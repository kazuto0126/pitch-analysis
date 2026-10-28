"""Automatic, source-image-only initialization over full-frame detections.

This development baseline assumes a rear-view pitcher is a uniquely dominant
foreground body. It is not player identity recognition or calibrated accuracy.
No stored operator selection, pose, events, pitcher metadata or GT is consumed.
"""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import math
from numbers import Real
from statistics import median

from ..native_person_boxes import FINAL_SCORE_THRESHOLD
from ..native_seeded_track import associate_saved_boxes, _validated_frames


POLICY = {
    "version": "automatic_full_frame_height_dominance_v1",
    "development_revision": 0,
    "observation_seconds": 0.5,
    "minimum_height_fraction": 0.25,
    "minimum_height_to_width": 1.2,
    "maximum_height_to_width": 5.0,
    "maximum_edge_extension_fraction": 0.02,
    "minimum_observation_coverage": 0.8,
    "minimum_height_margin_ratio": 1.2,
    "detector_score_threshold": FINAL_SCORE_THRESHOLD,
    "automatic_reacquisition": False,
}


def _finite(value):
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def _whole_image_records(records, width, height, fps):
    """Whitelist native detection facts and reject manually cropped evidence.

    Saved eligibility and selected_* are deliberately ignored. The unchanged
    detector score/class and image bounds define eligibility here. A historical
    detector crop/ROI must describe the complete source image on every frame.
    """
    if not isinstance(records, (list, tuple)) or not records:
        raise ValueError("A nonempty complete detection timeline is required")
    cleaned = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError("Detection rows must be objects")
        geometries = [record[key] for key in ("detector_input_geometry", "detector_geometry")
                      if key in record]
        if (not geometries or any(not isinstance(geometry, dict)
                or geometry.get("source_size") != [width, height]
                or geometry.get("crop_xyxy_px") != [0, 0, width, height]
                for geometry in geometries)
                or len(geometries) == 2 and geometries[0] != geometries[1]
                or record.get("operator_roi", [0, 0, 1, 1]) != [0, 0, 1, 1]):
            raise ValueError("Automatic selection requires full-source detections without an operator ROI")
        timestamp = record.get("timestamp_ms")
        if (type(record.get("frame_index")) is not int or record["frame_index"] != index
                or not _finite(timestamp)
                or abs(Fraction(str(timestamp)) - Fraction(index * 1000, 1) / fps) >= 1):
            raise ValueError("Detection timeline must match zero-origin fractional FPS within 1 ms")
        if not isinstance(record.get("candidates"), (list, tuple)):
            raise ValueError("Every frame requires the complete native candidate list")
        candidates = []
        for candidate in record["candidates"]:
            if not isinstance(candidate, dict):
                raise ValueError("Detection candidates must be objects")
            output_index = candidate.get("output_index")
            if type(output_index) is not int or output_index < 0:
                raise ValueError("Candidate indices must be nonnegative integers")
            box = candidate.get("bbox_original_xyxy_px")
            score, person_class = candidate.get("native_score"), candidate.get("class_id")
            valid_box = (isinstance(box, (list, tuple)) and len(box) == 4
                         and all(_finite(value) for value in box)
                         and box[2] > box[0] and box[3] > box[1])
            eligible = bool(valid_box and _finite(score) and score >= FINAL_SCORE_THRESHOLD
                            and type(person_class) is int and person_class == 0
                            and 0 <= (box[0] + box[2]) / 2 <= width
                            and 0 <= (box[1] + box[3]) / 2 <= height)
            candidates.append({"output_index": output_index, "eligible": eligible,
                               "bbox_original_xyxy_px": list(box) if valid_box else None})
        cleaned.append({"frame_index": index, "timestamp_ms": float(timestamp),
                        "decoded_bgr_sha256": record.get("decoded_bgr_sha256"),
                        "candidates": candidates})
    _validated_frames(cleaned)
    return cleaned


def select_automatic_subject(records, *, width: int, height: int, fps_fraction: str) -> dict:
    """Return automatic selection evidence and unchanged geometric associations.

    A tied/weak perspective margin or terminal track break produces no usable
    selection. The result never certifies identity, visibility or joint accuracy.
    """
    if type(width) is not int or type(height) is not int or min(width, height) <= 0:
        raise ValueError("Positive integer source dimensions are required")
    if not isinstance(fps_fraction, str):
        raise ValueError("Exact fractional FPS must be a string")
    try:
        fps = Fraction(fps_fraction)
    except (ValueError, ZeroDivisionError):
        raise ValueError("Positive exact fractional FPS is required") from None
    if fps <= 0:
        raise ValueError("Positive exact fractional FPS is required")
    clean = _whole_image_records(records, width, height, fps)
    result = {
        "schema_version": "automatic-query-subject-v1", "status": "insufficient_evidence",
        "evidence_status": "automatic_unreviewed", "policy": deepcopy(POLICY),
        "reason_codes": [], "selected_output_index": None, "selected_bbox_xyxy_px": None,
        "observation_frames": min(len(clean), max(3, math.ceil(fps / 2))),
        "source_frames": len(clean), "candidate_assessments": [], "tracks": [],
        "identity_confirmed": None, "pointwise_reliability": "unknown",
        "usable_for_analysis": None, "human_intervention_required": False,
    }
    observation_count = max(3, math.ceil(fps / 2))
    if len(clean) < observation_count:
        result["reason_codes"] = ["insufficient_observation_duration"]
        return result
    assessed = []
    for candidate in clean[0]["candidates"]:
        if not candidate["eligible"]:
            continue
        box = candidate["bbox_original_xyxy_px"]
        body_height, body_width = box[3] - box[1], box[2] - box[0]
        if (body_height / height < POLICY["minimum_height_fraction"]
                or not POLICY["minimum_height_to_width"] <= body_height / body_width <= POLICY["maximum_height_to_width"]
                or box[0] < -width * POLICY["maximum_edge_extension_fraction"]
                or box[1] < -height * POLICY["maximum_edge_extension_fraction"]
                or box[2] > width * (1 + POLICY["maximum_edge_extension_fraction"])
                or box[3] > height * (1 + POLICY["maximum_edge_extension_fraction"])):
            continue
        track = associate_saved_boxes(clean[:observation_count], seed_output_index=candidate["output_index"])
        observed = [row["selected_bbox_xyxy_px"] for row in track if row["selected_bbox_xyxy_px"] is not None]
        coverage = len(observed) / observation_count
        assessed.append({"output_index": candidate["output_index"], "observation_coverage": coverage,
                         "median_height_fraction": median((item[3] - item[1]) / height for item in observed),
                         "eligible_for_selection": coverage >= POLICY["minimum_observation_coverage"]})
    result["candidate_assessments"] = assessed
    choices = sorted((item for item in assessed if item["eligible_for_selection"]),
                     key=lambda item: (-item["median_height_fraction"], item["output_index"]))
    if not choices:
        result["reason_codes"] = ["no_sustained_full_body_candidate"]
        return result
    if len(choices) > 1 and choices[0]["median_height_fraction"] < choices[1]["median_height_fraction"] * POLICY["minimum_height_margin_ratio"]:
        result["reason_codes"] = ["ambiguous_foreground_subjects"]
        return result
    winner = choices[0]["output_index"]
    tracks = associate_saved_boxes(clean, seed_output_index=winner)
    # Keep the association algorithm, but never label an automatic seed as an
    # operator confirmation. This creates new query evidence, not edited raw data.
    for row in tracks:
        row["track_policy"] = "automatic_seed_mutual_unique_max_iou_v1"
        row["seed_origin"] = "automatic_full_frame_height_dominance_v1"
        if row["frame_index"] == 0:
            row["status"], row["reason"] = "automatically_initialized", "automatic_foreground_dominance"
    result["tracks"] = tracks
    result["proposed_initial_output_index"] = winner
    if any(row["selected_bbox_xyxy_px"] is None for row in tracks):
        result["reason_codes"] = ["terminal_subject_track_break"]
        return result
    result.update(status="subject_selected", selected_output_index=winner,
                  selected_bbox_xyxy_px=list(tracks[0]["selected_bbox_xyxy_px"]))
    return result
