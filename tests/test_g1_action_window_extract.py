import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from scripts.g1_action_window_extract import extract_source, pitcher_crop


class ActionWindowExtractionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.video = self.base / "sample.mp4"
        writer = cv2.VideoWriter(str(self.video), cv2.VideoWriter_fourcc(*"mp4v"), 15, (48, 32))
        self.assertTrue(writer.isOpened())
        try:
            for index in range(22):
                writer.write(np.full((32, 48, 3), (index * 4, 70, 115), np.uint8))
        finally:
            writer.release()
        self.video_sha = hashlib.sha256(self.video.read_bytes()).hexdigest()
        reader = cv2.VideoCapture(str(self.video), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
        self.rows = []
        try:
            for i in range(22):
                ok, bgr = reader.read()
                self.assertTrue(ok)
                self.rows.append({"frame_index": i, "source_video_sha256": self.video_sha,
                                  "decoded_bgr_sha256": hashlib.sha256(bgr).hexdigest(),
                                  "image_size": {"width": 48, "height": 32},
                                  "input_geometry": {"sdk_geometry": {"person_bbox_xyxy_px": [0, 0, 48, 32]}}})
        finally:
            reader.release()

    def case(self):
        pose = self.base / "pose.jsonl"
        pose.write_text("".join(json.dumps(row) + "\n" for row in self.rows), encoding="utf-8")
        return {
            "frame_count": 22, "fps": "15", "video": {"path": str(self.video), "sha256": self.video_sha},
            "pose": {"path": str(pose), "sha256": hashlib.sha256(pose.read_bytes()).hexdigest()},
            "views": {"complete": (0, 21), "head_cut": (3, 21), "tail_cut": (0, 15)},
        }

    def test_one_video_scan_reuses_only_identical_ordered_windows_and_owns_results(self):
        emb = np.empty(512, dtype=np.float32)
        logits = np.empty(400, dtype=np.float32)
        enc = Mock()
        dec = Mock()

        def encode(image):
            self.assertEqual(image.shape, (224, 224, 3))
            self.assertEqual(image.dtype, np.uint8)
            emb.fill(enc.call_count - 1)
            return emb

        def decode(sequence):
            self.assertEqual(sequence.shape, (16, 512))
            np.testing.assert_equal(sequence[:, 0], sequence[0, 0] + np.arange(16))
            logits.fill(sequence[0, 0])
            return logits

        enc.side_effect, dec.side_effect = encode, decode
        with patch("scripts.g1_action_window_extract.cv2.VideoCapture", wraps=cv2.VideoCapture) as opened:
            result, counts = extract_source(self.case(), enc, dec)
        self.assertEqual(opened.call_count, 1)
        self.assertEqual((enc.call_count, dec.call_count), (22, 3))
        self.assertEqual(counts, {"decoded_source_frames": 22, "sampled_source_frames": 22,
                                  "encoded_frames": 22, "missing_box_frames": [], "logical_windows": 6,
                                  "unique_windows": 3, "decoded_windows": 3, "missing_windows": 0})
        self.assertEqual([(a, b, v[0]) for a, b, v in result["complete"]],
                         [(0, 15, 0), (3, 18, 3), (6, 21, 6)])
        self.assertEqual([r[0] for r in result["head_cut"]], [3, 6])
        self.assertEqual([r[0] for r in result["tail_cut"]], [0])

    def test_missing_crop_propagates_only_into_containing_windows(self):
        self.rows[2]["input_geometry"] = None
        enc = Mock(return_value=np.ones(512))
        dec = Mock(return_value=np.ones(400))
        result, counts = extract_source(self.case(), enc, dec)
        self.assertEqual((enc.call_count, dec.call_count), (21, 2))
        self.assertEqual(counts["missing_box_frames"], [2])
        self.assertEqual(counts["missing_windows"], 1)
        self.assertIsNone(result["tail_cut"][0][2])
        self.assertIsNotNone(result["head_cut"][0][2])

    def test_fails_on_decoded_pixel_mismatch_before_first_feature_call(self):
        self.rows[0]["decoded_bgr_sha256"] = "0" * 64
        enc, dec = Mock(), Mock()
        with self.assertRaisesRegex(ValueError, "Decoded BGR"):
            extract_source(self.case(), enc, dec)
        enc.assert_not_called()
        dec.assert_not_called()

    def test_source_binding_and_frame_index_checked(self):
        for key, value in [("source_video_sha256", "wrong"), ("frame_index", 1)]:
            with self.subTest(key=key), patch.dict(self.rows[0], {key: value}):
                with self.assertRaisesRegex(ValueError, "Pose source or frame index"):
                    extract_source(self.case(), Mock(), Mock())


class PitcherCropTests(unittest.TestCase):
    def test_preserves_bgr_margins_and_black_letterbox(self):
        source = np.full((200, 300, 3), (17, 61, 211), np.uint8)
        source[50:150, 100:200, :] = (40, 90, 170)
        patch_image = pitcher_crop(source, [100, 50, 200, 150])
        np.testing.assert_equal(patch_image[0, 0], (17, 61, 211))
        np.testing.assert_equal(patch_image[112, 112], (40, 90, 170))
        cropped = pitcher_crop(source, [-10, 0, 350, 200])
        np.testing.assert_equal(cropped[0, 112], (0, 0, 0))
        np.testing.assert_equal(cropped[112, 112], (40, 90, 170))

    def test_invalid_box_is_missing(self):
        image = np.zeros((32, 32, 3), np.uint8)
        for box in [None, [], [0, 0, 0, 5], [0, 0, float("nan"), 2], [40, 40, 45, 45]]:
            with self.subTest(box=box):
                self.assertIsNone(pitcher_crop(image, box))
