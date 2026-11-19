"""Run the Windows launcher against a temporary CLI that records its arguments."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import venv


ROOT = Path(__file__).resolve().parents[1]
RELEASE = "analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json"
QUALIFICATION = "analysis_results/g1_reference_qualification_20261115_01/qualification.json"
QUALIFICATION_SHA = "b845f76521cea1c6e18971060262052f3851779a798508da0c0654ff5cd79f7a"


@unittest.skipUnless(os.name == "nt", "Requires Windows cmd.exe")
class LocalAppLauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="pitch launcher ")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        (cls.root / "scripts").mkdir()
        cls.launcher = cls.root / "scripts/start_local_app.cmd"
        shutil.copyfile(ROOT / "scripts/start_local_app.cmd", cls.launcher)
        venv.EnvBuilder(with_pip=False).create(cls.root / ".venv-analysis")
        for relative in (RELEASE, QUALIFICATION):
            target = cls.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{}", encoding="utf-8")
        package = cls.root / "pitch_analysis"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "cli.py").write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "Path('arguments.json').write_text(json.dumps(sys.argv[1:]))\n"
            "raise SystemExit(int(os.environ.get('LAUNCHER_TEST_EXIT', '0')))\n",
            encoding="utf-8",
        )

    def launch(self, *options, exit_code=0):
        captured = self.root / "arguments.json"
        captured.unlink(missing_ok=True)
        env = {**os.environ, "LAUNCHER_TEST_EXIT": str(exit_code), "PYTHONPATH": ""}
        result = subprocess.run(
            [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "start_local_app.cmd", *options],
            cwd=self.launcher.parent, env=env, capture_output=True, text=True, timeout=20,
            stdin=subprocess.DEVNULL,
        )
        argv = json.loads(captured.read_text()) if captured.exists() else None
        return result, argv

    def test_default_and_no_browser_keep_original_loading(self):
        for options in ((), ("/no-browser",)):
            with self.subTest(options=options):
                result, argv = self.launch(*options)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(argv[:3], ["serve-local-app", "--reference-release", RELEASE.replace("/", "\\")])
                self.assertNotIn("--reference-qualification", argv)
                self.assertNotIn("--detector-threads", argv)
                self.assertEqual("--open-browser" in argv, not options)

    def test_explicit_reuse_pins_digest_in_either_argument_order(self):
        for options in (("/reuse-qualified", "/no-browser"), ("/no-browser", "/reuse-qualified")):
            with self.subTest(options=options):
                result, argv = self.launch(*options)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn("--open-browser", argv)
                self.assertEqual(argv[argv.index("--reference-qualification") + 1], QUALIFICATION.replace("/", "\\"))
                self.assertEqual(argv[argv.index("--reference-qualification-sha256") + 1], QUALIFICATION_SHA)
                self.assertNotIn("--detector-threads", argv)

    def test_four_thread_detector_can_combine_with_qualified_reuse(self):
        for options in (("/four-thread-detector", "/no-browser"),
                        ("/reuse-qualified", "/four-thread-detector", "/no-browser")):
            with self.subTest(options=options):
                result, argv = self.launch(*options)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(argv[argv.index("--detector-threads") + 1], "4")
                self.assertNotIn("--open-browser", argv)
                self.assertEqual("--reference-qualification" in argv, "/reuse-qualified" in options)
                if "/reuse-qualified" in options:
                    self.assertEqual(argv[argv.index("--reference-qualification") + 1],
                                     QUALIFICATION.replace("/", "\\"))
                    self.assertEqual(argv[argv.index("--reference-qualification-sha256") + 1],
                                     QUALIFICATION_SHA)

    def test_missing_qualification_stops_before_cli(self):
        target = self.root / QUALIFICATION
        target.unlink()
        try:
            result, argv = self.launch("/reuse-qualified", "/no-browser")
            self.assertEqual(result.returncode, 1)
            self.assertIsNone(argv)
            self.assertIn("qualification is missing", result.stdout, result.stdout + result.stderr)
        finally:
            target.write_text("{}", encoding="utf-8")

    def test_rejected_qualification_propagates_failure(self):
        result, argv = self.launch("/reuse-qualified", "/no-browser", exit_code=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("--reference-qualification", argv)

    def test_unknown_option_stops_before_cli(self):
        result, argv = self.launch("/reuse-qualifed", "/no-browser")
        self.assertEqual(result.returncode, 2)
        self.assertIsNone(argv)
        self.assertIn("Usage:", result.stdout)
