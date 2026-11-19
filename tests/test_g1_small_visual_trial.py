"""Trial stop, no-retry and raw-response preservation tests; no real models."""

from contextlib import ExitStack
from copy import deepcopy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import run_g1_small_visual_trial as trial
from scripts.g1_small_visual_protocol import SAMPLE_FIELDS
from pitch_analysis.native_pose_io import read_json, reference, write_json


def prediction(status="unknown"):
    return {"status": status, **dict(zip(SAMPLE_FIELDS, (0, 7, 15) if status == "complete" else (None,) * 3))}


class TrialControlTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(trial, "OUT", self.root))
        self.stack.enter_context(patch.object(trial, "ROOT", self.root))
        self.stack.enter_context(patch.object(trial, "_verify_freeze"))
        self.stack.enter_context(patch.object(trial.subprocess, "run", return_value=SimpleNamespace(
            returncode=0, stdout=b"synthetic help", stderr=b"")))
        self.config = {"server_ref": {"path": "fake.exe"}}
        self.calls = []
        self.stack.enter_context(patch("builtins.print"))

    def fake_case(self, command, folder, **kwargs):
        ident = folder.name
        self.calls.append(ident)
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / "prediction.json", prediction())
        write_json(folder / "request_started.json", {"attempt": 1})
        write_json(folder / "response_completed.json", {"attempt": 1})
        return {"status": "completed", "wall_seconds": .01}

    def test_previous_attempt_blocks_every_further_call(self):
        write_json(self.root / "trial_claim.json", {})
        with patch.object(trial, "freeze") as freeze, patch.object(trial, "execute_cases") as execute:
            with self.assertRaisesRegex(FileExistsError, "rerun refused"):
                trial.run()
        freeze.assert_not_called()
        execute.assert_not_called()

    def test_resource_failure_before_inference_stops_the_trial(self):
        with patch("scripts.g1_small_visual_monitor.monitor_case", return_value={
                "status": "prestart_ram_insufficient", "wall_seconds": 0.}) as monitor:
            folder = self.root / "cases/synthetic"
            folder.mkdir(parents=True)
            result = trial.execute_cases(self.config)
        self.assertEqual(result["decision"], "stopped_prestart_ram_insufficient")
        self.assertEqual(result["failed_case"], "synthetic")
        self.assertEqual(monitor.call_count, 1)
        self.assertTrue(all(row["requests_started"] == 0 for row in result["calls"].values()))
        self.assertFalse(result["stage_results"])

    def test_synthetic_hallucination_prevents_all_real_cases(self):
        def hallucination(command, folder, **kwargs):
            result = self.fake_case(command, folder, **kwargs)
            (folder / "prediction.json").write_text(json.dumps(prediction("complete")))
            return result
        with patch("scripts.g1_small_visual_monitor.monitor_case", side_effect=hallucination):
            result = trial.execute_cases(self.config)
        self.assertEqual(result["decision"], "no_adoption_synthetic")
        self.assertEqual(self.calls, ["synthetic"])

    def test_unknown_completes_fail_initial_and_left_is_not_attempted(self):
        labels = {ident: ("complete" if ident in {"R01", "R04", "R07", "R10", "C01", "L01", "L02"}
                          else "missing_follow_through" if ident in {"R03", "R06", "R09", "R12", "C03", "L03"}
                          else "missing_preparation") for ident in trial.INITIAL + trial.LEFT}
        write_json(self.root / "scoring_labels.json", labels)
        with patch("scripts.g1_small_visual_monitor.monitor_case", side_effect=self.fake_case):
            result = trial.execute_cases(self.config)
        self.assertEqual(result["decision"], "no_adoption_initial")
        self.assertEqual(self.calls, ["synthetic", *trial.INITIAL])
        self.assertEqual(len(self.calls), len(set(self.calls)))
        self.assertEqual(result["calls"]["left"]["requests_started"], 0)
        self.assertFalse(result["stage_results"]["initial"]["passed"])


class ResourceAmendmentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.assets = self.root / "analysis_results/g1_small_visual_model_trial_20261119_01"
        self.assets.mkdir(parents=True)
        self.amendment = self.root / "amendment.md"
        self.amendment.write_text("Synthetic approval: one resource-only follow-up", encoding="utf-8")
        self.previous = {"decision": "stopped_memory_cap", "calls": {
            "synthetic": {"requests_started": 1, "responses_completed": 0},
            "initial": {"requests_started": 0, "responses_completed": 0},
            "left": {"requests_started": 0, "responses_completed": 0}}}
        self.result = self.assets / "result.json"
        write_json(self.result, self.previous)
        self.config = {}
        for key in ("server_ref", "model_ref", "projector_ref"):
            source = self.assets / key
            source.write_bytes(b"Non-executable synthetic asset: " + key.encode())
            self.config[key] = reference(self.root, source)
        for name, value in (("ROOT", self.root), ("ASSET_ROOT", self.assets), ("OUT", self.assets),
                            ("PEAK_MIB", 1024), ("AMENDMENT", self.amendment),
                            ("AMENDMENT_SHA", trial.sha(self.amendment)),
                            ("PREVIOUS_RESULT_SHA", trial.sha(self.result))):
            self.enterContext(patch.object(trial, name, value))

    def test_resource_only_followup_changes_output_and_cap_but_keeps_assets_and_model_command(self):
        command = trial.server_command(self.config, 12345)
        sealed = {path: path.read_bytes() for path in (self.result, self.amendment,
                  *(self.root / ref["path"] for ref in self.config.values()))}
        trial.configure_resource_amendment()
        self.assertEqual(trial.OUT, self.assets.with_name("g1_small_visual_model_trial_20261119_02"))
        self.assertEqual(trial.PEAK_MIB, 1536)
        self.assertEqual(trial.ASSET_ROOT, self.assets)
        self.assertEqual(trial.server_command(self.config, 12345), command)
        self.assertFalse(trial.OUT.exists(), "Configuration must not start or claim an inference")
        for path, original in sealed.items():
            self.assertEqual(path.read_bytes(), original)

    def test_followup_rejects_changed_approval_hashes_and_ineligible_first_attempts(self):
        for path in (self.amendment, self.result):
            original = path.read_bytes()
            try:
                path.write_bytes(original + b"tampered")
                with self.subTest(changed=path.name), self.assertRaisesRegex(ValueError, "has changed"):
                    trial.configure_resource_amendment()
            finally:
                path.write_bytes(original)
            self.assertEqual((trial.OUT, trial.PEAK_MIB, trial.ASSET_ROOT), (self.assets, 1024, self.assets))
        for field, value in (("decision", "stopped_time_cap"), ("synthetic_started", 0),
                             ("synthetic_completed", 1), ("initial_started", 1), ("left_started", 1)):
            previous = deepcopy(self.previous)
            if field == "decision":
                previous["decision"] = value
            else:
                stage, count = field.split("_")
                previous["calls"][stage]["responses_completed" if count == "completed" else "requests_started"] = value
            self.result.write_text(json.dumps(previous), encoding="utf-8")
            with self.subTest(ineligible=field), patch.object(trial, "PREVIOUS_RESULT_SHA", trial.sha(self.result)), \
                    self.assertRaisesRegex(ValueError, "single resource follow-up"):
                trial.configure_resource_amendment()
            self.assertEqual((trial.OUT, trial.PEAK_MIB, trial.ASSET_ROOT), (self.assets, 1024, self.assets))


class WorkerResponseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / "cases/synthetic"
        self.folder.mkdir(parents=True)
        write_json(self.folder / "input.json", {"synthetic": True})
        images = self.root / "prepared"
        images.mkdir()
        self.images = [images / f"{i:02}.png" for i in range(16)]
        for path in self.images:
            path.write_bytes(b"\x89PNG\r\n\x1a\nsynthetic")

    def invoke(self, content):
        raw = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        health = io.BytesIO(b"{}")
        health.status = 200
        process = Mock()
        process.poll.return_value = None
        with ExitStack() as stack:
            stack.enter_context(patch.object(trial, "OUT", self.root))
            stack.enter_context(patch.object(trial, "_synthetic_images", return_value=self.images))
            stack.enter_context(patch.object(trial, "server_command", return_value=["fake.exe"]))
            stack.enter_context(patch.object(trial.subprocess, "Popen", return_value=process))
            network = stack.enter_context(patch.object(trial, "local_request", side_effect=[health, io.BytesIO(raw)]))
            try:
                trial.worker("synthetic")
            finally:
                self.assertEqual(network.call_count, 2, "One health request and one model request; no retry")
                self.assertEqual((self.folder / "raw_response.json").read_bytes(), raw)
                process.terminate.assert_called_once()
                process.wait.assert_called_once()

    def test_malformed_answer_is_saved_before_validation_failure(self):
        with self.assertRaises(ValueError):
            self.invoke("```json\n{}\n```")
        self.assertTrue((self.folder / "response_completed.json").is_file())
        self.assertFalse((self.folder / "prediction.json").exists())
        self.assertEqual(read_json(self.folder / "failure.json")["type"], "ValueError")
        with patch.object(trial, "OUT", self.root), patch.object(trial.subprocess, "Popen") as launch:
            with self.assertRaises(FileExistsError):
                trial.worker("synthetic")
        launch.assert_not_called()

    def test_valid_unknown_is_not_promoted_to_complete(self):
        self.invoke(json.dumps(prediction()))
        self.assertEqual(read_json(self.folder / "prediction.json"), prediction())
        self.assertFalse((self.folder / "failure.json").exists())


if __name__ == "__main__":
    unittest.main()
