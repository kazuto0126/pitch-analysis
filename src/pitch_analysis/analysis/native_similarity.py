"""Native XY comparison features; coordinate coverage never certifies accuracy."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import math
from statistics import median

from ..native_pose import validate_frame


GROUPS = ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
POLICY = {
    "version": "native_xy_hip_center_torso_median_30hz_v1", "development_revision": 0,
    "sampling_hz": 30, "nearest_frame_tie": "earlier_source_frame",
    "minimum_group_raw_coverage": 0.8, "minimum_comparable_groups": 4,
    "required_groups": ["shoulder", "hip", "knee"], "required_arm_groups_any": ["elbow", "wrist"],
    "group_weights": {name: 1. for name in GROUPS},
    "scale": "median positive shoulder-midpoint to hip-midpoint distance over complete clip",
    "origin": "per-frame bilateral hip midpoint", "coordinate_interpolation": False,
    "body_rotation": False, "horizontal_mirror": False, "native_score_is_accuracy": False,
    "coordinate_availability_is_visibility": False,
}


def sufficient_groups(groups):
    return (len(groups) >= POLICY["minimum_comparable_groups"]
            and set(POLICY["required_groups"]).issubset(groups)
            and bool(set(POLICY["required_arm_groups_any"]).intersection(groups)))


def _midpoint(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def build_native_features(frames: list[dict], *, fps_fraction: str, window: dict,
                          throwing_side: str) -> dict:
    """Select comparison copies only; denominators use original window frames."""
    if not isinstance(fps_fraction, str):
        raise ValueError("A positive rational FPS string is required")
    try:
        fps = Fraction(fps_fraction)
    except (ValueError, ZeroDivisionError):
        raise ValueError("A positive rational FPS string is required") from None
    if fps <= 0 or throwing_side not in ("LEFT", "RIGHT"):
        raise ValueError("Positive rational FPS and explicit throwing side are required")
    if not isinstance(frames, list) or not frames or not isinstance(window, dict):
        raise ValueError("Complete native frames and an explicit activity window are required")
    start, end = window.get("start_frame"), window.get("end_frame")
    if (type(start) is not int or type(end) is not int or not 0 <= start <= end < len(frames)
            or window.get("end_inclusive") is not True):
        raise ValueError("Activity bounds must be inclusive original frame indices")
    positions, torso, identity = [], [], None
    for index, frame in enumerate(frames):
        validate_frame(frame)
        if (frame["topology"] != "coco_17" or frame["frame_index"] != index
                or abs(frame["timestamp_ms"] - float(Fraction(index * 1000) / fps)) > 1e-9):
            raise ValueError("Features require a complete zero-origin COCO17 fractional-FPS timeline")
        current = (frame["pitch_id"], frame["backend"], frame["source_video_sha256"],
                   frame["image_size"]["width"], frame["image_size"]["height"])
        if identity is not None and identity != current:
            raise ValueError("Features cannot mix source clips or native backends")
        identity = current
        points = {item["name"]: (item["x_px"], item["y_px"]) for item in frame["landmarks"]
                  if item["coordinate_state"] == "model_observed"}
        positions.append(points)
        names = [side + "_" + joint for side in ("LEFT", "RIGHT") for joint in ("HIP", "SHOULDER")]
        if all(name in points for name in names):
            length = math.dist(_midpoint(points["LEFT_HIP"], points["RIGHT_HIP"]),
                               _midpoint(points["LEFT_SHOULDER"], points["RIGHT_SHOULDER"]))
            if length > 0:
                torso.append(length)
    scale = median(torso) if torso else None
    normalized, counts = [], {name: {"raw_coordinate_frames": 0, "normalized_raw_frames": 0} for name in GROUPS}
    for index in range(start, end + 1):
        points = positions[index]
        center = (_midpoint(points["LEFT_HIP"], points["RIGHT_HIP"])
                  if all(name in points for name in ("LEFT_HIP", "RIGHT_HIP")) else None)
        row = {}
        for group in GROUPS:
            names = [side + "_" + group.upper() for side in ("LEFT", "RIGHT")]
            observed = all(name in points for name in names)
            counts[group]["raw_coordinate_frames"] += int(observed)
            available = observed and center is not None and scale is not None
            counts[group]["normalized_raw_frames"] += int(available)
            row[group] = [[(points[name][axis] - center[axis]) / scale for axis in (0, 1)]
                          for name in names] if available else None
        normalized.append(row)
    denominator = end - start + 1
    groups = {name: {**value, "raw_frame_denominator": denominator,
                     "coordinate_coverage": value["raw_coordinate_frames"] / denominator,
                     "normalized_coverage": value["normalized_raw_frames"] / denominator,
                     "eligible": value["normalized_raw_frames"] / denominator >= POLICY["minimum_group_raw_coverage"]}
              for name, value in counts.items()}
    eligible = [name for name in GROUPS if groups[name]["eligible"]]
    result = {"schema_version": "native-similarity-features-v1", "policy": deepcopy(POLICY),
              "status": "features_prepared", "reason_codes": [],
              "clip_id": identity[0], "backend": identity[1], "source_video_sha256": identity[2],
              "image_size": {"width": identity[3], "height": identity[4]}, "throwing_side": throwing_side,
              "fps_fraction": f"{fps.numerator}/{fps.denominator}", "original_frame_count": len(frames),
              "window": {"start_frame": start, "end_frame": end, "end_inclusive": True,
                         "raw_frame_count": denominator, "duration_seconds": float(Fraction(end - start) / fps)},
              "torso_scale_px": scale, "torso_scale_source_frames": len(torso),
              "groups": groups, "eligible_groups": eligible, "samples": [],
              "pointwise_reliability": "unknown", "usable_for_analysis": None,
              "new_inference_calls": 0, "interpolated_coordinates": 0}
    if scale is None:
        result.update(status="insufficient_evidence", reason_codes=["insufficient_body_scale"])
    elif not sufficient_groups(eligible):
        result.update(status="insufficient_evidence", reason_codes=["insufficient_group_coverage"])
    if scale is not None:
        target_count = math.floor(Fraction(end - start) / fps * POLICY["sampling_hz"]) + 1
        for sample_index in range(target_count):
            target_time = Fraction(start) / fps + Fraction(sample_index, POLICY["sampling_hz"])
            target_frame = target_time * fps
            earlier = math.floor(target_frame)
            index = earlier if target_frame - earlier <= Fraction(1, 2) else earlier + 1
            index = min(end, max(start, index))
            source_time = Fraction(index) / fps
            result["samples"].append({"sample_index": sample_index, "source_frame_index": index,
                "timestamp_seconds": float(source_time), "timestamp_seconds_fraction": str(source_time),
                "target_timestamp_seconds": float(target_time), "target_timestamp_seconds_fraction": str(target_time),
                "sampling_error_seconds": float(source_time - target_time),
                "groups": deepcopy(normalized[index - start])})
    result["sample_count"] = len(result["samples"])
    result["unique_sampled_source_frames"] = len({row["source_frame_index"] for row in result["samples"]})
    return result
