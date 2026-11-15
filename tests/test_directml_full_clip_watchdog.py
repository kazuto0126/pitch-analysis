"""Check the isolated trial watchdog with small, synthetic Windows children."""

import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from scripts import directml_full_clip_watchdog as watchdog


@unittest.skipUnless(os.name == "nt", "Windows process-tree watchdog")
class DirectMLWatchdogTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.root / "analysis_results")))
        self.log = self.directory / "arm.log"

    def launch(self, code, seconds=12):
        return watchdog.run_monitored([sys.executable, "-B", "-c", code], cwd=self.root,
                                      log_path=self.log, deadline=time.monotonic() + seconds)

    def test_prestart_memory_gate_launches_nothing(self):
        with patch.object(watchdog._Windows, "available", return_value=1023 * watchdog.MIB):
            result = self.launch("raise RuntimeError('must not execute')")
        self.assertEqual(result["stop_reason"], "available_ram_below_1024_mib_before_start")
        self.assertIsNone(result["exit_code"])
        self.assertEqual(result["processes"], [])
        self.assertFalse(self.log.exists())

    def test_runtime_memory_gate_stops_a_running_process(self):
        marker = self.directory / "ready.txt"
        child = (f"from pathlib import Path; import time; Path({str(marker)!r}).write_text('ready'); "
                 "print('child ready', flush=True); time.sleep(20)")
        code = ("import subprocess, sys; "
                f"subprocess.run([sys.executable, '-B', '-c', {child!r}], check=True, "
                "creationflags=subprocess.CREATE_NO_WINDOW)")

        def available():
            if marker.is_file():
                return 511 * watchdog.MIB
            return 2048 * watchdog.MIB

        with patch.object(watchdog._Windows, "available", side_effect=available):
            result = self.launch(code)
        self.assertEqual(result["stop_reason"], "available_ram_below_512_mib_during_run")
        self.assertEqual(result["minimum_available_mib"], 511)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertNotIn("cleanup_error", result)
        self.log.unlink()

    def test_shared_deadline_stops_the_arm(self):
        with patch.object(watchdog._Windows, "available", return_value=2048 * watchdog.MIB):
            result = self.launch("import time; time.sleep(20)", seconds=0.2)
        self.assertEqual(result["stop_reason"], "shared_deadline_reached")
        self.assertLess(result["elapsed_seconds"], 5)
        self.assertNotEqual(result["exit_code"], 0)

    def test_reports_real_child_working_set_and_stdout(self):
        payload = "import time; data=bytearray(16 * 1024**2); time.sleep(1.8)"
        code = ("import subprocess, sys; print('arm started', flush=True); "
                f"subprocess.run([sys.executable, '-B', '-c', {payload!r}], check=True, "
                "creationflags=subprocess.CREATE_NO_WINDOW); print('arm completed')")
        with patch.object(watchdog._Windows, "available", return_value=2048 * watchdog.MIB):
            result = self.launch(code)
        self.assertIsNone(result["stop_reason"], result)
        self.assertEqual(result["exit_code"], 0)
        self.assertGreaterEqual(result["job_peak_commit_bytes"], 16 * watchdog.MIB)
        non_launchers = [row for row in result["processes"] if not row["is_venv_launcher"]]
        self.assertGreaterEqual(len(non_launchers), 2)
        self.assertGreaterEqual(max(row["peak_working_set_bytes"] or 0 for row in non_launchers), 16 * watchdog.MIB)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(), ["arm started", "arm completed"])
