"""Automatic bracketing evidence, separate from confirmed events and raw pose."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import math
from pathlib import Path
from statistics import median

from ..native_pose_io import BoundReader, read_json, reference, sha256, write_json
from .motion import _midpoint, _percentile, _validate, assess_query_motion


POLICY = {
    "version": "automatic_native_boundary_bracketing_v1", "development_revision": 1,
    "velocity_lag_seconds": .1, "velocity_median_radius_seconds": .05,
    "minimum_signal_window_fraction": .6,
    "arm_high_percentile": .95, "arm_high_multiplier": .5,
    "minimum_arm_high_torso_per_second": 1., "maximum_burst_gap_seconds": .25,
    "minimum_burst_active_seconds": .1, "quiet_arm_fraction": .25,
    "prefix_search_seconds": .3, "minimum_prefix_seconds": .1,
    "minimum_recovery_seconds": .15, "padding_seconds": .2,
    "minimum_vertical_torso_fraction": .5, "minimum_knee_below_hip_fraction": .1,
    "minimum_ankle_below_knee_fraction": .1, "maximum_ankle_height_difference_fraction": .5,
    "coordinate_interpolation": False, "raw_coordinate_smoothing": False,
    "human_event_input": False, "used_by_existing_distances": False,
}


def _runs(mask):
    result = []
    for index, active in enumerate(mask):
        if active:
            if not result or result[-1][-1] != index - 1:
                result.append([index])
            else:
                result[-1].append(index)
    return result


def _support(points, scale):
    names = [side + "_" + joint for side in ("LEFT", "RIGHT")
             for joint in ("SHOULDER", "HIP", "KNEE", "ANKLE")]
    if not all(name in points for name in names):
        return None
    shoulders = _midpoint(points["LEFT_SHOULDER"], points["RIGHT_SHOULDER"])
    hips = _midpoint(points["LEFT_HIP"], points["RIGHT_HIP"])
    if hips[1] - shoulders[1] < scale * POLICY["minimum_vertical_torso_fraction"]:
        return False
    for side in ("LEFT", "RIGHT"):
        hip, knee, ankle = (points[side + "_" + joint][1] for joint in ("HIP", "KNEE", "ANKLE"))
        if (knee - hip < scale * POLICY["minimum_knee_below_hip_fraction"]
                or ankle - knee < scale * POLICY["minimum_ankle_below_knee_fraction"]):
            return False
    return abs(points["LEFT_ANKLE"][1] - points["RIGHT_ANKLE"][1]) <= scale * POLICY["maximum_ankle_height_difference_fraction"]


def assess_query_boundaries(frames: list[dict], *, fps_fraction: str) -> dict:
    """Produce automatic context evidence; never certify physical phases/accuracy."""
    base = assess_query_motion(frames, fps_fraction=fps_fraction)
    fps, positions = _validate(frames, fps_fraction)
    count = len(frames)
    result = {"schema_version": "automatic-query-boundaries-v1", "policy": deepcopy(POLICY),
              "status": "unresolved", "reason_codes": [], "frame_count": count,
              "fps_fraction": str(fps), "evidence_status": "automatic_unreviewed",
              "throwing_side": base["throwing_side"], "baseline_motion_window": base["motion_window"],
              "suggested_window": None, "suggested_window_used_for_distance": False,
              "prefix_context": None, "recovery_context": None, "burst_candidates": [],
              "motion_completeness_confirmed": None, "human_ground_truth": False,
              "pointwise_reliability": "unknown", "usable_for_analysis": None,
              "new_inference_calls": 0, "precise_biomechanical_events": None}
    side = base["throwing_side"]
    scale = base["side_evidence"].get("torso_scale_px")
    if side is None or scale is None:
        result["reason_codes"] = ["throwing_side_or_body_scale_unavailable"]
        return result
    lag = max(1, math.ceil(Fraction(str(POLICY["velocity_lag_seconds"])) * fps))
    radius = max(1, math.floor(Fraction(str(POLICY["velocity_median_radius_seconds"])) * fps))
    arms = []
    for points in positions:
        names = [side + "_" + joint for joint in ("SHOULDER", "ELBOW", "WRIST")]
        arms.append([tuple((points[name][axis] - points[names[0]][axis]) / scale for axis in (0, 1))
                     for name in names[1:]] if all(name in points for name in names) else None)
    raw = [None] * count
    for index in range(lag, count):
        if arms[index] is not None and arms[index-lag] is not None:
            raw[index] = median(math.dist(a, b) * float(fps) / lag
                                for a, b in zip(arms[index-lag], arms[index], strict=True))
    energy = []
    for index in range(count):
        block = raw[max(0, index-radius):min(count, index+radius+1)]
        valid = [value for value in block if value is not None]
        energy.append(median(valid) if len(valid) >= math.ceil(len(block) * POLICY["minimum_signal_window_fraction"]) else None)
    values = [value for value in energy if value is not None]
    threshold = max(POLICY["minimum_arm_high_torso_per_second"],
                    (_percentile(values, POLICY["arm_high_percentile"]) or 0) * POLICY["arm_high_multiplier"])
    groups = []
    for index, value in enumerate(energy):
        if value is not None and value > threshold:
            if not groups or Fraction(index - groups[-1][-1] - 1, 1) / fps > Fraction(str(POLICY["maximum_burst_gap_seconds"])):
                groups.append([index])
            else:
                groups[-1].append(index)
    groups = [group for group in groups if Fraction(len(group), 1) / fps >= Fraction(str(POLICY["minimum_burst_active_seconds"]))]
    result["burst_candidates"] = [{"start_frame": group[0], "end_frame": group[-1], "above_threshold_frames": len(group)} for group in groups]
    quiet_threshold = threshold * POLICY["quiet_arm_fraction"]
    support = [_support(points, scale) for points in positions]
    quiet_support = [supported is True and value is not None and value <= quiet_threshold
                     for supported, value in zip(support, energy, strict=True)]
    result["signal_evidence"] = {"lag_frames": lag, "median_radius_frames": radius,
        "torso_scale_px": scale, "arm_high_threshold": threshold, "quiet_arm_threshold": quiet_threshold,
        "filtered_arm_speed_by_frame": energy, "support_posture_by_frame": support,
        "quiet_support_by_frame": quiet_support, "coordinate_frame_denominator": count,
        "arm_coordinate_frames": sum(row is not None for row in arms),
        "signal_is_joint_accuracy": False}
    if len(groups) != 1:
        result["reason_codes"] = ["no_distinct_arm_activity" if not groups else "multiple_arm_activity_bursts"]
        return result
    burst_start, burst_end = groups[0][0], groups[0][-1]
    runs = _runs(quiet_support)
    prefixes = [run for run in runs if run[-1] < burst_start and Fraction(run[0], 1) / fps <= Fraction(str(POLICY["prefix_search_seconds"]))
                and Fraction(len(run), 1) / fps >= Fraction(str(POLICY["minimum_prefix_seconds"]))]
    recoveries = [run for run in runs if run[0] > burst_end
                  and Fraction(len(run), 1) / fps >= Fraction(str(POLICY["minimum_recovery_seconds"]))]
    prefix, recovery = (prefixes[0] if prefixes else None), (recoveries[0] if recoveries else None)
    for key, run in (("prefix_context", prefix), ("recovery_context", recovery)):
        if run is not None:
            result[key] = {"start_frame": run[0], "end_frame": run[-1], "source_frames": len(run)}
    if prefix is None:
        result["reason_codes"].append("no_initial_support_context")
    if recovery is None:
        result["reason_codes"].append("no_recovery_support_context")
    if prefix is not None and recovery is not None:
        padding = math.ceil(Fraction(str(POLICY["padding_seconds"])) * fps)
        # Use the minimum supported recovery duration, not its entire walking tail.
        recovery_end = recovery[0] + math.ceil(Fraction(str(POLICY["minimum_recovery_seconds"])) * fps) - 1
        start, end = max(0, prefix[0]-padding), min(count-1, recovery_end+padding)
        result.update(status="bracketed_activity", suggested_window={
            "start_frame": start, "end_frame": end, "end_inclusive": True,
            "start_seconds_fraction": str(Fraction(start, 1)/fps),
            "end_seconds_fraction": str(Fraction(end, 1)/fps),
            "touches_clip_start": start == 0, "touches_clip_end": end == count-1,
            "basis": "automatic quiet support before and after one arm-activity burst; not exact phases"})
    return result


def write_query_boundary_assessment(root, query_dir, output):
    """Assess saved immutable query evidence without new model calls."""
    from .pose import read_automatic_query_pose
    root = Path(root).resolve(strict=True)
    query_dir, output = Path(query_dir), Path(output)
    query_dir = (query_dir if query_dir.is_absolute() else root/query_dir).resolve(strict=True)
    output = (output if output.is_absolute() else root/output).resolve()
    if (not query_dir.is_relative_to(root/"analysis_results") or output.exists()
            or not output.is_relative_to(root/"analysis_results") or output == root/"analysis_results"):
        raise ValueError("Saved project query and fresh analysis_results output required")
    query = read_json(query_dir/"job.json")
    if (query.get("schema_version") != "automatic-query-job-v1" or query.get("evidence_status") != "automatic_unreviewed"
            or query.get("human_overlay_review") is not None or query.get("reference_promotion") is not False
            or query.get("status") not in ("motion_prepared", "insufficient_evidence")):
        raise ValueError("A completed unreviewed native query is required")
    if query.get("pose_ref") is None or query.get("motion_ref") is None:
        reason_codes = query.get("reason_codes")
        message = "Saved pose and motion evidence is required for boundary assessment."
        if query["status"] == "insufficient_evidence" and isinstance(reason_codes, list) and reason_codes:
            message += f" The automatic query stopped with {', '.join(map(str, reason_codes))}."
        raise ValueError(message)
    refs = [reference(root,query_dir/"job.json"), query["pose_ref"], query["motion_ref"]]
    reader = BoundReader(root,refs)
    if reader.path(query["pose_ref"]) != query_dir/"pose/job.json" or reader.path(query["motion_ref"]) != query_dir/"motion.json":
        raise ValueError("Query stages must bind their own sibling files")
    manifest, rows = read_automatic_query_pose(root,query_dir/"pose")
    if manifest["query_id"] != query["query_id"]:
        raise ValueError("Query/native identities differ")
    fps = manifest["timebase"]["fps_fraction"]
    if reader.json(query["motion_ref"]) != assess_query_motion(rows,fps_fraction=fps):
        raise ValueError("Saved baseline motion differs from native source")
    pose_job = reader.json(query["pose_ref"])
    refs += [pose_job["native_manifest_ref"],pose_job["native_keypoints_ref"],*manifest["source_refs"]]
    refs = list({(ref["path"],ref["sha256"]):ref for ref in refs}.values())
    result = assess_query_boundaries(rows,fps_fraction=fps)
    result.update(source_refs=refs,implementation_sha256=sha256(Path(__file__)),source_query_id=query["query_id"])
    bound = BoundReader(root,refs)
    for ref in refs:
        bound.path(ref)
    output.mkdir(parents=True,exist_ok=False)
    write_json(output/"boundaries.json",result)
    return result
