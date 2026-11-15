"""Read-only parity checks for the isolated G1 CPU and DirectML full-clip trial."""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re

from pitch_analysis.native_pose_io import BoundReader, read_json, reference
from pitch_analysis.native_seeded_track import _iou
from pitch_analysis.query.pose import read_automatic_query_pose
from pitch_analysis.query.subject import select_automatic_subject


GROUPS = {"shoulder", "elbow", "wrist", "hip", "knee", "ankle"}
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
AMBIGUITY = ["ambiguous_foreground_subjects"]
BOX_EDGE_LIMIT = 1.0
MIN_IOU = 0.98
SCORE_LIMIT = 0.005
POSE_LIMIT = 1.0
DISTANCE_LIMIT = 0.001


def _bind(root, ref, expected):
    if BoundReader(root, [ref]).path(ref) != expected:
        raise ValueError(f"Unexpected evidence path for {expected.name}")
    return expected


def _read_bound(root, ref, expected):
    return read_json(_bind(root, ref, expected))


def _read_rows(path):
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"Expected object rows in {path.name}")
    return rows


def _load_preparation(root, folder, count):
    outer = read_json(folder / "job.json")
    query_dir = folder / "query"
    query = _read_bound(root, outer["query_ref"], query_dir / "job.json")
    prep_dir = query_dir / "preparation"
    prep = _read_bound(root, query["preparation_ref"], prep_dir / "job.json")
    technical = _read_bound(root, prep["technical_ref"], prep_dir / "technical.json")
    _bind(root, prep["source_ref"], prep_dir / "input.mp4")
    if (technical["status"] != "ready_for_detection" or technical["source"]["sha256"] != prep["source_ref"]["sha256"]
            or technical["video"]["frame_count"] != count or prep["source_frame_count"] != count
            or prep["detector_calls_attempted"] != count or prep["detector_calls_completed"] != count
            or prep["detector_sessions"] != (count + 320) // 321):
        raise ValueError("Incomplete or inconsistent full-frame detector evidence")
    boxes = _read_rows(_bind(root, prep["person_boxes_ref"], prep_dir / "person_boxes.jsonl"))
    tracks = _read_rows(_bind(root, prep["subject_track_ref"], prep_dir / "subject_track.jsonl"))
    selection = _read_bound(root, prep["subject_selection_ref"], prep_dir / "subject_selection.json")
    if [row["frame_index"] for row in boxes] != list(range(count)):
        raise ValueError("Detector evidence does not cover every original frame")
    facts = technical["video"]
    replay = select_automatic_subject(boxes, width=facts["width"], height=facts["height"],
                                      fps_fraction=technical["timebase"]["fps_fraction"])
    if replay.pop("tracks") != tracks or replay != selection:
        raise ValueError("Saved selection or track differs from fixed-policy replay")
    detector_hashes = []
    for segment in range(prep["detector_sessions"]):
        directory = prep_dir / "detector_worker" / f"segment_{segment:03d}"
        detector_hashes.extend(_worker_inputs(directory, min(321, count - segment * 321), "detector"))
    return {"folder": folder, "query_dir": query_dir, "outer": outer, "query": query, "prep": prep,
            "technical": technical, "boxes": boxes, "tracks": tracks, "selection": selection,
            "detector_hashes": detector_hashes}


def _find_matching(neighbors, blocked=None):
    matched = {}

    def assign(left, seen):
        for right in neighbors[left]:
            if right in seen or (left, right) == blocked:
                continue
            seen.add(right)
            if right not in matched or assign(matched[right], seen):
                matched[right] = left
                return True
        return False

    if all(assign(left, set()) for left in neighbors):
        return {left: right for right, left in matched.items()}
    return None


def _box_matches(cpu, dml):
    left, right = [{b["output_index"]: b for b in row["candidates"] if b["eligible"]} for row in (cpu, dml)]
    if (len(left) != len(right) or len(left) != cpu["eligible_count"] or
            len(right) != dml["eligible_count"] or cpu["status"] != dml["status"]):
        return {}, [], "candidate_disposition_changed"
    metrics = {}
    for i, first in left.items():
        for j, second in right.items():
            a, b = (box["bbox_original_xyxy_px"] for box in (first, second))
            edge_delta = max(abs(x - y) for x, y in zip(a, b, strict=True))
            iou = _iou(a, b)
            if edge_delta <= BOX_EDGE_LIMIT and iou >= MIN_IOU:
                metrics[i, j] = (edge_delta, iou, abs(first["native_score"] - second["native_score"]))
    neighbors = {i: [j for j in right if (i, j) in metrics] for i in left}
    mapping = _find_matching(neighbors)
    if mapping is None:
        return {}, [], "candidate_geometry_changed"
    if any(_find_matching(neighbors, pair) is not None for pair in mapping.items()):
        return {}, [], "candidate_mapping_ambiguous"
    matched = [metrics[pair] for pair in mapping.items()]
    reason = "candidate_score_changed" if any(score > SCORE_LIMIT for _, _, score in matched) else None
    return mapping, matched, reason


def _same_index(cpu, dml, mapping):
    if cpu is None:
        return dml is None
    return cpu in mapping and mapping[cpu] == dml


def _compare_detector(cpu, dml, count, ambiguity):
    issues, candidate_issues, maps, metrics = [], [], [], []
    for index, (a, b) in enumerate(zip(cpu["boxes"], dml["boxes"], strict=True)):
        mapping, matched, reason = _box_matches(a, b)
        if reason:
            candidate_issues.append({"frame": index, "reason": reason})
        fields = ("timestamp_ms", "decoded_bgr_sha256", "detector_input_geometry", "operator_roi")
        if (any(a[key] != b[key] for key in fields)
                or cpu["detector_hashes"][index] != dml["detector_hashes"][index]):
            issues.append({"frame": index, "reason": "detector_input_changed"})
        maps.append(mapping)
        metrics.extend(matched)

    a, b = cpu["selection"], dml["selection"]
    expected = "insufficient_evidence" if ambiguity else "subject_selected"
    if (a["status"] != expected or b["status"] != expected
            or a["reason_codes"] != (AMBIGUITY if ambiguity else [])
            or a["reason_codes"] != b["reason_codes"]
            or a["observation_frames"] != b["observation_frames"]
            or not _same_index(a["selected_output_index"], b["selected_output_index"], maps[0])
            or (ambiguity and a["selected_output_index"] is not None)
            or (not ambiguity and a["selected_output_index"] is None)):
        issues.append({"reason": "selector_disposition_changed_or_unexpected"})
    if ambiguity:
        if cpu["tracks"] or dml["tracks"]:
            issues.append({"reason": "unexpected_track_on_ambiguity"})
    elif any([row["frame_index"] for row in arm["tracks"]] != list(range(count)) for arm in (cpu, dml)):
        issues.append({"reason": "track_timeline_incomplete"})
    else:
        for index, (first, second) in enumerate(zip(cpu["tracks"], dml["tracks"], strict=True)):
            selected = first["selected_output_index"]
            previous = first["previous_selected_output_index"]
            fields = ("timestamp_ms", "decoded_bgr_sha256", "status", "reason", "break_frame_index", "eligible_count")
            if (selected is None or first["break_frame_index"] is not None
                    or any(first[key] != second[key] for key in fields)
                    or not _same_index(selected, second["selected_output_index"], maps[index])
                    or not _same_index(previous, second["previous_selected_output_index"], maps[index - 1] if index else {})):
                issues.append({"frame": index, "reason": "track_identity_or_disposition_changed"})
    return {"passed": not issues and (ambiguity or not candidate_issues),
            "issues": issues, "candidate_issues": candidate_issues,
            "frames_checked": count, "matched_eligible_boxes": len(metrics),
            "max_edge_delta_px": max((m[0] for m in metrics), default=None),
            "min_iou": min((m[1] for m in metrics), default=None),
            "max_score_delta": max((m[2] for m in metrics), default=None),
            "cpu_selection": a["status"], "directml_selection": b["status"]}


def _worker_inputs(directory, count, name):
    records = _read_rows(directory / "worker_calls.jsonl")
    if len(records) != count * 2:
        raise ValueError(f"Incomplete {name} worker journal")
    hashes = []
    with (directory / "worker_outputs.bin").open("rb") as output:
        for index in range(count):
            start, end = records[2 * index:2 * index + 2]
            digest = start["input_sha256"]
            offset, length = end["output_offset_bytes"], end["output_length_bytes"]
            if (start["event"] != "started" or end["event"] != "completed"
                    or start["attempt_index"] != index + 1 or end["attempt_index"] != index + 1
                    or not SHA256.fullmatch(digest) or digest != end["input_sha256"]
                    or offset != output.tell() or length < 0 or length > 1_000_000):
                raise ValueError(f"Invalid {name} journal at worker call {index + 1}")
            payload = output.read(length)
            if len(payload) != length or hashlib.sha256(payload).hexdigest() != end["output_sha256"]:
                raise ValueError(f"Changed {name} output at worker call {index + 1}")
            hashes.append(digest)
        if output.read(1):
            raise ValueError(f"Unexpected {name} output bytes")
    return hashes


def _load_pose(root, arm, count):
    folder = arm["query_dir"] / "pose"
    job = _read_bound(root, arm["query"]["pose_ref"], folder / "job.json")
    manifest, rows = read_automatic_query_pose(root, folder)
    overlay = _bind(root, job["overlay_ref"], folder / "overlay.mp4")
    report = read_json(folder / "overlay_validation.json")
    fps = Fraction(manifest["timebase"]["fps_fraction"])
    if (report["overlay_sha256"] != job["overlay_ref"]["sha256"]
            or manifest["video"]["sha256"] != arm["prep"]["source_ref"]["sha256"]
            or report["source_sha256"] != manifest["video"]["sha256"]
            or any(report[key] != count for key in
                   ("verified_source_frames", "decoded_frame_count", "overlay_timestamps_verified_frames"))
            or any(report[key] != manifest["image_size"][key] for key in ("width", "height"))
            or not math.isclose(report["fps"], float(fps), rel_tol=0, abs_tol=1e-6)
            or not 0 <= report["max_overlay_timestamp_rounding_difference_ms"] < 1
            or fps != Fraction(arm["technical"]["timebase"]["fps_fraction"])
            or job["pose_calls_attempted"] != count or job["pose_calls_completed"] != count
            or len(rows) != count
            or any(row["decoded_bgr_sha256"] != arm["boxes"][i]["decoded_bgr_sha256"]
                   or row["model_selection"]["isolated_worker_attempt_index"] != i + 1 for i, row in enumerate(rows))):
        raise ValueError("At least one native pose or overlay timeline differs from the source")
    input_hashes = _worker_inputs(folder / "pose_worker", count, "pose")
    return rows, input_hashes, manifest["backend"], reference(root, overlay)


def _compare_pose_rows(cpu, dml, cpu_inputs, dml_inputs):
    issues, maximum, compared, input_changes = [], 0.0, 0, []
    for index, (a, b, a_input, b_input) in enumerate(zip(cpu, dml, cpu_inputs, dml_inputs, strict=True)):
        if a_input != b_input:
            input_changes.append(index)
        for first, second in zip(a["landmarks"], b["landmarks"], strict=True):
            name = first["name"]
            if (first["name"] != second["name"] or first["index"] != second["index"]
                    or first["coordinate_state"] != second["coordinate_state"]):
                issues.append({"frame": index, "landmark": name, "reason": "landmark_state_changed"})
                continue
            if first["coordinate_state"] != "model_observed":
                continue
            first_xy = first["x_px"], first["y_px"]
            second_xy = second["x_px"], second["y_px"]
            width, height = a["image_size"]["width"], a["image_size"]["height"]
            within = [0 <= x < width and 0 <= y < height for x, y in (first_xy, second_xy)]
            if within[0] != within[1]:
                issues.append({"frame": index, "landmark": name, "reason": "landmark_frame_visibility_changed"})
            if all(within):
                delta = math.dist(first_xy, second_xy)
                compared += 1
                maximum = max(maximum, delta)
                if delta > POSE_LIMIT:
                    issues.append({"frame": index, "landmark": name, "reason": "landmark_delta_exceeded", "delta_px": delta})
    if not compared:
        issues.append({"reason": "no_common_in_frame_landmarks"})
    return {"passed": not issues, "issues": issues, "input_hash_changed_frames": input_changes,
            "common_in_frame_landmarks": compared, "max_xy_delta_px": maximum if compared else None}


def _load_comparison(root, arm):
    folder = arm["folder"] / "distances"
    job = _read_bound(root, arm["outer"]["distance_ref"], folder / "job.json")
    if job["status"] != "initial_distances_prepared":
        raise ValueError("Expected completed engineering comparison")
    return _read_bound(root, job["comparison_ref"], folder / "comparison.json")


def _comparison_delta(first, second):
    if first is None or second is None:
        if first is not second:
            return None, "value_availability_changed"
        return None, None
    if (type(first) not in (int, float) or type(second) not in (int, float)
            or not math.isfinite(first) or not math.isfinite(second) or min(first, second) < 0):
        return None, "invalid_distance_value"
    delta = abs(first - second)
    return delta, "distance_delta_exceeded" if delta > DISTANCE_LIMIT else None


def _compare_distances(cpu, dml):
    issues, deltas = [], {}
    fields = ("query_throwing_side", "query_source_video_sha256", "reference_release_ref", "bank_version",
              "release_blockers", "reason_codes", "numerical_coverage_status", "query_motion_completeness_confirmed",
              "query_edge_truncation_warning")
    if (any(cpu[key] != dml[key] for key in fields)
            or any(arm["product_ranking_available"] is not False or arm["formal_acceptance"] is not False
                   or arm["ranking"] is not None or arm["formal_reference_release"] is not True
                   or arm["query_throwing_side"] not in {"LEFT", "RIGHT"}
                   or arm["numerical_coverage_status"] != "compared" for arm in (cpu, dml))):
        issues.append({"reason": "comparison_disposition_changed_or_unexpected"})
    a, b = cpu["pitchers"], dml["pitchers"]
    if (len(a) != 6 or len({p["pitcher_id"] for p in a}) != 6
            or sorted(p["throwing_side"] for p in a) != ["LEFT"] * 3 + ["RIGHT"] * 3
            or [p["pitcher_id"] for p in a] != [p["pitcher_id"] for p in b]):
        return {"passed": False, "issues": [*issues, {"reason": "reference_roster_changed"}], "deltas": deltas}
    for first, second in zip(a, b, strict=True):
        pitcher = first["pitcher_id"]
        fields = ("throwing_side", "status", "valid_reference_count", "reference_count",
                  "feature_reference_count", "feature_ready_reference_count", "per_group_valid_reference_counts")
        comparable = first["throwing_side"] == cpu["query_throwing_side"]
        if (any(first[key] != second[key] for key in fields)
                or first["status"] != ("compared" if comparable else "not_applicable")
                or (first["distance"] is not None) != comparable):
            issues.append({"pitcher": pitcher, "reason": "reference_availability_changed_or_unexpected"})
        values = deltas[pitcher] = {}
        values["distance"], reason = _comparison_delta(first["distance"], second["distance"])
        if reason:
            issues.append({"pitcher": pitcher, "reason": reason, "metric": "distance"})
        groups_a, groups_b = first["per_group_median_distances"], second["per_group_median_distances"]
        if set(groups_a) != GROUPS or set(groups_b) != GROUPS:
            issues.append({"pitcher": pitcher, "reason": "reference_group_set_changed"})
        for group in sorted(GROUPS & groups_a.keys() & groups_b.keys()):
            values[group], reason = _comparison_delta(groups_a[group], groups_b[group])
            if reason:
                issues.append({"pitcher": pitcher, "reason": reason, "metric": group})
    return {"passed": not issues, "issues": issues, "deltas": deltas}


def compare_results(root, cpu_output, dml_output, *, expected_frames, expected_ambiguity=False):
    """Compare completed output receipts without modifying them or running inference."""
    if type(expected_frames) is not int or expected_frames <= 0:
        raise ValueError("Expected frame count must be positive")
    root = Path(root).resolve(strict=True)
    paths = [(root / path).resolve(strict=True) for path in map(Path, (cpu_output, dml_output))]
    if any(not path.is_relative_to(root / "analysis_results") for path in paths):
        raise ValueError("Trial evidence must be inside analysis_results")
    result = {"passed": False, "expected_frames": expected_frames, "expected_ambiguity": expected_ambiguity}
    try:
        cpu, dml = (_load_preparation(root, path, expected_frames) for path in paths)
        if (cpu["prep"]["source_ref"]["sha256"] != dml["prep"]["source_ref"]["sha256"]
                or cpu["technical"]["timebase"] != dml["technical"]["timebase"]):
            raise ValueError("Both backends must analyze the same original source timeline")
        result["detector"] = _compare_detector(cpu, dml, expected_frames, expected_ambiguity)
        if expected_ambiguity:
            result["rejection"] = {"passed": all(
                arm["outer"]["status"] == "insufficient_evidence" and arm["prep"]["status"] == "insufficient_evidence"
                and arm["outer"]["reason_codes"] == AMBIGUITY and arm["query"]["reason_codes"] == AMBIGUITY
                and arm["prep"]["reason_codes"] == AMBIGUITY and arm["outer"]["pose_calls_attempted"] == 0
                and arm["query"]["pose_calls_attempted"] == arm["query"]["pose_calls_completed"] == 0
                and arm["query"].get("pose_ref") is None and arm["outer"].get("distance_ref") is None
                for arm in (cpu, dml))}
            result["passed"] = result["detector"]["passed"] and result["rejection"]["passed"]
            return result
        cpu_rows, cpu_inputs, cpu_backend, cpu_overlay = _load_pose(root, cpu, expected_frames)
        dml_rows, dml_inputs, dml_backend, dml_overlay = _load_pose(root, dml, expected_frames)
        if cpu_backend != dml_backend:
            raise ValueError("Native pose backend changed between the two arms")
        result["pose"] = _compare_pose_rows(cpu_rows, dml_rows, cpu_inputs, dml_inputs)
        result["overlay"] = {"cpu_ref": cpu_overlay, "directml_ref": dml_overlay,
                             "verified_frames_per_arm": expected_frames, "visual_review_required": True}
        workflows = {"cpu": cpu["outer"], "directml": dml["outer"]}
        if any(workflow["status"] != "initial_distances_prepared" for workflow in workflows.values()):
            result["comparison"] = {
                "passed": False,
                "status": "unavailable",
                "arms": {backend: {"status": workflow["status"], "reason_codes": workflow["reason_codes"]}
                         for backend, workflow in workflows.items()},
            }
        else:
            result["comparison"] = _compare_distances(_load_comparison(root, cpu), _load_comparison(root, dml))
    except (KeyError, TypeError, ValueError, OSError, ArithmeticError) as error:
        result["error"] = {"type": type(error).__name__, "message": str(error)}
        return result
    result["passed"] = all(result[key]["passed"] for key in ("detector", "pose", "comparison"))
    return result
