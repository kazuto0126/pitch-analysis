"""Angle readouts bind saved native points without analysis or source rewrites."""
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pitch_analysis.local_app import server
from pitch_analysis.native_pose_io import BoundReader, reference, write_json


def frame(index, pitch_id, source_sha):
    coords = {"RIGHT_SHOULDER": (10, 10), "RIGHT_ELBOW": (20, 10), "RIGHT_WRIST": (20, 20),
              "LEFT_HIP": (30, 30), "LEFT_KNEE": (40, 30), "LEFT_ANKLE": (40, 40)}
    return {"frame_index": index, "timestamp_ms": float(Fraction(index * 1000, 30)),
            "source_video_sha256": source_sha, "pitch_id": pitch_id, "backend": "saved-test-backend",
            "topology": "coco_17", "coordinate_space": "original_image_pixels_xy",
            "image_size": {"width": 100, "height": 100},
            "landmarks": [{"name": name, "coordinate_state": "model_observed", "x_px": xy[0], "y_px": xy[1]}
                          for name, xy in coords.items()]}


class AngleSourceTests(unittest.TestCase):
    def setUp(self):
        workspace = Path(__file__).resolve().parents[1]
        (workspace / ".cache").mkdir(exist_ok=True)
        self.temporary = self.enterContext(tempfile.TemporaryDirectory(dir=workspace / ".cache"))
        self.root = Path(self.temporary).resolve()
        folder = self.root / "analysis_results/query/pose"
        folder.mkdir(parents=True)
        query_video = self.root / "query.mp4"
        query_video.write_bytes(b"source-query")
        reference_video = self.root / "reference.mp4"
        reference_video.write_bytes(b"source-reference")
        self.query_video_ref = reference(self.root, query_video)
        self.reference_video_ref = reference(self.root, reference_video)
        self.query_path = folder / "native.jsonl"
        self.reference_path = self.root / "analysis_results/reference.jsonl"
        self.query_rows = [frame(i, "query-id", self.query_video_ref["sha256"]) for i in range(2)]
        self.reference_rows = [frame(i, "reference-id", self.reference_video_ref["sha256"]) for i in range(2)]
        self.write_rows(self.query_path, self.query_rows)
        self.write_rows(self.reference_path, self.reference_rows)
        self.query_ref = reference(self.root, self.query_path)
        self.reference_ref = reference(self.root, self.reference_path)
        manifest = folder / "manifest.json"
        write_json(manifest, {"schema_version": "automatic-query-native-v1", "query_id": "query-id", "pitch_id": "query-id",
                              "native_keypoints_ref": self.query_ref,
                              "video": {**self.query_video_ref, "frame_count": 2},
                              "timebase": {"frame_index_base": 0, "fps_fraction": "30/1"}})
        pose = folder / "job.json"
        write_json(pose, {"schema_version": "automatic-query-pose-job-v1", "status": "native_pose_prepared",
                          "query_id": "query-id", "native_manifest_ref": reference(self.root, manifest),
                          "native_keypoints_ref": self.query_ref})
        self.item = {"result_refs": [reference(self.root, pose)], "media_refs": {"source": self.query_video_ref}}
        self.reader = BoundReader(self.root, self.item["result_refs"])
        self.record = {"source_binding": {"source_refs": {"native_keypoints_ref": self.reference_ref}},
                       "source_video_sha256": self.reference_video_ref["sha256"], "pitch_id": "reference-id",
                       "throwing_side": "RIGHT", "frame_count": 2, "fps_fraction": "30/1"}
        self.manager = object.__new__(server.JobManager)
        self.manager.root = self.root
        self.manager.angle_evidence_cache = {}
        self.manager.reference_catalog = {"closure_refs": [self.reference_ref]}
        self.pairs = [[0, 0], [1, 0]]
        self.timeline = {"frame_count": 2, "fps_fraction": "30/1"}

    @staticmethod
    def write_rows(path, rows):
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def evidence(self):
        return self.manager._paired_angles(self.item, self.reader, self.record, self.pairs, self.timeline)

    def test_bound_angles_are_display_only_cached_and_do_not_change_saved_artifacts(self):
        paths = [self.query_path, self.reference_path, self.root / self.item["result_refs"][0]["path"]]
        original = {path: path.read_bytes() for path in paths}
        with patch.object(server, "_angle_frames", wraps=server._angle_frames) as load:
            value = self.evidence()
            self.assertEqual(load.call_count, 2)
            self.assertFalse(value["used_in_distance"])
            self.assertEqual(value["measurements"][1]["query_frame"], 1)
            self.assertAlmostEqual(value["measurements"][0]["throwing_elbow"]["query_deg"], 90)
            self.assertEqual(value["source_refs"]["query_keypoints"], self.query_ref)
            value["measurements"][0]["throwing_elbow"]["query_deg"] = 123
            second = self.evidence()
            self.assertEqual(load.call_count, 2)
            self.assertAlmostEqual(second["measurements"][0]["throwing_elbow"]["query_deg"], 90)
        self.assertEqual({path: path.read_bytes() for path in paths}, original)

    def test_ghost_skeleton_is_built_from_the_same_bound_points_and_moved_to_the_payload(self):
        payload = {"angle_evidence": self.evidence()}
        server._split_overlay(payload)
        self.assertNotIn("skeleton_overlay", payload["angle_evidence"])
        overlay = payload["skeleton_overlay"]
        self.assertEqual(overlay["schema_version"], "skeleton-overlay-v1")
        self.assertFalse(overlay["used_in_distance"])
        self.assertEqual([[p["query_frame"], p["reference_frame"]] for p in overlay["pairs"]], self.pairs)
        self.assertEqual(overlay["pairs"][0]["query"]["RIGHT_ELBOW"], [20, 10])
        server._split_overlay({"angle_evidence": None})

    def test_cached_angles_are_not_served_after_source_tampering(self):
        self.assertIsNotNone(self.evidence())
        self.query_path.write_text("changed", encoding="utf-8")
        self.assertIsNone(self.evidence())

    def test_reference_must_be_in_fixed_catalog_and_missing_optional_data_stays_absent(self):
        self.manager.reference_catalog["closure_refs"] = []
        self.assertIsNone(self.evidence())
        self.manager.reference_catalog["closure_refs"] = [self.reference_ref]
        self.item["result_refs"] = []
        self.assertIsNone(self.evidence())

    def test_bound_native_rows_reject_wrong_identity_timing_order_and_truncation(self):
        changed = []
        for key, value in (("source_video_sha256", "f" * 64), ("pitch_id", "other"),
                           ("frame_index", 8), ("timestamp_ms", 150), ("topology", "mediapipe_33")):
            rows = deepcopy(self.query_rows)
            rows[1][key] = value
            changed.append(rows)
        changed.append(self.query_rows[:1])
        changed.append([None])
        for rows in changed:
            with self.subTest(rows=rows):
                self.write_rows(self.query_path, rows)
                with self.assertRaises(ValueError):
                    server._angle_frames(self.query_path, source_sha=self.query_video_ref["sha256"],
                                         pitch_id="query-id", frame_count=2, fps_fraction="30/1")


if __name__ == "__main__":
    unittest.main()
