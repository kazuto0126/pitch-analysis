"""Resolve a display pair from saved distances and a fixed reference catalog."""

from fractions import Fraction
import math

from ..query.input import _InspectionIssue, _check_timeline, _probe_video, _video_facts


def reference_timeline(path, frame_count, fps_fraction):
    """Verify browser seek timing against the catalog's original-frame timeline."""
    try:
        probed = _probe_video(path)
        facts, fps = _video_facts(probed)
        if fps != Fraction(fps_fraction):
            return None
        timeline = {}
        _check_timeline(probed, {**facts, "frame_count": frame_count}, fps, timeline)
        start = float(Fraction(str(timeline["first_native_pts_ms"])) / 1000
                      - Fraction(facts["native_format"]["start_time"]))
    except (_InspectionIssue, KeyError, TypeError, ValueError, OSError, ArithmeticError):
        return None
    if not math.isfinite(start) or start < 0:
        return None
    return {"frame_count": frame_count, "fps_fraction": f"{fps.numerator}/{fps.denominator}",
            "source_start_seconds": start}


def _distance(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _query_side(comparison, query_sha):
    side = comparison.get("query_throwing_side")
    if (side not in ("LEFT", "RIGHT")
            or comparison.get("numerical_coverage_status") != "compared"
            or comparison.get("query_source_video_sha256") != query_sha):
        return None
    return side


def _aligned_clips(comparison, pitcher_id, side, query_sha):
    clips = [
        clip for clip in comparison["reference_comparisons"]
        if clip["pitcher_id"] == pitcher_id
        and clip["throwing_side"] == side and clip["status"] == "compared"
        and clip["source_video_sha256"] != query_sha
        and clip["alignment"]["status"] == "aligned" and _distance(clip["alignment"]["distance"])
    ]
    return sorted(clips, key=lambda c: (c["alignment"]["distance"], c["pitch_id"]))


def _payload(pitcher, clip, pairs, selection):
    return {
        "pitcher_id": pitcher["pitcher_id"], "pitcher_name": pitcher["display_name"],
        "pitch_id": clip["pitch_id"], "pitcher_distance": pitcher["distance"],
        "clip_distance": clip["alignment"]["distance"], "frame_pairs": pairs, "selection": selection,
    }


def closest_alignment(comparison, catalog, query_sha, query_timeline):
    side = _query_side(comparison, query_sha)
    if side is None:
        return None
    peers = [p for p in comparison["pitchers"] if p["throwing_side"] == side]
    if (len(peers) != 3 or len({p["pitcher_id"] for p in peers}) != 3
            or any(p["status"] != "compared" or not _distance(p["distance"]) for p in peers)):
        return None
    pitcher = min(peers, key=lambda p: p["distance"])
    clips = _aligned_clips(comparison, pitcher["pitcher_id"], side, query_sha)
    if not clips:
        return None
    checked = _clip_evidence(comparison, catalog, clips[0], side, query_timeline)
    if checked is None:
        return None
    record, video_ref, pairs = checked
    return _payload(pitcher, clips[0], pairs, "closest"), video_ref, record


def template_alignment(comparison, catalog, query_sha, query_timeline, pitcher_id):
    """Aligned evidence for a user-chosen same-side pitcher: (result, None) or (None, reason)."""
    side = _query_side(comparison, query_sha)
    if side is None:
        return None, "evidence_mismatch"
    peers = [p for p in comparison["pitchers"] if p["throwing_side"] == side and p["pitcher_id"] == pitcher_id]
    if len(peers) != 1:
        return None, "unknown_or_other_side_pitcher"
    pitcher = peers[0]
    if pitcher["status"] != "compared" or not _distance(pitcher["distance"]):
        return None, "pitcher_not_compared"
    balls, display = [], None
    for clip in _aligned_clips(comparison, pitcher_id, side, query_sha):
        checked = _clip_evidence(comparison, catalog, clip, side, query_timeline)
        if checked is None:
            continue
        record, video_ref, pairs = checked
        if display is None:
            display = clip, record, video_ref, pairs
        balls.append({"pitch_id": clip["pitch_id"], "record": record, "pairs": pairs})
    if len(balls) < 2:
        return None, "insufficient_aligned_balls"
    clip, record, video_ref, pairs = display
    return {"payload": _payload(pitcher, clip, pairs, "template"), "video_ref": video_ref,
            "record": record, "balls": balls}, None


def _clip_evidence(comparison, catalog, clip, side, query_timeline):
    """Catalog/SHA/timeline-checked (record, video_ref, frame pairs) for one clip, or None."""
    matches = [
        row for row in catalog["records"]
        if row["pitcher_id"] == clip["pitcher_id"] and row["pitch_id"] == clip["pitch_id"]
        and row["throwing_side"] == side and row["status"] == "ready"
        and row["source_video_sha256"] == clip["source_video_sha256"]
    ]
    if len(matches) != 1:
        return None
    record = matches[0]
    video_ref = record["source_binding"]["source_refs"]["video_ref"]
    if (video_ref["sha256"] != clip["source_video_sha256"]
            or video_ref not in catalog["closure_refs"] or video_ref not in comparison["source_refs"]):
        return None
    query_evidence = comparison["query_feature_evidence"]
    if (query_evidence["original_frame_count"] != query_timeline["frame_count"]
            or Fraction(query_evidence["fps_fraction"]) != Fraction(query_timeline["fps_fraction"])
            or clip["source_frame_count"] != record["frame_count"]
            or Fraction(clip["source_fps_fraction"]) != Fraction(record["fps_fraction"])):
        return None
    alignment = clip["alignment"]
    if len(alignment["path"]) != alignment["path_length"] or len(alignment["path"]) < 2:
        return None
    pairs = []
    previous = (-1, -1)
    for step in alignment["path"]:
        a, b = step["left_source_frame_index"], step["right_source_frame_index"]
        if (type(a) is not int or type(b) is not int
                or not 0 <= a < query_timeline["frame_count"] or not 0 <= b < record["frame_count"]
                or a < previous[0] or b < previous[1]):
            return None
        if (a, b) != previous:
            pairs.append([a, b])
        previous = a, b
    if len(pairs) < 2:
        return None
    return record, video_ref, pairs
