"""New-scope evaluation boundaries with opaque bytes, never footage or models."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import shutil
import unittest
from unittest.mock import Mock, patch

import test_prototype_independent_evaluation as legacy_fixtures

from pitch_analysis import input_conditioned_evaluation as evaluate
from pitch_analysis.native_pose_io import read_json, reference, write_json
from pitch_analysis.query.result_contract import (
    INPUT_CONDITIONED_BLOCKERS, INPUT_CONDITIONED_SCOPE, result_contract,
)


def current(record):
    record.update(scope=INPUT_CONDITIONED_SCOPE, result_contract=result_contract(),
                  release_blockers=list(INPUT_CONDITIONED_BLOCKERS),
                  product_ranking_available=False, formal_acceptance=False)
    return record


class SavedSession:
    """Write the normal local-app layout without decoding or opening a socket."""

    startup_seconds = .125

    def __init__(self, owner, root, release_path, qualification_ref, *, detector_threads):
        self.owner, self.root = owner, Path(root)
        owner.session_options.append((root, release_path, qualification_ref, detector_threads))
        self.terminal = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def upload(self, video):
        video = Path(video)
        case = self.owner.cases_by_path[video]
        cid = case["case_id"]
        self.owner.uploads.append(cid)
        if self.owner.interrupt_first and len(self.owner.uploads) == 1:
            raise KeyboardInterrupt("Synthetic interruption after the upload may have started")
        if cid == "Q01" and self.owner.preexisting_same_input_terminal is not None:
            self.terminal = deepcopy(self.owner.preexisting_same_input_terminal)
            return 202, {"job_id": self.terminal["job_id"], "status": "running"}
        if cid == "E02" and self.owner.e02_http is not None:
            return self.owner.e02_http
        if cid == "Q02" and self.owner.reuse_first_job:
            self.terminal = deepcopy(self.owner.first_terminal)
            return 202, {"job_id": self.terminal["job_id"], "status": "running"}

        self.owner.job_counter += 1
        jobid = f"{self.owner.job_counter:032x}"
        folder = self.root / "analysis_results/local_app/jobs" / jobid
        pipeline = folder / "pipeline"
        prep = pipeline / "query/preparation"
        prep.mkdir(parents=True)
        shutil.copyfile(video, folder / "upload.mp4")
        shutil.copyfile(video, prep / "input.mp4")
        source_ref = reference(self.root, prep / "input.mp4")
        error = case["kind"] == "error"
        early = cid in {"E01", "E02", "E03", "E04"}
        count = 0 if early else 3
        reasons = case.get("expected_reason_codes", [])
        status = "unsupported_input" if early else "insufficient_evidence" if error else "initial_distances_prepared"
        technical_ref = self.owner.write(prep / "technical.json", {
            "schema_version": "automatic-query-technical-v1",
            "status": "unsupported_input" if early else "ready_for_detection",
            "source": {"path": str(folder / "upload.mp4"), "sha256": source_ref["sha256"]},
            "video": {"frame_count": 3}, "timebase": {"fps_fraction": "30/1", "frame_index_base": 0},
            "timeline": {"decoded_frame_count": 3},
            "reasons": [{"code": "probe_failed", "details": {"returncode": 1}}] if cid == "E01" else [],
        })
        prep_ref = self.owner.write(prep / "job.json", {
            "schema_version": "automatic-query-preparation-v1", "technical_ref": technical_ref,
            "source_ref": source_ref, "detector_threads": 4,
        })
        query_ref = self.owner.write(pipeline / "query/job.json", {
            "schema_version": "automatic-query-job-v1", "preparation_ref": prep_ref,
            "status": "insufficient_evidence" if error else "motion_prepared",
            "throwing_side": case.get("throwing_side"), "execution_mode": "adopted_runtime",
            "detector_calls_attempted": count, "detector_calls_completed": count,
            "pose_calls_attempted": count, "pose_calls_completed": count,
        })
        job = current({
            "schema_version": "automatic-query-distance-workflow-v1", "status": status,
            "query_ref": query_ref, "reason_codes": reasons, "error": None,
        })
        refs = [query_ref, prep_ref, technical_ref]
        if not error:
            comparison = current(self.owner.fixture._comparison(case))
            comparison["schema_version"] = "native-similarity-comparison-v1"
            if self.owner.terminal_scope_violation == "mixed_stage":
                comparison["scope"] = "g1_development_diagnostic"
            comparison_ref = self.owner.write(pipeline / "distances/comparison.json", comparison)
            distance_ref = self.owner.write(pipeline / "distances/job.json", current({
                "schema_version": "automatic-query-distance-job-v1", "status": status,
                "comparison_ref": comparison_ref, "reason_codes": [],
            }))
            job["distance_ref"] = distance_ref
            refs.extend((distance_ref, comparison_ref))
        workflow_ref = self.owner.write(pipeline / "job.json", job)
        refs.append(workflow_ref)
        result = current({
            "pipeline_status": status, "throwing_side": case.get("throwing_side"),
            "reference_version": evaluate.legacy.RELEASE_VERSION,
            "numerical_coverage_status": None if error else "compared",
            "pitchers": [] if error else comparison["pitchers"],
            "evidence": {},
        })
        if self.owner.terminal_scope_violation == "product_ranking":
            result["product_ranking_available"] = True
        public = {
            "schema_version": "local-analysis-job-v1", "job_id": jobid,
            "filename": video.name, "status": "completed", "stage": "finished",
            "reference_ref": self.owner.fixture.release_ref, "from_saved_result": False,
            "detector_threads": 4, "result": result, "elapsed_seconds": .25,
            "reason_codes": reasons, "error": None,
        }
        disk = {**deepcopy(public), "media_refs": {"source": source_ref}, "result_refs": refs}
        self.owner.write(folder / "ui_job.json", disk)
        self.terminal = public
        if self.owner.first_terminal is None:
            self.owner.first_terminal = deepcopy(public)
        return 202, {"job_id": jobid, "status": "running", "from_saved_result": False}

    def read(self, job_id):
        if job_id != self.terminal["job_id"]:
            raise AssertionError("Harness polled a job it did not submit")
        return deepcopy(self.terminal)


class InputConditionedEvaluationTests(unittest.TestCase):
    """Compose legacy byte fixtures; importing this suite does not rerun them."""

    def setUp(self):
        self.fixture = legacy_fixtures.PrototypeEvaluationTests("test_missing_materials_prevent_freeze")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.manifest = deepcopy(self.fixture.manifest)
        self.manifest.update(input_scope=INPUT_CONDITIONED_SCOPE, formal_acceptance=False)
        proof = self.root / "recording-source-note.md"
        proof.write_text("Synthetic recording provenance fixture; never a real human review.\n", encoding="utf-8")
        for case in self.manifest["cases"]:
            if case["kind"] == "self_recorded":
                case.update(recording_origin="direct_recording", recording_provenance_ref=reference(self.root, proof))
        self.manifest_path = self.root / "conditioned_inputs.json"
        self.freeze_path = self.root / "analysis_results/conditioned_freeze.json"
        self.output = self.root / "analysis_results/conditioned_run"
        self.qualification_ref = self.write(self.root / "qualification.json", {"synthetic": "no model validation"})
        self.implementation = self.root / "implementation.txt"
        patches = (
            patch.object(evaluate.legacy, "RELEASE_SHA", self.fixture.release_ref["sha256"]),
            patch.object(evaluate, "_implementation_refs", side_effect=lambda root: [reference(root, self.implementation)]),
            patch.object(evaluate, "_validate_qualification"),
        )
        self.qualification_check = None
        for index, replacement in enumerate(patches):
            value = replacement.start()
            self.addCleanup(replacement.stop)
            if index == 2:
                self.qualification_check = value
        self.uploads, self.session_options = [], []
        self.job_counter = 0
        self.interrupt_first, self.reuse_first_job = False, False
        self.first_terminal, self.e02_http = None, None
        self.terminal_scope_violation = None
        self.preexisting_same_input_terminal = None

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, value)
        return reference(self.root, path)

    @staticmethod
    def replace(path, value):
        Path(path).write_text(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    def freeze(self):
        self.write(self.manifest_path, self.manifest)
        self.cases_by_path = {self.root / case["input_ref"]["path"]: case for case in self.manifest["cases"] if case.get("input_ref")}
        return evaluate.freeze_manifest(self.root, self.manifest_path, self.freeze_path,
                                        qualification_ref=self.qualification_ref)

    def factory(self, root, release_path, qualification_ref, *, detector_threads):
        return SavedSession(self, root, release_path, qualification_ref, detector_threads=detector_threads)

    def execute(self):
        # Fake sessions return immediately. This is not a cold-query benchmark.
        with patch.object(evaluate.time, "sleep"):
            return evaluate.run_evaluation(self.root, self.freeze_path, self.output, session_factory=self.factory)

    def case_result(self, summary, case_id):
        return next(row for row in summary["cases"] if row["case_id"] == case_id)

    def test_missing_inputs_prevent_freeze_before_qualification_or_execution(self):
        self.manifest["cases"][0]["input_ref"] = None
        with self.assertRaises(ValueError):
            self.freeze()
        self.qualification_check.assert_not_called()
        self.assertFalse(self.freeze_path.exists())
        self.assertEqual(self.uploads, [])

    def test_accepted_public_bullpen_notes_do_not_establish_actual_self_recording(self):
        case = self.manifest["cases"][0]
        case["recording_origin"] = "public_bullpen"
        self.write(self.manifest_path, self.manifest)
        value = evaluate.validate_manifest(self.root, self.manifest_path)
        self.assertEqual(value["status"], "not_ready")
        self.assertIn("Q01", value["issues_by_case"])
        self.assertEqual(value["pipeline_calls"], 0)

    def test_recording_declaration_needs_bound_provenance_and_current_input_scope(self):
        case = self.manifest["cases"][0]
        case["recording_provenance_ref"]["sha256"] = "0" * 64
        self.write(self.manifest_path, self.manifest)
        value = evaluate.validate_manifest(self.root, self.manifest_path)
        self.assertEqual(value["status"], "not_ready")
        self.assertIn("Q01", value["issues_by_case"])
        self.manifest["input_scope"] = "unknown_future_scope"
        self.replace(self.manifest_path, self.manifest)
        with self.assertRaises(ValueError):
            evaluate.validate_manifest(self.root, self.manifest_path)

    def test_freeze_binds_exact_four_thread_qualified_profile_and_current_contract(self):
        frozen = self.freeze()
        profile = frozen["execution_profile"]
        self.assertEqual(frozen["schema_version"], "input-conditioned-evaluation-freeze-v1")
        self.assertEqual(frozen["scope"], INPUT_CONDITIONED_SCOPE)
        self.assertIs(frozen["formal_acceptance"], False)
        self.assertEqual(profile["detector_threads"], 4)
        self.assertEqual(profile["qualification_ref"], self.qualification_ref)
        self.assertEqual(profile["reference_release_ref"], self.fixture.release_ref)
        self.assertEqual(profile["reference_reuse"], "PinnedReferenceReuse")
        self.assertEqual(profile["result_contract"], result_contract())
        self.assertEqual(profile["timing_scope"], "http_upload_to_terminal_result")
        self.assertEqual(profile["startup_timing"], "reported_separately")
        self.assertIs(profile["automatic_retry"], False)
        self.assertEqual(profile["case_uploads"], 1)
        self.assertEqual(profile["resource_guard"], {
            "policy": "windows_private_process_job", "per_case_deadline_seconds": 600,
            "prestart_minimum_available_mib": 1024, "running_minimum_available_mib": 512,
        })
        self.assertEqual(frozen["manifest_ref"], reference(self.root, self.manifest_path))

    def test_changed_frozen_implementation_prevents_any_session_or_upload(self):
        self.freeze()
        self.implementation.write_text("changed fixture implementation", encoding="utf-8")
        factory = Mock()
        with self.assertRaises(ValueError):
            evaluate.run_evaluation(self.root, self.freeze_path, self.output, session_factory=factory)
        factory.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_qualification_change_or_profile_downgrade_cannot_silently_fall_back(self):
        frozen = self.freeze()
        qualification_path = self.root / self.qualification_ref["path"]
        qualification_bytes = qualification_path.read_bytes()
        self.replace(qualification_path, {"changed": True})
        factory = Mock()
        with self.assertRaises(ValueError):
            evaluate.run_evaluation(self.root, self.freeze_path, self.output, session_factory=factory)
        factory.assert_not_called()
        qualification_path.write_bytes(qualification_bytes)
        frozen["execution_profile"]["detector_threads"] = 1
        self.replace(self.freeze_path, frozen)
        with self.assertRaises(ValueError):
            evaluate.run_evaluation(self.root, self.freeze_path, self.output, session_factory=factory)
        factory.assert_not_called()

    def test_changed_frozen_input_bytes_stop_before_a_new_upload(self):
        self.freeze()
        case = self.manifest["cases"][0]
        (self.root / case["input_ref"]["path"]).write_bytes(b"changed opaque query input")
        factory = Mock()
        with self.assertRaises(ValueError):
            evaluate.run_evaluation(self.root, self.freeze_path, self.output, session_factory=factory)
        factory.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_boolean_and_integer_profile_tampering_is_not_equal_to_frozen_policy(self):
        frozen = self.freeze()
        factory = Mock()
        for key, value in (("automatic_retry", 0), ("case_uploads", True)):
            with self.subTest(key=key):
                changed = deepcopy(frozen)
                changed["execution_profile"][key] = value
                self.replace(self.freeze_path, changed)
                with self.assertRaises(ValueError):
                    evaluate.run_evaluation(self.root, self.freeze_path, self.output, session_factory=factory)
                factory.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_new_contract_scores_numbers_without_legacy_completeness_blocker(self):
        case = self.manifest["cases"][0]
        comparison = current(self.fixture._comparison(case))
        job = current({"status": "initial_distances_prepared"})
        query = {"throwing_side": case["throwing_side"]}
        before = deepcopy(comparison)
        self.assertEqual(evaluate._score(case, self.fixture.roster, self.fixture.release_ref,
                         job, query, comparison, {}), "complete_engineering_comparison")
        self.assertEqual(comparison, before)
        comparison["pitchers"][0]["valid_reference_count"] = 2
        self.assertEqual(evaluate._score(case, self.fixture.roster, self.fixture.release_ref,
                         job, query, comparison, {}), "comparison_incomplete")

    def test_scoring_rejects_unknown_contracts_false_completeness_and_product_ranks(self):
        case = self.manifest["cases"][0]
        job = current({"status": "initial_distances_prepared"})
        for change in ("scope", "complete", "ranking", "pitcher_rank"):
            with self.subTest(change=change):
                comparison = current(self.fixture._comparison(case))
                if change == "scope":
                    comparison["scope"] = "unknown_scope"
                elif change == "complete":
                    comparison["result_contract"]["motion_completeness_confirmed"] = True
                elif change == "ranking":
                    comparison["ranking"] = []
                else:
                    comparison["pitchers"][0]["rank"] = 1
                self.assertEqual(evaluate._score(case, self.fixture.roster, self.fixture.release_ref,
                                 job, {"throwing_side": case["throwing_side"]}, comparison, {}), "scope_violation")

    def test_all_cases_use_mp4_only_session_profile_and_resume_without_reupload(self):
        self.freeze()
        first = self.execute()
        self.assertEqual(first["outcomes"], {"complete_engineering_comparison": 12, "expected_refusal": 8})
        self.assertTrue(all(not row["cold_run"] for row in first["cases"]))
        self.assertIs(first["formal_acceptance"], False)
        self.assertEqual(first["mvp_status"], "NOT_EVALUATED")
        self.assertEqual(len(self.uploads), 20)
        self.assertTrue(all(options == (self.root, self.fixture.release, self.qualification_ref, 4)
                            for options in self.session_options))
        with patch.object(evaluate, "_score", wraps=evaluate._score) as scoring:
            second = self.execute()
        self.assertEqual(first, second)
        self.assertEqual(len(self.uploads), 20)
        self.assertGreaterEqual(scoring.call_count, 20)

    def test_unknown_interrupted_submission_is_never_uploaded_again(self):
        self.freeze()
        self.interrupt_first = True
        try:
            self.execute()
        except KeyboardInterrupt:
            pass
        self.interrupt_first = False
        summary = self.execute()
        self.assertEqual(self.uploads.count("Q01"), 1)
        self.assertNotEqual(self.case_result(summary, "Q01")["outcome"], "complete_engineering_comparison")
        self.assertIs(summary["formal_acceptance"], False)

    def test_another_case_job_cannot_be_reused_as_new_cold_evidence(self):
        self.freeze()
        self.reuse_first_job = True
        summary = self.execute()
        self.assertNotEqual(self.case_result(summary, "Q02")["outcome"], "complete_engineering_comparison")
        self.assertEqual(self.uploads.count("Q02"), 1)
        self.assertIs(summary["formal_acceptance"], False)

    def test_preexisting_job_with_same_input_bytes_is_not_new_cold_evidence(self):
        self.freeze()
        video = self.root / self.manifest["cases"][0]["input_ref"]["path"]
        seed = self.factory(self.root, self.fixture.release, self.qualification_ref, detector_threads=4)
        _, existing = seed.upload(video)
        self.preexisting_same_input_terminal = deepcopy(seed.terminal)
        summary = self.execute()
        case = self.case_result(summary, "Q01")
        self.assertNotEqual(case["outcome"], "complete_engineering_comparison")
        self.assertFalse(case["cold_run"])
        submission = read_json(self.output / "Q01/submission.json")
        self.assertIn(existing["job_id"], submission["preexisting_job_ids"])
        count = len(self.uploads)
        self.assertEqual(self.execute(), summary)
        self.assertEqual(len(self.uploads), count)

    def test_resume_rechecks_submission_snapshot_even_with_matching_input_and_new_hash(self):
        self.freeze()
        summary = self.execute()
        case = self.case_result(summary, "Q01")
        submission_path = self.output / "Q01/submission.json"
        submission = read_json(submission_path)
        self.assertIn("preexisting_job_ids", submission)
        submission["preexisting_job_ids"].append(case["job_id"])
        self.replace(submission_path, submission)
        # Rebind the changed snapshot so this tests freshness, not a stale hash.
        receipt_path = self.output / "Q01/result.json"
        saved = read_json(receipt_path)
        saved["submission_ref"] = reference(self.root, submission_path)
        saved["evidence_refs"]["submission"] = saved["submission_ref"]
        self.replace(receipt_path, saved)
        count = len(self.uploads)
        with self.assertRaisesRegex(ValueError, "freshly submitted"):
            self.execute()
        self.assertEqual(len(self.uploads), count)

    def test_changed_bound_pipeline_evidence_is_rejected_on_resume_without_uploads(self):
        self.freeze()
        summary = self.execute()
        case = self.case_result(summary, "Q01")
        path = self.root / case["evidence_refs"]["workflow"]["path"]
        path.write_bytes(path.read_bytes() + b"\n")
        count = len(self.uploads)
        with self.assertRaises(ValueError):
            self.execute()
        self.assertEqual(len(self.uploads), count)

    def test_terminal_product_claim_or_mixed_stage_scope_stops_before_second_upload(self):
        self.freeze()
        for fault in ("product_ranking", "mixed_stage"):
            with self.subTest(fault=fault):
                self.terminal_scope_violation = fault
                self.output = self.root / "analysis_results" / f"scope_failure_{fault}"
                before = len(self.uploads)
                with self.assertRaises(ValueError):
                    self.execute()
                self.assertEqual(self.uploads[before:], ["Q01"])

    def unsupported_extension(self):
        case = next(c for c in self.manifest["cases"] if c["case_id"] == "E02")
        old = self.root / case["input_ref"]["path"]
        new = old.with_suffix(".webm")
        old.rename(new)
        case["input_ref"] = reference(self.root, new)
        case["expected_reason_codes"] = ["unsupported_file_extension"]
        return new

    def test_e02_preserves_original_extension_and_records_specific_prequeue_refusal(self):
        video = self.unsupported_extension()
        self.e02_http = (415, {"error": "請選擇單球 MP4 影片。"})
        self.freeze()
        summary = self.execute()
        row = self.case_result(summary, "E02")
        self.assertEqual(row["outcome"], "expected_refusal")
        self.assertFalse(row["cold_run"])
        self.assertEqual(row["input_ref"], reference(self.root, video))
        self.assertEqual(len(list((self.root / "analysis_results/local_app/jobs").iterdir())), 19)
        self.assertIs(summary["formal_acceptance"], False)

    def test_arbitrary_http_failure_is_not_an_expected_format_refusal(self):
        self.unsupported_extension()
        self.e02_http = (500, {"error": "請選擇單球 MP4 影片。"})
        self.freeze()
        summary = self.execute()
        self.assertNotEqual(self.case_result(summary, "E02")["outcome"], "expected_refusal")
        self.assertIs(summary["formal_acceptance"], False)

    def test_technical_failure_without_probe_evidence_cannot_pass_as_corrupt_input(self):
        case = next(c for c in self.manifest["cases"] if c["case_id"] == "E01")
        job = current({"status": "failed", "reason_codes": ["probe_failed"]})
        query = {"detector_calls_attempted": 0, "pose_calls_attempted": 0}
        self.assertEqual(evaluate._score(case, self.fixture.roster, self.fixture.release_ref,
                         job, query, None, {"reasons": []}), "unexpected_outcome")

    def test_http_session_rejects_active_jobs_before_server_creation_without_changing_them(self):
        path = self.root / "analysis_results/local_app/jobs" / ("f" * 32) / "ui_job.json"
        path.parent.mkdir(parents=True)
        for status in ("queued", "running"):
            with self.subTest(status=status):
                self.replace(path, {"job_id": "f" * 32, "status": status, "untouched": "user work"})
                before = path.read_bytes()
                with patch("pitch_analysis.local_app.server.create_server") as create:
                    with self.assertRaisesRegex(ValueError, "Another local analysis is active"):
                        with evaluate._HttpSession(self.root, self.fixture.release,
                                                   self.qualification_ref, detector_threads=4):
                            self.fail("An active job must stop before server startup")
                    create.assert_not_called()
                self.assertEqual(path.read_bytes(), before)

    def test_default_execution_requires_private_resource_guard_and_preserves_prestart_failure(self):
        self.freeze()

        def stop_before_child(root, freeze_path, output, case, profile):
            folder = output / case["case_id"]
            self.assertIs(read_json(folder / "started.json")["guarded_worker"], True)
            self.assertEqual(profile["resource_guard"]["policy"], "windows_private_process_job")
            report = {
                "schema_version": "input-conditioned-case-monitor-v1", "case_id": case["case_id"],
                "input_ref": case["input_ref"], "freeze_ref": reference(root, freeze_path),
                "watchdog": {"exit_code": None,
                    "stop_reason": "available_ram_below_1024_mib_before_start", "processes": []},
            }
            write_json(folder / "process_watchdog.json", report)
            return report

        with patch.object(evaluate, "_guarded_case", side_effect=stop_before_child) as guard, \
                patch.object(evaluate, "_HttpSession") as direct_session:
            with self.assertRaisesRegex(ValueError, "private case worker stopped"):
                evaluate.run_evaluation(self.root, self.freeze_path, self.output)
            guard.assert_called_once()
            direct_session.assert_not_called()
        self.assertEqual(self.uploads, [])
        receipt = read_json(self.output / "Q01/result.json")
        self.assertEqual(receipt["outcome"], "resource_guard_failure")
        self.assertFalse(receipt["cold_run"])
        self.assertFalse((self.output / "Q02").exists())

    def test_missing_or_failed_required_monitor_cannot_preserve_a_cold_success(self):
        self.freeze()
        case = self.manifest["cases"][0]
        folder = self.output / case["case_id"]
        folder.mkdir(parents=True)
        row = {"case_id": case["case_id"], "input_ref": case["input_ref"],
               "outcome": "complete_engineering_comparison", "cold_run": True}
        before = deepcopy(row)
        missing = evaluate._attach_monitor(self.root, row, folder, self.freeze_path, required=True)
        self.assertEqual(missing["outcome"], "resource_guard_unknown")
        self.assertEqual(missing["numerical_outcome"], row["outcome"])
        self.assertFalse(missing["cold_run"])
        for code, reason in ((1, None), (0, "available_ram_below_512_mib_during_run")):
            with self.subTest(exit_code=code, stop_reason=reason):
                self.replace(folder / "process_watchdog.json", {
                    "case_id": case["case_id"], "input_ref": case["input_ref"],
                    "freeze_ref": reference(self.root, self.freeze_path),
                    "watchdog": {"exit_code": code, "stop_reason": reason},
                })
                failed = evaluate._attach_monitor(self.root, row, folder, self.freeze_path, required=True)
                self.assertEqual(failed["outcome"], "resource_guard_failure")
                self.assertEqual(failed["numerical_outcome"], row["outcome"])
                self.assertFalse(failed["cold_run"])
        self.assertEqual(row, before)


if __name__ == "__main__":
    unittest.main()
