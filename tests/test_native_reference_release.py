"""Local reference publication keeps a fixed version and its source bindings.

The small loaded-bank fixture stands in for the already tested strict native
admission loader.  Publication still reads real, SHA-bound local files; none of
these synthetic review records are evidence about an actual pitcher.
"""
from __future__ import annotations

from collections import Counter
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pitch_analysis.analysis import native_reference_release as release
from pitch_analysis.analysis import native_similarity
from pitch_analysis.cli import main
from pitch_analysis.handoff.review import blank_review, record_review
from pitch_analysis.native_pose_io import BoundReader, read_json, reference, sha256, write_json
from pitch_analysis.query import motion


class NativeReferenceReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bank_dir = self.root / "analysis_results" / "development-bank"
        self.bank_dir.mkdir(parents=True)
        self.roster = [
            {"id": name, "display_name": name, "throws": side}
            for name, side in (("right_one", "RIGHT"), ("right_two", "RIGHT"),
                               ("right_three", "RIGHT"), ("left_one", "LEFT"),
                               ("left_two", "LEFT"), ("left_three", "LEFT"))
        ]
        shared = self.root / "shared"
        shared.mkdir()
        for filename in ("native_keypoints.jsonl", "overlay.mp4", "subject_track.jsonl"):
            (shared / filename).write_bytes(("opaque publication fixture " + filename).encode())
        write_json(shared / "native_manifest.json", {"schema_version": "saved-native-fixture"})
        write_json(shared / "review.json", {"schema_version": "skeleton-overlay-review-v1"})
        write_json(shared / "usage.json", {"schema_version": "saved-usage-fixture"})
        write_json(shared / "motion.json", {"status": "motion_assessed", "fixture": True})
        write_json(shared / "features.json", {"status": "features_prepared", "fixture": True})
        self.records = []
        ready_counts = [4, 4, 3, 4, 4, 3]
        for person, ready_count in zip(self.roster, ready_counts, strict=True):
            for index in range(5):
                pitch_id = f"{person['id']}_{index + 1:02d}"
                folder = self.root / "input" / pitch_id
                folder.mkdir(parents=True)
                video = folder / "clip.mp4"
                video.write_bytes(("distinct synthetic source " + pitch_id).encode())
                metadata = folder / "clip.json"
                write_json(metadata, {
                    "schema_version": "pitch-input-v1", "pitch_id": pitch_id,
                    "pitcher": deepcopy(person), "context": {"session_id": None},
                    "video": {"file": video.name, "camera_view": "rear_centerfield_broadcast",
                              "horizontal_mirror": False, "playback_speed": 1.0,
                              "contains_single_pitch": True, "continuous_shot": True,
                              "subject_framing": "full_body"},
                })
                source_refs = {
                    "video_ref": reference(self.root, video),
                    "metadata_ref": reference(self.root, metadata),
                    "native_manifest_ref": reference(self.root, shared / "native_manifest.json"),
                    "native_keypoints_ref": reference(self.root, shared / "native_keypoints.jsonl"),
                    "overlay_ref": reference(self.root, shared / "overlay.mp4"),
                    "track_ref": reference(self.root, shared / "subject_track.jsonl"),
                    "review_ref": reference(self.root, shared / "review.json"),
                }
                input_path = folder / "native_analysis_input.json"
                write_json(input_path, {"schema_version": "native-analysis-input-v1", "source_refs": source_refs})
                ready = index < ready_count
                self.records.append({
                    "pitcher_id": person["id"], "pitch_id": pitch_id,
                    "throwing_side": person["throws"], "source_video_sha256": sha256(video),
                    "source_video_id": None, "source_session_id": None,
                    "frame_count": 3, "fps_fraction": "30/1",
                    "analysis_input_ref": reference(self.root, input_path),
                    "source_binding": {
                        "source_refs": source_refs,
                        "usage_summary_ref": reference(self.root, shared / "usage.json"),
                        "human_overlay_review": {"status": "human_accepted",
                                                 "source_schema": "skeleton-overlay-review-v1"},
                    },
                    "status": "ready" if ready else "excluded",
                    "reason_codes": [] if ready else ["multiple_activity_windows"],
                    "candidate_status_from_review": "candidate",
                    "pointwise_reliability": "unknown", "usable_for_analysis": None,
                    "motion_ref": reference(self.root, shared / "motion.json"),
                    "features_ref": reference(self.root, shared / "features.json") if ready else None,
                    "motion": {"status": "motion_assessed", "fixture": True},
                    "features": {"status": "features_prepared", "fixture": True} if ready else None,
                })
        development_config = self.root / "development_config.json"
        write_json(development_config, {
            "schema_version": "native-reference-build-config-v1", "bank_version": "development-fixture-v1",
            "formal_release": False, "roster": self.roster,
            "sources": [{"analysis_input_ref": row["analysis_input_ref"]} for row in self.records],
        })
        counts = Counter(row["pitcher_id"] for row in self.records if row["status"] == "ready")
        self.bank = {
            "schema_version": "native-development-references-v1", "bank_version": "development-fixture-v1",
            "status": "development_only", "development_only": True, "formal_release": False,
            "formal_material_promotion": False, "pointwise_reliability": "unknown",
            "quality_status": "not_calibrated", "usable_for_analysis": None,
            "config_ref": reference(self.root, development_config), "implementation_refs": {},
            "feature_policy": deepcopy(native_similarity.POLICY), "motion_policy": deepcopy(motion.POLICY),
            "window_semantics": "automatic pose activity; not human biomechanical events",
            "reference_side_semantics": "validated metadata; automatic side is diagnostic only",
            "roster": self.roster, "records": self.records, "source_count": 30,
            "ready_count": 22, "excluded_count": 8,
            "ready_counts_by_pitcher": dict(counts),
        }
        self.bank_path = self.bank_dir / "native_reference_manifest.json"
        write_json(self.bank_path, self.persisted_bank())
        self.config = {
            "schema_version": release.CONFIG_SCHEMA, "release_version": "six-pitchers-fixture-v1",
            "bank_ref": reference(self.root, self.bank_path),
            "provenance_sources": [{"pitcher_id": row["pitcher_id"], "pitch_id": row["pitch_id"],
                                     "mapping_ref": None} for row in self.records],
        }
        self.config_path = self.root / "release_config.json"
        write_json(self.config_path, self.config)
        self.output = (self.root / "analysis_results" / "native_reference_releases"
                       / self.config["release_version"])
        self.manifest = self.output / release.MANIFEST_NAME
        loader = patch.object(release, "load_development_reference_bank", side_effect=lambda *_: deepcopy(self.bank))
        self.loader = loader.start()
        self.addCleanup(loader.stop)

    def persisted_bank(self):
        return {**self.bank, "records": [{key: value for key, value in row.items()
                                         if key not in ("motion", "features")} for row in self.records]}

    @staticmethod
    def rewrite(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    def refresh_config(self):
        self.rewrite(self.config_path, self.config)

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in self.root.rglob("*") if p.is_file() and not p.is_relative_to(self.output)}

    def publish(self):
        return release.write_native_reference_release(self.root, self.config_path)

    def verified_release_paths(self, manifest, manifest_ref):
        refs = [manifest_ref, *manifest["closure_refs"]]
        reader = BoundReader(self.root, refs)
        return {ref["path"]: reader.path(ref) for ref in refs}

    def fixed_reference_reuse(self, manifest, manifest_ref):
        # The fixture replaces the bank loader and has no installed implementation files.
        implementation_check = patch.object(release, "_implementations",
                                            return_value=self.bank["implementation_refs"])
        implementation_check.start()
        self.addCleanup(implementation_check.stop)
        return release.FixedReferenceReuse(self.root, manifest_ref, manifest)

    def add_mapping(self, index, *, old_shape=False, contract_version=2,
                    source_video_id=None, start_sec=10, end_sec=12, original_frame_count=3):
        row = self.records[index]
        source_refs = row["source_binding"]["source_refs"]
        candidate = self.root / "data" / "intake" / "handoff" / "candidates" / f"candidate_{index:03d}"
        source_dir = candidate / "source"
        source_dir.mkdir(parents=True)
        original_pitch = f"delivery_pitch_{index:03d}"
        original_batch = "fixture_delivery_batch"
        original_video = source_dir / f"{original_pitch}.mp4"
        original_video.write_bytes((self.root / source_refs["video_ref"]["path"]).read_bytes())
        original_json = source_dir / f"{original_pitch}.json"
        source_identity = {"video_id": source_video_id or f"source_{index:03d}",
                           "start_sec": start_sec, "end_sec": end_sec}
        write_json(original_json, {
            "contract_version": contract_version, "pitch_id": original_pitch, "batch_id": original_batch,
            "sha256": row["source_video_sha256"], "throws": row["throwing_side"][0],
            "source": source_identity, "game": {"game_id": "unknown"},
            "video": {"frame_count": original_frame_count},
        })
        provenance = {
            "schema": "handoff-candidate-v1", "internal_pitch_id": candidate.name,
            "original_pitch_id": original_pitch, "original_batch_id": original_batch, "status": "candidate",
            "video": {"file": original_video.name, "sha256": sha256(original_video)},
            "delivery_json": {"file": original_json.name, "sha256": sha256(original_json)},
            "required_reviews": ["pitcher_identity", "pitch_delivery_visible", "preparation_complete",
                                 "follow_through_complete"],
        }
        write_json(candidate / "provenance.json", provenance)
        write_json(candidate / "review.json", blank_review(provenance))
        for item in provenance["required_reviews"]:
            record_review(candidate, item=item, reviewer="Synthetic test fixture",
                          reviewed_at_utc="2026-11-06T00:00:00Z", conclusion="pass",
                          note="Synthetic fixture only; no actual pitcher judgment.")
        common = {"pitch_id": row["pitch_id"], "original_pitch_id": original_pitch,
                  "original_batch_id": original_batch, "internal_pitch_id": candidate.name, "frame_count": 3}
        if old_shape:
            mapping = {"schema": "candidate-trial-source-mapping-v1", "clips": [{
                **common, "metadata": source_refs["metadata_ref"]["path"],
                "metadata_sha256": source_refs["metadata_ref"]["sha256"],
                "video": source_refs["video_ref"]["path"], "video_sha256": row["source_video_sha256"],
                "source_json": original_json.relative_to(self.root).as_posix(),
                "source_json_sha256": sha256(original_json),
                "source_video": original_video.relative_to(self.root).as_posix(),
                "input_review": (candidate / "review.json").relative_to(self.root).as_posix(),
                "input_review_sha256": sha256(candidate / "review.json"),
                "candidate_dir": candidate.relative_to(self.root).as_posix(),
            }]}
        else:
            mapping = {"schema_version": "g3-reviewed-candidate-source-mapping-v1", "clips": [{
                **common, "metadata_ref": source_refs["metadata_ref"], "video_ref": source_refs["video_ref"],
                "original_metadata_ref": reference(self.root, original_json),
                "original_video_ref": reference(self.root, original_video),
                "provenance_ref": reference(self.root, candidate / "provenance.json"),
                "input_review_ref": reference(self.root, candidate / "review.json"),
                "local_review_ref": reference(self.root, candidate / "review.json"),
                "source_identity": source_identity,
            }]}
        mapping_path = (self.root / source_refs["metadata_ref"]["path"]).parent / "source_mapping.json"
        write_json(mapping_path, mapping)
        self.config["provenance_sources"][index]["mapping_ref"] = reference(self.root, mapping_path)
        self.refresh_config()
        return candidate

    def test_round_trip_retains_all_exclusions_unknowns_and_unchanged_saved_predictions(self):
        before = self.snapshot()
        bank_before = deepcopy(self.bank)
        with patch("subprocess.Popen", side_effect=AssertionError("publication must not infer")), \
                patch("cv2.VideoCapture", side_effect=AssertionError("publication must not decode")):
            result = self.publish()
            loaded = release.load_native_reference_release(self.root, self.output)
        self.assertEqual(result, read_json(self.manifest))
        self.assertEqual((result["source_count"], result["ready_count"], result["excluded_count"]), (30, 22, 8))
        self.assertTrue(result["formal_release"])
        self.assertFalse(result["formal_material_promotion"])
        self.assertFalse(result["product_release_approved"])
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertIsNone(result["usable_for_analysis"])
        self.assertEqual(loaded["bank_version"], self.config["release_version"])
        self.assertEqual(loaded["release_ref"], reference(self.root, self.manifest))
        self.assertEqual(len(loaded["records"]), 30)
        for old, current in zip(bank_before["records"], loaded["records"], strict=True):
            for key in ("features", "motion", "status", "reason_codes", "candidate_status_from_review"):
                self.assertEqual(current[key], old[key])
            provenance = current["source_provenance"]
            self.assertEqual(provenance["provenance_status"], "legacy_unknown")
            for key in ("original_pitch_id", "batch_id", "source_video_id", "session_id", "game_id"):
                self.assertIsNone(provenance[key])
        for row in result["records"]:
            self.assertEqual(row["overlay_review_schema"], "skeleton-overlay-review-v1")
            self.assertEqual(row["native_input_schema"], "native-analysis-input-v1")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.bank, bank_before)
        self.loader.assert_called()

    def test_same_release_version_is_not_overwritten(self):
        self.publish()
        before = self.manifest.read_bytes()
        with self.assertRaises(FileExistsError):
            self.publish()
        self.assertEqual(self.manifest.read_bytes(), before)

    def test_mutated_bound_raw_source_is_rejected_on_load(self):
        self.publish()
        source = self.root / self.records[0]["source_binding"]["source_refs"]["native_keypoints_ref"]["path"]
        source.write_bytes(source.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            release.load_native_reference_release(self.root, self.manifest)

    def test_mutated_bound_config_is_rejected_on_load(self):
        self.publish()
        self.config["release_version"] = "different-version"
        self.refresh_config()
        with self.assertRaises(ValueError):
            release.load_native_reference_release(self.root, self.manifest)

    def test_saved_release_cannot_claim_calibrated_points_or_product_acceptance(self):
        saved = self.publish()
        for changes in ({"product_release_approved": True}, {"usable_for_analysis": True},
                        {"pointwise_reliability": "reliable"}, {"ready_count": 30},
                        {"feature_policy": {"changed": True}}):
            with self.subTest(changes=changes):
                self.rewrite(self.manifest, {**saved, **changes})
                with self.assertRaises(ValueError):
                    release.load_native_reference_release(self.root, self.manifest)

    def test_changed_exclusion_status_cannot_be_hidden_by_refreshing_release_json(self):
        saved = self.publish()
        altered = deepcopy(saved)
        row = next(row for row in altered["records"] if row["status"] == "excluded")
        row.update(status="ready", reason_codes=[])
        self.rewrite(self.manifest, altered)
        with self.assertRaises(ValueError):
            release.load_native_reference_release(self.root, self.manifest)

    def test_config_requires_an_explicit_safe_version_and_no_extra_acceptance_fields(self):
        original = deepcopy(self.config)
        cases = [{**original, "release_version": value} for value in ("", "../escape", "UPPER", "a/b", "x" * 97)]
        cases += [{**original, "human_accepted": True}, {**original, "schema_version": "unknown"}]
        for config in cases:
            with self.subTest(config=config.get("release_version")):
                self.rewrite(self.config_path, config)
                with self.assertRaises(ValueError):
                    self.publish()
                self.assertFalse(self.output.exists())

    def test_missing_or_duplicate_provenance_entries_do_not_silently_drop_sources(self):
        original = deepcopy(self.config)
        for entries in (original["provenance_sources"][:-1],
                        original["provenance_sources"] + [original["provenance_sources"][0]]):
            with self.subTest(count=len(entries)):
                self.rewrite(self.config_path, {**original, "provenance_sources": entries})
                with self.assertRaises(ValueError):
                    self.publish()
                self.assertFalse(self.output.exists())

    def test_five_sources_per_pitcher_are_required_before_publication(self):
        self.records.pop()
        self.config["provenance_sources"].pop()
        self.refresh_config()
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_existing_three_ready_minimum_is_enforced_without_requiring_all_five(self):
        person = self.roster[0]["id"]
        ready = [row for row in self.records if row["pitcher_id"] == person and row["status"] == "ready"]
        for row in ready[2:]:
            row.update(status="excluded", reason_codes=["insufficient_group_coverage"], features=None)
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_duplicate_source_video_sha_is_not_published(self):
        self.records[1]["source_video_sha256"] = self.records[0]["source_video_sha256"]
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_duplicate_pitch_key_is_not_published(self):
        self.records[1]["pitch_id"] = self.records[0]["pitch_id"]
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_missing_mapping_cannot_hide_an_existing_delivery_mapping(self):
        metadata = self.root / self.records[0]["source_binding"]["source_refs"]["metadata_ref"]["path"]
        write_json(metadata.parent / "source_mapping.json", {"schema_version": "existing-delivery-mapping"})
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_strict_native_admission_failure_is_propagated_before_publication(self):
        self.loader.side_effect = ValueError("Human review has not accepted this native input")
        with self.assertRaisesRegex(ValueError, "Human review has not accepted"):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_existing_explicit_session_is_preserved_without_inventing_other_ids(self):
        row = self.records[0]
        metadata_ref = row["source_binding"]["source_refs"]["metadata_ref"]
        metadata_path = self.root / metadata_ref["path"]
        metadata = read_json(metadata_path)
        metadata["context"]["session_id"] = "explicit-session"
        self.rewrite(metadata_path, metadata)
        row["source_binding"]["source_refs"]["metadata_ref"] = reference(self.root, metadata_path)
        row["source_session_id"] = "explicit-session"
        result = self.publish()
        provenance = result["records"][0]["source_provenance"]
        self.assertEqual(provenance["session_id"], "explicit-session")
        self.assertIsNone(provenance["batch_id"])
        self.assertIsNone(provenance["source_video_id"])

    def test_both_delivery_mapping_shapes_preserve_real_ids_without_inventing_a_session(self):
        self.add_mapping(0)
        self.add_mapping(1, old_shape=True)
        before = self.snapshot()
        result = self.publish()
        loaded = release.load_native_reference_release(self.root, self.manifest)
        for index in (0, 1):
            provenance = result["records"][index]["source_provenance"]
            self.assertEqual(provenance["provenance_status"], "verified_delivery_mapping")
            self.assertEqual(provenance["original_pitch_id"], f"delivery_pitch_{index:03d}")
            self.assertEqual(provenance["batch_id"], "fixture_delivery_batch")
            self.assertEqual(provenance["source_video_id"], f"source_{index:03d}")
            self.assertEqual((provenance["source_start_sec"], provenance["source_end_sec"]), (10, 12))
            self.assertIsNone(provenance["session_id"])
            self.assertIsNone(provenance["game_id"])
            self.assertEqual(loaded["records"][index]["source_provenance"], provenance)
        self.assertEqual(self.snapshot(), before)

    def test_unapproved_delivery_contract_version_is_rejected_even_with_complete_review(self):
        self.add_mapping(0, contract_version=3)
        with self.assertRaisesRegex(ValueError, "contract_version 2"):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_delivery_frame_count_must_match_accepted_native_source(self):
        self.add_mapping(0, original_frame_count=4)
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_reencoded_duplicate_of_same_known_source_range_is_not_counted_twice(self):
        self.add_mapping(0, source_video_id="same_source")
        self.add_mapping(1, old_shape=True, source_video_id="same_source")
        self.assertNotEqual(self.records[0]["source_video_sha256"], self.records[1]["source_video_sha256"])
        with self.assertRaisesRegex(ValueError, "Duplicate known source"):
            self.publish()
        self.assertFalse(self.output.exists())

    def test_fixed_reference_reuses_one_derivation_per_instance_and_returns_isolated_records(self):
        manifest = self.publish()
        manifest_ref = reference(self.root, self.manifest)
        self.loader.reset_mock()
        reuse = self.fixed_reference_reuse(manifest, manifest_ref)
        first = reuse.load(self.root, self.manifest)
        reuse.validate_sources(self.verified_release_paths(manifest, manifest_ref))
        expected = deepcopy(first)
        first["records"][0]["features"]["fixture"] = False
        first["release_source_refs"].clear()

        self.assertEqual(reuse.load(self.root, self.manifest), expected)
        reuse.validate_sources(self.verified_release_paths(manifest, manifest_ref))
        self.loader.assert_called_once()

        restarted = release.FixedReferenceReuse(self.root, manifest_ref, manifest)
        self.assertEqual(restarted.load(self.root, self.manifest), expected)
        self.assertEqual(self.loader.call_count, 2)

    def test_fixed_reference_does_not_reuse_a_failed_initial_derivation(self):
        manifest = self.publish()
        manifest_ref = reference(self.root, self.manifest)
        reuse = release.FixedReferenceReuse(self.root, manifest_ref, manifest)
        original_loader = self.loader.side_effect
        self.loader.reset_mock()
        self.loader.side_effect = ValueError("Native admission failed")
        with self.assertRaisesRegex(ValueError, "Native admission failed"):
            reuse.load(self.root, self.manifest)

        self.loader.side_effect = original_loader
        self.assertEqual(reuse.load(self.root, self.manifest)["release_ref"], manifest_ref)
        self.assertEqual(reuse.load(self.root, self.manifest)["release_ref"], manifest_ref)
        self.assertEqual(self.loader.call_count, 2)

    def test_fixed_reference_rejects_manifest_mutation_with_unchanged_size_and_timestamp(self):
        manifest = self.publish()
        manifest_ref = reference(self.root, self.manifest)
        reuse = release.FixedReferenceReuse(self.root, manifest_ref, manifest)
        reuse.load(self.root, self.manifest)
        before = self.manifest.stat()
        original = self.manifest.read_bytes()
        changed = original.replace(b'"ready_count": 22', b'"ready_count": 21', 1)
        self.assertNotEqual(changed, original)
        self.manifest.write_bytes(changed)
        os.utime(self.manifest, ns=(before.st_atime_ns, before.st_mtime_ns))
        after = self.manifest.stat()
        self.assertEqual((after.st_size, after.st_mtime_ns), (before.st_size, before.st_mtime_ns))

        with self.assertRaises(ValueError):
            reuse.load(self.root, self.manifest)
        self.manifest.write_bytes(original)
        self.assertEqual(reuse.load(self.root, self.manifest)["release_ref"], manifest_ref)

    def test_fixed_reference_cannot_switch_to_another_version_path_with_the_same_bytes(self):
        manifest = self.publish()
        manifest_ref = reference(self.root, self.manifest)
        reuse = self.fixed_reference_reuse(manifest, manifest_ref)
        reuse.load(self.root, self.manifest)
        alternate = self.manifest.parent.with_name("another-version") / self.manifest.name
        alternate.parent.mkdir()
        alternate.write_bytes(self.manifest.read_bytes())

        with self.assertRaisesRegex(ValueError, "canonical path"):
            reuse.load(self.root, alternate)

    def test_fixed_reference_rejects_new_legacy_mapping_even_with_unchanged_closure(self):
        manifest = self.publish()
        manifest_ref = reference(self.root, self.manifest)
        reuse = self.fixed_reference_reuse(manifest, manifest_ref)
        reuse.load(self.root, self.manifest)
        reuse.validate_sources(self.verified_release_paths(manifest, manifest_ref))
        metadata_ref = manifest["records"][0]["source_binding"]["source_refs"]["metadata_ref"]
        mapping = (self.root / metadata_ref["path"]).with_name("source_mapping.json")
        write_json(mapping, {"schema_version": "new-legacy-source-mapping"})

        paths = self.verified_release_paths(manifest, manifest_ref)
        with self.assertRaisesRegex(ValueError, "mapping"):
            reuse.validate_sources(paths)

    def test_fixed_reference_rejects_linked_candidate_even_with_unchanged_sha(self):
        candidate = self.add_mapping(0)
        manifest = self.publish()
        manifest_ref = reference(self.root, self.manifest)
        reuse = self.fixed_reference_reuse(manifest, manifest_ref)
        reuse.load(self.root, self.manifest)
        reuse.validate_sources(self.verified_release_paths(manifest, manifest_ref))
        target = candidate.with_name("relocated_candidate")
        self.assertTrue(candidate.resolve().is_relative_to(self.root.resolve()))
        candidate.rename(target)
        try:
            candidate.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt":
                self.skipTest("directory links are unavailable")
            result = subprocess.run(["cmd", "/c", "mklink", "/J", str(candidate), str(target)],
                                    capture_output=True, check=False)
            if result.returncode or not candidate.is_junction():
                self.skipTest("directory junctions are unavailable")
        try:
            # SHA verification succeeds because the linked candidate has the original bytes.
            paths = self.verified_release_paths(manifest, manifest_ref)
            with self.assertRaises(ValueError):
                reuse.validate_sources(paths)
        finally:
            if candidate.is_symlink():
                candidate.unlink()
            else:
                candidate.rmdir()


class NativeReferenceReleaseCliTests(unittest.TestCase):
    def invoke(self, *, error=None):
        expected = {"status": "qualified_reference_catalog", "release_version": "catalog-v1",
                    "source_count": 30, "ready_count": 22, "excluded_count": 8}
        with patch("sys.argv", ["pitch-analysis", "publish-native-reference-release", "config/release.json"]), \
                patch.object(release, "write_native_reference_release", return_value=expected, side_effect=error) as publish, \
                patch("pitch_analysis.query.workflow.run_automatic_query", side_effect=AssertionError("no inference")), \
                redirect_stdout(StringIO()) as output:
            if error is not None:
                with self.assertRaises(SystemExit) as raised:
                    main()
                self.assertEqual(raised.exception.code, 1)
            else:
                main()
        publish.assert_called_once_with(Path.cwd(), "config/release.json")
        return json.loads(output.getvalue())

    def test_cli_publishes_local_catalog_without_claiming_product_acceptance(self):
        result = self.invoke()
        self.assertEqual(result["status"], "qualified_reference_catalog")
        self.assertEqual(result["reference_version"], "catalog-v1")
        self.assertEqual((result["source_count"], result["ready_count"], result["excluded_count"]), (30, 22, 8))
        self.assertTrue(result["formal_reference_release"])
        self.assertFalse(result["product_release_approved"])
        self.assertEqual(result["new_inference_calls"], 0)

    def test_cli_publication_error_emits_failure_and_exits_one(self):
        for error in (ValueError("source changed"), FileExistsError("version exists"),
                      KeyError("bank_ref"), TypeError("bad config")):
            with self.subTest(error=type(error).__name__):
                self.assertEqual(self.invoke(error=error), {"status": "failed", "error": str(error)})


if __name__ == "__main__":
    unittest.main()
