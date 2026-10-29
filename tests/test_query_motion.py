"""Motion evidence cannot substitute metadata, guessed events or filled points."""
from copy import deepcopy
from fractions import Fraction
import math
import unittest

from pitch_analysis.native_pose import TOPOLOGIES
from pitch_analysis.query.motion import POLICY, assess_query_motion


def native_motion(*, fps="30", seconds=4, intervals=((1, 2),), left=5., right=60.,
                  translation=(0., 0.), scale=1.):
    rate = Fraction(fps)
    count = math.ceil(rate * seconds)
    bases = {
        "LEFT_SHOULDER": (-15., -50.), "RIGHT_SHOULDER": (15., -50.),
        "LEFT_HIP": (-10., 0.), "RIGHT_HIP": (10., 0.),
        "LEFT_ELBOW": (-25., -30.), "RIGHT_ELBOW": (25., -30.),
        "LEFT_WRIST": (-30., -10.), "RIGHT_WRIST": (30., -10.),
        "LEFT_KNEE": (-15., 40.), "RIGHT_KNEE": (15., 40.),
        "LEFT_ANKLE": (-20., 80.), "RIGHT_ANKLE": (20., 80.),
    }
    amplitudes = {"LEFT_WRIST": left, "RIGHT_WRIST": right,
                  "LEFT_ELBOW": left * .6, "RIGHT_ELBOW": right * .6,
                  "LEFT_KNEE": 20., "RIGHT_KNEE": 10.,
                  "LEFT_ANKLE": 15., "RIGHT_ANKLE": 8.}
    rows = []
    for index in range(count):
        time = float(Fraction(index, 1) / rate)
        value = 0.
        for start, end in intervals:
            if start <= time <= end:
                value += 1 - abs((time - start) / (end - start) * 2 - 1)
        points = []
        for number, name in enumerate(TOPOLOGIES["coco_17"]["names"]):
            x, y = bases.get(name, (0., -70.))
            points.append({
                "name": name, "index": number,
                "x_px": 400. + translation[0] + scale * (x + amplitudes.get(name, 0.) * value),
                "y_px": 400. + translation[1] + scale * y,
                "z": None, "visibility": None, "presence": None, "native_score": .9,
                "coordinate_state": "model_observed", "missing_reason": None,
                "source_record": None,
            })
        rows.append({
            "schema_version": "native-keypoints-v1", "pitch_id": "q_fixture",
            "backend": "rtmpose_live_onnx", "topology": "coco_17", "frame_index": index,
            "timestamp_ms": float(Fraction(index * 1000, 1) / rate),
            "source_video_sha256": "a" * 64, "decoded_bgr_sha256": "b" * 64,
            "image_size": {"width": 1000, "height": 1000},
            "coordinate_space": "original_image_pixels_xy", "quality_status": "not_calibrated",
            "usable_for_analysis": None,
            "input_geometry": {"input_mode": "roi_affine", "roi_xywh": [0, 0, 1000, 1000],
                               "affine_src_to_input": [[1, 0, 0], [0, 1, 0]],
                               "affine_input_to_src": [[1, 0, 0], [0, 1, 0]], "sdk_geometry": {}},
            "model_selection": {"source": "automatic_query"}, "landmarks": points,
        })
    return rows


def missing(frame, names):
    for point in frame["landmarks"]:
        if point["name"] in names:
            point.update(x_px=None, y_px=None, coordinate_state="missing", missing_reason="test_missing")


class AutomaticQueryMotionTests(unittest.TestCase):
    def assess(self, rows, fps="30"):
        return assess_query_motion(rows, fps_fraction=fps)

    def test_right_activity_keeps_unknown_reliability_and_no_precise_events(self):
        rows = native_motion()
        before = deepcopy(rows)
        result = self.assess(rows)
        self.assertEqual(result["status"], "motion_assessed")
        self.assertEqual(result["throwing_side"], "RIGHT")
        self.assertEqual(result["evidence_status"], "automatic_unreviewed")
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertIsNone(result["usable_for_analysis"])
        self.assertIsNone(result["motion_completeness_confirmed"])
        self.assertFalse(result["edge_truncation_warning"])
        self.assertEqual(result["motion_window"]["start_frame"], 24)
        self.assertEqual(result["motion_window"]["end_frame"], 66)
        self.assertEqual(result["motion_window"]["raw_frame_count"], 43)
        self.assertNotIn("release", result)
        self.assertEqual(rows, before)
        result["policy"]["development_revision"] = 100
        self.assertEqual(POLICY["development_revision"], 0)

    def test_left_right_joint_swap_changes_side_only(self):
        rows = native_motion(left=60., right=5.)
        result = self.assess(rows)
        self.assertEqual(result["status"], "motion_assessed")
        self.assertEqual(result["throwing_side"], "LEFT")
        self.assertEqual(result["motion_window"]["start_frame"], 24)

    def test_thirty_and_sixty_fps_use_seconds_and_exact_fraction(self):
        first = self.assess(native_motion())
        second = self.assess(native_motion(fps="60"), "60")
        fractional = self.assess(native_motion(fps="60000/1001"), "60000/1001")
        for result in (second, fractional):
            self.assertEqual(result["throwing_side"], first["throwing_side"])
            self.assertAlmostEqual(result["side_evidence"]["arms"]["RIGHT"]["speed_percentile_torso_per_second"],
                                   first["side_evidence"]["arms"]["RIGHT"]["speed_percentile_torso_per_second"], places=9)
            self.assertAlmostEqual(result["motion_window"]["start_seconds"], .8, delta=1 / 30)
            self.assertAlmostEqual(result["motion_window"]["end_seconds"], 2.2, delta=1 / 30)
        window = fractional["motion_window"]
        self.assertEqual(Fraction(window["start_seconds_fraction"]),
                         Fraction(window["start_frame"] * 1001, 60000))

    def test_translation_and_scale_do_not_change_side_or_window(self):
        expected = self.assess(native_motion())
        result = self.assess(native_motion(translation=(900., -100.), scale=2.5))
        self.assertEqual(result["throwing_side"], expected["throwing_side"])
        self.assertEqual(result["motion_window"], expected["motion_window"])
        self.assertAlmostEqual(result["side_evidence"]["arms"]["RIGHT"]["speed_percentile_torso_per_second"],
                               expected["side_evidence"]["arms"]["RIGHT"]["speed_percentile_torso_per_second"])

    def test_static_video_has_no_side_and_no_motion(self):
        result = self.assess(native_motion(intervals=()))
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIsNone(result["throwing_side"])
        self.assertIsNone(result["motion_window"])
        self.assertEqual(result["reason_codes"], ["ambiguous_throwing_side", "no_sustained_activity"])

    def test_equal_arm_speeds_do_not_break_tie_using_label_or_score(self):
        rows = native_motion(left=60., right=60.)
        for frame in rows:
            for point in frame["landmarks"]:
                point["native_score"] = 0.0001 if point["name"].startswith("LEFT") else 99.
            frame["model_selection"]["throwing_side"] = "RIGHT"
        result = self.assess(rows)
        self.assertEqual(result["reason_codes"], ["ambiguous_throwing_side"])
        self.assertIsNotNone(result["motion_window"])
        self.assertIsNone(result["throwing_side"])

    def test_two_activity_windows_are_not_combined_into_single_pitch(self):
        result = self.assess(native_motion(seconds=5, intervals=((.5, 1.5), (3, 4))))
        self.assertEqual(result["reason_codes"], ["multiple_activity_windows"])
        self.assertIsNone(result["motion_window"])
        self.assertEqual(len(result["activity_evidence"]["segments_before_padding"]), 2)

    def test_short_spike_does_not_create_activity_window(self):
        result = self.assess(native_motion(intervals=((1., 1.2),)))
        self.assertIn("no_sustained_activity", result["reason_codes"])
        self.assertIsNone(result["motion_window"])

    def test_padding_is_bounded_and_flags_clip_edges_without_claiming_completeness(self):
        result = self.assess(native_motion(seconds=1, intervals=((0, 1),)))
        self.assertEqual(result["status"], "motion_assessed")
        self.assertTrue(result["edge_truncation_warning"])
        self.assertEqual(result["motion_window"]["start_frame"], 0)
        self.assertEqual(result["motion_window"]["end_frame"], 29)
        self.assertIsNone(result["motion_completeness_confirmed"])

    def test_missing_coordinate_coverage_uses_original_frame_denominator(self):
        rows = native_motion()
        for frame in rows[:25]:
            missing(frame, ["RIGHT_WRIST"])
        result = self.assess(rows)
        self.assertIn("insufficient_bilateral_arm_coverage", result["reason_codes"])
        self.assertIsNone(result["throwing_side"])
        self.assertEqual(result["side_evidence"]["bilateral_coordinate_frames"], 95)
        self.assertEqual(result["side_evidence"]["coordinate_frame_denominator"], 120)
        self.assertEqual(result["side_evidence"]["arms"]["RIGHT"]["speed_intervals"], 94)
        rows = native_motion()
        for frame in rows[:24]:
            missing(frame, ["RIGHT_WRIST"])
        self.assertEqual(self.assess(rows)["throwing_side"], "RIGHT")

    def test_no_interpolation_across_missing_pose(self):
        rows = native_motion()
        for frame in rows[40:43]:
            missing(frame, TOPOLOGIES["coco_17"]["names"])
        result = self.assess(rows)
        energy = result["activity_evidence"]["energy_torso_per_second_by_frame"]
        self.assertEqual(energy[40:44], [None] * 4)
        self.assertEqual(result["activity_evidence"]["joint_pair_counts_by_frame"][40:44], [0] * 4)
        self.assertEqual(result["side_evidence"]["bilateral_coordinate_frames"], 117)
        self.assertEqual(result["side_evidence"]["arms"]["RIGHT"]["speed_intervals"], 115)
        self.assertEqual(result["status"], "motion_assessed")

    def test_zero_body_scale_is_insufficient_not_infinite_energy(self):
        rows = native_motion()
        for frame in rows:
            for point in frame["landmarks"]:
                if point["name"].endswith("SHOULDER"):
                    point["y_px"] = 400.
        result = self.assess(rows)
        self.assertEqual(result["reason_codes"], ["insufficient_body_scale"])
        self.assertIsNone(result["side_evidence"]["torso_scale_px"])

    def test_missing_hips_cannot_be_replaced_by_shoulders(self):
        rows = native_motion()
        for frame in rows:
            missing(frame, ["LEFT_HIP", "RIGHT_HIP"])
        self.assertEqual(self.assess(rows)["reason_codes"], ["insufficient_body_scale"])

    def test_invalid_fps_or_empty_input_is_not_silent_insufficiency(self):
        for value in (30, 30., True, "0", "-30", "60000/0", "x"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                assess_query_motion(native_motion(seconds=.1), fps_fraction=value)
        for value in ([], None, [None]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.assess(value)

    def test_timeline_source_identity_and_dimensions_must_be_consistent(self):
        for key, value in (("frame_index", 99), ("timestamp_ms", 100.),
                           ("source_video_sha256", "c" * 64), ("pitch_id", "different"),
                           ("image_size", {"width": 999, "height": 1000}),
                           ("backend", "different")):
            rows = native_motion(seconds=.1)
            rows[1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.assess(rows)

    def test_native_schema_order_missing_semantics_and_finite_coordinates_are_required(self):
        for mutation in (lambda frame: frame["landmarks"].reverse(),
                         lambda frame: frame["landmarks"][0].update(x_px=float("nan")),
                         lambda frame: frame["landmarks"][0].update(coordinate_state="missing"),
                         lambda frame: frame.update(topology="mediapipe_33")):
            rows = native_motion(seconds=.1)
            mutation(rows[0])
            with self.assertRaises(ValueError):
                self.assess(rows)


if __name__ == "__main__":
    unittest.main()
