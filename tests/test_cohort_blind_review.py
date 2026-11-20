"""Synthetic blind-review preparation and exact comparison-membership checks.

The MP4 fixtures are opaque, distinct byte strings.  They are never decoded and
the feature fixtures are only SHA-bound saved files, not model measurements.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import csv
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import tempfile
import unittest

from pitch_analysis import cohort_blind_review as blind
from pitch_analysis.native_pose_io import read_json, reference, write_json


class CohortBlindReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.output = self.root / "analysis_results" / "blind_review"
        self.manifest_path = self.root / "private_input_manifest.json"
        self.catalog_path = self.root / "private_release_catalog.json"
        self.roster = [
            {"id": f"confidential_pitcher_{i:02d}",
             "display_name": f"Confidential Pitcher {i:02d}",
             "throws": "LEFT" if i <= 3 else "RIGHT"}
            for i in range(1, 7)
        ]
        self.records = []
        # A cohort is all ready clips, including its fourth and fifth clips.
        for person, ready_count in zip(self.roster, (3, 4, 5, 3, 4, 5), strict=True):
            for index in range(1, 6):
                pitch_id = f"{person['id']}_private_pitch_{index:02d}"
                folder = self.root / "confidential_reference_sources" / pitch_id
                folder.mkdir(parents=True)
                video = folder / "original_source.mp4"
                video.write_bytes(f"Synthetic original footage {pitch_id}; never decoded".encode())
                ready = index <= ready_count
                features_ref = None
                if ready:
                    features = folder / "private_saved_features.json"
                    write_json(features, {"fixture": pitch_id, "not_a_model_result": True})
                    features_ref = reference(self.root, features)
                video_ref = reference(self.root, video)
                self.records.append({
                    "pitcher_id": person["id"], "pitch_id": pitch_id,
                    "throwing_side": person["throws"],
                    "source_video_sha256": video_ref["sha256"],
                    "source_binding": {"source_refs": {"video_ref": video_ref}},
                    "features_ref": features_ref,
                    "status": "ready" if ready else "excluded",
                    "reason_codes": [] if ready else ["synthetic_excluded_source"],
                })
        self.catalog = {
            "schema_version": "native-reference-release-v1",
            "release_version": "arbitrary-synthetic-catalog-v7",
            "status": "qualified_reference_catalog", "roster": self.roster,
            "records": self.records, "source_count": 30, "ready_count": 24,
            "excluded_count": 6,
        }
        write_json(self.catalog_path, self.catalog)
        self.cases = []
        for index in range(1, 7):
            source = self.root / "confidential_query_sources" / f"original_query_{index:02d}.mp4"
            source.parent.mkdir(exist_ok=True)
            source.write_bytes(f"Synthetic self-recorded query {index}; never decoded".encode())
            self.cases.append({
                "case_id": f"Q{index:02d}", "kind": "self_recorded",
                "input_ref": reference(self.root, source),
                "throwing_side": "LEFT" if index <= 3 else "RIGHT",
            })
        # Deliberately not a formal twenty-case independent-evaluation manifest.
        self.manifest = {
            "schema_version": "prototype-independent-evaluation-manifest-v1",
            "evaluation_id": "synthetic-cohort-review",
            "reference_release_ref": reference(self.root, self.catalog_path),
            "cases": self.cases,
        }
        write_json(self.manifest_path, self.manifest)

    @staticmethod
    def rewrite(path, payload):
        path.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    def save_manifest(self):
        self.rewrite(self.manifest_path, self.manifest)

    def save_catalog(self):
        self.rewrite(self.catalog_path, self.catalog)
        self.manifest["reference_release_ref"] = reference(self.root, self.catalog_path)
        self.save_manifest()

    def prepare(self):
        return blind.prepare_review(self.root, self.manifest_path, self.output)

    def comparison(self, case=None):
        case = case or self.cases[0]
        side = case["throwing_side"]
        references = []
        for index, source in enumerate(self.records):
            compared = source["throwing_side"] == side and source["status"] == "ready"
            distance = (index + 1) / 100
            references.append({
                "pitcher_id": source["pitcher_id"], "pitch_id": source["pitch_id"],
                "source_video_sha256": source["source_video_sha256"],
                "throwing_side": source["throwing_side"],
                "status": "compared" if compared else (
                    "not_applicable" if source["throwing_side"] != side else "excluded"),
                "alignment": {"status": "aligned", "distance": distance,
                              "group_summaries": {"elbow": {"mean_distance": distance}}}
                if compared else None,
            })
        pitchers = []
        for person in self.roster:
            used = [row for row in references if row["pitcher_id"] == person["id"]
                    and row["status"] == "compared"]
            applicable = person["throws"] == side
            pitchers.append({
                "pitcher_id": person["id"], "throwing_side": person["throws"],
                "status": "compared" if applicable else "not_applicable", "rank": None,
                "reference_count": 5, "valid_reference_count": len(used),
                "distance": median(row["alignment"]["distance"] for row in used) if used else None,
                "per_group_valid_reference_counts": {"elbow": len(used)},
            })
        return {
            "schema_version": "native-similarity-comparison-v1",
            "evidence_contract_version": "native-comparison-evidence-v1",
            "status": "compared", "numerical_coverage_status": "compared",
            "bank_version": self.catalog["release_version"],
            "reference_release_ref": self.manifest["reference_release_ref"],
            "query_source_video_sha256": case["input_ref"]["sha256"],
            "query_throwing_side": side, "global_groups": ["elbow"],
            "product_ranking_available": False, "formal_acceptance": False, "ranking": None,
            "reference_comparisons": references, "pitchers": pitchers,
        }

    def check(self, comparison, case_id="Q01"):
        path = self.root / "private_comparison.json"
        if path.exists():
            self.rewrite(path, comparison)
        else:
            write_json(path, comparison)
        return blind.check_membership(self.root, self.output / "plan.json", case_id, path)

    def test_prepare_binds_six_queries_and_the_complete_saved_inventory(self):
        plan = self.prepare()
        self.assertEqual(plan["schema_version"], "cohort-blind-review-plan-v1")
        self.assertEqual(plan["input_manifest_ref"], reference(self.root, self.manifest_path))
        self.assertEqual(plan["reference_release_ref"], self.manifest["reference_release_ref"])
        self.assertEqual(read_json(self.output / "plan.json"), plan)
        self.assertEqual({row["case_id"] for row in plan["queries"]}, {row["case_id"] for row in self.cases})
        self.assertEqual(len(plan["source_inventory"]), 30)
        self.assertEqual(Counter(row["status"] for row in plan["source_inventory"]),
                         Counter({"ready": 24, "excluded": 6}))
        self.assertTrue(all(row["reason_codes"] == ["synthetic_excluded_source"]
                            for row in plan["source_inventory"] if row["status"] == "excluded"))
        self.assertEqual(plan["aggregation"]["statistic"], "median")

    def test_cohorts_copy_every_ready_clip_and_no_excluded_clip_without_reencoding(self):
        plan = self.prepare()
        self.assertEqual(len(plan["cohorts"]), 6)
        by_pitcher = {row["pitcher_id"]: row for row in plan["cohorts"]}
        expected_assets = set()
        for person in self.roster:
            cohort = by_pitcher[person["id"]]
            ready = [row for row in self.records if row["pitcher_id"] == person["id"] and row["status"] == "ready"]
            self.assertEqual(cohort["throwing_side"], person["throws"])
            self.assertEqual({(row["pitch_id"], row["source_video_sha256"]) for row in cohort["members"]},
                             {(row["pitch_id"], row["source_video_sha256"]) for row in ready})
            for member in cohort["members"]:
                destination = self.output / "reviewer" / member["media"]
                expected_assets.add(destination)
                self.assertEqual(destination.read_bytes(), (self.root / member["video_ref"]["path"]).read_bytes())
        for query in plan["queries"]:
            destination = self.output / "reviewer" / query["media"]
            expected_assets.add(destination)
            self.assertEqual(destination.read_bytes(), (self.root / query["source_ref"]["path"]).read_bytes())
        self.assertEqual(set((self.output / "reviewer" / "assets").iterdir()), expected_assets)

    def test_each_query_receives_all_three_same_hand_cohort_pairs(self):
        plan = self.prepare()
        self.assertEqual(len(plan["questions"]), 18)
        self.assertEqual(len({row["question_id"] for row in plan["questions"]}), 18)
        cohorts = {row["cohort_id"]: row for row in plan["cohorts"]}
        for case in self.cases:
            expected = {frozenset(pair) for pair in combinations(
                [key for key, row in cohorts.items() if row["throwing_side"] == case["throwing_side"]], 2)}
            actual = [frozenset((row["A"], row["B"])) for row in plan["questions"]
                      if row["case_id"] == case["case_id"]]
            self.assertEqual(len(actual), 3)
            self.assertEqual(set(actual), expected)

    def test_reviewer_package_contains_only_anonymous_media_and_questions(self):
        plan = self.prepare()
        public = read_json(self.output / "reviewer" / "public.json")
        self.assertEqual(set(public), {"schema_version", "review_id", "queries", "cohorts", "questions"})
        self.assertEqual(public["questions"], plan["questions"])
        self.assertEqual(set(public["queries"]), {case["case_id"] for case in self.cases})
        self.assertTrue((self.output / "reviewer" / "index.html").is_file())
        self.assertTrue((self.output / "reviewer" / "review.js").is_file())
        text = "\n".join(path.read_text(encoding="utf-8") for path in (self.output / "reviewer").rglob("*")
                         if path.is_file() and path.suffix in (".json", ".html", ".js", ".csv"))
        for person in self.roster:
            self.assertNotIn(person["id"], text)
            self.assertNotIn(person["display_name"], text)
        for source in self.records:
            self.assertNotIn(source["pitch_id"], text)
            self.assertNotIn(source["source_video_sha256"], text)
            self.assertNotIn(source["source_binding"]["source_refs"]["video_ref"]["path"], text)
        self.assertNotIn("confidential_query_sources", text)
        self.assertNotIn("private_saved_features.json", text)
        self.assertNotIn("private_release_catalog.json", text)
        forbidden = {"pitcher_id", "pitch_id", "throwing_side", "source_video_sha256", "distance", "rank",
                     "video_ref", "features_ref", "reference_release_ref"}

        def check_keys(value):
            if isinstance(value, dict):
                self.assertTrue(forbidden.isdisjoint(value))
                for child in value.values():
                    check_keys(child)
            elif isinstance(value, list):
                for child in value:
                    check_keys(child)

        check_keys(public)

    def test_answer_template_has_every_question_and_no_prefilled_human_answer(self):
        plan = self.prepare()
        with (self.output / "reviewer" / "answers_template.csv").open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            self.assertEqual(reader.fieldnames, ["protocol_id", "review_id", "question_id", "answer", "reviewer",
                                                  "reviewed_at_utc", "note"])
            rows = list(reader)
        self.assertEqual(len(rows), 18)
        self.assertEqual({row["question_id"] for row in rows},
                         {row["question_id"] for row in plan["questions"]})
        self.assertTrue(all(row["protocol_id"] and row["review_id"] for row in rows))
        self.assertTrue(all(row[key] == "" for row in rows
                            for key in ("answer", "reviewer", "reviewed_at_utc", "note")))

    def test_preparing_never_changes_any_saved_input_or_comparison(self):
        comparison = self.root / "saved_comparison.json"
        write_json(comparison, self.comparison())
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns)
                  for path in self.root.rglob("*") if path.is_file()}
        self.prepare()
        self.assertEqual({path: (path.read_bytes(), path.stat().st_mtime_ns) for path in before}, before)

    def test_changed_bound_sources_are_rejected_before_output_is_created(self):
        paths = [self.root / self.cases[0]["input_ref"]["path"],
                 self.root / self.records[0]["source_binding"]["source_refs"]["video_ref"]["path"],
                 self.root / self.records[0]["features_ref"]["path"]]
        for path in paths:
            with self.subTest(source=path.name):
                original = path.read_bytes()
                path.write_bytes(b"changed after SHA binding")
                try:
                    with self.assertRaises(ValueError):
                        self.prepare()
                    self.assertFalse(self.output.exists())
                finally:
                    path.write_bytes(original)

    def test_external_source_reference_is_rejected(self):
        self.cases[0]["input_ref"] = {"path": "../outside.mp4", "sha256": "0" * 64}
        self.save_manifest()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_invalid_manifest_composition_and_schema_are_rejected(self):
        original = deepcopy(self.manifest)
        for change in ("wrong_schema", "unbalanced_hands", "duplicate_case"):
            with self.subTest(change=change):
                self.manifest = deepcopy(original)
                if change == "wrong_schema":
                    self.manifest["schema_version"] = "unrelated-manifest-v1"
                elif change == "unbalanced_hands":
                    self.manifest["cases"][0]["throwing_side"] = "RIGHT"
                else:
                    self.manifest["cases"][1]["case_id"] = self.manifest["cases"][0]["case_id"]
                self.save_manifest()
                with self.assertRaises(ValueError):
                    self.prepare()
                self.assertFalse(self.output.exists())

    def test_catalog_must_have_unique_members_and_three_ready_clips_per_pitcher(self):
        original = deepcopy(self.catalog)
        for change in ("duplicate_pitch", "only_two_ready", "wrong_schema"):
            with self.subTest(change=change):
                self.catalog = deepcopy(original)
                if change == "duplicate_pitch":
                    self.catalog["records"][1]["pitch_id"] = self.catalog["records"][0]["pitch_id"]
                elif change == "only_two_ready":
                    self.catalog["records"][2].update(status="excluded", features_ref=None,
                                                      reason_codes=["synthetic_excluded_source"])
                    self.catalog.update(ready_count=23, excluded_count=7)
                else:
                    self.catalog["schema_version"] = "unrelated-catalog-v1"
                self.save_catalog()
                with self.assertRaises(ValueError):
                    self.prepare()
                self.assertFalse(self.output.exists())

    def test_existing_output_is_never_overwritten(self):
        self.output.mkdir(parents=True)
        sentinel = self.output / "do_not_overwrite.txt"
        sentinel.write_bytes(b"prior review")
        with self.assertRaises((ValueError, FileExistsError)):
            self.prepare()
        self.assertEqual(list(self.output.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_bytes(), b"prior review")

    def test_exact_saved_comparison_membership_matches_for_both_hands(self):
        self.prepare()
        for case in (self.cases[0], self.cases[3]):
            with self.subTest(side=case["throwing_side"]):
                result = self.check(self.comparison(case), case["case_id"])
                self.assertEqual(result["status"], "matched")

    def test_used_members_and_saved_aggregation_must_agree(self):
        self.prepare()
        for change in ("missing_reference", "wrong_denominator", "wrong_median"):
            with self.subTest(change=change):
                comparison = self.comparison()
                if change == "missing_reference":
                    missing = comparison["reference_comparisons"].pop(0)
                elif change == "wrong_denominator":
                    comparison["pitchers"][0]["valid_reference_count"] += 1
                else:
                    comparison["pitchers"][0]["distance"] += 1
                result = self.check(comparison)
                self.assertEqual(result["status"], "mismatched")
                if change == "missing_reference":
                    self.assertIn({key: missing[key] for key in
                                   ("pitcher_id", "pitch_id", "source_video_sha256")}, result["missing"])

    def test_same_count_substitution_reports_missing_and_unexpected_members(self):
        self.prepare()
        comparison = self.comparison()
        old = deepcopy(comparison["reference_comparisons"][0])
        replacement = comparison["reference_comparisons"][0]
        replacement.update(pitch_id="unexpected_same_count_substitute", source_video_sha256="a" * 64)
        result = self.check(comparison)
        self.assertEqual(result["status"], "mismatched")
        identity_keys = ("pitcher_id", "pitch_id", "source_video_sha256")
        self.assertIn({key: old[key] for key in identity_keys}, result["missing"])
        self.assertIn({key: replacement[key] for key in identity_keys}, result["unexpected"])

    def test_matching_pitch_identity_cannot_hide_a_different_source_hash(self):
        self.prepare()
        comparison = self.comparison()
        comparison["reference_comparisons"][0]["source_video_sha256"] = "b" * 64
        self.assertEqual(self.check(comparison)["status"], "mismatched")

    def test_noncompared_numerical_result_is_unavailable(self):
        self.prepare()
        comparison = self.comparison()
        comparison["numerical_coverage_status"] = "insufficient_evidence"
        comparison["status"] = "insufficient_evidence"
        self.assertEqual(self.check(comparison)["status"], "unavailable")

    def test_frozen_members_cannot_be_removed_from_the_plan(self):
        self.prepare()
        path = self.output / "plan.json"
        plan = read_json(path)
        plan["cohorts"][0]["members"].pop()
        self.rewrite(path, plan)
        with self.assertRaises(ValueError):
            self.check(self.comparison())

    def test_replaced_anonymous_video_cannot_pass_membership_check(self):
        self.prepare()
        public = read_json(self.output / "reviewer/public.json")
        clip = next(iter(public["cohorts"].values()))["clips"][0]
        (self.output / "reviewer" / clip["src"]).write_bytes(b"different visible stimulus")
        with self.assertRaises(ValueError):
            self.check(self.comparison())

    def test_product_rankings_are_not_accepted_as_review_evidence(self):
        self.prepare()
        for change in ("ranking", "formal_acceptance", "product_ranking_available"):
            with self.subTest(change=change):
                comparison = self.comparison()
                comparison[change] = [] if change == "ranking" else True
                with self.assertRaises(ValueError):
                    self.check(comparison)

    def test_group_denominators_and_member_sides_cannot_be_omitted_or_changed(self):
        self.prepare()
        for change in ("missing_group_counts", "wrong_member_side"):
            with self.subTest(change=change):
                comparison = self.comparison()
                if change == "missing_group_counts":
                    comparison["pitchers"][0]["per_group_valid_reference_counts"] = {}
                else:
                    comparison["reference_comparisons"][0]["throwing_side"] = "RIGHT"
                self.assertEqual(self.check(comparison)["status"], "mismatched")

    def test_review_id_binds_actual_query_and_reference_bytes(self):
        first = self.prepare()["review_id"]
        source = self.root / self.cases[0]["input_ref"]["path"]
        source.write_bytes(b"new query with the same anonymous Q01 alias")
        self.cases[0]["input_ref"] = reference(self.root, source)
        self.save_manifest()
        second = blind.prepare_review(self.root, self.manifest_path, self.root / "analysis_results/second")
        self.assertNotEqual(first, second["review_id"])
        source = self.root / self.records[0]["source_binding"]["source_refs"]["video_ref"]["path"]
        source.write_bytes(b"different reference bytes under the same pitcher and pitch alias")
        self.records[0]["source_video_sha256"] = reference(self.root, source)["sha256"]
        self.records[0]["source_binding"]["source_refs"]["video_ref"] = reference(self.root, source)
        self.save_catalog()
        third = blind.prepare_review(self.root, self.manifest_path, self.root / "analysis_results/third")
        self.assertNotEqual(second["review_id"], third["review_id"])

    def test_actual_rendered_viewer_and_template_are_bound(self):
        self.prepare()
        for name in ("review.js", "index.html", "answers_template.csv"):
            with self.subTest(file=name):
                path = self.output / "reviewer" / name
                original = path.read_bytes()
                path.write_bytes(original + b"\nchanged visible stimulus or answer metadata")
                try:
                    with self.assertRaises(ValueError):
                        self.check(self.comparison())
                finally:
                    path.write_bytes(original)


if __name__ == "__main__":
    unittest.main()
