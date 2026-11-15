"""Synthetic cases for the isolated grayscale ball-flight detector."""
from fractions import Fraction
import unittest

import cv2
import numpy as np

from scripts.g1_ball_flight_detector import detect


BOX = (20, 10, 100, 110)
WRISTS = {"RIGHT": (52, 55)}


def scene(sequence, wrists=WRISTS):
    for points in sequence:
        img = np.zeros((120, 180), np.uint8)
        for point in points:
            cv2.circle(img, point, 3, 230, thickness=-1)
        yield img, BOX, wrists


class BallFlightDetectorTests(unittest.TestCase):
    def test_gives_first_visible_frame_and_position_for_outbound_ball(self):
        sequence = [[], [(61, 55)], [(75, 55)], [(90, 55)], [(103, 55)]]
        result = detect(scene(sequence), Fraction(30))
        self.assertEqual(result["status"], "outbound")
        self.assertEqual(result["first_visible_frame"], 1)
        self.assertEqual(result["track_frames"], [1, 2, 3, 4])
        self.assertEqual(result["track_xy_px"], [[61, 55], [75, 55], [90, 55], [103, 55]])

    def test_incoming_ball_passing_wrist_does_not_count_as_outbound(self):
        sequence = [[], [(92, 55)], [(76, 55)], [(61, 55)], [(52, 55)],
                    [(43, 55)], [(32, 55)], [(21, 55)]]
        self.assertEqual(detect(scene(sequence), 30)["status"], "unknown")

    def test_repeated_frames_do_not_fill_track(self):
        sequence = [[], [(61, 55)], [(61, 55)], [(61, 55)], [(72, 55)]]
        result = detect(scene(sequence), 30)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["duplicate_frames"], 2)

    def test_single_repeat_preserves_original_frame_indices(self):
        sequence = [[], [(61, 55)], [(61, 55)], [(76, 55)], [(85, 55)]]
        result = detect(scene(sequence), Fraction(30000, 1001))
        self.assertEqual(result["status"], "outbound")
        self.assertEqual(result["track_frames"], [1, 3, 4])

    def test_absent_wrist_remains_unknown(self):
        sequence = [[], [(61, 55)], [(75, 55)], [(90, 55)]]
        result = detect(scene(sequence, {}), 30)
        self.assertEqual(result["reason_codes"], ["missing_wrist"])
        self.assertEqual(result["missing_wrist_frames"], 4)

    def test_large_bright_arm_or_caption_is_not_a_ball(self):
        def wide_regions():
            for offset in (0, 15, 30, 45):
                img = np.zeros((120, 180), np.uint8)
                cv2.rectangle(img, (45 + offset, 52), (59 + offset, 63), 220, -1)
                yield img, BOX, WRISTS

        self.assertEqual(detect(wide_regions(), 30)["status"], "unknown")

    def test_distinct_outbound_tracks_remain_ambiguous(self):
        sequence = [[], [(52, 55 + 10), (52, 55 - 10)],
                    [(52, 55 + 20), (52, 55 - 20)], [(52, 55 + 35), (52, 55 - 35)]]
        result = detect(scene(sequence), 30)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["reason_codes"], ["ambiguous_outbound_tracks"])

    def test_new_view_has_no_previous_frame_or_candidate_context(self):
        sequence = [[], [(61, 55)], [(75, 55)], [(90, 55)]]
        self.assertEqual(detect(scene(sequence), 30)["status"], "outbound")
        for truncated in (sequence[1:], sequence[:-1]):
            result = detect(scene(truncated), 30)
            self.assertEqual(result["status"], "unknown")
            self.assertEqual(result["processed_frames"], 3)

    def test_blob_cap_does_not_silently_rank_candidates(self):
        points = [(x, y) for x in range(30, 84, 8) for y in range(31, 85, 8)]
        result = detect(scene([[], points, [], []]), 30)
        self.assertEqual(result["reason_codes"], ["too_many_blob_candidates"])
        self.assertEqual(result["processed_frames"], 4)
