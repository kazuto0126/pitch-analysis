"""The chosen template's own joint-angle range at each query frame.

For a query frame, each template ball contributes one value: the median angle
over its reference frames aligned to that query frame. With at least
MINIMUM_BALLS values the range is their min..max. Throwing-elbow values are
taken only from frames where the arm does not point toward the camera; the
query frame carries the same flag. Trunk tilt is signed toward the throwing
side. Display only: nothing here enters distances or rankings, and model XY
angles have unknown reliability.
"""

from statistics import median

from .angle_evidence import DISPLAY_ROLES, _frames_by_index, angle_roles, arm_toward_camera, measure
from .angle_evidence import FORESHORTENED_BELOW
from .template_differences import _pairs

MINIMUM_BALLS = 2


def build_template_angle_ranges(query_frames, balls, throwing_side, query_frames_needed):
    roles = angle_roles(throwing_side)
    query = _frames_by_index(query_frames)
    query_camera = arm_toward_camera(query_frames, throwing_side)
    needed = sorted({int(q) for q in query_frames_needed if type(q) is int and q >= 0})
    per_ball, camera_balls = [], {}
    for item in balls:
        if not isinstance(item, dict) or not isinstance(item.get("pitch_id"), str):
            raise ValueError("Each template ball needs a pitch_id, frames and pairs")
        frames = _frames_by_index(item["frames"])
        camera = arm_toward_camera(item["frames"], throwing_side)
        grouped = {role: {} for role in DISPLAY_ROLES}
        hidden = set()
        for q, r in _pairs(item["pairs"]):
            for role in DISPLAY_ROLES:
                value, _ = measure(frames.get(r), role, roles, throwing_side)
                if value is None:
                    continue
                if role == "throwing_elbow" and camera.get(r) is not False:
                    hidden.add(q)  # elbow angle exists but the arm points at the camera (or is unmeasurable)
                    continue
                grouped[role].setdefault(q, []).append(value)
        for q in hidden - set(grouped["throwing_elbow"]):
            camera_balls[q] = camera_balls.get(q, 0) + 1
        per_ball.append({role: {q: median(values) for q, values in found.items()}
                         for role, found in grouped.items()})

    result = {}
    for q in needed:
        row = {}
        for role in DISPLAY_ROLES:
            query_deg, query_status = measure(query.get(q), role, roles, throwing_side)
            values = [found[role][q] for found in per_ball if q in found[role]]
            enough = len(values) >= MINIMUM_BALLS
            row[role] = {"query_deg": query_deg, "query_status": query_status,
                         "low_deg": min(values) if enough else None,
                         "high_deg": max(values) if enough else None,
                         "ball_count": len(values)}
        row["throwing_elbow"]["query_arm_toward_camera"] = query_camera.get(q)
        row["throwing_elbow"]["toward_camera_ball_count"] = camera_balls.get(q, 0)
        result[str(q)] = row
    return {"schema_version": "template-angle-ranges-v2", "used_in_distance": False,
            "pointwise_reliability": "unknown", "minimum_balls": MINIMUM_BALLS,
            "foreshortened_below": FORESHORTENED_BELOW, "frames": result}
