"""Versioned claims and local display boundaries, using only saved fixtures."""
from __future__ import annotations

from copy import deepcopy
import unittest
from unittest.mock import patch

import test_local_app as local_fixtures

from pitch_analysis.local_app.server import JobManager
from pitch_analysis.native_pose_io import read_json, reference, write_json
from pitch_analysis.query.comparison import run_query_with_distances
from pitch_analysis.query.preparation import _snapshot
from pitch_analysis.query.result_contract import (
    INPUT_CONDITIONED_BLOCKERS,
    INPUT_CONDITIONED_SCOPE,
    LEGACY_SCOPE,
    matching_result_contract,
    read_result_contract,
    result_contract,
)


class QueryResultContractTests(unittest.TestCase):
    def current(self):
        return {
            "scope": INPUT_CONDITIONED_SCOPE,
            "result_contract": result_contract(),
            "formal_acceptance": False,
            "product_ranking_available": False,
            "ranking": None,
            "pitchers": [{"pitcher_id": "fixture", "rank": None}],
            "query_motion_completeness_confirmed": None,
            "pointwise_reliability": "unknown",
        }

    def test_current_contract_states_unverified_input_conditions_and_closed_ranking(self):
        contract = read_result_contract(self.current())
        self.assertEqual(contract, {
            "schema_version": "query-result-contract-v1",
            "scope": "input_conditioned_single_pitch_v1",
            "complete_single_pitch_required": True,
            "completeness_policy": "input_precondition_unverified",
            "motion_completeness_confirmed": None,
            "truncated_input_may_produce_distances": True,
            "pointwise_reliability": "unknown",
            "comparison_claim": "same_side_2d_engineering_distance",
            "formal_acceptance": False,
            "product_ranking_available": False,
        })
        contract["motion_completeness_confirmed"] = True
        self.assertIsNone(result_contract()["motion_completeness_confirmed"])

    def test_legacy_absence_or_explicit_legacy_never_inherits_current_scope(self):
        for record in ({}, {"scope": LEGACY_SCOPE},
                       {"scope": LEGACY_SCOPE, "result_contract": result_contract(LEGACY_SCOPE)}):
            with self.subTest(record=record):
                before = deepcopy(record)
                actual = read_result_contract(record)
                self.assertEqual(actual["scope"], LEGACY_SCOPE)
                self.assertEqual(actual["completeness_policy"], "legacy_automatic_completeness_unresolved")
                self.assertNotEqual(actual, result_contract())
                self.assertEqual(record, before)

    def test_unknown_missing_null_or_tampered_contract_is_rejected(self):
        records = []
        missing = self.current()
        del missing["result_contract"]
        records.append(missing)
        records.extend((
            {"scope": "unknown_future_scope", "result_contract": result_contract()},
            {"scope": INPUT_CONDITIONED_SCOPE, "result_contract": None},
            {"result_contract": None},
        ))
        for key, value in (
            ("scope", LEGACY_SCOPE),
            ("completeness_policy", "automatically_verified"),
            ("motion_completeness_confirmed", True),
            ("complete_single_pitch_required", False),
            ("pointwise_reliability", "validated"),
            ("product_ranking_available", True),
            ("undeclared_claim", "extra"),
        ):
            record = self.current()
            record["result_contract"][key] = value
            records.append(record)
        for record in records:
            with self.subTest(record=record), self.assertRaises(ValueError):
                read_result_contract(record)

    def test_top_level_acceptance_ranks_and_accuracy_cannot_override_contract(self):
        for change in ("product_ranking_available", "formal_acceptance", "ranking", "pitcher_rank",
                       "query_motion_completeness_confirmed", "pointwise_reliability"):
            with self.subTest(change=change):
                record = self.current()
                if change == "pitcher_rank":
                    record["pitchers"][0]["rank"] = 1
                elif change == "ranking":
                    record["ranking"] = []
                elif change == "pointwise_reliability":
                    record[change] = "validated"
                else:
                    record[change] = True
                with self.assertRaises(ValueError):
                    read_result_contract(record)

    def test_stage_matching_accepts_current_and_legacy_separately(self):
        current = self.current()
        before = deepcopy(current)
        self.assertEqual(matching_result_contract(current, deepcopy(current)), result_contract())
        self.assertEqual(current, before)
        self.assertEqual(matching_result_contract({}, {"scope": LEGACY_SCOPE}), result_contract(LEGACY_SCOPE))
        for records in ((), (current, {}), ({}, current)):
            with self.subTest(records=records), self.assertRaises(ValueError):
                matching_result_contract(*records)


class LocalAppResultContractTests(unittest.TestCase):
    """Compose the existing fixture; do not inherit and rerun its legacy suite."""

    def setUp(self):
        self.fixture = local_fixtures.LocalAppTests("test_page_and_configuration_do_not_launch_analysis")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root, self.release = self.fixture.root, self.fixture.release
        self.case_number = 0

    @staticmethod
    def forbidden_runner(*args, **kwargs):
        raise AssertionError("Saved result-contract checks must not launch analysis")

    def manager(self):
        manager = JobManager(self.root, self.release, runner=self.forbidden_runner)
        self.addCleanup(manager.close)
        return manager

    @staticmethod
    def stamp(record):
        record.update(scope=INPUT_CONDITIONED_SCOPE, result_contract=result_contract(),
                      release_blockers=list(INPUT_CONDITIONED_BLOCKERS))

    def saved_case(self, *, distance_current=True, comparison_current=True):
        self.case_number += 1
        folder = self.root / "analysis_results" / f"contract_case_{self.case_number}" / "pipeline"
        upload = self.root / f"opaque_upload_{self.case_number}.mp4"
        upload.write_bytes(f"opaque fixture source {self.case_number}; never decoded".encode())
        self.fixture.runner(self.root, upload, self.release, folder)
        comparison_path = folder / "distances/comparison.json"
        comparison = read_json(comparison_path)
        for person in comparison["pitchers"]:
            person["rank"] = None
        if comparison_current:
            self.stamp(comparison)
        _snapshot(comparison_path, comparison)
        distance_path = folder / "distances/job.json"
        distance = read_json(distance_path)
        distance["comparison_ref"] = reference(self.root, comparison_path)
        if distance_current:
            self.stamp(distance)
        _snapshot(distance_path, distance)
        return folder / "distances"

    @staticmethod
    def snapshot(folder):
        return {path: (path.read_bytes(), path.stat().st_mtime_ns)
                for path in folder.rglob("*") if path.is_file()}

    def test_current_saved_result_preserves_claims_numbers_and_sources(self):
        directory = self.saved_case()
        before = self.snapshot(directory.parent)
        comparison = read_json(directory / "comparison.json")
        manager = self.manager()
        self.assertEqual(manager.config()["result_contract"], result_contract())
        display = manager.add_saved_result(directory)
        self.assertEqual(display["status"], "completed")
        result = display["result"]
        self.assertEqual(result["scope"], INPUT_CONDITIONED_SCOPE)
        self.assertEqual(result["result_contract"], result_contract())
        self.assertIs(result["product_ranking_available"], False)
        self.assertIsNone(result.get("ranking"))
        self.assertTrue(all(person.get("rank") is None for person in result["pitchers"]))
        self.assertEqual(result["release_blockers"], list(INPUT_CONDITIONED_BLOCKERS))
        original = {person["pitcher_id"]: person["distance"] for person in comparison["pitchers"]}
        self.assertEqual({person["pitcher_id"]: person["distance"] for person in result["pitchers"]}, original)
        self.assertEqual(self.snapshot(directory.parent), before)

    def test_legacy_saved_result_retains_historical_blockers_and_scope(self):
        directory = self.saved_case(distance_current=False, comparison_current=False)
        before = self.snapshot(directory.parent)
        manager = self.manager()
        self.assertEqual(manager.config()["result_contract"]["scope"], INPUT_CONDITIONED_SCOPE)
        result = manager.add_saved_result(directory)["result"]
        self.assertEqual(result["scope"], LEGACY_SCOPE)
        self.assertEqual(result["result_contract"], result_contract(LEGACY_SCOPE))
        self.assertEqual(result["release_blockers"], ["motion_completeness_unresolved"])
        self.assertIs(result["product_ranking_available"], False)
        self.assertEqual(self.snapshot(directory.parent), before)

    def test_mixed_distance_and_comparison_scopes_are_rejected_in_either_direction(self):
        manager = self.manager()
        for distance_current, comparison_current in ((True, False), (False, True)):
            with self.subTest(distance_current=distance_current):
                directory = self.saved_case(distance_current=distance_current,
                                            comparison_current=comparison_current)
                before = self.snapshot(directory.parent)
                with self.assertRaises(ValueError):
                    manager.add_saved_result(directory)
                self.assertEqual(self.snapshot(directory.parent), before)

    def test_server_rejects_unknown_missing_tampered_and_ranked_saved_comparisons(self):
        manager = self.manager()
        for change in ("unknown_scope", "missing_contract", "tampered_contract", "product_ranking",
                       "formal_acceptance", "ranking", "pitcher_rank"):
            with self.subTest(change=change):
                directory = self.saved_case()
                comparison_path = directory / "comparison.json"
                comparison = read_json(comparison_path)
                if change == "unknown_scope":
                    comparison["scope"] = "unrecognized_scope"
                elif change == "missing_contract":
                    del comparison["result_contract"]
                elif change == "tampered_contract":
                    comparison["result_contract"]["motion_completeness_confirmed"] = True
                elif change == "product_ranking":
                    comparison["product_ranking_available"] = True
                elif change == "formal_acceptance":
                    comparison["formal_acceptance"] = True
                elif change == "ranking":
                    comparison["ranking"] = []
                else:
                    comparison["pitchers"][0]["rank"] = 1
                _snapshot(comparison_path, comparison)
                distance_path = directory / "job.json"
                distance = read_json(distance_path)
                distance["comparison_ref"] = reference(self.root, comparison_path)
                _snapshot(distance_path, distance)
                with self.assertRaises(ValueError):
                    manager.add_saved_result(directory)

    def test_pre_distance_refusal_keeps_current_outer_scope_and_original_reason(self):
        output = self.root / "analysis_results/pre_distance_refusal"

        def refuse(root, video, query_output, **kwargs):
            query_output.mkdir()
            query = {
                "schema_version": "automatic-query-job-v1", "query_id": "refused_fixture",
                "status": "insufficient_evidence", "throwing_side": "LEFT",
                "reason_codes": ["multiple_activity_windows"], "error": None,
                "detector_calls_attempted": 20, "pose_calls_attempted": 20,
            }
            write_json(query_output / "job.json", query)
            return query

        with patch("pitch_analysis.query.workflow.run_automatic_query", side_effect=refuse) as query_run, \
                patch("pitch_analysis.query.comparison.write_query_distances") as distances:
            outer = run_query_with_distances(self.root, "never_decoded.mp4", self.release, output)
        query_run.assert_called_once()
        distances.assert_not_called()
        self.assertEqual(outer, read_json(output / "job.json"))
        self.assertEqual(outer["status"], "insufficient_evidence")
        self.assertEqual(outer["scope"], INPUT_CONDITIONED_SCOPE)
        self.assertEqual(outer["result_contract"], result_contract())
        self.assertEqual(outer["reason_codes"], ["multiple_activity_windows"])
        self.assertEqual((outer["detector_calls_attempted"], outer["pose_calls_attempted"]), (20, 20))
        self.assertFalse((output / "distances").exists())
        manager = self.manager()
        result = manager._result(manager._new("refused.mp4"), outer, outer["query_ref"])
        self.assertEqual(result["scope"], INPUT_CONDITIONED_SCOPE)
        self.assertEqual(result["result_contract"], result_contract())
        self.assertEqual(result["pipeline_status"], "insufficient_evidence")
        self.assertEqual(result["throwing_side"], "LEFT")
        self.assertTrue(all(person["distance"] is None for person in result["pitchers"]))
        self.assertIs(result["product_ranking_available"], False)

    def test_restored_unversioned_legacy_display_is_not_relabelled_or_rewritten(self):
        directory = self.saved_case(distance_current=False, comparison_current=False)
        manager = self.manager()
        public = manager.add_saved_result(directory)
        manager.close()
        display_path = manager.base / public["job_id"] / "ui_job.json"
        saved = read_json(display_path)
        saved["result"].pop("scope", None)
        saved["result"].pop("result_contract", None)
        _snapshot(display_path, saved)
        before = (display_path.read_bytes(), display_path.stat().st_mtime_ns)
        restored = self.manager()
        display = restored.get(public["job_id"], include_timeline=False)
        self.assertEqual(display["status"], "completed")
        self.assertNotEqual(display["result"].get("scope"), INPUT_CONDITIONED_SCOPE)
        self.assertEqual(read_result_contract(display["result"])["scope"], LEGACY_SCOPE)
        self.assertEqual(display["result"]["release_blockers"], ["motion_completeness_unresolved"])
        self.assertEqual((display_path.read_bytes(), display_path.stat().st_mtime_ns), before)

    def test_restored_current_display_with_tampered_claims_is_blocked_without_rewrite(self):
        directory = self.saved_case()
        source_before = self.snapshot(directory.parent)
        manager = self.manager()
        public = manager.add_saved_result(directory)
        manager.close()
        display_path = manager.base / public["job_id"] / "ui_job.json"
        saved = read_json(display_path)
        saved["result"]["result_contract"]["motion_completeness_confirmed"] = True
        _snapshot(display_path, saved)
        before = (display_path.read_bytes(), display_path.stat().st_mtime_ns)
        restored = self.manager()
        display = restored.get(public["job_id"], include_timeline=False)
        self.assertEqual(display["status"], "failed")
        self.assertEqual(display["stage"], "evidence_changed")
        self.assertIsNone(display["result"])
        self.assertEqual(display["reason_codes"], ["saved_evidence_changed"])
        self.assertEqual((display_path.read_bytes(), display_path.stat().st_mtime_ns), before)
        self.assertEqual(self.snapshot(directory.parent), source_before)


if __name__ == "__main__":
    unittest.main()
