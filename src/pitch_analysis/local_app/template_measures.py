"""Display-only 2D measures for template-pitcher difference hints.

Both measures describe the pose model's image projection in original pixels.
The horizontal component is taken as an absolute value, so left- and
right-handed throwers and arms pointing left or right share one scale.
Neither value is used in distances, and neither certifies a visible joint.
"""

import math

from .angle_evidence import _finite_number

MEASURES = ("shoulder_tilt", "elbow_height")

# Shoulder tilt is not judged when the shoulders' on-screen horizontal separation
# is below this fraction of torso length (mid-shoulder to mid-hip). Set a priori
# from geometry (1-2 px of point error swings the angle widely when the shoulders
# overlap), approved in view_mismatch_proposal_20261123; never tuned on an
# evaluated cohort.
SHOULDER_MIN_SEPARATION_RATIO = 0.3


def _point(frame, name):
    size = frame.get("image_size")
    landmarks = frame.get("landmarks")
    if (not isinstance(size, dict) or not isinstance(landmarks, (list, tuple))
            or any(type(size.get(key)) is not int or size[key] <= 0 for key in ("width", "height"))):
        return None, "missing_coordinates"
    found = [item for item in landmarks if isinstance(item, dict) and item.get("name") == name]
    if (len(found) != 1 or found[0].get("coordinate_state") != "model_observed"
            or not _finite_number(found[0].get("x_px")) or not _finite_number(found[0].get("y_px"))):
        return None, "missing_coordinates"
    x, y = found[0]["x_px"], found[0]["y_px"]
    if not (0 <= x < size["width"] and 0 <= y < size["height"]):
        return None, "outside_source_image"
    return (x, y), None


def measure(frame, throwing_side, kind):
    """Return (degrees, status) for one frame; degrees is None when unavailable.

    shoulder_tilt: atan2(T_shoulder.y - L_shoulder.y, |T_shoulder.x - L_shoulder.x|);
        positive means the throwing-side shoulder is lower in the image.
    elbow_height: atan2(T_shoulder.y - T_elbow.y, |T_elbow.x - T_shoulder.x|);
        positive means the throwing elbow is above the shoulder.
    """
    if throwing_side not in ("LEFT", "RIGHT"):
        raise ValueError("Explicit LEFT or RIGHT throwing_side is required")
    if kind not in MEASURES:
        raise ValueError("Unknown template measure")
    if not isinstance(frame, dict):
        return None, "missing_coordinates"
    lead = "LEFT" if throwing_side == "RIGHT" else "RIGHT"
    names = ((f"{lead}_SHOULDER", f"{throwing_side}_SHOULDER") if kind == "shoulder_tilt"
             else (f"{throwing_side}_SHOULDER", f"{throwing_side}_ELBOW"))
    points = []
    for name in names:
        value, status = _point(frame, name)
        if value is None:
            return None, status
        points.append(value)
    (ax, ay), (bx, by) = points
    if math.hypot(bx - ax, by - ay) < 1:
        return None, "degenerate_geometry"
    if kind == "shoulder_tilt":
        hips = []
        for name in ("LEFT_HIP", "RIGHT_HIP"):
            value, status = _point(frame, name)
            if value is None:
                return None, status
            hips.append(value)
        torso = math.hypot((ax + bx) / 2 - (hips[0][0] + hips[1][0]) / 2,
                           (ay + by) / 2 - (hips[0][1] + hips[1][1]) / 2)
        if torso < 1:
            return None, "degenerate_geometry"
        if abs(bx - ax) < SHOULDER_MIN_SEPARATION_RATIO * torso:
            return None, "shoulders_overlap"
        # a = lead shoulder, b = throwing shoulder; image y grows downward.
        return math.degrees(math.atan2(by - ay, abs(bx - ax))), "calculated_from_model_xy"
    # a = throwing shoulder, b = throwing elbow.
    return math.degrees(math.atan2(ay - by, abs(bx - ax))), "calculated_from_model_xy"
