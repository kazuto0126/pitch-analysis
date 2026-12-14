"""Display aligned native model XY geometry without changing comparison data.

Calculated angles describe the model's image projection. Neither a numerical
angle nor a coordinate-state label establishes human visibility or accuracy.
"""

import math
from numbers import Real

from ..geometry import joint_angle


def _finite_number(value):
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)
    except (OverflowError, TypeError):
        return False


def _frames_by_index(frames):
    try:
        frames = iter(frames)
    except TypeError as exc:
        raise ValueError("Original-frame dictionaries are required") from exc
    indexed = {}
    for frame in frames:
        if not isinstance(frame, dict):
            raise ValueError("Original-frame dictionaries are required")
        index = frame.get("frame_index")
        if type(index) is not int or index < 0 or index in indexed:
            raise ValueError("Original frame_index values must be unique nonnegative integers")
        landmarks = frame.get("landmarks")
        if isinstance(landmarks, (list, tuple)):
            names = [point["name"] for point in landmarks
                     if isinstance(point, dict) and isinstance(point.get("name"), str)]
            if len(set(names)) != len(names):
                raise ValueError("Duplicate landmark names make a frame ambiguous")
        indexed[index] = frame
    return indexed


# The throwing arm counts as pointing toward the camera at a frame when its on-screen
# length (shoulder-elbow plus elbow-wrist, over torso length) falls below this fraction of
# the same clip's typical longest value (see PEAK_PERCENTILE). Fixed a priori on 12/14 (design
# 2026-12-14-more-moment-feedback); never tuned on evaluated clips.
FORESHORTENED_BELOW = 0.75
PEAK_PERCENTILE = 0.9


def _coordinates(frame, names):
    """(list of (x, y) or None, status) for observed in-image joints, in the given order."""
    if frame is None:
        return None, "missing_coordinates"
    size = frame.get("image_size")
    if (not isinstance(size, dict)
            or any(type(size.get(key)) is not int or size[key] <= 0 for key in ("width", "height"))):
        return None, "missing_coordinates"
    landmarks = frame.get("landmarks")
    if not isinstance(landmarks, (list, tuple)):
        return None, "missing_coordinates"
    points = {point["name"]: point for point in landmarks
              if isinstance(point, dict) and isinstance(point.get("name"), str)}
    selected = [points.get(name) for name in names]
    if any(point is None or point.get("coordinate_state") != "model_observed"
           or not _finite_number(point.get("x_px")) or not _finite_number(point.get("y_px"))
           for point in selected):
        return None, "missing_coordinates"
    coordinates = [(point["x_px"], point["y_px"]) for point in selected]
    if any(not (0 <= x < size["width"] and 0 <= y < size["height"]) for x, y in coordinates):
        return None, "outside_source_image"
    return coordinates, None


def _angle(frame, names):
    coordinates, status = _coordinates(frame, names)
    if coordinates is None:
        return None, status
    # Keep original pixel aspect ratio. There is no score/visibility gate and
    # no independent width/height normalization, interpolation or smoothing.
    angle = joint_angle(*coordinates)
    if angle is None or not math.isfinite(angle):
        return None, "degenerate_geometry"
    return angle, "calculated_from_model_xy"


def angle_roles(throwing_side):
    """Joint triples for the two display angles of a LEFT or RIGHT thrower."""
    if throwing_side not in ("LEFT", "RIGHT"):
        raise ValueError("Explicit LEFT or RIGHT throwing_side is required")
    lead_side = "LEFT" if throwing_side == "RIGHT" else "RIGHT"
    return {
        "throwing_elbow": [f"{throwing_side}_{joint}" for joint in ("SHOULDER", "ELBOW", "WRIST")],
        "lead_knee": [f"{lead_side}_{joint}" for joint in ("HIP", "KNEE", "ANKLE")],
    }


def _torso(frame):
    """((hip_mid, shoulder_mid), status) from both hips and both shoulders."""
    coordinates, status = _coordinates(frame, ["LEFT_HIP", "RIGHT_HIP", "LEFT_SHOULDER", "RIGHT_SHOULDER"])
    if coordinates is None:
        return None, status
    (lhx, lhy), (rhx, rhy), (lsx, lsy), (rsx, rsy) = coordinates
    hip, shoulder = ((lhx + rhx) / 2, (lhy + rhy) / 2), ((lsx + rsx) / 2, (lsy + rsy) / 2)
    if math.hypot(shoulder[0] - hip[0], shoulder[1] - hip[1]) < 1:
        return None, "degenerate_geometry"
    return (hip, shoulder), None


def trunk_tilt(frame, throwing_side):
    """Signed degrees between hip-mid->shoulder-mid and image vertical.

    Rear-view input is required by the input contract, so the thrower's throwing side is
    image right for RIGHT and image left for LEFT; positive means leaning toward it.
    """
    if throwing_side not in ("LEFT", "RIGHT"):
        raise ValueError("Explicit LEFT or RIGHT throwing_side is required")
    torso, status = _torso(frame)
    if torso is None:
        return None, status
    (hx, hy), (sx, sy) = torso
    tilt = math.degrees(math.atan2(sx - hx, hy - sy))
    return (tilt if throwing_side == "RIGHT" else -tilt), "calculated_from_model_xy"


def arm_ratio(frame, throwing_side):
    """On-screen throwing-arm length over torso length, or None when not measurable."""
    torso, _ = _torso(frame)
    arm, _ = _coordinates(frame, [f"{throwing_side}_{joint}" for joint in ("SHOULDER", "ELBOW", "WRIST")])
    if torso is None or arm is None:
        return None
    (hx, hy), (sx, sy) = torso
    (ax, ay), (bx, by), (cx, cy) = arm
    return (math.hypot(bx - ax, by - ay) + math.hypot(cx - bx, cy - by)) / math.hypot(sx - hx, sy - hy)


def arm_toward_camera(frames, throwing_side):
    """{frame_index: True/False/None}; True when the arm is foreshortened against the clip peak."""
    ratios = {index: arm_ratio(frame, throwing_side) for index, frame in _frames_by_index(frames).items()}
    known = sorted(value for value in ratios.values() if value is not None)
    # The clip's reference length is its 90th percentile (nearest rank), not its maximum:
    # a single misplaced wrist can double the on-screen arm length and would otherwise flag
    # nearly every frame (found on the 12/14 demo clips).
    peak = known[math.ceil(PEAK_PERCENTILE * len(known)) - 1] if known else None
    return {index: None if value is None or not peak else value < FORESHORTENED_BELOW * peak
            for index, value in ratios.items()}


def measure(frame, role, roles, throwing_side):
    """(degrees, status) for one display role; trunk_tilt is signed, the others are joint angles."""
    if role == "trunk_tilt":
        return trunk_tilt(frame, throwing_side)
    return _angle(frame, roles[role])


DISPLAY_ROLES = ("throwing_elbow", "lead_knee", "trunk_tilt")


def build_angle_evidence(query_frames, reference_frames, frame_pairs, throwing_side):
    """Compute the display-only angles (two joint angles and trunk tilt) at every saved pair.

    Frame storage order is irrelevant; IDs must be unique. Pair order and
    repeated pairs are retained exactly. An absent ID never borrows a frame.
    """
    roles = angle_roles(throwing_side)
    query = _frames_by_index(query_frames)
    reference = _frames_by_index(reference_frames)
    if isinstance(frame_pairs, (str, bytes, dict)):
        raise ValueError("Original-frame pairs must contain two nonnegative integer IDs")
    try:
        pairs = list(frame_pairs)
    except TypeError as exc:
        raise ValueError("Original-frame pairs are required") from exc
    measurements = []
    for pair in pairs:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(type(index) is not int or index < 0 for index in pair)):
            raise ValueError("Original-frame pairs must contain two nonnegative integer IDs")
        q_index, r_index = pair
        row = {"query_frame": q_index, "reference_frame": r_index}
        for role in DISPLAY_ROLES:
            q_angle, q_status = measure(query.get(q_index), role, roles, throwing_side)
            r_angle, r_status = measure(reference.get(r_index), role, roles, throwing_side)
            row[role] = {"query_deg": q_angle, "reference_deg": r_angle,
                         "difference_deg": abs(q_angle - r_angle) if q_angle is not None and r_angle is not None else None,
                         "query_status": q_status, "reference_status": r_status}
        measurements.append(row)
    return {"schema_version": "aligned-model-xy-angles-v1", "coordinate_space": "original_image_pixels_xy",
            "pointwise_reliability": "unknown", "used_in_distance": False, "measurements": measurements}
