"""Portable archive checks use synthetic ZIPs and never execute their contents."""

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import prepare_g1_small_visual_runtime as runtime


class PortableArchiveTests(unittest.TestCase):
    def test_changed_archive_is_not_extracted(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "changed.zip"
            source.write_bytes(b"not the approved archive")
            destination = Path(directory) / "runtime"
            with self.assertRaisesRegex(ValueError, "SHA differs"):
                runtime.extract_verified(source, destination)
            self.assertFalse(destination.exists())

    def test_matching_hash_does_not_allow_path_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "synthetic.zip"
            with zipfile.ZipFile(source, "w") as bundle:
                bundle.writestr("../escape.exe", b"never executed")
            assets = (*runtime.ASSETS[:2], (source.name, "synthetic", hashlib.sha256(source.read_bytes()).hexdigest()))
            with patch.object(runtime, "ASSETS", assets), self.assertRaisesRegex(ValueError, "unsafe path"):
                runtime.extract_verified(source, Path(directory) / "runtime")
            self.assertFalse((Path(directory) / "escape.exe").exists())

    def test_valid_synthetic_archive_returns_exactly_one_server(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "synthetic.zip"
            with zipfile.ZipFile(source, "w") as bundle:
                bundle.writestr("portable/llama-server.exe", b"never executed")
                bundle.writestr("portable/LICENSE", b"synthetic")
            assets = (*runtime.ASSETS[:2], (source.name, "synthetic", hashlib.sha256(source.read_bytes()).hexdigest()))
            destination = Path(directory) / "runtime"
            with patch.object(runtime, "ASSETS", assets):
                result = runtime.extract_verified(source, destination)
            self.assertEqual(result, destination / "portable/llama-server.exe")
            self.assertEqual(result.read_bytes(), b"never executed")


if __name__ == "__main__":
    unittest.main()
