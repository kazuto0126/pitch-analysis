"""Exercise the offline trial guard with small Windows subprocesses."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pitch_analysis.native_pose_io import read_json, write_json
from scripts import g1_ball_flight_watchdog as watchdog


@unittest.skipUnless(os.name == "nt", "Windows process-tree watchdog")
class BallFlightWatchdogTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.root / "analysis_results")))
        self.log = self.directory / "synthetic.log"

    def launch(self, source, **limits):
        return watchdog.run_ball_trial([sys.executable, "-B", "-c", source], cwd=self.root,
                                       log_path=self.log, **limits)

    def test_measures_worker_without_system_ram_gate(self):
        with patch.object(watchdog.windows_jobs._Windows, "available", side_effect=AssertionError("unexpected gate")):
            trial = self.launch("import time; print('done', flush=True); time.sleep(0.35)")
        self.assertIsNone(trial["stop_reason"], trial)
        self.assertEqual(trial["exit_code"], 0)
        self.assertGreater(trial["peak_working_set_bytes"], 0)
        self.assertIn("done", self.log.read_text(encoding="utf-8"))
        receipt = self.directory / "timing.json"
        write_json(receipt, trial)
        self.assertEqual(read_json(receipt), trial)

    def test_stops_at_working_set_limit(self):
        trial = self.launch("import time; data = bytearray(32 * 1024**2); time.sleep(20)", max_working_set_mib=20)
        self.assertEqual(trial["stop_reason"], "working_set_limit_exceeded", trial)
        self.assertGreater(trial["peak_working_set_mib"], 20)
        self.assertNotEqual(trial["exit_code"], 0)
        self.assertNotIn("cleanup_error", trial)

    def test_stops_at_time_limit(self):
        trial = self.launch("import time; time.sleep(20)", max_seconds=0.2)
        self.assertEqual(trial["stop_reason"], "time_limit_exceeded", trial)
        self.assertLess(trial["elapsed_seconds"], 3)
        self.assertNotEqual(trial["exit_code"], 0)
        self.assertNotIn("cleanup_error", trial)
