"""Comparison copies for completeness; source predictions are never changed.

An evaluation view must use only its visible frames to calculate body scale.
The temporary zero-origin copy required by the existing feature builder is
mapped back to the original rational timeline before it leaves this adapter.
"""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction

from ..analysis.native_similarity import GROUPS, build_native_features
from .motion import _validate


def build_completeness_features(frames: list[dict], *, fps_fraction: str,
                                throwing_side: str, window: dict | None = None) -> dict:
    """Build 30 Hz samples plus normalized availability for every source frame.

    ``window`` selects an inclusive, read-only view. Neither scale estimation
    nor sampled coordinates use frames outside that view. Original frame IDs
    and timestamps are restored in the returned representation.
    """
    fps, _ = _validate(frames, fps_fraction)
    if window is None:
        start, end = 0, len(frames) - 1
    else:
        start, end = window.get("start_frame"), window.get("end_frame")
        if (type(start) is not int or type(end) is not int
                or window.get("end_inclusive") is not True
                or not 0 <= start <= end < len(frames)):
            raise ValueError("Completeness views require inclusive original frame indices")
    local = deepcopy(frames[start:end + 1])
    for index, frame in enumerate(local):
        frame["frame_index"] = index
        frame["timestamp_ms"] = float(Fraction(index * 1000) / fps)
    result = build_native_features(
        local, fps_fraction=fps_fraction, throwing_side=throwing_side,
        window={"start_frame": 0, "end_frame": len(local) - 1, "end_inclusive": True})
    scale_available = result["torso_scale_px"] is not None
    availability = []
    for index, frame in enumerate(local, start):
        points = {point["name"] for point in frame["landmarks"]
                  if point["coordinate_state"] == "model_observed"}
        center_available = {"LEFT_HIP", "RIGHT_HIP"}.issubset(points)
        groups = [group for group in GROUPS if scale_available and center_available
                  and {f"LEFT_{group.upper()}", f"RIGHT_{group.upper()}"}.issubset(points)]
        availability.append({"source_frame_index": index, "groups": groups})
    origin = Fraction(start) / fps
    for sample in result["samples"]:
        sample["source_frame_index"] += start
        source_time = Fraction(sample["source_frame_index"]) / fps
        target_time = Fraction(sample["target_timestamp_seconds_fraction"]) + origin
        sample.update(timestamp_seconds=float(source_time),
                      timestamp_seconds_fraction=str(source_time),
                      target_timestamp_seconds=float(target_time),
                      target_timestamp_seconds_fraction=str(target_time),
                      sampling_error_seconds=float(source_time - target_time))
    result["original_frame_count"] = len(frames)
    result["window"].update(start_frame=start, end_frame=end)
    result["raw_group_availability"] = availability
    result["completeness_input_schema"] = "native-completeness-feature-view-v1"
    result["scale_scope"] = "only_original_frames_in_this_view"
    result["time_rule"] = "original_frame_index / fps_fraction"
    result["source_coordinates_modified"] = False
    return result
