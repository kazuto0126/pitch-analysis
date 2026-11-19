"""Exercise only tiny synthetic processes and the new guard's fixed RAM gate."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import g1_clip_encoder_monitor as guard


@unittest.skipUnless(os.name == "nt", "Requires Windows job objects")
class ClipEncoderMonitorTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.temp = self.enterContext(tempfile.TemporaryDirectory(dir=self.root / "analysis_results"))
        self.out = Path(self.temp) / "monitor"

    def run_worker(self, source, **options):
        return guard.monitor_case([sys._base_executable, "-B", "-c", source], self.out, root=self.root, **options)

    def test_prestart_1024_gate_never_launches_below_the_frozen_budget(self):
        with patch.object(guard.jobs._Windows, "available", return_value=1023 * guard.jobs.MIB), \
                patch.object(guard.jobs, "_start_suspended") as start:
            result = self.run_worker("raise AssertionError('must not start')")
        start.assert_not_called()
        self.assertEqual(result["status"], "prestart_ram_insufficient")
        self.assertEqual(result["stop_reason"], "available_ram_below_1024_mib_before_start")

    def test_running_low_ram_cleans_up_only_the_private_tree(self):
        marker = Path(self.temp) / "ready"
        def available():
            return (511 if marker.exists() else 1024) * guard.jobs.MIB
        with patch.object(guard.jobs._Windows, "available", side_effect=available):
            result = self.run_worker(f"from pathlib import Path; import time; Path({str(marker)!r}).touch(); time.sleep(20)")
        self.assertEqual(result["status"], "available_ram_cap", result)
        self.assertNotEqual(result["returncode"], 0)
        self.assertNotIn("cleanup_error", result)

    def test_completed_receipt_is_exclusive_and_time_limit_is_enforced(self):
        with patch.object(guard.jobs._Windows, "available", return_value=2048 * guard.jobs.MIB):
            result = self.run_worker("print('synthetic only',flush=True)")
            self.assertEqual(result["status"], "completed", result)
            self.assertGreater(result["peak_working_set_upper_bound_bytes"], 0)
            with self.assertRaises(FileExistsError):
                self.run_worker("raise AssertionError('no second launch')")
            self.out = Path(self.temp) / "timed"
            result = self.run_worker("import time; time.sleep(20)", seconds=.15)
        self.assertEqual(result["status"], "time_cap", result)
        self.assertLess(result["wall_seconds"], 3)


if __name__ == "__main__":
    unittest.main()
