"""MP4-only query dispatch preserves terminal failure and intermediate meaning."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from pitch_analysis.native_pose_io import read_json
from pitch_analysis.query.workflow import run_automatic_query
import test_query_preparation as prep_tests
import test_query_pose as pose_tests


class AutomaticQueryWorkflowTests(unittest.TestCase):
    _write_video = prep_tests.AutomaticQueryPreparationTests._write_video
    _report = prep_tests.AutomaticQueryPreparationTests._report

    def setUp(self):
        prep_tests.AutomaticQueryPreparationTests.setUp(self)
        self.runtime_path = self.root / "config/seeded_skeleton_runtime.json"
        self.runtime_path.parent.mkdir()
        for key, filename in (("model_ref", "pose.onnx"), ("worker_ref", "pose_worker.py")):
            path = self.root / filename
            path.write_bytes(b"bound workflow pose fixture " + key.encode())
            self.runtime[key] = prep_tests.reference(self.root, path)
            self.runtime["source_refs"].append(self.runtime[key])
        prep_tests.write_json(self.runtime_path, self.runtime)
        self.pose_factory = pose_tests.FakePoseFactory()

    def run_query(self, *, report=None, **kwargs):
        return run_automatic_query(self.root, self.video, self.output, render_overlay=False,
                                   detector_factory=self.factory, pose_factory=self.pose_factory,
                                   inspector=lambda _: deepcopy(self._report() if report is None else report), **kwargs)

    def test_real_mp4_detection_and_pose_reach_motion_without_manual_files(self):
        result = self.run_query()
        # Native fixture points deliberately have zero torso scale. It must
        # refuse rather than invent a side/window, while both model stages ran.
        self.assertEqual(result["status"], "insufficient_evidence", result)
        self.assertEqual(result["stage"], "automatic_motion_assessment")
        self.assertEqual(result["reason_codes"], ["insufficient_body_scale"])
        self.assertEqual((result["detector_calls_completed"], result["pose_calls_completed"]), (20, 20))
        self.assertIsNone(result["comparison"])
        self.assertFalse(result["human_intervention_required"])
        self.assertFalse(result["reference_promotion"])
        self.assertEqual(result, read_json(self.output / "job.json"))
        self.assertEqual(result["automatic_boundary_status"], "unresolved")
        self.assertFalse(result["boundary_assessment_used_for_distance"])
        self.assertEqual(read_json(self.output / "boundaries.json")["reason_codes"],
                         ["throwing_side_or_body_scale_unavailable"])
        self.assertFalse(self.video.with_suffix(".json").exists())

    def test_positive_motion_is_still_an_intermediate_without_similarity(self):
        motion = {"status": "motion_assessed", "throwing_side": "RIGHT", "motion_window":
                  {"start_frame": 3, "end_frame": 17}, "reason_codes": []}
        with patch("pitch_analysis.query.workflow.assess_query_motion", return_value=motion) as assess:
            result = self.run_query()
        self.assertEqual(result["status"], "motion_prepared")
        self.assertEqual(result["stage"], "awaiting_similarity_implementation")
        self.assertEqual(result["throwing_side"], "RIGHT")
        self.assertEqual(result["motion_window"], motion["motion_window"])
        self.assertIsNone(result["comparison"])
        self.assertEqual(len(assess.call_args.args[0]), 20)
        self.assertEqual(assess.call_args.kwargs, {"fps_fraction": "30/1"})
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertIsNone(result["usable_for_analysis"])

    def test_technical_refusal_stops_before_models_or_native_output(self):
        report = self._report()
        report.update(status="unsupported_input", reason_codes=["unsupported_codec"])
        result = self.run_query(report=report)
        self.assertEqual(result["status"], "unsupported_input")
        self.assertEqual(result["reason_codes"], ["unsupported_codec"])
        self.assertEqual((result["detector_calls_attempted"], result["pose_calls_attempted"]), (0, 0))
        self.assertFalse((self.output / "pose").exists())

    def test_detector_failure_stops_before_pose_without_automatic_retry(self):
        self.factory = prep_tests.FakeDetectorFactory(fail_at=2)
        result = self.run_query()
        self.assertEqual(result["status"], "failed")
        self.assertEqual((result["detector_calls_attempted"], result["detector_calls_completed"]), (2, 1))
        self.assertEqual(self.pose_factory.instances, [])
        self.assertFalse(result["automatic_retry"])

    def test_pose_failure_preserves_attempts_and_never_calls_motion(self):
        self.pose_factory = pose_tests.FakePoseFactory(fail_at=3)
        with patch("pitch_analysis.query.workflow.assess_query_motion") as assess:
            result = self.run_query()
        self.assertEqual(result["status"], "failed")
        self.assertEqual((result["pose_calls_attempted"], result["pose_calls_completed"]), (3, 2))
        assess.assert_not_called()
        self.assertFalse((self.output / "motion.json").exists())

    def test_cli_only_accepts_mp4_and_output_no_manual_metadata(self):
        from pitch_analysis.cli import main
        with patch("sys.argv", ["pitch-analysis", "run-automatic-query", "my.mp4", "metadata.json", "--output", "new"]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main()
        self.assertEqual(error.exception.code, 2)
        with patch("sys.argv", ["pitch-analysis", "run-automatic-query", "my.mp4", "--output", "new"]):
            with patch("pitch_analysis.query.workflow.run_automatic_query", return_value={"status": "motion_prepared"}) as run:
                with redirect_stdout(io.StringIO()):
                    main()
        self.assertEqual(run.call_args.args, (Path.cwd(), "my.mp4", "new"))

    def test_cli_refusal_has_nonzero_exit_code(self):
        from pitch_analysis.cli import main
        with patch("sys.argv", ["pitch-analysis", "run-automatic-query", "my.mp4", "--output", "new"]):
            with patch("pitch_analysis.query.workflow.run_automatic_query", return_value={"status": "insufficient_evidence"}):
                with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as error:
                    main()
        self.assertEqual(error.exception.code, 1)
