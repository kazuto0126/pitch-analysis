"""Where a query differs from a chosen template pitcher beyond its own spread.

For every query frame, each template ball contributes one value: the median of
its aligned reference frames. A frame is judged only when the query value and
at least MINIMUM_BALLS ball values exist; it differs when the query lies
outside the balls' min..max range by more than the measure's threshold.
Display only: nothing here enters distances or rankings.
"""

from statistics import median

from .angle_evidence import _frames_by_index
from .template_measures import MEASURES, measure

# Conservative floors for 2D skeleton jitter (design 5.3). Fixed constants:
# never tune them from evaluated cohort results.
MINIMUM_EXCESS_DEG = {"shoulder_tilt": 5.0, "elbow_height": 10.0}
MINIMUM_BALLS = 2
MAX_SEGMENTS = 3


def _pairs(value):
    if isinstance(value, (str, bytes, dict)):
        raise ValueError("Original-frame pairs must contain two nonnegative integer IDs")
    pairs = list(value)
    for pair in pairs:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(type(index) is not int or index < 0 for index in pair)):
            raise ValueError("Original-frame pairs must contain two nonnegative integer IDs")
    return [tuple(pair) for pair in pairs]


def _ball_values(ball, throwing_side, kind):
    """query frame -> median measure over that ball's paired reference frames."""
    grouped = {}
    for q, r in ball["pairs"]:
        value, _ = measure(ball["frames"].get(r), throwing_side, kind)
        if value is not None:
            grouped.setdefault(q, []).append(value)
    return {q: median(values) for q, values in grouped.items()}


def build_template_differences(query_frames, balls, throwing_side, *, pitcher_id, pitcher_name,
                               display_pitch_id):
    if throwing_side not in ("LEFT", "RIGHT"):
        raise ValueError("Explicit LEFT or RIGHT throwing_side is required")
    query = _frames_by_index(query_frames)
    prepared = []
    for item in balls:
        if not isinstance(item, dict) or not isinstance(item.get("pitch_id"), str):
            raise ValueError("Each template ball needs a pitch_id, frames and pairs")
        prepared.append({"pitch_id": item["pitch_id"], "frames": _frames_by_index(item["frames"]),
                         "pairs": _pairs(item["pairs"])})
    ids = [item["pitch_id"] for item in prepared]
    if len(set(ids)) != len(ids) or display_pitch_id not in ids:
        raise ValueError("The display ball must be one of the uniquely identified template balls")
    display = prepared[ids.index(display_pitch_id)]

    judged, segments = set(), []
    for kind in MEASURES:
        per_ball = [_ball_values(item, throwing_side, kind) for item in prepared]
        current = None
        for q in sorted(query):
            value, _ = measure(query[q], throwing_side, kind)
            values = [found[q] for found in per_ball if q in found]
            row = None
            if value is not None and len(values) >= MINIMUM_BALLS:
                judged.add(q)
                low, high = min(values), max(values)
                excess = value - high if value > high else low - value if value < low else 0.0
                if excess > MINIMUM_EXCESS_DEG[kind]:
                    row = {"q": q, "direction": "above" if value > high else "below", "excess": excess,
                           "value": value, "low": low, "high": high}
            if (row and current and current["direction"] == row["direction"]
                    and current["end_query_frame"] == q - 1):
                current["end_query_frame"] = q
                if row["excess"] > current["best"]["excess"]:
                    current["best"] = row
            elif row:
                current = {"measure": kind, "direction": row["direction"], "start_query_frame": q,
                           "end_query_frame": q, "best": row}
                segments.append(current)
            else:
                current = None

    if not judged:
        # Never let "nothing could be judged" read as "no difference".
        return {"schema_version": "template-differences-v1", "status": "unavailable",
                "pitcher_id": pitcher_id, "reason": "no_judgeable_frames"}
    output = []
    for segment in segments:
        best = segment.pop("best")
        partners = sorted(r for q, r in display["pairs"] if q == best["q"])
        segment.update(representative_query_frame=best["q"],
                       representative_reference_frame=partners[(len(partners) - 1) // 2] if partners else None,
                       query_deg=best["value"], reference_min_deg=best["low"], reference_max_deg=best["high"],
                       excess_deg=best["excess"])
        output.append(segment)
    output.sort(key=lambda item: (-item["excess_deg"], item["representative_query_frame"]))
    return {"schema_version": "template-differences-v1", "status": "ready", "pitcher_id": pitcher_id,
            "pitcher_name": pitcher_name, "display_pitch_id": display_pitch_id,
            "reference_ball_count": len(prepared), "thresholds_deg": dict(MINIMUM_EXCESS_DEG),
            "minimum_balls": MINIMUM_BALLS, "judged_frame_count": len(judged),
            "segments": output[:MAX_SEGMENTS], "coordinate_space": "original_image_pixels_xy",
            "pointwise_reliability": "unknown", "used_in_distance": False}
