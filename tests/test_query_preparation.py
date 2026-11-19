"""MP4-only query orchestration with real tiny videos and synthetic detection."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from fractions import Fraction
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from pitch_analysis.native_pose_io import read_json, reference, sha256, write_json
from pitch_analysis.query.preparation import _snapshot, prepare_automatic_query


EXPECTED_RUNTIME = {"python": "fixture-python", "numpy": "fixture-numpy", "onnxruntime": "fixture-onnx"}


class QuerySnapshotTests(unittest.TestCase):
    def test_replaces_job_after_transient_windows_sharing_violation(self):
        error = PermissionError("sharing violation")
        error.winerror = 32
        replace = os.replace
        with tempfile.TemporaryDirectory() as directory:
            job = Path(directory) / "job.json"
            _snapshot(job, {"status": "previous"})
            with patch("pitch_analysis.query.preparation.os.replace") as blocked:
                # The third attempt must use the same already-flushed staging file.
                def replace_after_readers_close(source, target):
                    if blocked.call_count <= 2:
                        raise error
                    replace(source, target)
                blocked.side_effect = replace_after_readers_close
                with patch("pitch_analysis.query.preparation.sleep"):
                    _snapshot(job, {"status": "latest"})
            self.assertEqual(blocked.call_count, 3)
            self.assertEqual(len({call.args[0] for call in blocked.call_args_list}), 1)
            self.assertEqual(read_json(job), {"status": "latest"})
            self.assertEqual(list(job.parent.iterdir()), [job])

    def test_failed_replace_does_not_block_a_later_failure_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            job = Path(directory) / "job.json"
            _snapshot(job, {"status": "processing"})
            with patch("pitch_analysis.query.preparation.os.replace", side_effect=PermissionError("unwritable")):
                with self.assertRaisesRegex(PermissionError, "unwritable"):
                    _snapshot(job, {"status": "transient"})
            self.assertEqual(read_json(job), {"status": "processing"})
            self.assertEqual(list(job.parent.iterdir()), [job])
            _snapshot(job, {"status": "failed"})
            self.assertEqual(read_json(job), {"status": "failed"})


class FakeDetectorFactory:
    """Track session budgets and failures without launching a worker or model."""

    def __init__(self, *, fail_at=None, wrong_runtime=False):
        self.fail_at = fail_at
        self.wrong_runtime = wrong_runtime
        self.instances = []
        self.attempts = 0

    def __call__(self, runtime, worker, model, **kwargs):
        detector = FakeDetector(self, runtime, worker, model, **kwargs)
        self.instances.append(detector)
        return detector


class FakeDetector:
    def __init__(self, factory, runtime, worker, model, *, expected_model_sha256, max_calls, output_dir):
        self.factory = factory
        self.runtime, self.worker, self.model = runtime, worker, model
        self.expected_model_sha256 = expected_model_sha256
        self.limit, self.output_dir = max_calls, output_dir
        self.calls_attempted = self.calls_completed = 0
        self.closed = False
        versions = dict(EXPECTED_RUNTIME)
        if factory.wrong_runtime:
            versions["onnxruntime"] = "unexpected-version"
        self.metadata = {"runtime": versions}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def run(self, tensor):
        self.calls_attempted += 1
        self.factory.attempts += 1
        if self.calls_attempted > self.limit:
            raise AssertionError("Detector session exceeded its declared call budget")
        if tensor.shape != (1, 3, 640, 640) or tensor.dtype != np.float32:
            raise AssertionError("Expected the real full-frame detector preprocessing")
        if self.factory.attempts == self.factory.fail_at:
            raise RuntimeError("synthetic detector failed; no automatic retry")
        self.calls_completed += 1
        # The taller foreground body deliberately has the lower score. Both
        # remain present so automatic selection must resolve actual ambiguity.
        return (
            np.array([[[140, 60, 280, 580, .8], [20, 120, 80, 320, .95]]], dtype=np.float32),
            np.zeros((1, 2), dtype=np.int64),
        )


class AutomaticQueryPreparationTests(unittest.TestCase):
    def setUp(self):
        cache = Path(__file__).resolve().parents[1] / ".cache"
        cache.mkdir(exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=cache, prefix="query-preparation-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.video = self.root / "my-pitch.mp4"
        self.output = self.root / "analysis_results" / "query"
        self.runtime_path = self.root / "runtime.json"
        self.factory = FakeDetectorFactory()
        self._write_video()
        refs = {}
        for key, filename in (("runtime_ref", "python.exe"), ("detector_worker_ref", "worker.py"),
                              ("detector_model_ref", "detector.onnx")):
            path = self.root / filename
            path.write_bytes(b"synthetic bound source: " + key.encode("ascii"))
            refs[key] = reference(self.root, path)
        self.runtime = {
            "schema_version": "seeded-skeleton-runtime-v1", **refs,
            "source_refs": list(refs.values()), "expected_runtime": dict(EXPECTED_RUNTIME),
            "final_detector_score_threshold": .7,
        }
        write_json(self.runtime_path, self.runtime)

    def _write_video(self, count=20):
        writer = cv2.VideoWriter(str(self.video), cv2.VideoWriter_fourcc(*"mp4v"), 30., (64, 96))
        self.assertTrue(writer.isOpened(), "The local OpenCV runtime must write the tiny MP4 fixture")
        try:
            for index in range(count):
                frame = np.full((96, 64, 3), index % 200, dtype=np.uint8)
                frame[10:86, 21:42] = (80, 130, 200)
                writer.write(frame)
        finally:
            writer.release()
        self.frame_count = count

    def _report(self):
        # This test isolates orchestration from codec/probe policy. The separate
        # query-input tests exercise preflight; OpenCV still decodes this MP4.
        return {
            "schema_version": "automatic-query-technical-v1", "status": "ready_for_detection",
            "source": {"path": str(self.video), "sha256": sha256(self.video)},
            "video": {"width": 64, "height": 96, "frame_count": self.frame_count},
            "timebase": {"fps_fraction": "30/1", "frame_index_base": 0},
            "reason_codes": [],
        }

    def _prepare(self, *, report=None, **kwargs):
        inspector = Mock(return_value=deepcopy(self._report() if report is None else report))
        result = prepare_automatic_query(
            self.root, self.video, kwargs.pop("output", self.output),
            runtime_config=kwargs.pop("runtime_config", self.runtime_path),
            detector_factory=self.factory, inspector=inspector, **kwargs,
        )
        inspector.assert_called_once_with(self.video)
        self.assertEqual(read_json(self.output / "job.json"), result)
        return result

    def _rows(self, filename):
        return [json.loads(line) for line in (self.output / filename).read_text(encoding="utf-8").splitlines()]

    def test_mp4_only_prepares_subject_and_preserves_source_without_claiming_comparison(self):
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.iterdir() if p.is_file()}
        self.assertFalse(self.video.with_suffix(".json").exists())
        self.assertFalse((self.root / "annotations").exists())
        result = self._prepare()
        self.assertEqual(result["status"], "subject_prepared")
        self.assertEqual(result["stage"], "awaiting_pose_implementation")
        self.assertEqual(result["evidence_status"], "automatic_unreviewed")
        self.assertEqual((result["pose_calls"], result["detector_calls_attempted"], result["detector_calls_completed"]), (0, 20, 20))
        for field in ("comparison", "throwing_side", "motion_window", "human_overlay_review", "usable_for_analysis"):
            self.assertIsNone(result[field])
        self.assertFalse(result["reference_promotion"])
        self.assertFalse(result["human_intervention_required"])
        self.assertEqual(result["source_ref"]["sha256"], sha256(self.video))
        self.assertEqual((self.root / result["source_ref"]["path"]).read_bytes(), before[self.video][0])
        for field in ("technical_ref", "runtime_config_ref", "subject_selection_ref", "subject_track_ref", "person_boxes_ref"):
            self.assertEqual(sha256(self.root / result[field]["path"]), result[field]["sha256"])
        selection = read_json(self.output / "subject_selection.json")
        self.assertEqual((selection["status"], selection["selected_output_index"]), ("subject_selected", 0))
        boxes, tracks = self._rows("person_boxes.jsonl"), self._rows("subject_track.jsonl")
        self.assertEqual(len(boxes), 20)
        self.assertTrue(all(len(row["candidates"]) == 2 for row in boxes))
        self.assertTrue(all(row["detector_input_geometry"]["crop_xyxy_px"] == [0, 0, 64, 96] for row in boxes))
        self.assertEqual([row["frame_index"] for row in tracks], list(range(20)))
        self.assertTrue(all(row["seed_origin"] == "automatic_full_frame_height_dominance_v1" for row in tracks))
        self.assertEqual(tracks[0]["status"], "automatically_initialized")
        self.assertTrue(self.factory.instances[0].closed)
        for path, (content, modified) in before.items():
            self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (content, modified))
        self.assertFalse(self.video.with_suffix(".json").exists())

    def test_unsupported_input_retains_reason_without_snapshot_or_detector(self):
        report = self._report()
        report.update(status="unsupported_input", reason_codes=["unsupported_codec"])
        result = self._prepare(report=report)
        self.assertEqual(result["status"], "unsupported_input")
        self.assertEqual(result["reason_codes"], ["unsupported_codec"])
        self.assertEqual(read_json(self.output / "technical.json"), report)
        self.assertEqual(self.factory.instances, [])
        self.assertEqual((result["detector_calls_attempted"], result["pose_calls"]), (0, 0))
        self.assertFalse((self.output / "input.mp4").exists())
        self.assertFalse((self.output / "person_boxes.jsonl").exists())

    def test_four_thread_normal_entry_binds_original_sources_and_remains_readable_by_pose(self):
        from pitch_analysis.query import cpu_detector
        from pitch_analysis.query.pose import _prepared

        project = Path(__file__).resolve().parents[1]
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("native_person_box_onnx_worker.py", "native_person_box_four_thread_worker.py"):
            shutil.copyfile(project / "scripts" / name, scripts / name)
        adapter = self.root / "cpu_detector.py"
        shutil.copyfile(Path(cpu_detector.__file__), adapter)
        self.runtime["detector_worker_ref"] = reference(self.root, scripts / "native_person_box_onnx_worker.py")
        self.runtime["source_refs"].append(self.runtime["detector_worker_ref"])
        # Pose re-reading checks dependency closure without executing this fixture.
        self.runtime.update(worker_ref=self.runtime["detector_worker_ref"],
                            model_ref=self.runtime["detector_model_ref"])
        self.runtime_path.write_text(json.dumps(self.runtime), encoding="utf-8")
        original = self.runtime_path.read_bytes()
        with patch.object(cpu_detector, "__file__", str(adapter)), \
                patch.object(cpu_detector, "FourThreadDetectorTransport", self.factory), \
                patch("pitch_analysis.query.preparation.inspect_query_video", return_value=self._report()):
            result = prepare_automatic_query(self.root, self.video, self.output,
                                             runtime_config=self.runtime_path, detector_threads=4)
        self.assertEqual((result["status"], result["execution_mode"], result["detector_threads"]),
                         ("subject_prepared", "adopted_runtime", 4))
        self.assertEqual(result["detector_calls_completed"], 20)
        self.assertEqual(self.runtime_path.read_bytes(), original)
        derived = read_json(self.root / result["runtime_config_ref"]["path"])
        self.assertEqual(derived["detector_threads"], {"intra_op": 4, "inter_op": 1})
        self.assertEqual(derived["detector_worker_ref"]["path"], "scripts/native_person_box_four_thread_worker.py")
        self.assertTrue(all(ref in derived["source_refs"] for ref in self.runtime["source_refs"]))
        self.assertIn(reference(self.root, adapter), derived["source_refs"])
        self.assertIn(reference(self.root, self.runtime_path), derived["source_refs"])
        self.assertEqual(self.factory.instances[0].worker, scripts / "native_person_box_four_thread_worker.py")
        prep, _, _, _, loaded, _, refs = _prepared(self.root, self.output)
        self.assertEqual((prep["detector_threads"], loaded), (4, derived))
        self.assertIn(reference(self.root, adapter), refs)
        adapter.write_bytes(b"modified after preparation")
        with self.assertRaisesRegex(ValueError, "Changed or external"):
            _prepared(self.root, self.output)
        self.assertEqual(self.factory.attempts, 20)

    def test_invalid_detector_thread_setting_creates_no_job(self):
        for value in (True, 0, 2, "4"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "detector_threads"):
                self._prepare(detector_threads=value)
            self.assertFalse(self.output.exists())
        self.assertEqual(self.factory.attempts, 0)

    def test_four_thread_setting_refuses_an_unbound_original_worker(self):
        result = self._prepare(detector_threads=4)
        self.assertEqual(result["status"], "failed")
        self.assertIn("adopted detector worker", result["error"]["message"])
        self.assertEqual(self.factory.attempts, 0)

    def test_missing_runtime_configuration_never_starts_detector(self):
        result = self._prepare(runtime_config="missing-runtime.json")
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error"]["type"], "FileNotFoundError")
        self.assertEqual(result["detector_calls_attempted"], 0)
        self.assertEqual(self.factory.instances, [])
        self.assertEqual(sha256(self.output / "input.mp4"), sha256(self.video))

    def test_modified_runtime_dependency_is_rejected_before_detector_construction(self):
        (self.root / "detector.onnx").write_bytes(b"changed after binding")
        result = self._prepare()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error"]["type"], "ValueError")
        self.assertEqual(result["detector_calls_attempted"], 0)
        self.assertEqual(self.factory.instances, [])

    def test_worker_runtime_mismatch_closes_session_without_inference(self):
        self.factory = FakeDetectorFactory(wrong_runtime=True)
        result = self._prepare()
        self.assertEqual(result["status"], "failed")
        self.assertIn("runtime differs", result["error"]["message"])
        self.assertEqual((result["detector_calls_attempted"], result["detector_calls_completed"], result["pose_calls"]), (0, 0, 0))
        self.assertEqual(len(self.factory.instances), 1)
        self.assertEqual(self.factory.attempts, 0)
        self.assertTrue(self.factory.instances[0].closed)
        self.assertFalse((self.output / "subject_selection.json").exists())

    def test_partial_failure_saves_attempts_and_completed_rows_without_retry(self):
        self.factory = FakeDetectorFactory(fail_at=3)
        before = self.video.read_bytes()
        result = self._prepare()
        self.assertEqual(result["status"], "failed")
        self.assertEqual((result["detector_calls_attempted"], result["detector_calls_completed"], result["frames_detected"]), (3, 2, 2))
        self.assertEqual([row["frame_index"] for row in self._rows("person_boxes.jsonl")], [0, 1])
        self.assertEqual(result["pose_calls"], 0)
        self.assertFalse(result["automatic_retry"])
        self.assertEqual((len(self.factory.instances), self.factory.attempts), (1, 3))
        self.assertTrue(self.factory.instances[0].closed)
        self.assertFalse((self.output / "subject_selection.json").exists())
        self.assertEqual(self.video.read_bytes(), before)
        self.assertEqual((self.output / "input.mp4").read_bytes(), before)
        self.assertFalse((self.output / "job.pending").exists())

    def test_more_than_321_frames_uses_two_bounded_sessions_and_one_complete_timeline(self):
        self._write_video(322)
        result = self._prepare()
        self.assertEqual(result["status"], "subject_prepared")
        self.assertEqual(result["detector_sessions"], 2)
        self.assertEqual([instance.limit for instance in self.factory.instances], [321, 1])
        self.assertEqual([instance.calls_completed for instance in self.factory.instances], [321, 1])
        self.assertTrue(all(instance.closed for instance in self.factory.instances))
        self.assertEqual((result["detector_calls_attempted"], result["detector_calls_completed"], result["frames_detected"]), (322, 322, 322))
        rows = self._rows("person_boxes.jsonl")
        self.assertEqual([row["frame_index"] for row in rows], list(range(322)))
        self.assertEqual(rows[-1]["timestamp_ms"], float(Fraction(321000, 30)))
        self.assertEqual(len(self._rows("subject_track.jsonl")), 322)
        self.assertEqual(result["pose_calls"], 0)

    def test_second_session_failure_keeps_first_session_counts_and_never_retries(self):
        self._write_video(322)
        self.factory = FakeDetectorFactory(fail_at=322)
        result = self._prepare()
        self.assertEqual(result["status"], "failed")
        self.assertEqual((result["detector_calls_attempted"], result["detector_calls_completed"], result["frames_detected"]), (322, 321, 321))
        self.assertEqual([instance.calls_attempted for instance in self.factory.instances], [321, 1])
        self.assertEqual(len(self._rows("person_boxes.jsonl")), 321)
        self.assertTrue(all(instance.closed for instance in self.factory.instances))
        self.assertFalse((self.output / "subject_selection.json").exists())

    def test_existing_and_escaping_outputs_are_rejected_before_inspection(self):
        self.output.mkdir(parents=True)
        sentinel = self.output / "keep.txt"
        sentinel.write_bytes(b"existing result")
        inspector = Mock(side_effect=AssertionError("Output validation must precede source inspection"))
        targets = [self.output, self.root / "analysis_results" / ".." / "escaped",
                   self.root.parent / (self.root.name + "-outside")]
        for target in targets:
            with self.subTest(target=str(target)), self.assertRaisesRegex(ValueError, "fresh project analysis_results"):
                prepare_automatic_query(self.root, self.video, target, inspector=inspector, detector_factory=self.factory)
        inspector.assert_not_called()
        self.assertEqual(self.factory.instances, [])
        self.assertEqual(sentinel.read_bytes(), b"existing result")
        self.assertEqual(list(self.output.iterdir()), [sentinel])
        self.assertFalse(targets[1].resolve().exists())
        self.assertFalse(targets[2].exists())

    def test_source_hash_mismatch_stops_before_detection_and_retains_failure(self):
        report = self._report()
        report["source"]["sha256"] = "0" * 64
        before = self.video.read_bytes()
        result = self._prepare(report=report)
        self.assertEqual(result["status"], "failed")
        self.assertIn("source changed", result["error"]["message"])
        self.assertEqual(self.factory.instances, [])
        self.assertEqual(self.video.read_bytes(), before)
        self.assertEqual((self.output / "input.mp4").read_bytes(), before)


class AutomaticQueryCliTests(unittest.TestCase):
    def test_cli_accepts_only_mp4_and_output_without_metadata(self):
        from pitch_analysis.cli import main

        result = {"status": "subject_prepared", "pose_calls": 0, "comparison": None}
        output = io.StringIO()
        with patch("sys.argv", ["pitch-analysis", "prepare-automatic-query", "clip.mp4", "--output", "analysis_results/query"]), \
                patch("pitch_analysis.query.preparation.prepare_automatic_query", return_value=result) as prepare, redirect_stdout(output):
            main()
        prepare.assert_called_once_with(Path.cwd(), "clip.mp4", "analysis_results/query")
        self.assertEqual(json.loads(output.getvalue()), result)

    def test_cli_returns_nonzero_for_refused_incomplete_or_failed_query(self):
        from pitch_analysis.cli import main

        for status in ("unsupported_input", "insufficient_evidence", "failed"):
            output = io.StringIO()
            with self.subTest(status=status), \
                    patch("sys.argv", ["pitch-analysis", "prepare-automatic-query", "clip.mp4", "--output", "analysis_results/query"]), \
                    patch("pitch_analysis.query.preparation.prepare_automatic_query", return_value={"status": status}), \
                    redirect_stdout(output), self.assertRaises(SystemExit) as error:
                main()
            self.assertEqual(error.exception.code, 1)
            self.assertEqual(json.loads(output.getvalue())["status"], status)

    def test_cli_rejects_extra_metadata_argument_before_preparation(self):
        from pitch_analysis.cli import main

        with patch("sys.argv", ["pitch-analysis", "prepare-automatic-query", "clip.mp4", "metadata.json", "--output", "analysis_results/query"]), \
                patch("pitch_analysis.query.preparation.prepare_automatic_query") as prepare, \
                redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main()
        self.assertEqual(error.exception.code, 2)
        prepare.assert_not_called()


if __name__ == "__main__":
    unittest.main()
