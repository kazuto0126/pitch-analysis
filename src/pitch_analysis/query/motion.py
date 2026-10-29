"""Uncalibrated, pose-only throwing-side and single-activity evidence.

This revision-zero development policy is fixed before replaying real clips.
Activity bounds are not preparation, foot plant, release or follow-through
annotations. Model coordinates and scores do not establish pointwise accuracy.
"""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import math
from statistics import median

from ..native_pose import COMMON_JOINTS, validate_frame


POLICY = {
    "version": "automatic_native_motion_v1",
    "development_revision": 0,
    "minimum_bilateral_arm_coordinate_coverage": 0.8,
    "arm_speed_percentile": 0.9,
    "minimum_arm_speed_ratio": 1.25,
    "minimum_arm_speed_torso_per_second": 0.15,
    "activity_speed_percentile": 0.9,
    "activity_percentile_multiplier": 0.15,
    "minimum_activity_speed_torso_per_second": 0.15,
    "maximum_activity_gap_seconds": 0.25,
    "minimum_activity_duration_seconds": 0.25,
    "activity_padding_seconds": 0.2,
    "timestamp_tolerance_ms": 1.0,
    "coordinate_interpolation": False,
    "score_used_as_visibility": False,
}


def _percentile(values, fraction):
    """Linear percentile, specified explicitly for repeatable small samples."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower, upper = math.floor(position), math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _validate(frames, fps_fraction):
    if not isinstance(fps_fraction, str):
        raise ValueError("Positive exact fractional FPS must be a string")
    try:
        fps = Fraction(fps_fraction)
    except (ValueError, ZeroDivisionError):
        raise ValueError("Positive exact fractional FPS is required") from None
    if fps <= 0:
        raise ValueError("Positive exact fractional FPS is required")
    if not isinstance(frames, list) or not frames:
        raise ValueError("A nonempty complete native frame list is required")
    identity = None
    positions = []
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise ValueError("Every native frame must be an object")
        validate_frame(frame)
        if frame["topology"] != "coco_17":
            raise ValueError("Automatic query motion requires native COCO17 frames")
        if (type(frame["frame_index"]) is not int or frame["frame_index"] != index
                or abs(Fraction(str(frame["timestamp_ms"]))
                       - Fraction(index * 1000, 1) / fps)
                >= Fraction(str(POLICY["timestamp_tolerance_ms"]))):
            raise ValueError("Native timeline must preserve zero-origin fractional FPS within 1 ms")
        current = (frame["pitch_id"], frame["backend"], frame["source_video_sha256"],
                   frame["image_size"]["width"], frame["image_size"]["height"])
        if identity is not None and current != identity:
            raise ValueError("Native frames must retain one source, subject ID, backend and image size")
        identity = current
        positions.append({point["name"]: (point["x_px"], point["y_px"])
                          for point in frame["landmarks"]
                          if point["coordinate_state"] == "model_observed"})
    return fps, positions


def _midpoint(left, right):
    return ((left[0] + right[0]) / 2, (left[1] + right[1]) / 2)


def _relative(point, origin, scale):
    return ((point[0] - origin[0]) / scale, (point[1] - origin[1]) / scale)


def _speed(left, right, fps):
    return math.dist(left, right) * float(fps)


def _segments(active_indices, fps):
    """Group above-threshold intervals, allowing only the fixed short gap."""
    groups = []
    maximum_gap = Fraction(str(POLICY["maximum_activity_gap_seconds"]))
    for index in active_indices:
        if not groups or Fraction(index - groups[-1][-1] - 1, 1) / fps > maximum_gap:
            groups.append([index])
        else:
            groups[-1].append(index)
    minimum_duration = Fraction(str(POLICY["minimum_activity_duration_seconds"]))
    return [(group[0] - 1, group[-1]) for group in groups
            if Fraction(group[-1] - group[0] + 1, 1) / fps >= minimum_duration]


def assess_query_motion(frames: list[dict], *, fps_fraction: str) -> dict:
    """Assess one complete original timeline without metadata or human events.

    The side estimate requires bilateral coordinate availability; missing points
    remain missing. Speeds are body-relative torso lengths per second, with
    native-score values retained only in the caller's raw data. A successful
    assessment does not prove a pitch, its completeness, or accurate joints.
    """
    fps, positions = _validate(frames, fps_fraction)
    count = len(positions)
    result = {
        "schema_version": "automatic-query-motion-v1",
        "scope": "automatic_activity_and_throwing_side",
        "status": "insufficient_evidence", "evidence_status": "automatic_unreviewed",
        "policy": deepcopy(POLICY), "reason_codes": [],
        "frame_count": count, "fps_fraction": f"{fps.numerator}/{fps.denominator}",
        "time_rule": "frame_index / fps_fraction", "frame_index_base": 0,
        "throwing_side": None, "side_evidence": {}, "motion_window": None,
        "activity_evidence": {}, "edge_truncation_warning": False,
        "motion_completeness_confirmed": None,
        "pointwise_reliability": "unknown", "usable_for_analysis": None,
        "human_intervention_required": False,
    }
    torso_names = ("LEFT_SHOULDER", "RIGHT_SHOULDER", "LEFT_HIP", "RIGHT_HIP")
    torso_lengths = []
    for points in positions:
        if all(name in points for name in torso_names):
            length = math.dist(_midpoint(points["LEFT_SHOULDER"], points["RIGHT_SHOULDER"]),
                               _midpoint(points["LEFT_HIP"], points["RIGHT_HIP"]))
            if length > 0:
                torso_lengths.append(length)
    if not torso_lengths:
        result["reason_codes"] = ["insufficient_body_scale"]
        result["side_evidence"] = {"torso_scale_px": None, "torso_scale_frames": 0}
        return result
    scale = median(torso_lengths)
    centered, arms = [], {"LEFT": [], "RIGHT": []}
    simultaneous_count = 0
    for points in positions:
        hips_present = all(name in points for name in ("LEFT_HIP", "RIGHT_HIP"))
        center = _midpoint(points["LEFT_HIP"], points["RIGHT_HIP"]) if hips_present else None
        centered.append({name: _relative(points[name], center, scale) for name in COMMON_JOINTS
                         if center is not None and name in points})
        for side in arms:
            shoulder, wrist = f"{side}_SHOULDER", f"{side}_WRIST"
            arms[side].append(_relative(points[wrist], points[shoulder], scale)
                              if hips_present and shoulder in points and wrist in points else None)
        if all(arms[side][-1] is not None for side in arms):
            simultaneous_count += 1
    arm_speeds, availability = {}, {}
    for side, relative_positions in arms.items():
        speeds = [_speed(previous, current, fps)
                  for previous, current in zip(relative_positions, relative_positions[1:])
                  if previous is not None and current is not None]
        available = sum(point is not None for point in relative_positions)
        availability[side] = {
            "coordinate_frames": available, "coordinate_frame_denominator": count,
            "coordinate_coverage": available / count, "speed_intervals": len(speeds),
            "speed_interval_denominator": max(0, count - 1),
            "speed_percentile_torso_per_second": _percentile(speeds, POLICY["arm_speed_percentile"]),
        }
        arm_speeds[side] = availability[side]["speed_percentile_torso_per_second"]
    result["side_evidence"] = {
        "torso_scale_px": scale, "torso_scale_frames": len(torso_lengths),
        "bilateral_coordinate_frames": simultaneous_count,
        "coordinate_frame_denominator": count,
        "bilateral_coordinate_coverage": simultaneous_count / count,
        "arms": availability,
        "speed_definition": "adjacent wrist-minus-same-side-shoulder XY / median torso length / elapsed seconds",
    }
    if simultaneous_count / count < POLICY["minimum_bilateral_arm_coordinate_coverage"]:
        result["reason_codes"].append("insufficient_bilateral_arm_coverage")
    elif any(value is None for value in arm_speeds.values()):
        result["reason_codes"].append("insufficient_adjacent_arm_samples")
    else:
        leading = max(arm_speeds, key=arm_speeds.get)
        other = "LEFT" if leading == "RIGHT" else "RIGHT"
        if (arm_speeds[leading] > POLICY["minimum_arm_speed_torso_per_second"]
                and arm_speeds[leading] >= arm_speeds[other] * POLICY["minimum_arm_speed_ratio"]):
            result["throwing_side"] = leading
        else:
            result["reason_codes"].append("ambiguous_throwing_side")
    energy, joint_counts = [None], [0]
    for previous, current in zip(centered, centered[1:]):
        speeds = [_speed(previous[name], current[name], fps) for name in COMMON_JOINTS
                  if name in previous and name in current]
        energy.append(median(speeds) if speeds else None)
        joint_counts.append(len(speeds))
    observed_energy = [value for value in energy if value is not None]
    energy_percentile = _percentile(observed_energy, POLICY["activity_speed_percentile"])
    threshold = max(POLICY["minimum_activity_speed_torso_per_second"],
                    (energy_percentile or 0) * POLICY["activity_percentile_multiplier"])
    active = [index for index, value in enumerate(energy) if value is not None and value > threshold]
    segments = _segments(active, fps)
    result["activity_evidence"] = {
        "speed_definition": "median adjacent speed of available hip-centered 12 joints / median torso length",
        "activity_percentile_torso_per_second": energy_percentile,
        "threshold_torso_per_second": threshold,
        "observed_intervals": len(observed_energy), "interval_denominator": max(0, count - 1),
        "active_interval_count": len(active),
        "joint_pair_counts_by_frame": joint_counts,
        "energy_torso_per_second_by_frame": energy,
        "segments_before_padding": [{"start_frame": start, "end_frame": end} for start, end in segments],
    }
    if not segments:
        result["reason_codes"].append("no_sustained_activity")
    elif len(segments) != 1:
        result["reason_codes"].append("multiple_activity_windows")
    else:
        start, end = segments[0]
        padding = math.ceil(Fraction(str(POLICY["activity_padding_seconds"])) * fps)
        padded_start, padded_end = max(0, start - padding), min(count - 1, end + padding)
        result["motion_window"] = {
            "start_frame": padded_start, "end_frame": padded_end, "end_inclusive": True,
            "start_seconds": float(Fraction(padded_start, 1) / fps),
            "end_seconds": float(Fraction(padded_end, 1) / fps),
            "start_seconds_fraction": str(Fraction(padded_start, 1) / fps),
            "end_seconds_fraction": str(Fraction(padded_end, 1) / fps),
            "raw_frame_count": padded_end - padded_start + 1,
            "basis": "pose activity, not biomechanical event annotations",
        }
        result["edge_truncation_warning"] = padded_start == 0 or padded_end == count - 1
    if not result["reason_codes"]:
        result["status"] = "motion_assessed"
    return result
