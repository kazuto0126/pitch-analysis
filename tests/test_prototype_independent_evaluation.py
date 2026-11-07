"""Synthetic boundaries for the independent evaluator; no real footage or models."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pitch_analysis.native_pose_io import reference, write_json


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("prototype_eval", ROOT / "scripts/run_prototype_independent_evaluation.py")
evaluate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluate)


class PrototypeEvaluationTests(unittest.TestCase):
    def setUp(self):
        temp = ROOT / "analysis_results/prototype_evaluation_test_tmp"
        temp.mkdir(parents=True, exist_ok=True)
        directory = tempfile.TemporaryDirectory(dir=temp)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.roster = {f"p{i}": "LEFT" if i < 3 else "RIGHT" for i in range(6)}
        self.release = self.root / "native_reference_release.json"
        self.release_ref = self._write(self.release, {
            "schema_version": "native-reference-release-v1", "release_version": evaluate.RELEASE_VERSION,
            "status": "qualified_reference_catalog", "roster": [{"id": k, "throws": v} for k, v in self.roster.items()],
            "records": [{"source_provenance": {"source_video_id": "old_broadcast", "game_id": "old_game"}}],
        })
        release_patch = patch.object(evaluate, "RELEASE_SHA", self.release_ref["sha256"])
        release_patch.start()
        self.addCleanup(release_patch.stop)
        impl = self.root / "implementation.txt"
        impl.write_text("frozen fixture implementation", encoding="utf-8")
        impl_patch = patch.object(evaluate, "_code_refs", side_effect=lambda root: [reference(root, impl)])
        impl_patch.start()
        self.addCleanup(impl_patch.stop)
        review = {"status": "accepted", "reviewer": "synthetic fixture", "reviewed_at_utc": "2026-11-07T00:00:00+00:00", "note": "Known test construction"}
        self.cases = []
        for i in range(1, 13):
            cid = f"Q{i:02d}"
            side = "LEFT" if (i - 1) % 6 < 3 else "RIGHT"
            self.cases.append({"case_id": cid, "kind": "self_recorded" if i < 7 else "broadcast",
                               "input_ref": self._video(cid), "throwing_side": side, "person_id": side,
                               "source_id": cid, "session_id": f"session-{cid}", "original_video_id": f"video-{cid}",
                               "original_review": review, "independence_review": review})
        for cid, (condition, allowed) in evaluate.ERROR_CASES.items():
            reasons = ["probe_failed"] if cid == "E01" else [sorted(allowed)[0]]
            self.cases.append({"case_id": cid, "kind": "error", "input_ref": self._video(cid),
                               "error_condition": condition, "expected_reason_codes": reasons, "error_review": review})
        exclusions = self._write(self.root / "exclusions.json", {"schema_version": "prototype-development-exclusions-v1",
                                 "source_video_sha256": [], "source_ids": [], "session_ids": [], "original_video_ids": ["old_development"]})
        self.manifest = {"schema_version": evaluate.SCHEMA, "evaluation_id": "synthetic-test",
                         "reference_release_ref": self.release_ref, "development_exclusion_ref": exclusions, "cases": self.cases}
        self.manifest_path = self.root / "inputs.json"
        self.freeze_path = self.root / "analysis_results/freeze.json"
        self.output = self.root / "analysis_results/run"

    def _write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, value)
        return reference(self.root, path)

    def _video(self, cid):
        path = self.root / f"{cid}.mp4"
        path.write_bytes(f"Synthetic byte fixture {cid}; never decoded".encode())
        return reference(self.root, path)

    def _freeze(self):
        self._write(self.manifest_path, self.manifest)
        return evaluate.freeze_manifest(self.root, self.manifest_path, self.freeze_path)

    def _comparison(self, case):
        side = case["throwing_side"]
        return {"query_throwing_side": side, "query_source_video_sha256": case["input_ref"]["sha256"],
                "numerical_coverage_status": "compared", "counts": {"same_side_pitchers": 3, "compared_pitchers": 3},
                "global_groups": ["shoulder", "hip", "knee", "elbow"], "ranking": None,
                "product_ranking_available": False, "formal_acceptance": False, "query_motion_completeness_confirmed": None,
                "release_blockers": ["motion_completeness_unresolved"], "formal_reference_release": True,
                "reference_release_ref": self.release_ref, "bank_version": evaluate.RELEASE_VERSION,
                "pitchers": [{"pitcher_id": k, "throwing_side": v, "status": "compared" if side == v else "not_applicable",
                              "valid_reference_count": 3 if side == v else 0, "distance": 0.2 if side == v else None,
                              "rank": None} for k, v in self.roster.items()]}

    def test_missing_materials_prevent_freeze(self):
        self.cases[0]["input_ref"] = None
        with self.assertRaisesRegex(ValueError, "19/20 ready"):
            self._freeze()
        self.assertFalse(self.freeze_path.exists())

    def test_different_bytes_do_not_hide_an_overlapping_original(self):
        self.cases[0]["original_video_id"] = "old_development"
        self.cases[6]["original_video_id"] = "old_broadcast"
        self._write(self.manifest_path, self.manifest)
        value = evaluate.validate_manifest(self.root, self.manifest_path)
        self.assertEqual(value["ready_cases"], 18)
        self.assertEqual(value["issues_by_case"]["Q01"], ["overlapping_original_video_id"])
        self.assertEqual(value["issues_by_case"]["Q07"], ["overlapping_original_video_id"])

    def test_unknown_session_and_wrong_hand_mix_are_not_independent(self):
        self.cases[0]["session_id"] = "unknown"
        self.cases[4]["throwing_side"] = "LEFT"
        self._write(self.manifest_path, self.manifest)
        value = evaluate.validate_manifest(self.root, self.manifest_path)
        self.assertFalse(value["composition_ready"])
        self.assertIn("unestablished_session_id", value["issues_by_case"]["Q01"])

    def test_frozen_input_change_stops_before_any_pipeline_call(self):
        self._freeze()
        (self.root / "Q01.mp4").write_bytes(b"changed")
        runner = Mock()
        with self.assertRaisesRegex(ValueError, "Frozen inputs changed"):
            evaluate.run_evaluation(self.root, self.freeze_path, self.output, runner=runner)
        runner.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_numeric_status_does_not_hide_wrong_side_or_missing_peer(self):
        case = self.cases[0]
        result = self._comparison(case)
        job = {"status": "initial_distances_prepared", "product_ranking_available": False}
        query = {"throwing_side": "RIGHT"}
        self.assertEqual(evaluate._score(case, self.roster, self.release_ref, job, query, result, {}), "comparison_incomplete")
        query["throwing_side"] = "LEFT"
        result["pitchers"][0]["valid_reference_count"] = 2
        self.assertEqual(evaluate._score(case, self.roster, self.release_ref, job, query, result, {}), "comparison_incomplete")

    def test_a_bound_result_from_another_case_is_not_cold_evidence(self):
        saved = self._write(self.output / "other/pipeline/query/job.json", {"status": "motion_prepared"})
        with self.assertRaisesRegex(ValueError, "own cold-run output"):
            evaluate._read_stage(self.root, saved, self.output / "Q01/pipeline/query/job.json")

    def test_probe_environment_failure_and_product_rank_are_not_passes(self):
        case = self.cases[12]
        job = {"status": "failed", "product_ranking_available": False, "reason_codes": ["probe_failed"]}
        self.assertEqual(evaluate._score(case, self.roster, self.release_ref, job, {}, None, {"reasons": []}), "unexpected_outcome")
        job["product_ranking_available"] = True
        self.assertEqual(evaluate._score(case, self.roster, self.release_ref, job, {}, None, {}), "scope_violation")

    def test_one_frozen_run_uses_only_mp4_and_resumes_without_repetition(self):
        self._freeze()
        cases = {c["case_id"]: c for c in self.cases}
        calls = []

        def runner(root, video, release, output):
            self.assertEqual(root, self.root)
            self.assertEqual(release, self.release)
            self.assertFalse(output.exists())
            cid = output.parent.name
            calls.append(cid)
            case = cases[cid]
            self.assertEqual(video, root / case["input_ref"]["path"])
            error = case["kind"] == "error"
            reasons = case.get("expected_reason_codes", [])
            technical_ref = self._write(output / "query/preparation/technical.json", {
                "source": {"sha256": case["input_ref"]["sha256"]},
                "reasons": [{"code": "probe_failed", "details": {"returncode": 1}}] if cid == "E01" else []})
            prep_ref = self._write(output / "query/preparation/job.json", {"technical_ref": technical_ref})
            query_ref = self._write(output / "query/job.json", {"preparation_ref": prep_ref,
                "throwing_side": case.get("throwing_side"), "execution_mode": "injected_test_dependencies",
                "detector_calls_attempted": 0 if error else 1, "pose_calls_attempted": 0 if error else 1})
            job = {"product_ranking_available": False, "query_ref": query_ref, "reason_codes": reasons,
                   "status": "failed" if error else "initial_distances_prepared"}
            if not error:
                comparison_ref = self._write(output / "distances/comparison.json", self._comparison(case))
                job["distance_ref"] = self._write(output / "distances/job.json", {"comparison_ref": comparison_ref})
            self._write(output / "job.json", job)
            return job

        first = evaluate.run_evaluation(self.root, self.freeze_path, self.output, runner=runner)
        second = evaluate.run_evaluation(self.root, self.freeze_path, self.output, runner=runner)
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 20)
        self.assertEqual(first["outcomes"], {"complete_engineering_comparison": 12, "expected_refusal": 8})
        self.assertTrue(all(not row["cold_run"] for row in first["cases"]))
        self.assertFalse(first["formal_acceptance"])
        self.assertEqual(first["mvp_status"], "NOT_EVALUATED")


if __name__ == "__main__":
    unittest.main()
