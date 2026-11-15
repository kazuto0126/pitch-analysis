"""Verify scoring of a full view, a reset crop and an incoming control."""

import unittest

from scripts.run_g1_ball_flight_trial import score


class BallFlightTrialScoringTests(unittest.TestCase):
    def setUp(self):
        self.inputs = {"sources": {"test": {"frame_count": 20}},
                       "views": [{"id": "full", "source": "test", "span": [0, 19]},
                                 {"id": "cut", "source": "test", "span": [3, 12]}]}
        self.scoring = {"targets": {"test": {"visible_band": [6, 8], "release": [4, 5],
                                             "non_outbound_bands": [[13, 17]]}}}

    @staticmethod
    def row(count, frames):
        return {"scanned_frames": count, "scan_seconds": 0.01,
                "detection": {"status": "outbound", "reason_codes": [], "track_frames": frames,
                              "first_visible_frame": frames[0]}}

    def test_crop_frame_origin_is_restored_only_at_scoring(self):
        result = score(self.inputs, self.scoring, {"full": self.row(20, [6, 7, 8]), "cut": self.row(10, [4, 5, 6])})
        self.assertEqual(result["views"][0]["signed_offset_from_release_interval_frames"], 1)
        self.assertEqual(result["views"][1]["trajectory_source_frames"], [7, 8, 9])
        self.assertEqual(result["consistent_cuts"], 1)

    def test_incoming_control_fails_original_and_cannot_confirm_crop(self):
        result = score(self.inputs, self.scoring, {"full": self.row(20, [13, 14, 15]), "cut": self.row(10, [4, 5, 6])})
        self.assertEqual(result["views"][0]["false_control_bands"], [[13, 17]])
        self.assertEqual(result["wrong_views"], 1)
        self.assertEqual(result["consistent_cuts"], 0)
        self.assertFalse(result["passed"])
