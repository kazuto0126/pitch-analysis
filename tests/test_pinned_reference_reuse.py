"""Exercise the opt-in qualification checks against synthetic local releases."""

from copy import deepcopy
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from pitch_analysis.analysis import native_reference_release as release
from pitch_analysis.analysis import pinned_reference_reuse as pinned
from pitch_analysis.analysis.native_similarity_comparison import compare_native_query
from pitch_analysis.native_pose_io import reference, sha256, write_json
from pitch_analysis.query.comparison import write_query_distances

import test_native_reference_release as release_fixtures
import test_native_similarity_comparison as similarity_fixtures
import test_query_comparison as query_fixtures


class PinnedReferenceReuseTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture = release_fixtures.NativeReferenceReleaseTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.root = fixture.root.resolve(strict=True)
        fixture.config["release_version"] = "native-six-pitchers-v1-20261106"
        self.release_path = (self.root / "analysis_results/native_reference_releases"
                             / fixture.config["release_version"] / release.MANIFEST_NAME)

        # Store per-pitch numerical features that the real comparison can consume.
        for index, record in enumerate(fixture.records):
            if record["status"] == "ready":
                feature = similarity_fixtures.features(index / 10, side=record["throwing_side"])
                feature["source_video_sha256"] = record["source_video_sha256"]
                target = self.root / f"shared/features_{index}.json"
                write_json(target, feature)
                record.update(features_ref=reference(self.root, target), features=feature)
        fixture.rewrite(fixture.bank_path, fixture.persisted_bank())
        fixture.config["bank_ref"] = reference(self.root, fixture.bank_path)
        fixture.refresh_config()
        self.manifest = fixture.publish()
        self.release_ref = reference(self.root, self.release_path)

        self.validation_files = {
            "analysis.native_input": self.root / "validator.py",
            "pitch-input-v1": self.root / "pitch-input-v1.json",
        }
        for path in self.validation_files.values():
            path.write_bytes(b"original validation fixture")

        def validation_sources(root):
            return {name: reference(root, path) for name, path in self.validation_files.items()}

        self.runtime = {
            "python_version": "3.12.14",
            "python_executable_sha256": "1" * 64,
            "python_base_executable_sha256": "2" * 64,
            "platform": "Windows",
            "machine": "AMD64",
            "package_versions": {"jsonschema": "4.26.0", "referencing": "0.37.0",
                                 "jsonschema-specifications": "2025.9.1", "rpds-py": "2026.6.3",
                                 "attrs": "26.1.0", "numpy": "2.5.3"},
        }
        self.enterContext(patch.object(pinned, "_validation_sources", side_effect=validation_sources))
        self.enterContext(patch.object(pinned, "_runtime", side_effect=lambda: deepcopy(self.runtime)))
        self.enterContext(patch.object(release, "_implementations", return_value={}))
        self.qualification_path = self.root / "analysis_results/qualification.json"
        self.qualification = {
            "schema_version": "g1-reference-qualification-preparation-v1",
            "status": "strict_load_verified_locally",
            "checked_at_utc": "2026-11-13T01:59:50.397760+00:00",
            "release_ref": self.release_ref,
            "closure_count": len(self.manifest["closure_refs"]),
            "sources": 30,
            "frames": 90,
            "ready": 22,
            "excluded": 8,
            "path_rule": "every declared reference resolves to the same root-relative path",
            "validation_sources": validation_sources(self.root),
            "runtime": deepcopy(self.runtime),
            "strict_load_seconds": 1.0,
            "new_model_calls": 0,
            "production_reader_configured": False,
        }
        write_json(self.qualification_path, self.qualification)
        self.qualification_sha = sha256(self.qualification_path)

    def pinned_reuse(self, *, sha=None):
        return pinned.PinnedReferenceReuse(
            self.root, self.release_ref, self.manifest, self.qualification_path,
            self.qualification_sha if sha is None else sha,
        )

    def verified_paths(self):
        return self.fixture.verified_release_paths(self.manifest, self.release_ref)

    def first_source(self, kind):
        ref = self.manifest["records"][0]["source_binding"]["source_refs"][kind]
        return self.root / ref["path"]

    def test_reads_strict_equivalent_bank_without_deriving_and_isolates_cached_results(self):
        strict = release.load_native_reference_release(self.root, self.release_path)
        reuse = self.pinned_reuse()
        self.fixture.loader.reset_mock()
        with patch.object(release, "load_native_reference_release", side_effect=AssertionError("strict derivation")):
            first = reuse.load(self.root, self.release_path)
            self.assertEqual(first, strict)
            reuse.validate_sources(self.verified_paths())
            first["records"][0]["features"]["samples"].clear()
            first["release_source_refs"].clear()
            self.assertEqual(reuse.load(self.root, self.release_path), strict)
            reuse.validate_sources(self.verified_paths())
        self.fixture.loader.assert_not_called()

    def test_requires_external_digest_and_rejects_bad_or_missing_receipt(self):
        for sha in ("", "not-a-hash", "0" * 64):
            with self.subTest(sha=sha), self.assertRaises(ValueError):
                self.pinned_reuse(sha=sha).load(self.root, self.release_path)

        reuse = self.pinned_reuse()
        reuse.load(self.root, self.release_path)
        original = self.qualification_path.read_bytes()
        self.qualification_path.write_bytes(original.replace(b'"strict_load_seconds": 1.0',
                                                             b'"strict_load_seconds": 2.0'))
        self.assertNotEqual(self.qualification_path.read_bytes(), original)
        with self.assertRaises(ValueError):
            reuse.load(self.root, self.release_path)
        self.qualification_path.unlink()
        with self.assertRaises((OSError, ValueError)):
            reuse.load(self.root, self.release_path)

    def test_matching_digest_does_not_authorize_an_unqualified_or_wrong_release_receipt(self):
        for changes in ({"status": "self_declared"}, {"schema_version": "unknown"},
                        {"release_ref": {**self.release_ref, "sha256": "0" * 64}},
                        {"closure_count": self.qualification["closure_count"] + 1},
                        {"frames": self.qualification["frames"] + 1}):
            with self.subTest(changes=changes):
                self.fixture.rewrite(self.qualification_path, {**self.qualification, **changes})
                with self.assertRaises(ValueError):
                    self.pinned_reuse(sha=sha256(self.qualification_path)).load(self.root, self.release_path)

    def test_rejects_validation_code_schema_and_runtime_changes_after_load(self):
        reuse = self.pinned_reuse()
        reuse.load(self.root, self.release_path)
        paths = self.verified_paths()
        for path in self.validation_files.values():
            original = path.read_bytes()
            path.write_bytes(b"changed validation fixture")
            try:
                with self.subTest(path=path.name), self.assertRaises(ValueError):
                    reuse.validate_sources(paths)
            finally:
                path.write_bytes(original)
        self.runtime["package_versions"]["numpy"] = "different"
        with self.assertRaises(ValueError):
            reuse.load(self.root, self.release_path)

    def test_rejects_missing_or_changed_source_with_unchanged_size_and_mtime(self):
        source = self.first_source("video_ref")
        before = source.stat()
        original = source.read_bytes()
        changed = original.replace(b"distinct", b"modified", 1)
        self.assertNotEqual(changed, original)
        source.write_bytes(changed)
        os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
        after = source.stat()
        self.assertEqual((before.st_size, before.st_mtime_ns), (after.st_size, after.st_mtime_ns))
        with self.assertRaises(ValueError):
            self.pinned_reuse().load(self.root, self.release_path)
        source.unlink()
        with self.assertRaises((OSError, ValueError)):
            self.pinned_reuse().load(self.root, self.release_path)

    def test_rejects_derived_payload_when_bytes_read_for_json_differ_from_verified_file(self):
        ref = self.manifest["records"][0]["features_ref"]
        feature = self.root / ref["path"]
        read_bytes = Path.read_bytes
        original = read_bytes(feature)

        def changed_read(path):
            return original + b" " if path == feature else read_bytes(path)

        with patch.object(Path, "read_bytes", new=changed_read), self.assertRaises(ValueError):
            self.pinned_reuse().load(self.root, self.release_path)
        self.assertEqual(sha256(feature), ref["sha256"])

    def test_rejects_alternate_release_path_with_identical_bytes(self):
        alternate = self.release_path.parent.with_name("different-release") / release.MANIFEST_NAME
        alternate.parent.mkdir()
        alternate.write_bytes(self.release_path.read_bytes())
        with self.assertRaises(ValueError):
            self.pinned_reuse().load(self.root, alternate)

    def test_rejects_same_byte_source_resolving_to_another_project_path(self):
        reuse = self.pinned_reuse()
        reuse.load(self.root, self.release_path)
        source = self.first_source("video_ref")
        alternate = source.with_name("other.mp4")
        alternate.write_bytes(source.read_bytes())
        resolve = Path.resolve

        def redirected(path, *args, **kwargs):
            return alternate if path == source else resolve(path, *args, **kwargs)

        # Exercise path binding even in environments that cannot create links.
        with patch.object(Path, "resolve", new=redirected):
            paths = self.verified_paths()
            self.assertEqual(paths[source.relative_to(self.root).as_posix()], alternate)
            with self.assertRaises(ValueError):
                reuse.validate_sources(paths)
            with self.assertRaises(ValueError):
                self.pinned_reuse().load(self.root, self.release_path)

    def test_rejects_source_redirected_to_same_bytes_inside_root(self):
        reuse = self.pinned_reuse()
        reuse.load(self.root, self.release_path)
        source = self.first_source("video_ref")
        ref = self.manifest["records"][0]["source_binding"]["source_refs"]["video_ref"]
        target = source.parent.with_name("renamed-source")
        source.parent.rename(target)
        try:
            source.parent.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt":
                self.skipTest("directory links are unavailable")
            result = subprocess.run(["cmd", "/c", "mklink", "/J", str(source.parent), str(target)],
                                    capture_output=True, check=False)
            if result.returncode or not source.parent.is_junction():
                self.skipTest("directory junctions are unavailable")
        self.addCleanup(source.parent.unlink if source.parent.is_symlink() else source.parent.rmdir)
        self.assertEqual(sha256(source), ref["sha256"])
        self.assertNotEqual(source.resolve(strict=True), source)
        with self.assertRaises(ValueError):
            reuse.validate_sources(self.verified_paths())
        with self.assertRaises(ValueError):
            self.pinned_reuse().load(self.root, self.release_path)

    def test_rejects_new_legacy_mapping_after_warming_pinned_bank(self):
        reuse = self.pinned_reuse()
        reuse.load(self.root, self.release_path)
        reuse.validate_sources(self.verified_paths())
        mapping = self.first_source("metadata_ref").with_name("source_mapping.json")
        write_json(mapping, {"schema_version": "late-mapping-fixture"})
        with self.assertRaisesRegex(ValueError, "mapping"):
            reuse.validate_sources(self.verified_paths())

    def test_source_or_receipt_change_during_comparison_invalidates_success_receipt(self):
        query_fixture = query_fixtures.QueryDistanceTests()
        query_fixture.root = self.root
        query_dir = self.root / "analysis_results/query"
        query_fixture.make_query(query_dir)
        cases = ((self.qualification_path, "SHA-256"), (self.first_source("video_ref"), "Changed or external"))
        for target, error in cases:
            with self.subTest(path=target.name):
                output = self.root / "analysis_results" / f"distances-{target.stem}"
                original = target.read_bytes()

                def change_after_comparison(*args):
                    result = compare_native_query(*args)
                    target.write_bytes(original + b" ")
                    return result

                try:
                    with patch("pitch_analysis.query.comparison.compare_native_query",
                               side_effect=change_after_comparison) as call:
                        result = write_query_distances(self.root, query_dir, self.release_path, output,
                                                       reference_reuse=self.pinned_reuse())
                finally:
                    target.write_bytes(original)
                call.assert_called_once()
                self.assertEqual(result["status"], "failed", result)
                self.assertIn(error, result["error"]["message"])
                self.assertNotIn("comparison_ref", result)
