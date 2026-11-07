"""Completeness views retain time, raw coverage and source isolation."""
from copy import deepcopy
from fractions import Fraction
import unittest

from pitch_analysis.query.completeness_inputs import build_completeness_features
from test_query_motion import native_motion, missing


class CompletenessInputTests(unittest.TestCase):
    def test_fractional_view_keeps_original_time_without_mutating_source(self):
        frames = native_motion(fps="60000/1001", seconds=1)
        before = deepcopy(frames)
        result = build_completeness_features(
            frames, fps_fraction="60000/1001", throwing_side="RIGHT",
            window={"start_frame": 17, "end_frame": 48, "end_inclusive": True})
        self.assertEqual(frames, before)
        self.assertEqual(result["samples"][0]["source_frame_index"], 17)
        self.assertEqual(Fraction(result["samples"][0]["timestamp_seconds_fraction"]),
                         Fraction(17 * 1001, 60000))
        self.assertEqual([r["source_frame_index"] for r in result["raw_group_availability"]],
                         list(range(17, 49)))
        self.assertEqual(result["original_frame_count"], len(frames))
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertIsNone(result["usable_for_analysis"])

    def test_unsampled_bad_frame_is_still_in_raw_denominator(self):
        frames = native_motion(fps="60", seconds=1)
        missing(frames[1], ["LEFT_KNEE"])
        result = build_completeness_features(frames, fps_fraction="60", throwing_side="RIGHT")
        self.assertNotIn(1, [s["source_frame_index"] for s in result["samples"]])
        self.assertNotIn("knee", result["raw_group_availability"][1]["groups"])
        self.assertEqual(len(result["raw_group_availability"]), 60)
        self.assertEqual(result["groups"]["knee"]["normalized_raw_frames"], 59)

    def test_no_hip_center_means_no_normalized_group(self):
        frames = native_motion(seconds=1)
        missing(frames[4], ["LEFT_HIP"])
        result = build_completeness_features(frames, fps_fraction="30", throwing_side="LEFT")
        self.assertEqual(result["raw_group_availability"][4]["groups"], [])

    def test_outside_view_cannot_supply_normalization_scale(self):
        frames = native_motion(seconds=1)
        window = {"start_frame": 10, "end_frame": 19, "end_inclusive": True}
        first = build_completeness_features(frames, fps_fraction="30", throwing_side="RIGHT", window=window)
        for index, frame in enumerate(frames):
            if index < 10 or index > 19:
                for point in frame["landmarks"]:
                    if point["name"].endswith("SHOULDER"):
                        point["y_px"] -= 500
        second = build_completeness_features(frames, fps_fraction="30", throwing_side="RIGHT", window=window)
        self.assertEqual(first, second)

    def test_view_rejects_bad_bounds_and_mixed_original_timeline(self):
        frames = native_motion(seconds=1)
        for bounds in [(True, 4), (-1, 4), (5, 4), (0, 30)]:
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                build_completeness_features(
                    frames, fps_fraction="30", throwing_side="RIGHT",
                    window={"start_frame": bounds[0], "end_frame": bounds[1], "end_inclusive": True})
        frames[-1]["frame_index"] -= 1
        with self.assertRaises(ValueError):
            build_completeness_features(frames, fps_fraction="30", throwing_side="RIGHT")


if __name__ == "__main__":
    unittest.main()
