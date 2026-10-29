"""Automatic pose keeps human-reviewed contracts and immutable sources apart."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest

import numpy as np

from pitch_analysis.native_pose import NativePoseFrame, validate_manifest
from pitch_analysis.native_pose_io import read_json, reference, sha256
from pitch_analysis.query.pose import read_automatic_query_pose, write_automatic_query_pose
from pitch_analysis.query.subject import select_automatic_subject
import test_query_preparation as preparation_tests

EXPECTED_RUNTIME = preparation_tests.EXPECTED_RUNTIME


class FakePoseFactory:
    def __init__(self, *, fail_at=None, wrong_runtime=False, missing=False, callback=None):
        self.fail_at, self.wrong_runtime, self.missing = fail_at, wrong_runtime, missing
        self.callback, self.instances = callback, []

    def __call__(self, runtime, worker, model, **kwargs):
        pose = FakePose(self, **kwargs)
        self.instances.append(pose)
        return pose


class FakePose:
    def __init__(self, factory, *, max_calls, output_dir, expected_model_sha256):
        self.factory, self.limit = factory, max_calls
        self.calls_attempted = self.calls_completed = 0
        self.closed = False
        self.metadata = {"runtime": dict(EXPECTED_RUNTIME)}
        if factory.wrong_runtime:
            self.metadata["runtime"]["onnxruntime"] = "wrong"

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def run(self, tensor):
        self.calls_attempted += 1
        if self.calls_attempted > self.limit:
            raise AssertionError("More than one native pose call per original frame")
        if tensor.shape != (1, 3, 256, 192) or tensor.dtype != np.float32:
            raise AssertionError("Expected the unchanged adopted affine preprocessing")
        if self.calls_attempted == self.factory.fail_at:
            raise RuntimeError("synthetic pose failure")
        if self.factory.callback:
            self.factory.callback()
        self.calls_completed += 1
        x, y = np.zeros((1, 17, 384), np.float32), np.zeros((1, 17, 512), np.float32)
        x[:, :, 128], y[:, :, 180] = 2., 3.
        if self.factory.missing:
            x[:, 10, :] = 0.
        return x, y


class AutomaticQueryPoseTests(unittest.TestCase):
    _write_video = preparation_tests.AutomaticQueryPreparationTests._write_video
    _report = preparation_tests.AutomaticQueryPreparationTests._report
    _prepare = preparation_tests.AutomaticQueryPreparationTests._prepare

    def setUp(self):
        preparation_tests.AutomaticQueryPreparationTests.setUp(self)
        self.pose_output = self.root / "analysis_results" / "pose"
        for key, filename in (("model_ref", "pose.onnx"), ("worker_ref", "pose_worker.py")):
            path = self.root / filename
            path.write_bytes(b"synthetic bound pose file " + key.encode())
            self.runtime[key] = reference(self.root, path)
            self.runtime["source_refs"].append(self.runtime[key])
        self.runtime_path.write_text(json.dumps(self.runtime), encoding="utf-8")
        self.prep = self._prepare()
        self.assertEqual(self.prep["status"], "subject_prepared")
        self.pose_factory = FakePoseFactory()

    def run_pose(self, **kwargs):
        result = write_automatic_query_pose(
            self.root, self.output, kwargs.pop("output", self.pose_output),
            pose_factory=kwargs.pop("pose_factory", self.pose_factory), **kwargs)
        self.assertEqual(result, read_json(self.pose_output / "job.json"))
        return result

    def rows(self, filename="native_keypoints.jsonl"):
        return [json.loads(line) for line in (self.pose_output / filename).read_text(encoding="utf-8").splitlines()]

    def rebind_preparation(self, *keys):
        mapping = {"person_boxes_ref": "person_boxes.jsonl", "subject_track_ref": "subject_track.jsonl",
                   "subject_selection_ref": "subject_selection.json", "technical_ref": "technical.json"}
        for key in keys:
            self.prep[key] = reference(self.root, self.output / mapping[key])
        (self.output / "job.json").write_text(json.dumps(self.prep), encoding="utf-8")

    def test_pose_uses_automatic_track_and_new_envelope_without_review_or_promotion(self):
        before = {p: (sha256(p), p.stat().st_mtime_ns) for p in self.output.rglob("*") if p.is_file()}
        result = self.run_pose()
        self.assertEqual(result["status"], "native_pose_prepared")
        self.assertEqual((result["frames_completed"], result["pose_calls_attempted"], result["pose_calls_completed"]), (20, 20, 20))
        self.assertEqual(result["new_detector_calls"], 0)
        manifest = read_json(self.pose_output / "query_native_manifest.json")
        self.assertEqual(manifest["schema_version"], "automatic-query-native-v1")
        self.assertEqual(manifest["pitch_id"], self.prep["query_id"])
        self.assertEqual(manifest["evidence_status"], "automatic_unreviewed")
        self.assertIsNone(manifest["human_overlay_review"])
        self.assertIsNone(manifest["usable_for_analysis"])
        self.assertFalse(manifest["reference_promotion"])
        self.assertNotIn("reviewer", manifest)
        # The old reviewed-source validator is deliberately still incompatible.
        with self.assertRaises(ValueError):
            validate_manifest(manifest)
        rows = self.rows()
        loaded_manifest, loaded_rows = read_automatic_query_pose(self.root, self.pose_output)
        self.assertEqual((loaded_manifest, loaded_rows), (manifest, rows))
        for index, row in enumerate(rows):
            NativePoseFrame(row)
            self.assertEqual(row["frame_index"], index)
            self.assertAlmostEqual(row["timestamp_ms"], index * 1000 / 30)
            self.assertEqual(len(row["landmarks"]), 17)
            self.assertNotIn("initial_seed_ref", row["model_selection"])
            self.assertEqual(row["model_selection"]["person_box_selection"]["status"],
                             "automatically_initialized" if index == 0 else "linked")
            self.assertEqual(row["input_geometry"]["sdk_geometry"]["crop_xyxy"], [0, 0, 64, 96])
        self.assertTrue(self.pose_factory.instances[0].closed)
        for path, facts in before.items():
            self.assertEqual((sha256(path), path.stat().st_mtime_ns), facts)

    def test_tampered_snapshot_is_refused_before_any_worker(self):
        (self.output / "input.mp4").write_bytes(b"changed")
        result = self.run_pose()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["pose_calls_attempted"], 0)
        self.assertEqual(self.pose_factory.instances, [])

    def test_technical_sha_and_status_are_both_checked(self):
        path = self.output / "technical.json"
        technical = read_json(path)
        technical["status"] = "unsupported_input"
        path.write_text(json.dumps(technical), encoding="utf-8")
        self.rebind_preparation("technical_ref")
        result = self.run_pose()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.pose_factory.instances, [])

    def test_editable_selected_boxes_cannot_override_automatic_policy(self):
        path = self.output / "subject_track.jsonl"
        tracks = [json.loads(line) for line in path.read_text().splitlines()]
        tracks[5]["selected_bbox_xyxy_px"] = [1, 2, 12, 70]
        path.write_text("".join(json.dumps(row) + "\n" for row in tracks), encoding="utf-8")
        self.rebind_preparation("subject_track_ref")
        result = self.run_pose()
        self.assertEqual(result["status"], "failed")
        self.assertIn("fixed-policy replay", result["error"]["message"])
        self.assertEqual(self.pose_factory.instances, [])

    def test_pixel_mismatch_keeps_partial_output_and_does_not_retry(self):
        path = self.output / "person_boxes.jsonl"
        boxes = [json.loads(line) for line in path.read_text().splitlines()]
        boxes[3]["decoded_bgr_sha256"] = "a" * 64
        selection = select_automatic_subject(boxes, width=64, height=96, fps_fraction="30/1")
        tracks = selection.pop("tracks")
        path.write_text("".join(json.dumps(row) + "\n" for row in boxes), encoding="utf-8")
        (self.output / "subject_track.jsonl").write_text("".join(json.dumps(row) + "\n" for row in tracks), encoding="utf-8")
        (self.output / "subject_selection.json").write_text(json.dumps(selection), encoding="utf-8")
        self.rebind_preparation("person_boxes_ref", "subject_track_ref", "subject_selection_ref")
        result = self.run_pose()
        self.assertEqual(result["status"], "failed")
        self.assertEqual((result["pose_calls_attempted"], result["frames_completed"], result["failed_frame_index"]), (3, 3, 3))
        self.assertEqual(len(self.rows("native.partial.jsonl")), 3)
        self.assertFalse((self.pose_output / "query_native_manifest.json").exists())
        self.assertTrue(self.pose_factory.instances[0].closed)

    def test_failed_native_call_is_not_repeated_and_counts_attempt_separately(self):
        self.pose_factory = FakePoseFactory(fail_at=2)
        result = self.run_pose()
        self.assertEqual(result["status"], "failed")
        self.assertEqual((result["pose_calls_attempted"], result["pose_calls_completed"], result["frames_completed"]), (2, 1, 1))
        self.assertEqual(len(self.pose_factory.instances), 1)
        self.assertFalse(result["automatic_retry"])
        self.assertFalse((self.pose_output / "native_keypoints.jsonl").exists())

    def test_runtime_mismatch_stops_before_inference(self):
        self.pose_factory = FakePoseFactory(wrong_runtime=True)
        result = self.run_pose()
        self.assertEqual((result["status"], result["pose_calls_attempted"]), ("failed", 0))
        self.assertTrue(self.pose_factory.instances[0].closed)

    def test_native_missing_response_stays_missing_without_fake_joint(self):
        self.pose_factory = FakePoseFactory(missing=True)
        result = self.run_pose()
        self.assertEqual(result["status"], "native_pose_prepared")
        for row in self.rows():
            wrist = row["landmarks"][10]
            self.assertEqual(wrist["coordinate_state"], "missing")
            self.assertEqual(wrist["missing_reason"], "nonpositive_native_response")
            self.assertIsNone(wrist["x_px"])
            self.assertIsNone(wrist["y_px"])

    def test_bound_runtime_changed_during_inference_cannot_publish_completed_dataset(self):
        model = self.root / "pose.onnx"
        self.pose_factory = FakePoseFactory(callback=lambda: model.write_bytes(b"changed during run"))
        result = self.run_pose()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["pose_calls_completed"], 20)
        self.assertFalse((self.pose_output / "query_native_manifest.json").exists())

    def test_injected_preparation_cannot_be_exported_as_real_runtime(self):
        result = self.run_pose(pose_factory=None)
        self.assertEqual(result["status"], "failed")
        self.assertIn("Injected preparation", result["error"]["message"])
        self.assertEqual(result["pose_calls_attempted"], 0)

    def test_old_human_preparation_is_rejected(self):
        self.prep["evidence_status"] = "human_accepted"
        (self.output / "job.json").write_text(json.dumps(self.prep), encoding="utf-8")
        result = self.run_pose()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.pose_factory.instances, [])

    def test_overlay_is_generated_from_real_frames_without_additional_inference(self):
        result = self.run_pose(render_overlay=True)
        self.assertEqual(result["status"], "native_pose_prepared", result)
        self.assertEqual(result["pose_calls_completed"], 20)
        receipt = read_json(self.pose_output / "overlay_validation.json")
        self.assertEqual(receipt["decoded_frame_count"], 20)
        self.assertEqual(receipt["verified_source_frames"], 20)
        self.assertEqual(receipt["new_inference_calls"], 0)
        self.assertEqual(receipt["evidence_status"], "automatic_unreviewed")
        self.assertEqual(sha256(self.pose_output / "overlay.mp4"), result["overlay_ref"]["sha256"])

    def test_existing_or_external_output_is_refused_without_overwrite(self):
        self.pose_output.mkdir()
        sentinel = self.pose_output / "keep.txt"
        sentinel.write_text("keep", encoding="utf-8")
        for output in (self.pose_output, self.root / "outside-analysis"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                write_automatic_query_pose(self.root, self.output, output, pose_factory=self.pose_factory)
        self.assertEqual(sentinel.read_text(), "keep")
        self.assertEqual(self.pose_factory.instances, [])

    def test_partial_or_failed_pose_job_cannot_be_read_as_completed(self):
        result = self.run_pose()
        result["status"] = "failed"
        (self.pose_output / "job.json").write_text(json.dumps(result), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "completed"):
            read_automatic_query_pose(self.root, self.pose_output)

    def test_native_reader_rejects_tampered_completed_rows(self):
        self.run_pose()
        with (self.pose_output / "native_keypoints.jsonl").open("a", encoding="utf-8") as sink:
            sink.write("{}\n")
        with self.assertRaisesRegex(ValueError, "Changed"):
            read_automatic_query_pose(self.root, self.pose_output)
