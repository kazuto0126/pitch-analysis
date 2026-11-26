"""The chosen template's own joint-angle range at each query frame.

For a query frame, each template ball contributes one value: the median angle
over its reference frames aligned to that query frame. With at least
MINIMUM_BALLS values the range is their min..max. Display only: nothing here
enters distances or rankings, and model XY angles have unknown reliability.
"""

from statistics import median

from .angle_evidence import _angle, _frames_by_index, angle_roles
from .template_differences import _pairs

MINIMUM_BALLS = 2


def build_template_angle_ranges(query_frames, balls, throwing_side, query_frames_needed):
    roles = angle_roles(throwing_side)
    query = _frames_by_index(query_frames)
    needed = sorted({int(q) for q in query_frames_needed if type(q) is int and q >= 0})
    per_ball = []
    for item in balls:
        if not isinstance(item, dict) or not isinstance(item.get("pitch_id"), str):
            raise ValueError("Each template ball needs a pitch_id, frames and pairs")
        frames = _frames_by_index(item["frames"])
        grouped = {role: {} for role in roles}
        for q, r in _pairs(item["pairs"]):
            for role, names in roles.items():
                value, _ = _angle(frames.get(r), names)
                if value is not None:
                    grouped[role].setdefault(q, []).append(value)
        per_ball.append({role: {q: median(values) for q, values in found.items()}
                         for role, found in grouped.items()})

    result = {}
    for q in needed:
        row = {}
        for role, names in roles.items():
            query_deg, query_status = _angle(query.get(q), names)
            values = [found[role][q] for found in per_ball if q in found[role]]
            enough = len(values) >= MINIMUM_BALLS
            row[role] = {"query_deg": query_deg, "query_status": query_status,
                         "low_deg": min(values) if enough else None,
                         "high_deg": max(values) if enough else None,
                         "ball_count": len(values)}
        result[str(q)] = row
    return {"schema_version": "template-angle-ranges-v1", "used_in_distance": False,
            "pointwise_reliability": "unknown", "minimum_balls": MINIMUM_BALLS, "frames": result}
