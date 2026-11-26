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


def _angle(frame, names):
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


def build_angle_evidence(query_frames, reference_frames, frame_pairs, throwing_side):
    """Compute two display-only angles at every saved original-frame pair.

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
        for role, names in roles.items():
            q_angle, q_status = _angle(query.get(q_index), names)
            r_angle, r_status = _angle(reference.get(r_index), names)
            row[role] = {"query_deg": q_angle, "reference_deg": r_angle,
                         "difference_deg": abs(q_angle - r_angle) if q_angle is not None and r_angle is not None else None,
                         "query_status": q_status, "reference_status": r_status}
        measurements.append(row)
    return {"schema_version": "aligned-model-xy-angles-v1", "coordinate_space": "original_image_pixels_xy",
            "pointwise_reliability": "unknown", "used_in_distance": False, "measurements": measurements}
