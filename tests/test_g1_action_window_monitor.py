"""Synthetic worker coverage for the action model's resource guard."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.g1_action_window_monitor import monitor


@unittest.skipUnless(os.name == "nt", "Requires Windows process accounting")
class ActionWindowMonitorTests(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.python = sys._base_executable

    def test_records_worker_and_rejects_overwriting_existing_log(self):
        command = [self.python, "-B", "-c", "import time; print('ready'); time.sleep(.1)"]
        result = monitor(command, self.out)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["returncode"], 0)
        self.assertGreater(result["peak_working_set_bytes"], 0)
        self.assertGreaterEqual(result["peak_working_set_upper_bound_bytes"], result["peak_working_set_bytes"])
        self.assertIn("ready", (self.out / "worker.log").read_text())
        with self.assertRaises(FileExistsError):
            monitor(command, self.out)

    def test_times_out(self):
        command = [self.python, "-B", "-c", "import time; time.sleep(20)"]
        result = monitor(command, self.out, seconds=.2)
        self.assertEqual(result["status"], "time_cap", result)
        self.assertNotEqual(result["returncode"], 0)
        self.assertLess(result["wall_seconds"], 4)

    def test_failed_launch_records_reason_and_exit_state(self):
        result = monitor([str(self.out / "no_such_worker.exe")], self.out)
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["returncode"])
        self.assertTrue(result["error"])

    def test_aggregate_working_set_includes_child(self):
        worker = "import time; a = bytearray(20 * 1024**2); time.sleep(15)"
        source = (
            "import sys, subprocess; a = bytearray(20 * 1024**2); "
            f"subprocess.run([sys.executable, '-B', '-c', {worker!r}])"
        )
        result = monitor([self.python, "-B", "-c", source], self.out, seconds=4, peak_mib=52)
        self.assertEqual(result["status"], "memory_cap", result)
        self.assertGreaterEqual(len(result["process_peak_working_set_bytes"]), 2)
        self.assertGreater(result["peak_working_set_upper_bound_bytes"], 52 * 1024**2)
        self.assertLess(max(result["process_peak_working_set_bytes"].values()), 52 * 1024**2)
        self.assertNotEqual(result["returncode"], 0)
