"""Synthetic regression checks for the isolated DirectML parity evaluator."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.directml_full_clip_checks import (
    GROUPS, _box_matches, _compare_detector, _compare_distances, _compare_pose_rows, _worker_inputs, compare_results,
)


def box(index, edges, score=0.9):
    return {"output_index": index, "eligible": True, "bbox_original_xyxy_px": edges, "native_score": score}


def frame(*boxes):
    return {"eligible_count": len(boxes), "status": "ambiguous_subject_boxes", "candidates": boxes,
            "timestamp_ms": 0, "decoded_bgr_sha256": "a" * 64, "detector_input_geometry": {},
            "operator_roi": [0, 0, 1, 1]}


def landmark(name, index, x, y, state="model_observed"):
    return {"name": name, "index": index, "x_px": x, "y_px": y, "coordinate_state": state}


class FullClipParityTests(unittest.TestCase):
    def test_unique_candidates_may_have_different_output_order(self):
        a = frame(box(0, [0, 0, 100, 100]), box(4, [110, 0, 210, 100]))
        b = frame(box(8, [110.2, 0, 210, 100]), box(3, [0.1, 0, 100, 100]))
        match, metrics, reason = _box_matches(a, b)
        self.assertEqual(match, {0: 3, 4: 8})
        self.assertEqual(len(metrics), 2)
        self.assertIsNone(reason)

    def test_score_and_nonunique_matching_are_rejected(self):
        edges = [0, 0, 100, 100]
        one = frame(box(0, edges))
        self.assertEqual(_box_matches(one, frame(box(1, edges, 0.88)))[2], "candidate_score_changed")
        two = frame(box(0, edges), box(1, edges))
        self.assertEqual(_box_matches(two, two)[2], "candidate_mapping_ambiguous")

    def test_ambiguity_gate_preserves_rejection_with_candidate_diff_reported(self):
        selection = {"status": "insufficient_evidence", "reason_codes": ["ambiguous_foreground_subjects"],
                     "observation_frames": 1, "selected_output_index": None}
        a = {"boxes": [frame(box(0, [0, 0, 100, 100]))], "detector_hashes": ["a" * 64],
             "selection": selection, "tracks": []}
        b = deepcopy(a)
        b["boxes"][0]["candidates"][0]["native_score"] = 0.89
        report = _compare_detector(a, b, 1, True)
        self.assertTrue(report["passed"])
        self.assertEqual(report["candidate_issues"][0]["reason"], "candidate_score_changed")
        b["selection"]["reason_codes"] = ["other"]
        self.assertFalse(_compare_detector(a, b, 1, True)["passed"])

    def test_track_checks_mapped_previous_and_current_box_indices(self):
        a = {"boxes": [frame(box(0, [0, 0, 100, 100])), frame(box(4, [0, 0, 100, 100]))],
             "detector_hashes": ["a" * 64] * 2,
             "selection": {"status": "subject_selected", "reason_codes": [], "observation_frames": 2,
                           "selected_output_index": 0}, "tracks": []}
        for index, (current, previous) in enumerate(((0, None), (4, 0))):
            a["tracks"].append({"frame_index": index, "timestamp_ms": index, "decoded_bgr_sha256": "a" * 64,
                                "status": "tracked", "reason": None, "break_frame_index": None, "eligible_count": 1,
                                "selected_output_index": current, "previous_selected_output_index": previous})
        b = deepcopy(a)
        b["boxes"][0]["candidates"][0]["output_index"] = 3
        b["boxes"][1]["candidates"][0]["output_index"] = 8
        b["selection"]["selected_output_index"] = 3
        b["tracks"][0]["selected_output_index"] = 3
        b["tracks"][1].update(selected_output_index=8, previous_selected_output_index=3)
        self.assertTrue(_compare_detector(a, b, 2, False)["passed"])
        b["tracks"][1]["previous_selected_output_index"] = 8
        report = _compare_detector(a, b, 2, False)
        self.assertFalse(report["passed"])
        self.assertEqual(report["issues"], [{"frame": 1, "reason": "track_identity_or_disposition_changed"}])

    def test_pose_changed_tensor_passes_only_within_xy_and_state_bounds(self):
        a = [{"landmarks": [landmark("NOSE", 0, 5, 5), landmark("LEFT_EYE", 1, None, None, "missing")],
              "image_size": {"width": 10, "height": 10}}]
        b = deepcopy(a)
        b[0]["landmarks"][0]["x_px"] = 6
        okay = _compare_pose_rows(a, b, ["a"], ["b"])
        self.assertTrue(okay["passed"])
        self.assertEqual(okay["input_hash_changed_frames"], [0])
        self.assertEqual(okay["max_xy_delta_px"], 1.0)
        b[0]["landmarks"][0]["x_px"] = 6.01
        b[0]["landmarks"][1] = landmark("LEFT_EYE", 1, 4, 4)
        report = _compare_pose_rows(a, b, ["a"], ["b"])
        self.assertFalse(report["passed"])
        self.assertEqual([issue["reason"] for issue in report["issues"]],
                         ["landmark_delta_exceeded", "landmark_state_changed"])

    def test_comparison_checks_counts_availability_and_group_distances(self):
        a = {"query_throwing_side": "RIGHT", "query_source_video_sha256": "a" * 64,
             "reference_release_ref": {}, "bank_version": "v", "release_blockers": [],
             "reason_codes": [], "numerical_coverage_status": "compared", "query_motion_completeness_confirmed": False,
             "query_edge_truncation_warning": False, "product_ranking_available": False, "formal_acceptance": False,
             "formal_reference_release": True, "ranking": None, "pitchers": []}
        for index in range(6):
            right = index < 3
            a["pitchers"].append({"pitcher_id": str(index), "throwing_side": "RIGHT" if right else "LEFT",
                                  "status": "compared" if right else "not_applicable", "valid_reference_count": int(right),
                                  "reference_count": 5, "feature_reference_count": int(right), "feature_ready_reference_count": int(right),
                                  "distance": 0.2 if right else None,
                                  "per_group_valid_reference_counts": {g: int(right) for g in GROUPS},
                                  "per_group_median_distances": {g: (0.2 if right else None) for g in GROUPS}})
        b = deepcopy(a)
        b["pitchers"][0]["distance"] = 0.2009
        self.assertTrue(_compare_distances(a, b)["passed"])
        b["pitchers"][0]["per_group_median_distances"]["elbow"] = 0.2011
        b["pitchers"][1]["valid_reference_count"] += 1
        b["pitchers"][2]["per_group_median_distances"]["knee"] = None
        report = _compare_distances(a, b)
        self.assertFalse(report["passed"])
        self.assertEqual([issue["reason"] for issue in report["issues"]],
                         ["distance_delta_exceeded", "reference_availability_changed_or_unexpected",
                          "value_availability_changed"])

    def test_rejected_motion_reports_no_distance_and_retains_pose_evidence(self):
        rejected = {"status": "insufficient_evidence", "reason_codes": ["multiple_activity_windows"]}
        arm = {"prep": {"source_ref": {"sha256": "a" * 64}}, "technical": {"timebase": {}}, "outer": rejected}
        module = "scripts.directml_full_clip_checks"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cpu = root / "analysis_results/cpu"
            dml = root / "analysis_results/dml"
            cpu.mkdir(parents=True)
            dml.mkdir()
            with (patch(f"{module}._load_preparation", return_value=arm),
                  patch(f"{module}._compare_detector", return_value={"passed": True}),
                  patch(f"{module}._load_pose", return_value=([], [], "rtmpose", {})),
                  patch(f"{module}._compare_pose_rows", return_value={"passed": True}),
                  patch(f"{module}._load_comparison") as load_comparison):
                report = compare_results(root, cpu, dml, expected_frames=352)
        load_comparison.assert_not_called()
        self.assertTrue(report["pose"]["passed"])
        self.assertFalse(report["passed"])
        self.assertNotIn("error", report)
        self.assertEqual(report["comparison"], {"passed": False, "status": "unavailable",
                                                "arms": {"cpu": rejected, "directml": rejected}})

    def test_worker_check_reads_bounded_payloads_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            data = b"raw detections"
            digest = "a" * 64
            records = [
                {"attempt_index": 1, "event": "started", "input_sha256": digest},
                {"attempt_index": 1, "event": "completed", "input_sha256": digest, "output_offset_bytes": 0,
                 "output_length_bytes": len(data), "output_sha256": hashlib.sha256(data).hexdigest()},
            ]
            (base / "worker_calls.jsonl").write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
            output = base / "worker_outputs.bin"
            output.write_bytes(data)
            self.assertEqual(_worker_inputs(base, 1, "detector"), [digest])
            output.write_bytes(data + b"x")
            with self.assertRaises(ValueError):
                _worker_inputs(base, 1, "detector")
