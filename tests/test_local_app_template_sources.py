"""Template differences bind saved native points and serve the matching reference ball."""
from fractions import Fraction
import http.client
import json
import math
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from pitch_analysis.local_app import server
from pitch_analysis.native_pose_io import BoundReader, reference, write_json, sha256

FRAMES = 3


def row(index, pitch_id, source_sha, elbow):
    coords = {"LEFT_SHOULDER": (20, 50), "RIGHT_SHOULDER": (60, 50),
              "RIGHT_ELBOW": (100, 50 - 40 * math.tan(math.radians(elbow))), "RIGHT_WRIST": (110, 40),
              "LEFT_HIP": (30, 80), "LEFT_KNEE": (40, 85), "LEFT_ANKLE": (40, 95)}
    return {"frame_index": index, "timestamp_ms": float(Fraction(index * 1000, 30)),
            "source_video_sha256": source_sha, "pitch_id": pitch_id, "backend": "saved-test-backend",
            "topology": "coco_17", "coordinate_space": "original_image_pixels_xy",
            "image_size": {"width": 200, "height": 100},
            "landmarks": [{"name": name, "coordinate_state": "model_observed", "x_px": xy[0], "y_px": xy[1]}
                          for name, xy in coords.items()]}


class TemplateSourceTests(unittest.TestCase):
    def setUp(self):
        workspace = Path(__file__).resolve().parents[1]
        (workspace / ".cache").mkdir(exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=workspace / ".cache"))).resolve()
        pose_dir = self.root / "analysis_results/query/pose"
        pose_dir.mkdir(parents=True)
        query_video = self.root / "query.mp4"
        query_video.write_bytes(b"source-query")
        self.query_video_ref = reference(self.root, query_video)
        query_points = pose_dir / "native.jsonl"
        self.write_rows(query_points, [row(i, "query-id", self.query_video_ref["sha256"], -40) for i in range(FRAMES)])
        self.query_ref = reference(self.root, query_points)
        manifest = pose_dir / "manifest.json"
        write_json(manifest, {"schema_version": "automatic-query-native-v1", "query_id": "query-id",
                              "pitch_id": "query-id", "native_keypoints_ref": self.query_ref,
                              "video": {**self.query_video_ref, "frame_count": FRAMES},
                              "timebase": {"frame_index_base": 0, "fps_fraction": "30/1"}})
        pose = pose_dir / "job.json"
        write_json(pose, {"schema_version": "automatic-query-pose-job-v1", "status": "native_pose_prepared",
                          "query_id": "query-id", "native_manifest_ref": reference(self.root, manifest),
                          "native_keypoints_ref": self.query_ref})
        self.records, video_refs, closure = [], [], []
        clips = []
        for pitch_id, elbow, distance in (("a1", 20, .2), ("a2", 30, .1), ("a3", 25, .3)):
            video = self.root / f"reference_{pitch_id}.mp4"
            video.write_bytes(b"reference-" + pitch_id.encode())
            video_ref = reference(self.root, video)
            points = self.root / f"analysis_results/reference_{pitch_id}.jsonl"
            self.write_rows(points, [row(i, pitch_id, video_ref["sha256"], elbow) for i in range(FRAMES)])
            points_ref = reference(self.root, points)
            video_refs.append(video_ref)
            closure += [video_ref, points_ref]
            self.records.append({"pitcher_id": "right_a", "pitch_id": pitch_id, "throwing_side": "RIGHT",
                                 "status": "ready", "source_video_sha256": video_ref["sha256"],
                                 "frame_count": FRAMES, "fps_fraction": "30/1",
                                 "source_binding": {"source_refs": {"video_ref": video_ref,
                                                                    "native_keypoints_ref": points_ref}}})
            clips.append({"pitcher_id": "right_a", "pitch_id": pitch_id, "throwing_side": "RIGHT",
                          "source_video_sha256": video_ref["sha256"], "status": "compared",
                          "source_frame_count": FRAMES, "source_fps_fraction": "30/1",
                          "alignment": {"status": "aligned", "distance": distance, "path_length": FRAMES,
                                        "path": [{"left_source_frame_index": i, "right_source_frame_index": i}
                                                 for i in range(FRAMES)]}})
        self.video_refs = video_refs
        comparison = self.root / "analysis_results/distances/comparison.json"
        comparison.parent.mkdir(parents=True)
        write_json(comparison, {
            "schema_version": "native-similarity-comparison-v1", "reference_release_ref": {"path": "release"},
            "bank_version": "test-bank", "query_throwing_side": "RIGHT", "numerical_coverage_status": "compared",
            "query_source_video_sha256": self.query_video_ref["sha256"], "source_refs": video_refs,
            "query_feature_evidence": {"original_frame_count": FRAMES, "fps_fraction": "30/1"},
            "pitchers": [{"pitcher_id": p, "display_name": p.upper(), "throwing_side": side,
                          "status": "compared", "distance": d}
                         for p, side, d in (("right_a", "RIGHT", .1), ("right_b", "RIGHT", .2),
                                            ("right_c", "RIGHT", .4), ("left_a", "LEFT", .1))],
            "reference_comparisons": clips})
        self.item = {"job_id": "f" * 32, "result": {"pipeline_status": "initial_distances_prepared"},
                     "result_refs": [reference(self.root, pose), reference(self.root, comparison)],
                     "media_refs": {"source": self.query_video_ref}}
        self.reader = BoundReader(self.root, self.item["result_refs"])
        self.manager = object.__new__(server.JobManager)
        self.manager.root = self.root
        self.manager.angle_evidence_cache = {}
        self.manager.template_cache = {}
        self.manager.reference_timelines = {}
        self.manager.release_ref = {"path": "release"}
        self.manager.version = "test-bank"
        self.manager.reference_catalog = {"records": self.records, "closure_refs": closure}
        self.timeline = {"frame_count": FRAMES, "fps_fraction": "30/1", "source_start_seconds": 0}
        clock = {"frame_count": FRAMES, "fps_fraction": "30/1", "source_start_seconds": 0}
        self.enterContext(patch.object(server, "reference_timeline", return_value=clock))
        self.enterContext(patch.object(server.JobManager, "_review_timeline",
                                       return_value={**clock, "fps_fraction": "30/1"}))

    @staticmethod
    def write_rows(path, rows):
        path.write_text("".join(json.dumps(item) + "\n" for item in rows), encoding="utf-8")

    def template(self, pitcher_id, **options):
        return self.manager._template_comparison(self.item, self.reader, self.timeline, pitcher_id, **options)

    def test_no_template_keeps_existing_closest_selection(self):
        payload, _ = self.manager._aligned_comparison(self.item, self.reader, self.timeline)
        self.assertEqual((payload["pitcher_id"], payload["pitch_id"], payload["selection"]),
                         ("right_a", "a2", "closest"))
        self.assertEqual(payload["reference"]["url"], f"/media/{'f' * 32}/reference.mp4")

    def test_template_payload_and_reference_media_use_same_ball(self):
        pair, differences = self.template("right_a")
        payload, path = pair
        self.assertEqual(differences["status"], "ready")
        self.assertEqual(payload["pitch_id"], differences["display_pitch_id"])
        self.assertEqual(payload["pitch_id"], "a2")
        self.assertEqual(sha256(path), self.video_refs[1]["sha256"])
        self.assertEqual(payload["reference"]["url"], f"/media/{'f' * 32}/reference.mp4?template=right_a")
        self.assertEqual(differences["reference_ball_count"], 3)
        (segment,) = differences["segments"]
        self.assertEqual((segment["measure"], segment["direction"]), ("elbow_height", "below"))
        self.assertAlmostEqual(segment["excess_deg"], 60, places=4)
        self.assertIn("angle_evidence", payload)

    def test_unusable_template_is_reported_not_raised(self):
        for value, reason in (("left_a", "unknown_or_other_side_pitcher"), ("no_such", "unknown_or_other_side_pitcher"),
                              ("../x", "unknown_or_other_side_pitcher")):
            with self.subTest(value=value):
                pair, differences = self.template(value)
                self.assertIsNone(pair)
                self.assertEqual((differences["status"], differences["reason"], differences["pitcher_id"]),
                                 ("unavailable", reason, value))

    def test_template_evidence_is_display_only_and_cached(self):
        paths = [self.root / ref["path"] for ref in self.item["result_refs"]]
        paths += [self.root / r["source_binding"]["source_refs"]["native_keypoints_ref"]["path"] for r in self.records]
        original = {path: path.read_bytes() for path in paths}
        with patch.object(server, "_angle_frames", wraps=server._angle_frames) as load:
            first = self.template("right_a")[1]
            calls = load.call_count
            first["segments"].clear()
            second = self.template("right_a")[1]
            self.assertEqual(calls, 6)  # angles: query + display ball; differences: query + 3 balls
            self.assertEqual(load.call_count, calls)  # both readouts are served from cache
            self.assertEqual(len(second["segments"]), 1)
        self.assertEqual({path: path.read_bytes() for path in paths}, original)

    def test_template_payload_carries_angle_ranges_for_every_paired_query_frame(self):
        payload = self.template("right_a")[0][0]
        ranges = payload["template_angle_ranges"]
        self.assertEqual(ranges["schema_version"], "template-angle-ranges-v1")
        self.assertIs(ranges["used_in_distance"], False)
        self.assertEqual(sorted(ranges["frames"]), sorted({str(q) for q, _ in payload["frame_pairs"]}))
        knee = ranges["frames"]["0"]["lead_knee"]
        self.assertEqual(knee["ball_count"], 3)
        self.assertAlmostEqual(knee["low_deg"], knee["high_deg"])

    def test_closest_selection_and_picker_only_requests_have_no_ranges(self):
        payload, _ = self.manager._aligned_comparison(self.item, self.reader, self.timeline)
        self.assertNotIn("template_angle_ranges", payload)
        picker_only = self.template("right_a", include_differences=False)[0][0]
        self.assertNotIn("template_angle_ranges", picker_only)

    def test_cached_ranges_are_copies(self):
        first = self.template("right_a")[0][0]["template_angle_ranges"]
        first["frames"].clear()
        second = self.template("right_a")[0][0]["template_angle_ranges"]
        self.assertEqual(len(second["frames"]), FRAMES)

    def test_ranges_are_dropped_after_source_tampering(self):
        self.template("right_a")
        (self.root / self.records[0]["source_binding"]["source_refs"]["native_keypoints_ref"]["path"]).write_text(
            "changed", encoding="utf-8")
        pair = self.template("right_a")[0]
        self.assertTrue(pair is None or "template_angle_ranges" not in pair[0])

    def test_ball_distance_ranges_use_each_aligned_same_side_ball(self):
        ranges = self.manager._ball_distance_ranges(self.item, self.reader)
        self.assertEqual(ranges, {"right_a": {"low_distance": .1, "high_distance": .3, "ball_count": 3}})

    def test_ball_distance_ranges_skip_unaligned_balls_and_other_sides(self):
        path = self.root / self.item["result_refs"][1]["path"]
        comparison = json.loads(path.read_text(encoding="utf-8"))
        comparison["reference_comparisons"][0]["alignment"]["status"] = "unaligned"
        comparison["reference_comparisons"].append({**comparison["reference_comparisons"][1], "pitcher_id": "left_a",
                                                    "throwing_side": "LEFT"})
        path.write_text(json.dumps(comparison), encoding="utf-8")
        self.item["result_refs"][1] = reference(self.root, path)
        reader = BoundReader(self.root, self.item["result_refs"])
        ranges = self.manager._ball_distance_ranges(self.item, reader)
        self.assertEqual(ranges, {"right_a": {"low_distance": .1, "high_distance": .3, "ball_count": 2}})

    def test_ball_distance_ranges_are_empty_for_a_mismatched_comparison(self):
        self.manager.version = "other-bank"
        self.assertEqual(self.manager._ball_distance_ranges(self.item, self.reader), {})

    def test_cached_differences_are_not_served_after_source_tampering(self):
        self.assertEqual(self.template("right_a")[1]["status"], "ready")
        (self.root / self.records[0]["source_binding"]["source_refs"]["native_keypoints_ref"]["path"]).write_text(
            "changed", encoding="utf-8")
        self.assertEqual(self.template("right_a")[1]["reason"], "evidence_mismatch")


class _StubManager:
    def __init__(self):
        self.calls = []

    def get(self, jobid, *, include_timeline=True, template=None):
        self.calls.append(("get", jobid, template))
        return {"job_id": jobid, "template": template}

    def media(self, jobid, kind, *, template=None):
        self.calls.append(("media", jobid, kind, template))
        raise KeyError(kind)

    def close(self):
        pass


class TemplateHttpTests(unittest.TestCase):
    def setUp(self):
        self.httpd = server.LocalServer(("127.0.0.1", 0), server.Handler)
        self.httpd.manager = _StubManager()
        thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.httpd.shutdown(), self.httpd.server_close(), thread.join(3)))

    def request(self, path):
        conn = http.client.HTTPConnection(*self.httpd.server_address, timeout=5)
        try:
            conn.request("GET", path)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_http_template_query_reaches_job_and_media(self):
        job = "a" * 32
        status, body = self.request(f"/api/jobs/{job}?template=right_a")
        self.assertEqual((status, json.loads(body)["template"]), (200, "right_a"))
        self.assertEqual(self.request(f"/api/jobs/{job}")[0], 200)
        self.assertEqual(self.request(f"/api/jobs/{job}?template=")[0], 200)
        self.assertEqual(self.request(f"/media/{job}/reference.mp4?template=no_such")[0], 404)
        self.assertEqual(self.httpd.manager.calls, [
            ("get", job, "right_a"), ("get", job, None), ("get", job, None),
            ("media", job, "reference", "no_such")])


if __name__ == "__main__":
    unittest.main()
