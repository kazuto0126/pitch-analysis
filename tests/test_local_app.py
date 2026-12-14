"""Local HTTP workflow, fixed-version evidence and job boundaries without models."""
from __future__ import annotations

from contextlib import redirect_stdout
from copy import deepcopy
import http.client
from io import BytesIO, StringIO
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote

from pitch_analysis.analysis.native_reference_release import FixedReferenceReuse
from pitch_analysis.cli import main
from pitch_analysis.local_app.server import JobManager, create_server
from pitch_analysis.native_pose_io import reference, sha256, write_json
from pitch_analysis.query.preparation import _snapshot


class LocalAppTests(unittest.TestCase):
    """Transport tests inject saved-result writers, never detector/pose calls."""

    def setUp(self):
        cache = Path(__file__).resolve().parents[1] / ".cache"
        cache.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=cache, prefix="local-app-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.roster = [{"id": ident, "display_name": ident, "throws": side}
                       for ident, side in (("right_a", "RIGHT"), ("right_b", "RIGHT"),
                                           ("right_c", "RIGHT"), ("left_a", "LEFT"),
                                           ("left_b", "LEFT"), ("left_c", "LEFT"))]
        bound = self.root / "bound.json"
        write_json(bound, {"fixture": "immutable source; no model"})
        self.release = self.root / "analysis_results/native_reference_releases/test-release/native_reference_release.json"
        self.release.parent.mkdir(parents=True)
        write_json(self.release, {
            "schema_version": "native-reference-release-v1", "release_version": "test-release",
            "status": "qualified_reference_catalog", "formal_release": True,
            "development_only": False, "formal_material_promotion": False,
            "product_release_approved": False, "pointwise_reliability": "unknown",
            "usable_for_analysis": None, "reference_release_qualification": "qualified_catalog_only",
            "roster": self.roster, "closure_refs": [reference(self.root, bound)],
            "source_count": 30, "ready_count": 22, "excluded_count": 8,
        })
        self.calls = []
        self.server = None

    def runner(self, root, upload, release, output):
        """Write real bound artifact paths with opaque video bytes, no decoding."""
        self.calls.append((Path(root), Path(upload), Path(release), Path(output)))
        output = Path(output)
        prep = output / "query/preparation"
        pose = output / "query/pose"
        distances = output / "distances"
        prep.mkdir(parents=True)
        pose.mkdir()
        distances.mkdir()
        shutil.copyfile(upload, prep / "input.mp4")
        overlay = pose / "overlay.mp4"
        overlay.write_bytes(b"0123456789-overlay-video")
        source_ref = reference(root, prep / "input.mp4")
        timebase = {"fps_fraction": "60000/1001", "frame_index_base": 0}
        write_json(prep / "technical.json", {
            "schema_version": "automatic-query-technical-v1", "status": "ready_for_detection",
            "source": {"sha256": source_ref["sha256"]}, "timebase": timebase,
            "video": {"frame_count": 285, "native_format": {"start_time": "0.000000"}},
            "timeline": {"first_native_pts_ms": 16.683, "decoded_frame_count": 285, "native_pts_count": 285,
                         "checked_frame_count": 285, "max_abs_deviation_ms": .0006},
        })
        _snapshot(prep / "job.json", {
            "status": "subject_prepared", "source_ref": source_ref, "query_id": "fixture-query",
            "technical_ref": reference(root, prep / "technical.json"),
        })
        write_json(pose / "query_native_manifest.json", {
            "schema_version": "automatic-query-native-v1", "query_id": "fixture-query",
            "video": {**source_ref, "frame_count": 285}, "timebase": timebase,
        })
        _snapshot(pose / "job.json", {
            "schema_version": "automatic-query-pose-job-v1", "query_id": "fixture-query",
            "status": "native_pose_prepared", "overlay_ref": reference(root, overlay),
            "preparation_ref": reference(root, prep / "job.json"),
            "native_manifest_ref": reference(root, pose / "query_native_manifest.json"),
        })
        _snapshot(output / "query/job.json", {
            "schema_version": "automatic-query-job-v1",
            "status": "motion_prepared", "throwing_side": "RIGHT",
            "preparation_ref": reference(root, prep / "job.json"),
            "pose_ref": reference(root, pose / "job.json"),
        })
        pitchers = []
        # Deliberately reverse the roster and use non-ranked distances. The app
        # must expose the fixed six-person roster, rather than sort a leaderboard.
        for index, person in enumerate(reversed(self.roster)):
            same_side = person["throws"] == "RIGHT"
            pitchers.append({
                "pitcher_id": person["id"], "display_name": person["display_name"],
                "throwing_side": person["throws"], "status": "ready" if same_side else "not_applicable",
                "distance": float(index) if same_side else None,
                "valid_reference_count": 3 if same_side else 0, "reference_count": 5,
                "per_group_median_distances": {"elbow": .25} if same_side else {},
            })
        write_json(distances / "comparison.json", {
            "bank_version": "test-release", "status": "development_diagnostic",
            "numerical_coverage_status": "compared", "query_throwing_side": "RIGHT",
            "pitchers": pitchers, "ranking": None, "product_ranking_available": False,
            "formal_acceptance": False, "release_blockers": ["motion_completeness_unresolved"],
            "reference_release_ref": reference(root, release),
        })
        _snapshot(distances / "job.json", {
            "schema_version": "automatic-query-distance-job-v1",
            "status": "initial_distances_prepared",
            "comparison_ref": reference(root, distances / "comparison.json"),
            "source_refs": [reference(root, output / "query/job.json")],
        })
        result = {
            "schema_version": "automatic-query-distance-workflow-v1",
            "status": "initial_distances_prepared", "reason_codes": [], "error": None,
            "product_ranking_available": False, "query_ref": reference(root, output / "query/job.json"),
            "distance_ref": reference(root, distances / "job.json"),
        }
        _snapshot(output / "job.json", result)
        return result

    def start(self, runner=None, *, use_default=False, **options):
        self.server = create_server(self.root, self.release, runner=None if use_default else runner or self.runner,
                                    **options)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": .02}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        return self.server

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(3)
            self.server = None

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def json_request(self, method, path, body=None, headers=None):
        status, _, payload = self.request(method, path, body, headers)
        return status, json.loads(payload)

    def submit(self, filename="pitch.mp4", content=b"opaque test source video"):
        return self.json_request("POST", "/api/jobs", content, {
            "Content-Type": "application/octet-stream", "X-Filename": quote(filename),
        })

    def wait(self, job_id):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            code, job = self.json_request("GET", "/api/jobs/" + job_id)
            self.assertEqual(code, 200)
            if job["status"] not in {"queued", "running"}:
                return job
            time.sleep(.01)
        self.fail("Fake local job did not finish")

    def completed(self):
        code, submission = self.submit()
        self.assertEqual(code, 202, submission)
        job = self.wait(submission["job_id"])
        self.assertEqual(job["status"], "completed", job)
        return job

    def test_config_lists_demo_jobs_from_the_project_file(self):
        self.start()
        code, config = self.json_request("GET", "/api/config")
        self.assertEqual((code, config["demo_jobs"]), (200, []))
        demo = self.root / "config/local_app/demo_jobs.json"
        demo.parent.mkdir(parents=True, exist_ok=True)
        demo.write_text(json.dumps({"schema_version": "local-app-demo-jobs-v1", "jobs": [
            {"job_id": "a" * 32, "label": "Paul Skenes（大聯盟，Q07）"},
            {"job_id": "not-an-id", "label": "bad"}, {"job_id": "b" * 32, "label": ""}]}), encoding="utf-8")
        code, config = self.json_request("GET", "/api/config")
        self.assertEqual(config["demo_jobs"], [{"job_id": "a" * 32, "label": "Paul Skenes（大聯盟，Q07）"}])
        demo.write_text("{broken", encoding="utf-8")
        self.assertEqual(self.json_request("GET", "/api/config")[1]["demo_jobs"], [])

    def test_page_and_configuration_do_not_launch_analysis(self):
        self.start()
        before = self.release.read_bytes()
        code, config = self.json_request("GET", "/api/config")
        self.assertEqual(code, 200)
        self.assertEqual(config["reference_version"], "test-release")
        self.assertEqual(config["reference_sha256"], sha256(self.release))
        self.assertEqual(config["detector_threads"], 1)
        self.assertEqual(config["roster"], self.roster)
        code, headers, html = self.request("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertTrue(html)
        for url in ("/native-motion-viewer.js", "/sync-playback.js", "/moment-suggestions.js", "/similarity-bars.js",
                    "/ghost-overlay.js", "/heat-strip.js"):
            with self.subTest(url=url):
                code, headers, script = self.request("GET", url)
                self.assertEqual(code, 200)
                self.assertIn("text/javascript", headers["Content-Type"])
                self.assertTrue(script)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.release.read_bytes(), before)

    def test_changed_bound_release_source_prevents_startup(self):
        (self.root / "bound.json").write_text('{"changed":true}', encoding="utf-8")
        with self.assertRaises(ValueError):
            create_server(self.root, self.release, runner=self.runner)
        with patch("pitch_analysis.local_app.server.PinnedReferenceReuse") as pinned:
            with self.assertRaisesRegex(ValueError, "Changed or external source input"):
                create_server(self.root, self.release, qualification_path="qualification.json",
                              qualification_sha256="a" * 64)
        pinned.assert_not_called()
        self.assertEqual(self.calls, [])

    def test_non_loopback_binding_is_rejected(self):
        with self.assertRaises(ValueError):
            create_server(self.root, self.release, host="0.0.0.0", runner=self.runner)

    def test_completed_job_uses_one_pipeline_call_and_fixed_roster_without_ranking(self):
        self.start()
        job = self.completed()
        self.assertEqual(job["detector_threads"], 1)
        self.assertEqual(len(self.calls), 1)
        root, upload, release, output = self.calls[0]
        self.assertEqual(root, self.root)
        self.assertEqual(release, self.release)
        self.assertTrue(output.is_relative_to(self.root / "analysis_results"))
        self.assertEqual(upload.read_bytes(), b"opaque test source video")
        result = job["result"]
        self.assertEqual(result["pipeline_status"], "initial_distances_prepared")
        self.assertEqual(result["throwing_side"], "RIGHT")
        self.assertFalse(result["product_ranking_available"])
        self.assertEqual(result["release_blockers"], ["motion_completeness_unresolved"])
        self.assertEqual([p["pitcher_id"] for p in result["pitchers"]], [p["id"] for p in self.roster])
        self.assertEqual(result["reference_version"], "test-release")

    def test_two_finished_jobs_receive_distinct_non_overwritten_source_copies(self):
        self.start()
        first = self.completed()
        first_upload = self.calls[0][1]
        first_bytes = first_upload.read_bytes()
        second = self.completed()
        self.assertNotEqual(first["job_id"], second["job_id"])
        self.assertNotEqual(first_upload, self.calls[1][1])
        self.assertEqual(first_upload.read_bytes(), first_bytes)

    def test_upload_state_save_failure_releases_slot_even_if_failure_receipt_also_fails(self):
        manager = JobManager(self.root, self.release, runner=self.runner)
        self.addCleanup(manager.close)
        save, schedule = manager._save, manager.executor.submit
        futures, rejected = [], []

        def capture(*args, **kwargs):
            future = schedule(*args, **kwargs)
            futures.append(future)
            return future

        def unwritable(item):
            if item["stage"] in {"queued", "upload_failed", "state_save_failed"}:
                rejected.append(item["stage"])
                raise PermissionError("synthetic state volume is unwritable")
            save(item)

        self.enterContext(patch.object(manager.executor, "submit", side_effect=capture))
        with patch.object(manager, "_save", side_effect=unwritable), self.assertRaises(PermissionError):
            manager.submit("first.mp4", BytesIO(b"first source"), len(b"first source"))
        self.assertIn("queued", rejected)
        first = next(iter(manager.jobs.values()))
        first_upload = manager.base / first["job_id"] / "upload.mp4"
        original = first_upload.read_bytes()
        self.assertEqual(original, b"first source")
        self.assertEqual(self.calls, [], "A rejected upload must not run the analysis")
        self.assertEqual(futures, [])
        self.assertIsNone(manager.active, "A failed failure-receipt write must release the upload slot")
        self.assertEqual((first["status"], first["stage"]), ("failed", "state_save_failed"))
        self.assertIn("local_state_save_failed", first["reason_codes"])
        self.assertEqual(first["media_refs"]["source"], reference(self.root, first_upload))
        second = manager.submit("second.mp4", BytesIO(b"second source"), len(b"second source"))
        futures[0].result(timeout=3)
        self.assertNotEqual(second["job_id"], first["job_id"])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][1].read_bytes(), b"second source")
        self.assertEqual(first_upload.read_bytes(), original)
        self.assertEqual(manager.get(second["job_id"])["status"], "completed")
        self.assertIsNone(manager.active)

    def test_final_state_save_failure_preserves_completed_outputs_and_releases_slot(self):
        snapshots = {}

        def runner(root, upload, release, output):
            result = self.runner(root, upload, release, output)
            snapshots[Path(output)] = {p: p.read_bytes() for p in Path(output).rglob("*") if p.is_file()}
            return result

        manager = JobManager(self.root, self.release, runner=runner)
        self.addCleanup(manager.close)
        save, schedule = manager._save, manager.executor.submit
        futures = []

        def capture(*args, **kwargs):
            future = schedule(*args, **kwargs)
            futures.append(future)
            return future

        def unwritable(item):
            if item["stage"] in {"finished", "state_save_failed"}:
                raise PermissionError("synthetic final state write failed")
            save(item)

        self.enterContext(patch.object(manager.executor, "submit", side_effect=capture))
        with patch.object(manager, "_save", side_effect=unwritable):
            first = manager.submit("first.mp4", BytesIO(b"first source"), len(b"first source"))
            try:
                futures[0].result(timeout=3)
            except PermissionError:
                # The old implementation leaks this exception from its finally;
                # the regression assertions still inspect the shared manager.
                pass
        first_id = first["job_id"]
        item = manager.jobs[first_id]
        original_result = deepcopy(item["result"])
        original_media = deepcopy(item["media_refs"])
        original_outputs = snapshots[manager.base / first_id / "pipeline"]
        self.assertEqual(len(self.calls), 1)
        self.assertIsNone(manager.active, "The final UI write must not keep a completed worker's slot busy")
        self.assertEqual((item["status"], item["stage"]), ("failed", "state_save_failed"))
        self.assertIn("local_state_save_failed", item["reason_codes"])
        self.assertEqual(item["result"]["pipeline_status"], "initial_distances_prepared")
        self.assertTrue(item["result"]["evidence"]["overlay_url"])
        self.assertTrue(item["media_refs"]["overlay"])
        self.assertTrue(item["result_refs"])
        self.assertEqual(manager.get(first_id, include_timeline=False)["result"], original_result)
        second = manager.submit("second.mp4", BytesIO(b"second source"), len(b"second source"))
        futures[1].result(timeout=3)
        self.assertEqual(len(self.calls), 2, "Saving state must never retry the first analysis")
        self.assertNotEqual(second["job_id"], first_id)
        self.assertEqual(manager.get(second["job_id"])["status"], "completed")
        self.assertEqual(manager.jobs[first_id]["result"], original_result)
        self.assertEqual(manager.jobs[first_id]["media_refs"], original_media)
        for path, data in original_outputs.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertEqual((manager.base / first_id / "upload.mp4").read_bytes(), b"first source")
        self.assertIsNone(manager.active)

    def test_default_worker_shares_one_fixed_reference_reuse_across_uploads(self):
        caches = []

        def runner(root, upload, release, output, *, reference_reuse):
            caches.append(reference_reuse)
            return self.runner(root, upload, release, output)

        with patch("pitch_analysis.local_app.server.run_query_with_distances", side_effect=runner):
            self.start(use_default=True)
            self.assertNotIn("detector_threads", self.server.manager.runner.keywords)
            self.assertEqual(self.server.manager.detector_threads, 1)
            self.completed()
            self.completed()
        self.assertEqual(len(caches), 2)
        self.assertIsInstance(caches[0], FixedReferenceReuse)
        self.assertIs(caches[0], caches[1])

    def test_pinned_worker_is_opt_in_and_shares_reuse_across_uploads(self):
        qualification = "analysis_results/qualification.json"
        digest = "a" * 64
        caches = []

        def runner(root, upload, release, output, *, reference_reuse):
            caches.append(reference_reuse)
            return self.runner(root, upload, release, output)

        with (patch("pitch_analysis.local_app.server.PinnedReferenceReuse") as pinned,
              patch("pitch_analysis.local_app.server.run_query_with_distances", side_effect=runner)):
            self.start(use_default=True, qualification_path=qualification, qualification_sha256=digest)
            self.completed()
            self.completed()
        pinned.assert_called_once_with(self.root, reference(self.root, self.release),
                                       json.loads(self.release.read_bytes()), qualification, digest)
        self.assertEqual(caches, [pinned.return_value, pinned.return_value])

    def test_four_thread_default_worker_records_setting_and_forwards_it(self):
        calls = []

        def runner(root, upload, release, output, *, reference_reuse, detector_threads):
            calls.append((reference_reuse, detector_threads))
            return self.runner(root, upload, release, output)

        with patch("pitch_analysis.local_app.server.run_query_with_distances", side_effect=runner) as pipeline:
            self.start(use_default=True, detector_threads=4)
            self.assertEqual(self.server.manager.runner.keywords["detector_threads"], 4)
            code, config = self.json_request("GET", "/api/config")
            self.assertEqual(code, 200)
            self.assertEqual(config["detector_threads"], 4)
            pipeline.assert_not_called()
            job = self.completed()
            self.assertEqual(job["detector_threads"], 4)
            saved = self.root / "analysis_results/local_app/jobs" / job["job_id"] / "ui_job.json"
            self.assertEqual(json.loads(saved.read_text())["detector_threads"], 4)
        self.assertEqual(len(calls), 1)
        self.assertIsInstance(calls[0][0], FixedReferenceReuse)
        self.assertEqual(calls[0][1], 4)

    def test_invalid_detector_threads_are_rejected_before_starting_a_worker(self):
        for threads in (0, 2, 8, True, 4.0, "4", None):
            with self.subTest(threads=threads):
                with self.assertRaisesRegex(ValueError, "detector_threads must be 1 or 4"):
                    create_server(self.root, self.release, detector_threads=threads)
        self.assertFalse((self.root / "analysis_results/local_app/jobs").exists())
        self.assertEqual(self.calls, [])

    def test_four_threads_reject_an_injected_runner(self):
        with self.assertRaisesRegex(ValueError, "requires the default local analysis runner"):
            create_server(self.root, self.release, detector_threads=4, runner=self.runner)
        self.assertFalse((self.root / "analysis_results/local_app/jobs").exists())
        self.assertEqual(self.calls, [])

    def test_qualification_requires_both_options(self):
        for options in ({"qualification_path": "qualification.json"},
                        {"qualification_sha256": "a" * 64}):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "required together"):
                JobManager(self.root, self.release, **options)
        with self.assertRaisesRegex(ValueError, "requires the default local analysis runner"):
            JobManager(self.root, self.release, runner=self.runner, qualification_path="qualification.json",
                       qualification_sha256="a" * 64)

    def test_invalid_qualification_prevents_startup_without_fallback(self):
        with (patch("pitch_analysis.local_app.server.PinnedReferenceReuse", side_effect=ValueError("Invalid digest")),
              patch("pitch_analysis.local_app.server.FixedReferenceReuse") as fixed):
            with self.assertRaisesRegex(ValueError, "Invalid digest"):
                create_server(self.root, self.release, qualification_path="qualification.json",
                              qualification_sha256="a" * 64)
        fixed.assert_not_called()
        self.assertFalse((self.root / "analysis_results/local_app/jobs").exists())

    def test_cli_passes_explicit_qualification_and_digest_to_server(self):
        arguments = ["pitch-analysis", "serve-local-app", "--reference-release", str(self.release),
                     "--reference-qualification", "qualification.json", "--reference-qualification-sha256", "a" * 64]
        with (patch("sys.argv", arguments),
              patch("pitch_analysis.local_app.server.serve_local_app") as serve):
            main()
        serve.assert_called_once_with(Path.cwd(), str(self.release), port=0, open_browser=False, saved_results=[],
                                      qualification_path="qualification.json", qualification_sha256="a" * 64)

    def test_cli_reports_missing_qualification_digest(self):
        arguments = ["pitch-analysis", "serve-local-app", "--reference-release", str(self.release),
                     "--reference-qualification", "qualification.json"]
        with (patch("sys.argv", arguments), redirect_stdout(StringIO()) as output,
              self.assertRaises(SystemExit) as exc):
            main()
        self.assertEqual(exc.exception.code, 1)
        result = json.loads(output.getvalue())
        self.assertEqual(result["status"], "failed")
        self.assertIn("required together", result["error"])

    def test_cli_passes_explicit_four_thread_detector_to_server(self):
        arguments = ["pitch-analysis", "serve-local-app", "--reference-release", str(self.release),
                     "--detector-threads", "4"]
        with (patch("sys.argv", arguments),
              patch("pitch_analysis.local_app.server.serve_local_app") as serve):
            main()
        serve.assert_called_once_with(Path.cwd(), str(self.release), port=0, open_browser=False, saved_results=[],
                                      qualification_path=None, qualification_sha256=None, detector_threads=4)

    def test_second_upload_is_rejected_while_a_job_is_running(self):
        entered, release = threading.Event(), threading.Event()
        def blocking(*args):
            entered.set()
            release.wait(5)
            return self.runner(*args)
        self.start(blocking)
        try:
            status, first = self.submit()
            self.assertEqual(status, 202)
            self.assertTrue(entered.wait(3))
            status, _ = self.submit("second.mp4")
            self.assertEqual(status, 409)
        finally:
            release.set()
        self.wait(first["job_id"])
        self.assertEqual(len(self.calls), 1)

    def stream_submit(self, filename, size=1_538_861):
        """Upload like the evaluation client: a file-object body sent in blocks."""
        return self.json_request("POST", "/api/jobs", BytesIO(b"\0" * size), {
            "Content-Type": "application/octet-stream", "Content-Length": str(size),
            "X-Filename": quote(filename, safe=""),
        })

    def test_streamed_large_non_mp4_receives_415_instead_of_connection_abort(self):
        self.start()
        for _ in range(3):
            code, payload = self.stream_submit("E02_unsupported.mkv")
            self.assertEqual((code, payload), (415, {"error": "請選擇單球 MP4 影片。"}))
        self.assertEqual(self.calls, [])

    def test_streamed_large_upload_while_busy_receives_409(self):
        entered, release = threading.Event(), threading.Event()
        def blocking(*args):
            entered.set()
            release.wait(5)
            return self.runner(*args)
        self.start(blocking)
        try:
            status, first = self.submit()
            self.assertEqual(status, 202)
            self.assertTrue(entered.wait(3))
            code, payload = self.stream_submit("second.mp4")
            self.assertEqual((code, payload), (409, {"error": "目前已有工作正在處理，請等待完成。"}))
        finally:
            release.set()
        self.wait(first["job_id"])
        self.assertEqual(len(self.calls), 1)

    def test_invalid_filename_empty_upload_and_non_mp4_do_not_start_pipeline(self):
        self.start()
        for filename, payload in (("wrong.txt", b"data"), ("pitch.mp4", b""),
                                  ("../escape.mp4", b"data"), ("..\\escape.mp4", b"data")):
            with self.subTest(filename=filename, empty=not payload):
                code, _ = self.submit(filename, payload)
                self.assertIn(code, (400, 415))
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root / "escape.mp4").exists())

    def test_cross_origin_request_cannot_launch_local_analysis(self):
        self.start()
        code, _ = self.json_request("POST", "/api/jobs", b"opaque source", {
            "Content-Type": "application/octet-stream", "X-Filename": "pitch.mp4",
            "Origin": "https://example.invalid",
        })
        self.assertEqual(code, 403)
        self.assertEqual(self.calls, [])

    def test_existing_saved_result_can_be_displayed_without_running_pipeline(self):
        upload = self.root / "fixture.mp4"
        upload.write_bytes(b"fixture source")
        folder = self.root / "analysis_results/review_case/pipeline"
        self.runner(self.root, upload, self.release, folder)
        def forbidden(*args):
            raise AssertionError("Saved-result display must not launch analysis")
        self.start(forbidden)
        public = self.server.manager.add_saved_result(folder / "distances")
        self.assertEqual(public["status"], "completed")
        code, result = self.json_request("GET", "/api/jobs/" + public["job_id"])
        self.assertEqual(code, 200)
        self.assertEqual(result["result"]["reference_version"], "test-release")
        code, listing = self.json_request("GET", "/api/jobs")
        self.assertEqual(code, 200)
        row = next(job for job in listing["jobs"] if job["job_id"] == public["job_id"])
        self.assertEqual(row["filename"], "distances")
        self.assertEqual(row["display_name"], "review_case")
        self.assertEqual(row["result"]["throwing_side"], "RIGHT")
        snapshot = self.root / "analysis_results/local_app/jobs" / public["job_id"] / "ui_job.json"
        disk = json.loads(snapshot.read_bytes())
        self.assertIsNone(disk["detector_threads"], "Imported results must not inherit this service's thread setting")
        self.assertNotIn("display_name", disk)
        self.assertNotIn("timeline", disk["result"])
        self.assertEqual(result["result"]["timeline"], {
            "fps_fraction": "60000/1001", "frame_count": 285,
            "source_start_seconds": .016683, "overlay_start_seconds": 0,
        })

    def test_timeline_uses_bound_evidence_and_falls_back_to_original_playback(self):
        self.start()
        job = self.completed()
        output = self.calls[0][3] / "query"
        self.assertEqual(job["result"]["timeline"]["overlay_start_seconds"], 0)
        (output / "pose/query_native_manifest.json").write_text("{}", encoding="utf-8")
        code, response = self.json_request("GET", "/api/jobs/" + job["job_id"])
        self.assertEqual(code, 200)
        self.assertEqual(response["result"]["timeline"], {
            "fps_fraction": "60000/1001", "frame_count": 285,
            "source_start_seconds": .016683, "overlay_start_seconds": None,
        })
        (output / "preparation/technical.json").write_text("{}", encoding="utf-8")
        code, response = self.json_request("GET", "/api/jobs/" + job["job_id"])
        self.assertEqual(code, 200)
        self.assertIsNone(response["result"]["timeline"])
        self.assertTrue(response["result"]["evidence"]["source_url"])

    def test_runner_exception_is_saved_as_failure_and_releases_single_job_slot(self):
        calls = []
        def raises(*args):
            calls.append(args)
            raise RuntimeError("test worker failure")
        self.start(raises)
        code, first = self.submit()
        self.assertEqual(code, 202)
        failed = self.wait(first["job_id"])
        self.assertEqual(failed["status"], "failed")
        self.assertTrue(failed["error"])
        code, second = self.submit()
        self.assertEqual(code, 202)
        self.assertNotEqual(first["job_id"], second["job_id"])
        self.wait(second["job_id"])
        self.assertEqual(len(calls), 2)

    def test_insufficient_pipeline_is_not_presented_as_product_comparison_success(self):
        def insufficient(root, upload, release, output):
            output.mkdir(parents=True)
            result = {"status": "insufficient_evidence", "reason_codes": ["subject_ambiguous"],
                      "error": None, "product_ranking_available": False}
            write_json(output / "job.json", result)
            return result
        self.start(insufficient)
        code, submitted = self.submit()
        self.assertEqual(code, 202)
        job = self.wait(submitted["job_id"])
        self.assertEqual(job["result"]["pipeline_status"], "insufficient_evidence")
        self.assertFalse(job["result"]["product_ranking_available"])
        self.assertEqual(job["reason_codes"], ["subject_ambiguous"])

    def test_motion_refusal_preserves_the_bound_query_side_across_restart(self):
        def refuse(root, upload, release, output):
            query_path = output / "query/job.json"
            query_path.parent.mkdir(parents=True)
            query = {"schema_version": "automatic-query-job-v1", "status": "insufficient_evidence",
                     "throwing_side": "LEFT", "reason_codes": ["multiple_activity_windows"]}
            write_json(query_path, query)
            return {"status": query["status"], "reason_codes": query["reason_codes"],
                    "query_ref": reference(root, query_path)}

        self.start(refuse)
        job = self.completed()
        self.assertEqual(job["result"]["throwing_side"], "LEFT")
        self.assertEqual(job["result"]["pipeline_status"], "insufficient_evidence")
        self.assertEqual(job["reason_codes"], ["multiple_activity_windows"])
        self.assertTrue(all(row["distance"] is None for row in job["result"]["pitchers"]))
        self.assertFalse(job["result"]["product_ranking_available"])
        self.stop()

        # Simulate an existing display record from before the side was preserved.
        folder = self.root / "analysis_results/local_app/jobs" / job["job_id"]
        display_path = folder / "ui_job.json"
        saved = json.loads(display_path.read_bytes())
        self.assertEqual(saved["result"]["throwing_side"], "LEFT")
        saved["result"]["throwing_side"] = None
        _snapshot(display_path, saved)
        before = sha256(display_path)
        self.start()
        self.assertEqual(self.json_request("GET", "/api/jobs")[1]["jobs"][0]["result"]["throwing_side"], "LEFT")
        self.assertEqual(self.json_request("GET", "/api/jobs/" + job["job_id"])[1]["result"]["throwing_side"], "LEFT")
        self.assertEqual(sha256(display_path), before)

        query_path = folder / "pipeline/query/job.json"
        changed = json.loads(query_path.read_bytes())
        changed["throwing_side"] = "RIGHT"
        _snapshot(query_path, changed)
        _, invalid = self.json_request("GET", "/api/jobs/" + job["job_id"])
        self.assertIsNone(invalid["result"])
        self.assertEqual(invalid["reason_codes"], ["saved_evidence_changed"])

    def test_bound_media_supports_video_ranges_and_rejects_invalid_range(self):
        self.start()
        job = self.completed()
        url = job["result"]["evidence"]["overlay_url"]
        self.assertTrue(url)
        code, headers, body = self.request("GET", url, headers={"Range": "bytes=2-5"})
        self.assertEqual(code, 206)
        self.assertEqual(body, b"2345")
        self.assertEqual(headers["Content-Range"], "bytes 2-5/24")
        code, _, _ = self.request("GET", url, headers={"Range": "bytes=999-1000"})
        self.assertEqual(code, 416)

    def test_media_cannot_escape_job_scope_or_serve_a_changed_overlay(self):
        self.start()
        job = self.completed()
        ident = job["job_id"]
        for path in ("/media/unknown/source.mp4", f"/media/{ident}/../../bound.json",
                     f"/media/{ident}/bound.json", "/api/jobs/unknown"):
            with self.subTest(path=path):
                code, _, _ = self.request("GET", path)
                self.assertNotEqual(code, 200)
        (self.calls[0][3] / "query/pose/overlay.mp4").write_bytes(b"changed")
        code, _, _ = self.request("GET", job["result"]["evidence"]["overlay_url"])
        self.assertNotIn(code, (200, 206))


if __name__ == "__main__":
    unittest.main()
