"""Comparison copies retain source geometry, missing data and raw denominators."""
from copy import deepcopy
from fractions import Fraction
import unittest

import test_native_pose_contract as fixtures

from pitch_analysis.analysis.native_similarity import POLICY, build_native_features


BASE = {
    "LEFT_SHOULDER": (-20., -100.), "RIGHT_SHOULDER": (20., -100.),
    "LEFT_ELBOW": (-35., -60.), "RIGHT_ELBOW": (35., -60.),
    "LEFT_WRIST": (-45., -25.), "RIGHT_WRIST": (45., -25.),
    "LEFT_HIP": (-10., 0.), "RIGHT_HIP": (10., 0.),
    "LEFT_KNEE": (-12., 70.), "RIGHT_KNEE": (12., 70.),
    "LEFT_ANKLE": (-16., 130.), "RIGHT_ANKLE": (16., 130.),
}


def frames(count=5, fps="30/1"):
    rate = Fraction(fps)
    result = []
    for index in range(count):
        row = fixtures.make_frame(index=index)
        row["timestamp_ms"] = float(Fraction(index * 1000) / rate)
        for point in row["landmarks"]:
            if point["name"] in BASE:
                point["x_px"], point["y_px"] = BASE[point["name"]]
        result.append(row)
    return result


def point(row, name):
    return next(item for item in row["landmarks"] if item["name"] == name)


def missing(row, *names):
    for name in names:
        point(row, name).update(x_px=None, y_px=None, coordinate_state="missing",
                                missing_reason="fixture_occlusion")


def build(rows, fps="30/1", *, start=0, end=None, side="RIGHT"):
    return build_native_features(rows, fps_fraction=fps, throwing_side=side,
                                 window={"start_frame": start,
                                         "end_frame": len(rows) - 1 if end is None else end,
                                         "end_inclusive": True})


class NativeSimilarityFeatureTests(unittest.TestCase):
    def test_known_geometry_uses_hip_origin_and_one_torso_length_scale(self):
        result = build(frames())
        self.assertEqual(result["status"], "features_prepared")
        self.assertEqual(result["torso_scale_px"], 100.)
        self.assertEqual(result["samples"][0]["groups"]["shoulder"], [[-.2, -1.], [.2, -1.]])
        self.assertEqual(result["samples"][0]["groups"]["hip"], [[-.1, 0.], [.1, 0.]])
        self.assertEqual(result["window"]["raw_frame_count"], 5)

    def test_per_frame_translation_and_uniform_scale_preserve_features(self):
        original = frames()
        changed = deepcopy(original)
        for index, row in enumerate(changed):
            for item in row["landmarks"]:
                item["x_px"] = item["x_px"] * 3 + index * 17 - 73
                item["y_px"] = item["y_px"] * 3 - index * 9 + 141
        first, second = build(original), build(changed)
        self.assertEqual(second["torso_scale_px"], 300.)
        self.assertEqual([s["groups"] for s in first["samples"]],
                         [s["groups"] for s in second["samples"]])

    def test_rotation_and_mirror_are_not_silently_removed(self):
        original = frames()
        rotated, mirrored = deepcopy(original), deepcopy(original)
        for row in rotated:
            for item in row["landmarks"]:
                item["x_px"], item["y_px"] = -item["y_px"], item["x_px"]
        for row in mirrored:
            for item in row["landmarks"]:
                item["x_px"] *= -1
        base = build(original)["samples"][0]["groups"]
        rotation = build(rotated)["samples"][0]["groups"]
        mirror = build(mirrored)["samples"][0]["groups"]
        self.assertEqual(rotation["shoulder"], [[1., -.2], [1., .2]])
        self.assertEqual(mirror["shoulder"], [[.2, -1.], [-.2, -1.]])
        self.assertNotEqual(base, rotation)
        self.assertNotEqual(base, mirror)

    def test_fractional_fps_keeps_source_time_and_sampling_error(self):
        rows = frames(15, "60000/1001")
        result = build(rows, "60000/1001")
        self.assertEqual(result["fps_fraction"], "60000/1001")
        self.assertEqual([s["source_frame_index"] for s in result["samples"]], list(range(0, 15, 2)))
        last = result["samples"][-1]
        self.assertEqual(last["timestamp_seconds_fraction"], str(Fraction(14 * 1001, 60000)))
        self.assertEqual(last["target_timestamp_seconds_fraction"], str(Fraction(7, 30)))
        self.assertAlmostEqual(last["sampling_error_seconds"], float(Fraction(7, 30000)))
        self.assertEqual(result["unique_sampled_source_frames"], 8)

    def test_exact_half_frame_tie_chooses_earlier_original_frame(self):
        result = build(frames(3, "15/1"), "15/1")
        self.assertEqual([s["source_frame_index"] for s in result["samples"]], [0, 0, 1, 1, 2])
        self.assertAlmostEqual(result["samples"][1]["sampling_error_seconds"], -1 / 30)

    def test_twenty_four_fps_duplicates_do_not_inflate_raw_coverage(self):
        rows = frames(5, "24/1")
        missing(rows[2], "LEFT_WRIST")
        result = build(rows, "24/1")
        self.assertEqual([s["source_frame_index"] for s in result["samples"]], [0, 1, 2, 2, 3, 4])
        self.assertEqual((result["sample_count"], result["unique_sampled_source_frames"]), (6, 5))
        wrist = result["groups"]["wrist"]
        self.assertEqual((wrist["normalized_raw_frames"], wrist["raw_frame_denominator"]), (4, 5))
        self.assertEqual(wrist["normalized_coverage"], .8)
        self.assertTrue(wrist["eligible"])
        self.assertIsNone(result["samples"][2]["groups"]["wrist"])
        self.assertIsNone(result["samples"][3]["groups"]["wrist"])
        # Two comparison copies of one original remain isolated dictionaries.
        result["samples"][2]["groups"]["elbow"][0][0] = 999.
        self.assertEqual(result["samples"][3]["groups"]["elbow"][0][0], -.35)

    def test_missing_hip_center_masks_groups_without_inventing_coordinates(self):
        rows = frames()
        missing(rows[2], "LEFT_HIP")
        result = build(rows)
        self.assertEqual(result["groups"]["wrist"]["coordinate_coverage"], 1.)
        self.assertEqual(result["groups"]["wrist"]["normalized_coverage"], .8)
        self.assertTrue(all(value is None for value in result["samples"][2]["groups"].values()))
        self.assertEqual(result["torso_scale_source_frames"], 4)
        missing(rows[3], "RIGHT_HIP")
        insufficient = build(rows)
        self.assertEqual(insufficient["status"], "insufficient_evidence")
        self.assertEqual(insufficient["reason_codes"], ["insufficient_group_coverage"])
        self.assertTrue(all(not item["eligible"] for item in insufficient["groups"].values()))

    def test_one_missing_point_keeps_the_bilateral_group_missing(self):
        rows = frames()
        missing(rows[1], "RIGHT_ELBOW")
        result = build(rows)
        self.assertIsNone(result["samples"][1]["groups"]["elbow"])
        self.assertEqual(result["samples"][0]["groups"]["elbow"], [[-.35, -.6], [.35, -.6]])
        self.assertEqual(result["samples"][2]["groups"]["elbow"], [[-.35, -.6], [.35, -.6]])
        self.assertEqual(result["interpolated_coordinates"], 0)

    def test_coverage_requires_core_groups_and_an_arm_group(self):
        rows = frames()
        for row in rows:
            missing(row, "LEFT_WRIST", "LEFT_ANKLE")
        result = build(rows)
        self.assertEqual(result["status"], "features_prepared")
        self.assertEqual(result["eligible_groups"], ["shoulder", "elbow", "hip", "knee"])
        for row in rows:
            missing(row, "LEFT_ELBOW")
        self.assertEqual(build(rows)["status"], "insufficient_evidence")
        no_arm = frames()
        for row in no_arm:
            missing(row, "LEFT_ELBOW", "LEFT_WRIST")
        result = build(no_arm)
        self.assertEqual(len(result["eligible_groups"]), 4)
        self.assertEqual(result["status"], "insufficient_evidence")

    def test_window_coverage_and_samples_use_original_inclusive_indices(self):
        rows = frames(10)
        for index, row in enumerate(rows):
            point(row, "LEFT_WRIST")["x_px"] += index * 2
            if index < 5:
                missing(row, "RIGHT_WRIST")
        result = build(rows, start=5, end=9)
        self.assertEqual(result["groups"]["wrist"]["normalized_coverage"], 1.)
        self.assertEqual(result["groups"]["wrist"]["raw_frame_denominator"], 5)
        self.assertEqual([s["source_frame_index"] for s in result["samples"]], [5, 6, 7, 8, 9])
        self.assertEqual([s["sample_index"] for s in result["samples"]], [0, 1, 2, 3, 4])
        self.assertEqual(result["samples"][0]["groups"]["wrist"][0][0], -.35)
        self.assertEqual(result["samples"][0]["timestamp_seconds_fraction"], "1/6")
        self.assertAlmostEqual(result["window"]["duration_seconds"], 4 / 30)

    def test_scale_uses_complete_clip_median_not_window_specific_rescaling(self):
        rows = frames()
        for row, length in zip(rows, [100., 100., 100., 200., 300.]):
            for side in ("LEFT", "RIGHT"):
                point(row, side + "_SHOULDER")["y_px"] = -length
        result = build(rows, start=3, end=4)
        self.assertEqual(result["torso_scale_px"], 100.)
        self.assertEqual(result["torso_scale_source_frames"], 5)
        self.assertEqual(result["samples"][0]["groups"]["shoulder"][0][1], -2.)
        missing(rows[0], "LEFT_SHOULDER")
        result = build(rows, start=3, end=4)
        self.assertEqual(result["torso_scale_px"], 150.)
        self.assertEqual(result["torso_scale_source_frames"], 4)

    def test_zero_torso_scale_returns_insufficiency_with_no_fabricated_samples(self):
        rows = frames()
        for row in rows:
            for side in ("LEFT", "RIGHT"):
                point(row, side + "_SHOULDER")["y_px"] = 0.
        result = build(rows)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["reason_codes"], ["insufficient_body_scale"])
        self.assertIsNone(result["torso_scale_px"])
        self.assertEqual(result["samples"], [])
        self.assertEqual(result["sample_count"], 0)

    def test_input_and_global_policy_are_unchanged_and_outputs_remain_uncalibrated(self):
        rows = frames()
        before = deepcopy(rows)
        result = build(rows, side="LEFT")
        self.assertEqual(rows, before)
        self.assertEqual(result["throwing_side"], "LEFT")
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertIsNone(result["usable_for_analysis"])
        self.assertEqual(result["new_inference_calls"], 0)
        result["policy"]["required_groups"][0] = "changed"
        result["samples"][0]["groups"]["hip"][0][0] = 99.
        self.assertEqual(POLICY["required_groups"], ["shoulder", "hip", "knee"])
        self.assertEqual(build(rows)["samples"][0]["groups"]["hip"][0][0], -.1)
        self.assertEqual(rows, before)

    def test_invalid_timebase_hand_or_window_is_not_silent_insufficiency(self):
        rows = frames()
        for fps in (True, 30, "0/1", "-1", "1/0", "bad", "inf"):
            with self.subTest(fps=fps), self.assertRaises(ValueError):
                build(rows, fps)
        for side in (None, "BOTH", False):
            with self.subTest(side=side), self.assertRaises(ValueError):
                build(rows, side=side)
        for window in ({}, {"start_frame": 0, "end_frame": 4, "end_inclusive": False},
                       {"start_frame": True, "end_frame": 4, "end_inclusive": True},
                       {"start_frame": -1, "end_frame": 4, "end_inclusive": True},
                       {"start_frame": 1, "end_frame": 5, "end_inclusive": True},
                       {"start_frame": 3, "end_frame": 2, "end_inclusive": True}):
            with self.subTest(window=window), self.assertRaises(ValueError):
                build_native_features(rows, fps_fraction="30/1", throwing_side="RIGHT", window=window)
        with self.assertRaises(ValueError):
            build([])

    def test_source_identity_native_schema_and_exact_timeline_are_validated(self):
        changes = [("pitch_id", "different"), ("backend", "different"),
                   ("source_video_sha256", "f" * 64), ("frame_index", 0),
                   ("timestamp_ms", 33.4), ("image_size", {"width": 101, "height": 200})]
        for field, value in changes:
            rows = frames()
            rows[1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                build(rows)
        with self.assertRaises(ValueError):
            build([fixtures.make_frame("mediapipe_33", index=0)])
        for field in ("x_px", "native_score"):
            rows = frames()
            point(rows[1], "LEFT_WRIST")[field] = float("nan")
            with self.subTest(field=field), self.assertRaises(ValueError):
                build(rows)

    def test_finite_raw_projections_are_not_score_gated_or_clipped_to_image(self):
        rows = frames()
        for row in rows:
            for item in row["landmarks"]:
                item["native_score"] = .00001
            point(row, "LEFT_WRIST").update(x_px=-200., y_px=1000.)
        result = build(rows)
        self.assertEqual(result["groups"]["wrist"]["normalized_coverage"], 1.)
        self.assertEqual(result["samples"][0]["groups"]["wrist"][0], [-2., 10.])
        self.assertEqual(result["status"], "features_prepared")
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertTrue(all(item["native_score"] == .00001 for row in rows for item in row["landmarks"]))


if __name__ == "__main__":
    unittest.main()
