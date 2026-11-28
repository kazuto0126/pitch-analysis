"""Run the backup script on a small temporary project tree."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt", "Requires Windows cmd.exe and robocopy")
class BackupProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pitch backup ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.project = self.base / "project"
        (self.project / "scripts").mkdir(parents=True)
        shutil.copyfile(ROOT / "scripts/backup_project.cmd", self.project / "scripts/backup_project.cmd")
        for relative, text in {"README.md": "readme", "analysis_results/run/demo.mp4": "video",
                               ".git/HEAD": "ref: refs/heads/main", "src/pkg/__pycache__/x.pyc": "cache",
                               ".claude/worktrees/w/file.txt": "worktree", ".cache/tmp.txt": "cache",
                               "src/pkg/code.py": "code"}.items():
            path = self.project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def run_backup(self, *args):
        env = {key: value for key, value in os.environ.items() if key != "NoDefaultCurrentDirectoryInExePath"}
        result = subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "backup_project.cmd", *args],
                                cwd=self.project / "scripts", env=env, capture_output=True, timeout=120,
                                stdin=subprocess.DEVNULL)
        return result.returncode, result.stdout.decode("utf-8", "replace")

    def test_copies_project_and_history_but_skips_work_and_cache_folders(self):
        dest = self.base / "usb" / "pitch-backup"
        code, out = self.run_backup(str(dest))
        self.assertEqual(code, 0, out)
        for relative in ("README.md", "analysis_results/run/demo.mp4", ".git/HEAD", "src/pkg/code.py",
                         "scripts/backup_project.cmd"):
            self.assertTrue((dest / relative).exists(), relative)
        for relative in (".claude", ".cache", "src/pkg/__pycache__"):
            self.assertFalse((dest / relative).exists(), relative)
        self.assertIn("備份完成", out)

    def test_never_deletes_extra_files_at_the_destination(self):
        dest = self.base / "usb" / "pitch-backup"
        dest.mkdir(parents=True)
        (dest / "keep_me.txt").write_text("user file", encoding="utf-8")
        code, out = self.run_backup(str(dest))
        self.assertEqual(code, 0, out)
        self.assertTrue((dest / "keep_me.txt").exists())

    def test_requires_a_destination(self):
        code, out = self.run_backup()
        self.assertNotEqual(code, 0)
        self.assertIn("用法", out)

    def test_refuses_a_destination_inside_the_project(self):
        code, out = self.run_backup(str(self.project / "backup"))
        self.assertNotEqual(code, 0)
        self.assertIn("不能備份到專案資料夾裡", out)
        self.assertFalse((self.project / "backup").exists())


if __name__ == "__main__":
    unittest.main()
