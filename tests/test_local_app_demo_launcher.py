"""Run the one-click demo launcher against a stub start_local_app.cmd."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEMO_JOBS = {
    "Q12": "8eff8458e6dc4cc0a2de5a4e3b2eff96",
    "Q07": "7fefc267cbab4d668f6f082b4822212f",
    "Q02": "66961ac9741a441a8f4891960914376c",
    "Q04": "10bf0af6263a424ca39b3989b24864b2",
    "Starnes": "adf06f15da674ebca90f0d9229e0bfbf",
}
BACKUP = "analysis_results/demo_recording_20261126_01/demo.mp4"
SAMPLE = "analysis_results/demo_recording_20261126_01/not_a_video.txt"


@unittest.skipUnless(os.name == "nt", "Requires Windows cmd.exe")
class DemoLauncherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pitch demo ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "scripts").mkdir()
        shutil.copyfile(ROOT / "scripts/start_demo.cmd", self.root / "scripts/start_demo.cmd")
        (self.root / "scripts/start_local_app.cmd").write_text(
            "@echo off\r\necho %*> \"%~dp0..\\launcher_args.txt\"\r\nexit /b 0\r\n", encoding="ascii")
        for job in DEMO_JOBS.values():
            folder = self.root / "analysis_results/local_app/jobs" / job
            folder.mkdir(parents=True)
            (folder / "ui_job.json").write_text("{}", encoding="utf-8")
        (self.root / BACKUP).parent.mkdir(parents=True, exist_ok=True)
        (self.root / BACKUP).write_bytes(b"mp4")

    def run_demo(self, *options):
        env = {**os.environ, "PITCH_DEMO_NO_EXPLORER": "1"}
        result = subprocess.run(
            [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "start_demo.cmd", *options],
            cwd=self.root / "scripts", env=env, capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
        return result.returncode, result.stdout.decode("utf-8", "replace")

    def launcher_args(self):
        path = self.root / "launcher_args.txt"
        return path.read_text(encoding="ascii").strip() if path.exists() else None

    def test_check_reports_all_demo_jobs_and_does_not_start(self):
        code, out = self.run_demo("/check")
        self.assertEqual(code, 0, out)
        for name in DEMO_JOBS:
            self.assertIn(f"[OK] {name}", out)
        self.assertIn("[OK]", out.split("Starnes")[-1])
        self.assertIsNone(self.launcher_args())

    def test_check_fails_and_names_missing_job(self):
        shutil.rmtree(self.root / "analysis_results/local_app/jobs" / DEMO_JOBS["Q07"])
        code, out = self.run_demo("/check")
        self.assertEqual(code, 1, out)
        self.assertIn("[缺] Q07", out)

    def test_default_prepares_sample_and_starts_qualified_four_thread(self):
        code, out = self.run_demo()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.launcher_args(), "/reuse-qualified /four-thread-detector")
        self.assertTrue((self.root / SAMPLE).exists())

    def test_default_still_starts_when_a_job_is_missing(self):
        shutil.rmtree(self.root / "analysis_results/local_app/jobs" / DEMO_JOBS["Q02"])
        code, out = self.run_demo()
        self.assertIn("[缺] Q02", out)
        self.assertEqual(self.launcher_args(), "/reuse-qualified /four-thread-detector")

    def test_unknown_option_prints_usage_without_starting(self):
        code, out = self.run_demo("/bogus")
        self.assertNotEqual(code, 0)
        self.assertIn("start_demo.cmd", out)
        self.assertIsNone(self.launcher_args())


if __name__ == "__main__":
    unittest.main()
