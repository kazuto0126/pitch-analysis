"""Diagnostic distance orchestration binds immutable automatic-query evidence."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pitch_analysis.native_pose import CAPABILITIES
from pitch_analysis.native_pose_io import read_json, reference, sha256, write_json
from pitch_analysis.query.comparison import run_query_with_distances, write_query_distances
from pitch_analysis.analysis.native_reference import MANIFEST_NAME
from pitch_analysis.analysis.native_similarity_comparison import compare_native_query
from pitch_analysis.query.motion import assess_query_motion
from pitch_analysis.query.result_contract import INPUT_CONDITIONED_BLOCKERS, INPUT_CONDITIONED_SCOPE, result_contract
import test_native_similarity_comparison as comparison_fixtures
import test_query_motion as motion_fixtures
import test_query_workflow as workflow_fixtures


class QueryDistanceTests(unittest.TestCase):
    def test_featureless_bank_source_remains_visible_in_comparison_denominators(self):
        self.bank['records']=[{**comparison_fixtures.reference(0,index),'status':'ready','reason_codes':[]}
                              for index in range(3)]
        self.bank['records'].append({'pitcher_id':'p0','pitch_id':'no_window','throwing_side':'RIGHT',
            'source_video_sha256':comparison_fixtures.digest('no_window'),'features':None,
            'status':'excluded','reason_codes':['multiple_activity_windows']})
        result=self.run_distances()
        self.assertEqual(result['status'],'initial_distances_prepared',result.get('error'))
        compared=read_json(self.output/'comparison.json')
        self.assertEqual(compared['counts']['total_references'],4)
        self.assertEqual(compared['counts']['missing_feature_references'],1)
        self.assertEqual(compared['pitchers'][0]['reference_count'],4)
        self.assertEqual(compared['pitchers'][0]['valid_reference_count'],3)
        self.assertIn('multiple_activity_windows',compared['reference_comparisons'][-1]['reason_codes'])
        self.assertIsNone(compared['ranking'])

    def setUp(self):
        cache = Path(__file__).resolve().parents[1] / ".cache"
        cache.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=cache, prefix="query-distances-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.query_dir = self.root / "analysis_results/query"
        self.query = self.make_query(self.query_dir)
        self.bank_path = self.root / "development_bank.json"
        write_json(self.bank_path, {"schema_version": "bound-test-bank"})
        self.bank = {"bank_version": "test-development-v1",
                     "roster": comparison_fixtures.roster(), "records": []}
        self.output = self.root / "analysis_results/distances"

    def make_query(self, folder):
        """Persist a real automatic native envelope; no detector/model is run."""
        pose, prep = folder / "pose", folder / "preparation"
        pose.mkdir(parents=True)
        prep.mkdir()
        video = prep / "input.mp4"
        video.write_bytes(b"opaque source binding; comparisons never decode it")
        track = prep / "subject_track.jsonl"
        track.write_text('{"fixture": "already completed automatic track"}\n', encoding="utf-8")
        write_json(prep / "job.json", {"schema_version": "bound-preparation-fixture"})
        rows = motion_fixtures.native_motion()
        query_id = "q_" + "d" * 32
        for row in rows:
            row["pitch_id"] = query_id
            row["source_video_sha256"] = sha256(video)
            row["model_selection"]["evidence_status"] = "automatic_unreviewed"
        native = pose / "native_keypoints.jsonl"
        native.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        native_ref = reference(self.root, native)
        manifest = {
            "schema_version": "automatic-query-native-v1", "query_id": query_id,
            "pitch_id": query_id, "evidence_status": "automatic_unreviewed",
            "quality_status": "not_calibrated", "pointwise_reliability": "unknown",
            "usable_for_analysis": None, "human_overlay_review": None,
            "reference_promotion": False, "topology": "coco_17",
            "inference_mode": "live_stateless_roi", "capabilities": deepcopy(CAPABILITIES["coco_17"]),
            "backend": {"name": "rtmpose_live_onnx"},
            "native_keypoints_ref": native_ref,
            "video": {**reference(self.root, video), "frame_count": len(rows), "fps": 30.},
            "timebase": {"fps_fraction": "30/1", "frame_index_base": 0},
            "image_size": {"width": 1000, "height": 1000},
            "subject_provenance": {"track_ref": reference(self.root, track)},
            "source_refs": [reference(self.root, video), reference(self.root, track)],
        }
        write_json(pose / "query_native_manifest.json", manifest)
        write_json(pose / "job.json", {
            "schema_version": "automatic-query-pose-job-v1", "status": "native_pose_prepared",
            "evidence_status": "automatic_unreviewed", "query_id": query_id,
            "native_manifest_ref": reference(self.root, pose / "query_native_manifest.json"),
            "native_keypoints_ref": native_ref,
        })
        motion = assess_query_motion(rows, fps_fraction="30/1")
        self.assertEqual(motion["status"], "motion_assessed")
        write_json(folder / "motion.json", motion)
        job = {
            "schema_version": "automatic-query-job-v1", "status": "motion_prepared",
            "evidence_status": "automatic_unreviewed", "query_id": query_id,
            "human_overlay_review": None, "reference_promotion": False, "comparison": None,
            "throwing_side": motion["throwing_side"], "motion_window": motion["motion_window"],
            "pose_ref": reference(self.root, pose / "job.json"),
            "preparation_ref": reference(self.root, prep / "job.json"),
            "motion_ref": reference(self.root, folder / "motion.json"),
            "detector_calls_attempted": len(rows), "pose_calls_attempted": len(rows),
            "reason_codes": [], "error": None,
        }
        write_json(folder / "job.json", job)
        return job

    def run_distances(self, *, output=None):
        with patch("pitch_analysis.query.comparison.load_development_reference_bank", return_value=self.bank):
            return write_query_distances(self.root, self.query_dir, self.bank_path, output or self.output)

    def snapshot(self, folder):
        return {path: (path.read_bytes(), path.stat().st_mtime_ns)
                for path in folder.rglob("*") if path.is_file()}

    def replace_query(self, changes):
        job = deepcopy(self.query)
        job.update(changes)
        (self.query_dir / "job.json").write_text(json.dumps(job), encoding="utf-8")

    def test_completed_saved_query_generates_fresh_outputs_without_inference_or_source_changes(self):
        before = self.snapshot(self.query_dir)
        bank_before = (self.bank_path.read_bytes(), self.bank_path.stat().st_mtime_ns)
        with patch("pitch_analysis.query.pose.IsolatedOnnxTransport",
                   side_effect=AssertionError("distance resume must not run inference")), \
                patch("pitch_analysis.query.workflow.run_automatic_query",
                      side_effect=AssertionError("distance resume must not rerun the query")):
            result = self.run_distances()
        self.assertEqual(result, read_json(self.output / "job.json"))
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["new_inference_calls"], 0)
        self.assertFalse(result["reference_promotion"])
        self.assertFalse(result["formal_reference_release"])
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertIsNone(result["usable_for_analysis"])
        self.assertEqual(self.snapshot(self.query_dir), before)
        self.assertEqual((self.bank_path.read_bytes(), self.bank_path.stat().st_mtime_ns), bank_before)
        self.assertEqual({path.name for path in self.output.iterdir()},
                         {"job.json", "query_features.json", "comparison.json"})
        features = read_json(self.output / "query_features.json")
        self.assertEqual(features["status"], "features_prepared")
        self.assertEqual(features["window"]["start_frame"], 24)
        for key in ("comparison_ref", "query_features_ref"):
            self.assertEqual(result[key]["sha256"], sha256(self.root / result[key]["path"]))

    def test_development_diagnostic_preserves_distances_but_suppresses_all_product_ranks(self):
        self.bank["records"] = [{**record, "status": "ready", "reason_codes": []}
                                for record in comparison_fixtures.complete_references()]
        bank_before = deepcopy(self.bank)
        result = self.run_distances()
        self.assertEqual(result["status"], "initial_distances_prepared", result)
        comparison = read_json(self.output / "comparison.json")
        self.assertEqual(comparison["numerical_coverage_status"], "compared")
        self.assertEqual(comparison["status"], "development_diagnostic")
        self.assertIsNone(comparison["ranking"])
        self.assertFalse(comparison["product_ranking_available"])
        self.assertFalse(comparison["formal_acceptance"])
        self.assertTrue(all(row["rank"] is None for row in comparison["pitchers"]))
        self.assertEqual(comparison["scope"], INPUT_CONDITIONED_SCOPE)
        self.assertEqual(comparison["result_contract"], result_contract())
        self.assertEqual(result["result_contract"], comparison["result_contract"])
        expected = compare_native_query(read_json(self.output / "query_features.json"),
                                        self.bank["records"], self.bank["roster"])
        for row in expected["pitchers"]:
            row["rank"] = None
        for key in ("pitchers", "reference_comparisons", "global_groups", "counts"):
            self.assertEqual(comparison[key], expected[key])
        self.assertEqual(sum(row["distance"] is not None for row in comparison["pitchers"]), 3)
        self.assertIsNone(comparison["query_motion_completeness_confirmed"])
        self.assertEqual(comparison["bank_version"], "test-development-v1")
        self.assertEqual(self.bank, bank_before)
        self.assertEqual(comparison["bank_source_inventory"], [
            {key: row[key] for key in ("pitcher_id", "pitch_id", "throwing_side",
                                      "source_video_sha256", "status", "reason_codes")}
            for row in bank_before["records"]])

    def test_bank_directory_binds_the_actual_manifest_file(self):
        folder = self.root / "analysis_results/reference-bank"
        folder.mkdir()
        manifest = folder / MANIFEST_NAME
        manifest.write_bytes(self.bank_path.read_bytes())
        before = self.snapshot(folder)
        with patch("pitch_analysis.query.comparison.load_development_reference_bank", return_value=self.bank) as load:
            result = write_query_distances(self.root, self.query_dir, folder, self.output)
        self.assertEqual(result["status"], "insufficient_evidence", result)
        load.assert_called_once_with(self.root, manifest)
        self.assertIn(reference(self.root, manifest), result["source_refs"])
        self.assertEqual(self.snapshot(folder), before)

    def test_fixed_reference_release_preserves_numbers_and_only_clears_bank_blocker(self):
        self.bank["records"] = [{**record, "status": "ready", "reason_codes": []}
                                for record in comparison_fixtures.complete_references()]
        self.run_distances()
        previous = read_json(self.output / "comparison.json")
        folder = self.root / "analysis_results/native_reference_releases/test-release"
        folder.mkdir(parents=True)
        manifest = folder / "native_reference_release.json"
        manifest.write_text('{"fixture":"verified by the release loader"}', encoding="utf-8")
        released = {**deepcopy(self.bank), "bank_version": "test-release", "formal_release": True,
                    "release_ref": reference(self.root, manifest),
                    "release_source_refs": [reference(self.root, manifest)]}
        before = self.snapshot(self.query_dir)
        output = self.root / "analysis_results/released-distances"
        with patch("pitch_analysis.query.comparison.load_native_reference_release", return_value=released) as load, \
                patch("pitch_analysis.query.comparison.load_development_reference_bank") as old_load:
            result = write_query_distances(self.root, self.query_dir, folder, output)
        load.assert_called_once_with(self.root, manifest)
        old_load.assert_not_called()
        current = read_json(output / "comparison.json")
        self.assertEqual(result["status"], "initial_distances_prepared")
        self.assertEqual(current["release_blockers"], list(INPUT_CONDITIONED_BLOCKERS))
        self.assertEqual(result["release_blockers"], current["release_blockers"])
        self.assertTrue(result["formal_reference_release"])
        self.assertEqual(result["reference_release_version"], "test-release")
        self.assertEqual(result["reference_release_ref"], reference(self.root, manifest))
        self.assertIn(reference(self.root, manifest), result["source_refs"])
        self.assertEqual(current["pitchers"], previous["pitchers"])
        self.assertEqual(current["global_groups"], previous["global_groups"])
        self.assertEqual(current["counts"], previous["counts"])
        self.assertIsNone(current["ranking"])
        self.assertFalse(current["product_ranking_available"])
        self.assertFalse(current["formal_acceptance"])
        self.assertEqual(self.snapshot(self.query_dir), before)

    def test_invalid_release_does_not_fall_back_to_a_development_bank(self):
        manifest = self.root / "analysis_results/native_reference_release.json"
        manifest.write_text('{"fixture":"invalid release"}', encoding="utf-8")
        with patch("pitch_analysis.query.comparison.load_native_reference_release", side_effect=ValueError("changed release")), \
                patch("pitch_analysis.query.comparison.load_development_reference_bank") as old_load:
            result = write_query_distances(self.root, self.query_dir, manifest, self.output)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error"]["message"], "changed release")
        old_load.assert_not_called()
        self.assertIn("reference_bank_not_released", result["release_blockers"])
        self.assertFalse((self.output / "comparison.json").exists())

    def make_reuse_fixture(self):
        manifest = self.root / "analysis_results/native_reference_releases/test-release/native_reference_release.json"
        manifest.parent.mkdir(parents=True)
        write_json(manifest, {"fixture": "fixed release"})
        source = manifest.parent / "source.json"
        write_json(source, {"fixture": "reference source"})
        bank = {**self.bank, "bank_version": "test-release", "release_ref": reference(self.root, manifest),
                "release_source_refs": [reference(self.root, source)]}
        return manifest, source, Mock(load=Mock(return_value=bank))

    def test_reuse_checks_resolved_paths_on_both_sides_of_comparison(self):
        manifest, source, reuse = self.make_reuse_fixture()
        observed = []
        with patch("pitch_analysis.query.comparison.load_native_reference_release") as loader, \
                patch("pitch_analysis.query.comparison.compare_native_query", wraps=compare_native_query) as compare:
            def validate(paths):
                self.assertEqual(compare.call_count, len(observed))
                observed.append(paths)

            reuse.validate_sources.side_effect = validate
            result = write_query_distances(self.root, self.query_dir, manifest, self.output, reference_reuse=reuse)
        loader.assert_not_called()
        reuse.load.assert_called_once_with(self.root, manifest)
        self.assertEqual(len(observed), 2)
        self.assertEqual(observed[0], observed[1])
        self.assertEqual(observed[0][reference(self.root, source)["path"]], source)
        self.assertEqual(observed[0][reference(self.root, manifest)["path"]], manifest)
        self.assertEqual(result["status"], "insufficient_evidence", result)
        self.assertIn("comparison_ref", result)

    def test_reuse_post_check_failure_leaves_no_authoritative_comparison(self):
        manifest, _, reuse = self.make_reuse_fixture()
        reuse.validate_sources.side_effect = [None, ValueError("reference path changed during comparison")]
        result = write_query_distances(self.root, self.query_dir, manifest, self.output, reference_reuse=reuse)
        self.assertEqual(reuse.validate_sources.call_count, 2)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error"]["message"], "reference path changed during comparison")
        self.assertNotIn("comparison_ref", result)
        self.assertEqual(result, read_json(self.output / "job.json"))

    def test_reuse_preserves_post_comparison_source_hash_check(self):
        manifest, source, reuse = self.make_reuse_fixture()
        original = source.read_bytes()
        before = source.stat()

        def change_source(*args):
            result = compare_native_query(*args)
            source.write_bytes(original.replace(b"reference", b"different"))
            os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
            return result

        with patch("pitch_analysis.query.comparison.compare_native_query", side_effect=change_source):
            result = write_query_distances(self.root, self.query_dir, manifest, self.output, reference_reuse=reuse)
        self.assertNotEqual(source.read_bytes(), original)
        after = source.stat()
        self.assertEqual((after.st_size, after.st_mtime_ns), (before.st_size, before.st_mtime_ns))
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("Changed or external", result["error"]["message"])
        self.assertNotIn("comparison_ref", result)

    def test_empty_bank_exposes_insufficiency_without_zero_distances(self):
        result = self.run_distances()
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["numerical_coverage_status"], "incomplete_reference_coverage")
        self.assertIn("incomplete_reference_coverage", result["reason_codes"])
        comparison = read_json(self.output / "comparison.json")
        self.assertEqual(len(comparison["pitchers"]), 6)
        self.assertTrue(all(row["distance"] is None for row in comparison["pitchers"]))
        self.assertIsNone(comparison["ranking"])

    def test_incomplete_or_reviewed_jobs_are_not_accepted_as_automatic_motion_evidence(self):
        changes = [{"status": "insufficient_evidence"}, {"evidence_status": "human_reviewed"},
                   {"human_overlay_review": {"reviewer": "fixture"}}, {"reference_promotion": True},
                   {"comparison": {}}, {"schema_version": "other"}]
        for index, change in enumerate(changes):
            self.replace_query(change)
            output = self.root / "analysis_results" / f"refused-{index}"
            with self.subTest(change=change), \
                    patch("pitch_analysis.query.comparison.load_development_reference_bank") as load:
                result = write_query_distances(self.root, self.query_dir, self.bank_path, output)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["reason_codes"], ["query_distance_preparation_failed"])
                self.assertIn("completed unreviewed", result["error"]["message"])
                self.assertFalse((output / "query_features.json").exists())
                load.assert_not_called()
                self.assertEqual(result, read_json(output / "job.json"))

    def test_changed_bound_motion_or_native_source_is_rejected_before_comparison(self):
        targets = [self.query_dir / "motion.json", self.query_dir / "pose/native_keypoints.jsonl",
                   self.query_dir / "preparation/input.mp4"]
        for index, path in enumerate(targets):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            try:
                with self.subTest(path=path.name):
                    result = self.run_distances(output=self.root / "analysis_results" / f"changed-{index}")
                    self.assertEqual(result["status"], "failed")
                    self.assertIn("Changed or external", result["error"]["message"])
            finally:
                path.write_bytes(original)

    def test_rehashed_but_forged_motion_is_recomputed_from_unchanged_native_rows(self):
        motion_path = self.query_dir / "motion.json"
        motion = read_json(motion_path)
        motion["motion_window"]["start_frame"] += 1
        motion_path.write_text(json.dumps(motion), encoding="utf-8")
        self.replace_query({"motion_ref": reference(self.root, motion_path), "motion_window": motion["motion_window"]})
        result = self.run_distances()
        self.assertEqual(result["status"], "failed")
        self.assertIn("unchanged native source", result["error"]["message"])
        self.assertFalse((self.output / "query_features.json").exists())

    def test_hash_valid_reference_to_wrong_sibling_is_refused(self):
        alternate = self.query_dir / "other-motion.json"
        alternate.write_bytes((self.query_dir / "motion.json").read_bytes())
        self.replace_query({"motion_ref": reference(self.root, alternate)})
        result = self.run_distances()
        self.assertEqual(result["status"], "failed")
        self.assertIn("exact sibling", result["error"]["message"])

    def test_post_comparison_source_change_invalidates_the_final_receipt(self):
        def changed_bank(*args):
            self.bank_path.write_bytes(b"changed during bank load")
            return self.bank
        with patch("pitch_analysis.query.comparison.load_development_reference_bank", side_effect=changed_bank):
            result = write_query_distances(self.root, self.query_dir, self.bank_path, self.output)
        self.assertEqual(result["status"], "failed")
        self.assertIn("Changed or external", result["error"]["message"])
        self.assertEqual(read_json(self.output / "job.json")["status"], "failed")

    def test_nested_native_source_changed_during_comparison_invalidates_final_receipt(self):
        targets = [self.query_dir / "pose/native_keypoints.jsonl",
                   self.query_dir / "pose/query_native_manifest.json",
                   self.query_dir / "preparation/input.mp4",
                   self.query_dir / "preparation/subject_track.jsonl"]
        for index, source in enumerate(targets):
            original = source.read_bytes()
            output = self.root / "analysis_results" / f"changed-during-comparison-{index}"
            def changed_native(*args):
                result = compare_native_query(*args)
                source.write_bytes(original + b" ")
                return result
            try:
                with self.subTest(source=source.name), \
                        patch("pitch_analysis.query.comparison.compare_native_query", side_effect=changed_native):
                    result = self.run_distances(output=output)
                    self.assertEqual(result["status"], "failed", result)
                    self.assertIn("Changed or external", result["error"]["message"])
                    self.assertEqual(read_json(output / "job.json")["status"], "failed")
            finally:
                source.write_bytes(original)

    def test_existing_and_escaping_outputs_are_rejected_without_overwriting(self):
        self.output.mkdir()
        sentinel = self.output / "keep.txt"
        sentinel.write_bytes(b"keep")
        for output in (self.output, self.root / "escaped", self.root.parent / (self.root.name + "-escape")):
            with self.subTest(output=output), self.assertRaisesRegex(ValueError, "fresh project analysis_results"):
                write_query_distances(self.root, self.query_dir, self.bank_path, output)
        self.assertEqual(sentinel.read_bytes(), b"keep")
        self.assertEqual(list(self.output.iterdir()), [sentinel])

    def test_wrapper_runs_one_query_then_diagnostic_and_preserves_model_call_counters(self):
        wrapper = self.root / "analysis_results/wrapper"
        detector, pose, inspector = Mock(), Mock(), Mock()
        def prepared(root, video, output, **kwargs):
            self.assertEqual((root, video), (self.root, "new.mp4"))
            self.assertEqual(kwargs, {"render_overlay": False, "detector_factory": detector,
                                      "pose_factory": pose, "inspector": inspector})
            return self.make_query(output)
        with patch("pitch_analysis.query.workflow.run_automatic_query", side_effect=prepared) as run, \
                patch("pitch_analysis.query.comparison.load_development_reference_bank", return_value=self.bank):
            result = run_query_with_distances(self.root, "new.mp4", self.bank_path, wrapper,
                                             render_overlay=False, detector_factory=detector,
                                             pose_factory=pose, inspector=inspector)
        run.assert_called_once()
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual((result["detector_calls_attempted"], result["pose_calls_attempted"]), (120, 120))
        self.assertIsNone(result["comparison"])
        self.assertFalse(result["product_ranking_available"])
        self.assertEqual(result, read_json(wrapper / "job.json"))
        self.assertEqual(result["distance_ref"]["sha256"], sha256(wrapper / "distances/job.json"))
        self.assertEqual(read_json(wrapper / "query/job.json")["status"], "motion_prepared")

    def test_wrapper_propagates_incomplete_query_without_creating_distance_stage(self):
        for status, reason, error, counters in (
                ("unsupported_input", "unsupported_codec", None, (0, 0)),
                ("insufficient_evidence", "ambiguous_throwing_side", None, (20, 20)),
                ("failed", "automatic_query_pose_failed",
                 {"type": "RuntimeError", "message": "fixture pose failed"}, (20, 3))):
            wrapper = self.root / "analysis_results" / status
            def incomplete(root, video, output, **kwargs):
                output.mkdir()
                result = {"query_id": "q_incomplete", "status": status,
                          "reason_codes": [reason], "error": error,
                          "detector_calls_attempted": counters[0], "pose_calls_attempted": counters[1]}
                write_json(output / "job.json", result)
                return result
            with self.subTest(status=status), \
                    patch("pitch_analysis.query.workflow.run_automatic_query", side_effect=incomplete), \
                    patch("pitch_analysis.query.comparison.write_query_distances") as distance:
                result = run_query_with_distances(self.root, "bad.mp4", self.bank_path, wrapper)
                distance.assert_not_called()
                self.assertEqual(result["status"], status)
                self.assertEqual(result["reason_codes"], [reason])
                self.assertEqual(result["error"], error)
                self.assertEqual((result["detector_calls_attempted"], result["pose_calls_attempted"]), counters)
                self.assertFalse((wrapper / "distances").exists())
                self.assertEqual(result, read_json(wrapper / "job.json"))

    def test_wrapper_propagates_saved_distance_failure_and_original_query_counters(self):
        wrapper = self.root / "analysis_results/distance-failure"
        error = {"type": "ValueError", "message": "bound reference bank changed"}
        def distances(root, query, bank, output):
            output.mkdir()
            result = {"status": "failed", "reason_codes": ["query_distance_preparation_failed"],
                      "error": error}
            write_json(output / "job.json", result)
            return result
        with patch("pitch_analysis.query.workflow.run_automatic_query",
                   side_effect=lambda root, video, output, **kwargs: self.make_query(output)), \
                patch("pitch_analysis.query.comparison.write_query_distances", side_effect=distances) as distance:
            result = run_query_with_distances(self.root, "new.mp4", self.bank_path, wrapper)
        distance.assert_called_once_with(self.root, wrapper / "query", self.bank_path, wrapper / "distances")
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error"], error)
        self.assertEqual(result["reason_codes"], ["query_distance_preparation_failed"])
        self.assertEqual((result["detector_calls_attempted"], result["pose_calls_attempted"]), (120, 120))
        self.assertEqual(result["distance_ref"], reference(self.root, wrapper / "distances/job.json"))
        self.assertEqual(result, read_json(wrapper / "job.json"))

    def test_wrapper_failure_is_saved_and_existing_output_never_runs_query(self):
        wrapper = self.root / "analysis_results/failed-wrapper"
        with patch("pitch_analysis.query.workflow.run_automatic_query", side_effect=RuntimeError("fixture failure")) as run:
            result = run_query_with_distances(self.root, "bad.mp4", self.bank_path, wrapper)
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["reason_codes"], ["automatic_query_distance_workflow_failed"])
            self.assertEqual(result["error"], {"type": "RuntimeError", "message": "fixture failure"})
            self.assertEqual(result, read_json(wrapper / "job.json"))
            with self.assertRaisesRegex(ValueError, "fresh project analysis_results"):
                run_query_with_distances(self.root, "bad.mp4", self.bank_path, wrapper)
        run.assert_called_once()

    def test_wrapper_forwards_opt_in_reference_reuse(self):
        wrapper = self.root / "analysis_results/reuse-wrapper"
        manifest, _, reuse = self.make_reuse_fixture()
        with patch("pitch_analysis.query.workflow.run_automatic_query",
                   side_effect=lambda root, video, output, **kwargs: self.make_query(output)):
            result = run_query_with_distances(self.root, "new.mp4", manifest, wrapper, reference_reuse=reuse)
        reuse.load.assert_called_once_with(self.root, manifest)
        self.assertEqual(reuse.validate_sources.call_count, 2)
        self.assertEqual(result["status"], "insufficient_evidence", result)
        self.assertEqual(result["distance_ref"], reference(self.root, wrapper / "distances/job.json"))


class QueryDistanceAutomaticWorkflowTests(unittest.TestCase):
    """Exercise the wrapper against real tiny-video stages and synthetic models."""

    _write_video = workflow_fixtures.AutomaticQueryWorkflowTests._write_video
    _report = workflow_fixtures.AutomaticQueryWorkflowTests._report
    setUp = workflow_fixtures.AutomaticQueryWorkflowTests.setUp

    def test_mp4_wrapper_preserves_real_motion_insufficiency_without_comparison(self):
        with patch("pitch_analysis.query.comparison.write_query_distances") as distances:
            result = run_query_with_distances(
                self.root, self.video, self.root / "unused-bank.json", self.output,
                render_overlay=False, detector_factory=self.factory, pose_factory=self.pose_factory,
                inspector=lambda _: deepcopy(self._report()))
        distances.assert_not_called()
        self.assertEqual(result["status"], "insufficient_evidence", result)
        self.assertEqual(result["reason_codes"], ["insufficient_body_scale"])
        self.assertEqual((result["detector_calls_attempted"], result["pose_calls_attempted"]), (20, 20))
        self.assertEqual(self.factory.attempts, 20)
        self.assertEqual(sum(pose.calls_attempted for pose in self.pose_factory.instances), 20)
        self.assertEqual(result["query_ref"], reference(self.root, self.output / "query/job.json"))
        self.assertIsNone(result["comparison"])
        self.assertFalse(result["product_ranking_available"])
        self.assertFalse((self.output / "distances").exists())
        self.assertEqual(result, read_json(self.output / "job.json"))


if __name__ == "__main__":
    unittest.main()
