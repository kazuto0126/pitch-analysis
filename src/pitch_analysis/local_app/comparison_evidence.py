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


def closest_alignment(comparison, catalog, query_sha, query_timeline):
    side = comparison.get("query_throwing_side")
    if (side not in ("LEFT", "RIGHT")
            or comparison.get("numerical_coverage_status") != "compared"
            or comparison.get("query_source_video_sha256") != query_sha):
        return None
    peers = [p for p in comparison["pitchers"] if p["throwing_side"] == side]
    if (len(peers) != 3 or len({p["pitcher_id"] for p in peers}) != 3
            or any(p["status"] != "compared" or not _distance(p["distance"]) for p in peers)):
        return None
    pitcher = min(peers, key=lambda p: p["distance"])
    clips = [
        clip for clip in comparison["reference_comparisons"]
        if clip["pitcher_id"] == pitcher["pitcher_id"]
        and clip["throwing_side"] == side and clip["status"] == "compared"
        and clip["source_video_sha256"] != query_sha
        and clip["alignment"]["status"] == "aligned" and _distance(clip["alignment"]["distance"])
    ]
    if not clips:
        return None
    clip = min(clips, key=lambda c: (c["alignment"]["distance"], c["pitch_id"]))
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
    return {
        "pitcher_id": pitcher["pitcher_id"], "pitcher_name": pitcher["display_name"],
        "pitch_id": clip["pitch_id"], "pitcher_distance": pitcher["distance"],
        "clip_distance": alignment["distance"], "frame_pairs": pairs,
    }, video_ref, record
