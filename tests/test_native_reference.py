"""Reference banks retain the real accepted-input gate and recompute artifacts."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_native_analysis_input as fixtures

from pitch_analysis.analysis import native_reference as bank
from pitch_analysis.analysis.native_input import load_native_analysis_input
from pitch_analysis.native_pose_io import read_json, reference, write_json
from pitch_analysis.query.motion import assess_query_motion


class NativeReferenceTests(unittest.TestCase):
    def setup_bank(self, root, *, missing_arm=False):
        helper = fixtures.NativeAnalysisInputTests()
        data = helper.fixture(root)
        if missing_arm:
            for frame in data["payloads"]:
                for point in frame["landmarks"]:
                    if point["name"] in ("RIGHT_ELBOW", "RIGHT_WRIST"):
                        point.update(x_px=None, y_px=None, coordinate_state="missing",
                                     missing_reason="saved_native_missing")
            helper.refresh(data, raw=True)
        helper.prepare(data)
        for relative, module in bank._IMPLEMENTATION_PATHS.values():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(Path(module.__file__).read_bytes())
        roster = [{"id": name, "display_name": name, "throws": side} for name, side in (
            ("fixture_pitcher", "RIGHT"), ("right_two", "RIGHT"), ("right_three", "RIGHT"),
            ("left_one", "LEFT"), ("left_two", "LEFT"), ("left_three", "LEFT"))]
        config = {"schema_version": bank.CONFIG_SCHEMA, "bank_version": "test-development-1",
                  "formal_release": False, "roster": roster,
                  "sources": [{"analysis_input_ref": reference(root, data["output"] / "native_analysis_input.json")}]}
        config_path = root / "reference_config.json"
        write_json(config_path, config)
        data.update(config=config, config_path=config_path,
                    bank_output=root / "analysis_results" / "development_bank")
        # This three-frame saved fixture cannot contain sustained activity. Only
        # the motion result is patched; the existing human-review gate is real.
        motion = assess_query_motion(data["payloads"], fps_fraction="60000/1001")
        motion.update(throwing_side="LEFT", motion_window={
            "start_frame": 0, "end_frame": 2, "end_inclusive": True},
            reason_codes=["fixture_diagnostic_side"], status="insufficient_evidence")
        data["motion"] = motion
        return data

    def build(self, data):
        return bank.write_development_reference_bank(data["root"], data["config_path"], data["bank_output"])

    @staticmethod
    def rewrite(path, payload):
        path.write_text(__import__("json").dumps(payload), encoding="utf-8")

    def refresh_config(self, data):
        self.rewrite(data["config_path"], data["config"])

    def test_round_trip_preserves_accepted_gate_metadata_side_and_unchanged_sources(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            before = {path: path.read_bytes() for path in data["root"].rglob("*") if path.is_file()}
            with patch.object(bank, "assess_query_motion", return_value=data["motion"]), \
                    patch("subprocess.Popen", side_effect=AssertionError("no inference")), \
                    patch("cv2.VideoCapture", side_effect=AssertionError("no decoder")):
                manifest = self.build(data)
                loaded = bank.load_development_reference_bank(data["root"], data["bank_output"])
            record = loaded["records"][0]
            self.assertEqual(record["status"], "ready")
            self.assertEqual(record["throwing_side"], "RIGHT")
            self.assertEqual(record["automatic_throwing_side_diagnostic"], "LEFT")
            self.assertEqual(record["features"]["throwing_side"], "RIGHT")
            self.assertEqual(record["features"]["original_frame_count"], 3)
            self.assertEqual(record["candidate_status_from_review"], "candidate")
            self.assertEqual(record["source_binding"]["human_overlay_review"]["status"], "human_accepted")
            self.assertIsNone(record["source_session_id"])
            self.assertIsNone(record["source_video_id"])
            self.assertFalse(manifest["formal_release"])
            self.assertFalse(manifest["formal_material_promotion"])
            self.assertEqual((manifest["ready_count"], manifest["excluded_count"]), (1, 0))
            self.assertEqual(manifest["ready_counts_by_pitcher"]["left_one"], 0)
            self.assertFalse(manifest["all_roster_pitchers_represented"])
            self.assertEqual(manifest["new_inference_calls"], 0)
            self.assertIsNone(manifest["usable_for_analysis"])
            self.assertEqual({path: path.read_bytes() for path in before}, before)
            self.assertEqual(set(path.name for path in (data["bank_output"] / "source001").iterdir()),
                             {"motion.json", "features.json"})
            loaded["records"][0]["features"]["samples"][0]["groups"]["hip"][0][0] = 1000
            self.assertNotIn("features", read_json(data["bank_output"] / bank.MANIFEST_NAME)["records"][0])

    def test_absent_activity_window_records_exclusion_without_features(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            with patch("subprocess.Popen", side_effect=AssertionError("no inference")):
                result = self.build(data)
                loaded = bank.load_development_reference_bank(data["root"], data["bank_output"] / bank.MANIFEST_NAME)
            self.assertEqual((result["ready_count"], result["excluded_count"]), (0, 1))
            self.assertEqual(result["records"][0]["status"], "excluded")
            self.assertIn("no_single_automatic_activity_window", result["records"][0]["reason_codes"])
            self.assertIsNone(loaded["records"][0]["features"])
            self.assertFalse((data["bank_output"] / "source001" / "features.json").exists())

    def test_changed_source_hash_rejected_before_output_creation(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            data["config"]["sources"][0]["analysis_input_ref"]["sha256"] = "0" * 64
            self.refresh_config(data)
            with self.assertRaisesRegex(ValueError, "Changed or external source"):
                self.build(data)
            self.assertFalse(data["bank_output"].exists())

    def test_window_present_with_insufficient_arm_groups_is_still_excluded(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp), missing_arm=True)
            with patch.object(bank, "assess_query_motion", return_value=data["motion"]):
                manifest = self.build(data)
                loaded = bank.load_development_reference_bank(data["root"], data["bank_output"])
            self.assertEqual(manifest["records"][0]["status"], "excluded")
            self.assertEqual(manifest["records"][0]["reason_codes"], ["insufficient_group_coverage"])
            features = loaded["records"][0]["features"]
            self.assertEqual(features["status"], "insufficient_evidence")
            self.assertEqual(features["groups"]["elbow"]["raw_coordinate_frames"], 0)
            self.assertEqual(features["groups"]["elbow"]["raw_frame_denominator"], 3)
            self.assertEqual(manifest["ready_count"], 0)

    def test_no_forged_acceptance_even_with_a_refreshed_review_hash(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            data["entry"]["human_overlay_review"] = "pending"
            self.rewrite(data["review"], data["review_payload"])
            envelope_path = data["output"] / "native_analysis_input.json"
            envelope = read_json(envelope_path)
            envelope["source_refs"]["review_ref"] = reference(data["root"], data["review"])
            self.rewrite(envelope_path, envelope)
            data["config"]["sources"][0]["analysis_input_ref"] = reference(data["root"], envelope_path)
            self.refresh_config(data)
            with self.assertRaisesRegex(ValueError, "Human review has not accepted"):
                self.build(data)
            self.assertFalse(data["bank_output"].exists())

    def test_duplicate_pitch_key_is_not_silently_counted(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            data["config"]["sources"].append(deepcopy(data["config"]["sources"][0]))
            self.refresh_config(data)
            with self.assertRaisesRegex(ValueError, "Duplicate reference"):
                self.build(data)
            self.assertFalse(data["bank_output"].exists())

    def test_duplicate_source_sha_is_rejected_even_with_a_different_pitch_key(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            data["config"]["sources"].append(deepcopy(data["config"]["sources"][0]))
            self.refresh_config(data)
            accepted = load_native_analysis_input(data["root"], data["output"])
            # Isolate the second dedup key without duplicating the considerable
            # accepted-input fixture. Both wrappers retain the real review.
            class AlternateKey:
                manifest = accepted.manifest
                metadata = {**accepted.metadata, "pitch_id": "different_pitch"}
            with patch.object(bank, "load_native_analysis_input", side_effect=[accepted, AlternateKey()]):
                with self.assertRaisesRegex(ValueError, "Duplicate reference"):
                    self.build(data)
            self.assertFalse(data["bank_output"].exists())

    def test_metadata_identity_and_side_must_match_roster(self):
        for problem in ("identity", "side"):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
                data = self.setup_bank(Path(temp))
                if problem == "identity":
                    data["config"]["roster"][0]["id"] = "some_other_pitcher"
                else:
                    data["config"]["roster"][0]["throws"] = "LEFT"
                    data["config"]["roster"][3]["throws"] = "RIGHT"
                self.refresh_config(data)
                with self.assertRaisesRegex(ValueError, "metadata identity/throws"):
                    self.build(data)

    def test_full_roster_and_development_only_config_are_required(self):
        for problem in ("formal", "roster_count", "duplicate_id", "side_balance", "extra_field"):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
                data = self.setup_bank(Path(temp))
                if problem == "formal":
                    data["config"]["formal_release"] = True
                elif problem == "roster_count":
                    data["config"]["roster"].pop()
                elif problem == "duplicate_id":
                    data["config"]["roster"][1]["id"] = "fixture_pitcher"
                elif problem == "side_balance":
                    data["config"]["roster"][0]["throws"] = "LEFT"
                else:
                    data["config"]["sources"][0]["human_accepted"] = True
                self.refresh_config(data)
                with self.assertRaises(ValueError):
                    self.build(data)

    def test_fresh_output_and_analysis_results_containment(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            self.build(data)
            with self.assertRaises(FileExistsError):
                self.build(data)
            with self.assertRaisesRegex(ValueError, "analysis_results"):
                bank.write_development_reference_bank(data["root"], data["config_path"], data["root"] / "outside")

    def test_loader_rejects_changed_numeric_features_even_with_updated_file_hash(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            with patch.object(bank, "assess_query_motion", return_value=data["motion"]):
                manifest = self.build(data)
                path = data["bank_output"] / "source001" / "features.json"
                features = read_json(path)
                features["samples"][0]["groups"]["hip"][0][0] += 1
                self.rewrite(path, features)
                manifest["records"][0]["features_ref"] = reference(data["root"], path)
                self.rewrite(data["bank_output"] / bank.MANIFEST_NAME, manifest)
                with self.assertRaisesRegex(ValueError, "features differ"):
                    bank.load_development_reference_bank(data["root"], data["bank_output"])

    def test_loader_recomputes_motion_even_when_derived_hash_is_updated(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            data = self.setup_bank(Path(temp))
            manifest = self.build(data)
            path = data["bank_output"] / "source001" / "motion.json"
            motion = read_json(path)
            motion["throwing_side"] = "RIGHT"
            self.rewrite(path, motion)
            manifest["records"][0]["motion_ref"] = reference(data["root"], path)
            self.rewrite(data["bank_output"] / bank.MANIFEST_NAME, manifest)
            with self.assertRaisesRegex(ValueError, "motion differs"):
                bank.load_development_reference_bank(data["root"], data["bank_output"])

    def test_loader_rejects_identity_side_sha_policy_and_usability_forgery(self):
        for problem in ("identity", "side", "sha", "policy", "usable", "count"):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
                data = self.setup_bank(Path(temp))
                manifest = self.build(data)
                if problem == "identity":
                    manifest["records"][0]["pitcher_id"] = "right_two"
                elif problem == "side":
                    manifest["records"][0]["throwing_side"] = "LEFT"
                elif problem == "sha":
                    manifest["records"][0]["source_video_sha256"] = "0" * 64
                elif problem == "policy":
                    manifest["feature_policy"]["minimum_group_raw_coverage"] = 0
                elif problem == "count":
                    manifest["ready_count"] = 99
                else:
                    manifest["usable_for_analysis"] = True
                self.rewrite(data["bank_output"] / bank.MANIFEST_NAME, manifest)
                with self.assertRaises(ValueError):
                    bank.load_development_reference_bank(data["root"], data["bank_output"])

    def test_loader_rechecks_accepted_source_and_implementation_after_build(self):
        for problem in ("review", "implementation", "config"):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
                data = self.setup_bank(Path(temp))
                self.build(data)
                if problem == "review":
                    path = data["review"]
                elif problem == "config":
                    path = data["config_path"]
                else:
                    path = data["root"] / bank._IMPLEMENTATION_PATHS["features"][0]
                with path.open("ab") as stream:
                    stream.write(b"\n")
                with self.assertRaises(ValueError):
                    bank.load_development_reference_bank(data["root"], data["bank_output"])


if __name__ == "__main__":
    unittest.main()
