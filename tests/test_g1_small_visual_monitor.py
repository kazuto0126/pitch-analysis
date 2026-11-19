"""Private-job safeguards use tiny synthetic Windows processes, never a model."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from scripts import g1_small_visual_monitor as guard


@unittest.skipUnless(os.name == "nt", "Requires Windows job accounting")
class SmallVisualMonitorTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.root / "analysis_results")))
        self.out = self.directory / "case"
        self.python = sys._base_executable
        self.enterContext(patch.object(guard.jobs._Windows, "available", return_value=2048 * guard.jobs.MIB))

    def run_case(self, source, **kwargs):
        return guard.monitor_case([self.python, "-B", "-c", source], self.out, root=self.root, **kwargs)

    def test_records_real_working_set_commit_stdout_and_refuses_reuse(self):
        result = self.run_case("import time; print('ready', flush=True); time.sleep(.1)")
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual((result["returncode"], result["exit_code"]), (0, 0))
        self.assertGreater(result["peak_working_set_bytes"], 0)
        self.assertGreaterEqual(result["peak_working_set_upper_bound_bytes"], result["peak_working_set_bytes"])
        self.assertGreater(result["job_peak_commit_bytes"], 0)
        self.assertEqual((self.out / "worker.log").read_text().strip(), "ready")
        with self.assertRaises(FileExistsError):
            self.run_case("raise AssertionError('must not launch')")

    def test_prestart_ram_gate_creates_no_process(self):
        with patch.object(guard.jobs._Windows, "available", return_value=1535 * guard.jobs.MIB), \
                patch.object(guard.jobs, "_start_suspended") as start:
            result = self.run_case("raise AssertionError('must not launch')")
        start.assert_not_called()
        self.assertEqual(result["status"], "prestart_ram_insufficient")
        self.assertIsNone(result["returncode"])
        self.assertEqual(result["process_peak_working_set_bytes"], {})
        self.assertFalse((self.out / "worker.log").exists())

    def test_expired_shared_deadline_never_starts_worker(self):
        with patch.object(guard.jobs, "_start_suspended") as start:
            result = self.run_case("raise AssertionError('must not launch')", deadline=time.monotonic() - 1)
        start.assert_not_called()
        self.assertEqual(result["stop_reason"], "shared_deadline_before_start")

    def test_runtime_ram_drop_kills_only_the_case(self):
        ready = self.directory / "ready.txt"
        def available():
            return (511 if ready.exists() else 2048) * guard.jobs.MIB
        with patch.object(guard.jobs._Windows, "available", side_effect=available):
            result = self.run_case(f"from pathlib import Path; import time; Path({str(ready)!r}).touch(); time.sleep(20)")
        self.assertEqual(result["status"], "available_ram_cap", result)
        self.assertEqual(result["minimum_available_mib"], 511)
        self.assertNotEqual(result["returncode"], 0)
        self.assertNotIn("cleanup_error", result)

    def test_case_and_shared_deadlines_both_bound_the_tree(self):
        for shared in (False, True):
            self.out = self.directory / str(shared)
            limits = {"seconds": 3, "deadline": time.monotonic() + .15} if shared else {"seconds": .15}
            with self.subTest(shared=shared):
                result = self.run_case("import time; time.sleep(20)", **limits)
                self.assertEqual(result["status"], "time_cap", result)
                self.assertLess(result["wall_seconds"], 3)
                self.assertNotEqual(result["returncode"], 0)

    def test_limit_sums_parent_child_and_grandchild_os_peaks(self):
        grandchild = "import time; data=bytearray(32*1024**2); time.sleep(20)"
        child = ("import subprocess,sys; data=bytearray(12*1024**2); "
                 f"subprocess.run([sys.executable,'-B','-c',{grandchild!r}],check=True)")
        parent = ("import subprocess,sys; data=bytearray(12*1024**2); "
                  f"subprocess.run([sys.executable,'-B','-c',{child!r}],check=True)")
        result = self.run_case(parent, seconds=5, peak_mib=70)
        self.assertEqual(result["status"], "memory_cap", result)
        self.assertGreaterEqual(len(result["process_peak_working_set_bytes"]), 3)
        self.assertGreater(result["peak_working_set_upper_bound_bytes"], 70 * guard.jobs.MIB)
        self.assertLess(max(result["process_peak_working_set_bytes"].values()), 70 * guard.jobs.MIB)
        self.assertNotIn("cleanup_error", result)

    def test_orphaned_child_is_cleaned_without_affecting_an_unrelated_process(self):
        unrelated = subprocess.Popen([self.python, "-B", "-c", "import time; time.sleep(20)"],
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(lambda: unrelated.wait(timeout=3))
        self.addCleanup(lambda: unrelated.terminate() if unrelated.poll() is None else None)
        marker = self.directory / "child_ready"
        child = f"from pathlib import Path; import time; Path({str(marker)!r}).touch(); time.sleep(20)"
        source = ("import subprocess,sys,time; from pathlib import Path; "
                  f"subprocess.Popen([sys.executable,'-B','-c',{child!r}]); "
                  f"p=Path({str(marker)!r});\nwhile not p.exists(): time.sleep(.005)")
        result = self.run_case(source)
        self.assertEqual(result["status"], "child_processes_remaining", result)
        self.assertGreaterEqual(len(result["process_peak_working_set_bytes"]), 2)
        self.assertIsNone(unrelated.poll())
        self.assertNotIn("cleanup_error", result)

    def test_launch_failure_has_exclusive_log_and_does_not_report_success(self):
        result = guard.monitor_case([str(self.directory / "missing.exe")], self.out, root=self.root)
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["returncode"])
        self.assertTrue(result["error"])
        self.assertTrue((self.out / "worker.log").exists())

    def test_assignment_failure_terminates_only_the_unassigned_suspended_root(self):
        marker = self.directory / "must_not_run"
        windows = guard.jobs._Windows()
        windows.job_assign = lambda *_: False
        with patch.object(guard.jobs, "_Windows", return_value=windows):
            result = self.run_case(f"from pathlib import Path; Path({str(marker)!r}).touch()")
        self.assertEqual(result["status"], "failed", result)
        self.assertNotEqual(result["returncode"], 0)
        self.assertFalse(marker.exists())
        self.assertNotIn("cleanup_error", result)

    def test_prestart_os_error_is_a_failed_receipt_without_a_worker(self):
        with patch.object(guard.jobs._Windows, "available", side_effect=OSError("synthetic unavailable memory API")), \
                patch.object(guard.jobs, "_start_suspended") as start:
            result = self.run_case("raise AssertionError('must not run')")
        start.assert_not_called()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["stop_reason"], "monitor_setup_error")
        self.assertIn("unavailable memory API", result["error"])

    def test_bad_limits_do_not_claim_a_case(self):
        for limits in ({"seconds": True}, {"seconds": 0}, {"peak_mib": float("inf")}, {"deadline": float("nan")}):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.run_case("raise AssertionError('must not launch')", **limits)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
