"""Exercise the isolated trial wiring without loading a model or requiring videos."""
import argparse
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import run_directml_full_clip as trial


class DirectMLFullClipRunnerTests(unittest.TestCase):
    def test_freeze_stops_before_writing_when_delivery_is_incomplete(self):
        intake = {"sources": {"single_pitch": {"status": "ready_for_detection"},
                              "ambiguous_foreground": {"status": "missing"}}, "source_notes_present": True}
        with (patch.object(trial, "check_environment", return_value={}),
              patch.object(trial, "inspect_handoff", return_value=intake),
              patch.object(trial, "write_json") as write):
            with self.assertRaisesRegex(ValueError, "Both technically ready MP4s"):
                trial.freeze(["a" * 64, "b" * 64])
            write.assert_not_called()

    def test_directml_arm_overrides_detector_only(self):
        fixture_receipt = {"status": "initial_distances_prepared"}

        def run(root, source, catalog, output, **kwargs):
            self.assertIs(trial.preparation._load_runtime, trial.directml_preparation_runtime)
            self.assertIs(trial.pose._load_runtime, trial.ORIGINAL_LOAD_RUNTIME)
            self.assertIs(kwargs["detector_factory"], trial.directml_factory)
            self.assertIs(kwargs["pose_factory"], trial.pose.IsolatedOnnxTransport)
            output.mkdir()
            (output / "job.json").write_text("{}", encoding="utf-8")
            return fixture_receipt

        with (tempfile.TemporaryDirectory() as folder,
                patch.object(trial, "load_claim", return_value={"cases": {"single_pitch": {"snapshot": {}}}}),
                patch.object(trial, "bound", return_value=Path(folder) / "input.mp4"),
                patch.object(trial, "release_reader", return_value=object()),
                patch.object(trial, "run_query_with_distances", side_effect=run),
                patch.object(trial, "reference", return_value={"path": "job.json", "sha256": "a" * 64})):
            result = trial.run_arm("directml", "single_pitch", "b" * 64, Path(folder))
            self.assertEqual(result["status"], fixture_receipt["status"])
            self.assertIs(trial.preparation._load_runtime, trial.ORIGINAL_LOAD_RUNTIME)

    def test_second_trial_uses_a_separate_local_output(self):
        output = trial.trial_output("g1_directml_full_clip_20261115_02")
        self.assertEqual(output.parent, trial.OUT.parent)
        self.assertNotEqual(output, trial.OUT)
        with self.assertRaises(argparse.ArgumentTypeError):
            trial.trial_output("../g1_directml_full_clip_20261115_02")

    def test_handshake_does_not_modify_the_reported_runtime(self):
        metadata = {"providers": ["DmlExecutionProvider", "CPUExecutionProvider"],
                    "runtime": {"onnxruntime": "1.24.4"}, "worker_pid": 123}
        with patch.object(trial, "ORIGINAL_VALIDATE") as validate:
            trial.validate_trial_handshake(metadata, "a" * 64)
            self.assertEqual(validate.call_args.args[0]["runtime"]["onnxruntime"], "1.23.2")
        self.assertEqual(metadata["runtime"]["onnxruntime"], "1.24.4")
        with self.assertRaises(trial.transport.DetectorTransportError):
            trial.validate_trial_handshake({**metadata, "providers": ["CPUExecutionProvider"]}, "a" * 64)
