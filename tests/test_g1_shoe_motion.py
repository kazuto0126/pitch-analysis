"""Synthetic source image tests for the offline G1 shoe trial."""

from dataclasses import replace
from fractions import Fraction
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from scripts.g1_shoe_motion import FrameGeometry, extract_speed_rows, frame_geometry, pair_speed
from pitch_analysis.native_pose_io import read_json, write_json


def scene(shoe_shift=0):
    rng = np.random.default_rng(13)
    before = rng.integers(40, 216, (220, 360), dtype=np.uint8)
    shape = (27, 27)
    shoe = rng.integers(0, 256, shape, dtype=np.uint8)
    before[145:172, 121:148] = shoe
    matrix = np.float32([[1, 0, 2], [0, 1, -1]])
    after = cv2.warpAffine(before, matrix, (360, 220), borderMode=cv2.BORDER_REFLECT)
    if shoe_shift:
        after[145:171, 123:150] = 128
        after[144:171, 123 + shoe_shift:150 + shoe_shift] = shoe
    earlier = FrameGeometry(((134, 158), (191, 158)), 76, (99, 64, 212, 174))
    later = FrameGeometry(((136 + shoe_shift, 157), (193, 157)), 76, (101, 63, 214, 173))
    return before, after, earlier, later


class ShoeMotionTests(unittest.TestCase):
    def test_background_translation_is_removed_for_both_shoes(self):
        speeds, reasons = pair_speed(*scene(), Fraction(30))
        self.assertEqual(reasons, ("tracked", "tracked"))
        self.assertTrue(all(value < 0.03 for value in speeds))

    def test_shoe_movement_remains_after_background_translation(self):
        speeds, reasons = pair_speed(*scene(shoe_shift=5), Fraction(30))
        self.assertEqual(reasons, ("tracked", "tracked"))
        self.assertAlmostEqual(speeds[0], 5 * 30 / 76, delta=0.15)
        self.assertLess(speeds[1], 0.03)

    def test_missing_or_off_target_shoe_is_not_zero_motion(self):
        before, after, earlier, later = scene()
        speeds, reasons = pair_speed(before, after, earlier, replace(later, ankles=(None, (300, 157))), Fraction(30))
        self.assertEqual(speeds, (None, None))
        self.assertEqual(reasons, ("ankle_unavailable", "insufficient_verified_shoe_tracks"))

    def test_missing_background_or_texture_remains_missing(self):
        before, after, earlier, later = scene()
        box = (0, 0, 360, 220)
        speeds, reasons = pair_speed(before, after, replace(earlier, person_box=box),
                                     replace(later, person_box=box), Fraction(30))
        self.assertEqual(speeds, (None, None))
        self.assertEqual(reasons, ("insufficient_background_corners",) * 2)
        blank = np.zeros_like(before)
        speeds, reasons = pair_speed(blank, blank, earlier, later, Fraction(30))
        self.assertEqual(speeds, (None, None))
        self.assertEqual(reasons, ("insufficient_shoe_corners",) * 2)

    def test_raw_ankle_and_finite_in_bounds_points_are_required(self):
        def point(name, x, y, state="model_observed"):
            return {"name": name, "x_px": x, "y_px": y, "coordinate_state": state}

        row = {
            "image_size": {"width": 360, "height": 220},
            "model_selection": {},
            "input_geometry": {"sdk_geometry": {"person_bbox_xyxy_px": [99, 64, 212, 174]}},
            "landmarks": [
                point("LEFT_SHOULDER", 110, 70), point("RIGHT_SHOULDER", 130, 70),
                point("LEFT_HIP", 110, 110), point("RIGHT_HIP", 130, 110),
                point("LEFT_ANKLE", 120, 158, "interpolated"),
                point("RIGHT_ANKLE", 360, 158),
            ],
        }
        self.assertEqual(frame_geometry(row), FrameGeometry((None, None), 40, (99, 64, 212, 174)))
        row["landmarks"][-1]["x_px"] = float("nan")
        self.assertEqual(frame_geometry(row).ankles, (None, None))

    def test_stream_checks_each_decoded_frame_binding_and_stays_adjacent(self):
        before, after, earlier, later = scene()
        decoded = [cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR) for frame in (before, after)]
        records = [{"frame_index": i, "source_video_sha256": "same-source",
                    "decoded_bgr_sha256": hashlib.sha256(image).hexdigest()}
                   for i, image in enumerate(decoded)]
        reader = Mock()
        reader.isOpened.return_value = True
        reader.get.side_effect = (2, 1, 2)
        reader.read.side_effect = [(True, image) for image in decoded]
        checkpoint = Mock()
        with patch("scripts.g1_shoe_motion.cv2.VideoCapture", return_value=reader), patch(
            "scripts.g1_shoe_motion.frame_geometry", side_effect=[earlier, later]
        ):
            speeds, summary = extract_speed_rows(Path("synthetic.mp4"), records, Fraction(30), checkpoint=checkpoint)
        self.assertEqual(speeds[0], (None, None))
        self.assertEqual(summary["evaluated_pairs"], 1)
        self.assertEqual(summary["tracked_pairs_by_side"], {"LEFT": 1, "RIGHT": 1})
        with TemporaryDirectory() as directory:
            report = Path(directory) / "shoe_motion.json"
            write_json(report, summary)
            self.assertEqual(read_json(report)["reasons_by_frame"], [
                ["no_previous_frame", "no_previous_frame"],
                ["tracked", "tracked"],
            ])
        self.assertEqual(checkpoint.call_count, 3)
        self.assertEqual(reader.read.call_count, 2)
        reader.release.assert_called_once()

        reader.reset_mock()
        reader.get.side_effect = (2, 1)
        reader.read.side_effect = [(True, decoded[1])]
        with patch("scripts.g1_shoe_motion.cv2.VideoCapture", return_value=reader):
            with self.assertRaisesRegex(ValueError, "at 0"):
                extract_speed_rows(Path("synthetic.mp4"), records, Fraction(30), checkpoint=Mock())
        reader.release.assert_called_once()
