"""Template joint-angle ranges from synthetic native XY only; no models or videos."""

import math
import unittest

from pitch_analysis.local_app.template_angle_ranges import MINIMUM_BALLS, build_template_angle_ranges
from test_local_app_template_measures import frame, point


def arm(index, elbow=90.0, knee=150.0):
    """RIGHT-handed frame with exact throwing-elbow and lead (LEFT) knee angles in degrees."""
    e, k = math.radians(elbow), math.radians(knee)
    return frame(index,
                 RIGHT_SHOULDER=(70, 50), RIGHT_ELBOW=(100, 50),
                 RIGHT_WRIST=(100 - 30 * math.cos(e), 50 - 30 * math.sin(e)),
                 LEFT_HIP=(30, 60), LEFT_KNEE=(60, 60),
                 LEFT_ANKLE=(60 - 30 * math.cos(k), 60 + 30 * math.sin(k)))


def ball(pitch_id, elbows, pairs=None):
    return {"pitch_id": pitch_id, "frames": [arm(i, elbow=v) for i, v in enumerate(elbows)],
            "pairs": pairs if pairs is not None else [[i, i] for i in range(len(elbows))]}


def build(query_elbows, balls, needed=None):
    query = [arm(i, elbow=v) for i, v in enumerate(query_elbows)]
    return build_template_angle_ranges(query, balls, "RIGHT",
                                       needed if needed is not None else range(len(query_elbows)))


class TemplateAngleRangeTests(unittest.TestCase):
    def test_contract_fields(self):
        result = build([90], [ball("a", [80]), ball("b", [100])])
        self.assertEqual(result["schema_version"], "template-angle-ranges-v2")
        self.assertIs(result["used_in_distance"], False)
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertEqual(result["minimum_balls"], MINIMUM_BALLS)
        self.assertEqual(MINIMUM_BALLS, 2)

    def test_range_is_min_max_of_ball_values(self):
        result = build([120], [ball("a", [80]), ball("b", [100]), ball("c", [90])])
        entry = result["frames"]["0"]["throwing_elbow"]
        self.assertAlmostEqual(entry["query_deg"], 120.0, places=6)
        self.assertEqual(entry["query_status"], "calculated_from_model_xy")
        self.assertAlmostEqual(entry["low_deg"], 80.0, places=6)
        self.assertAlmostEqual(entry["high_deg"], 100.0, places=6)
        self.assertEqual(entry["ball_count"], 3)
        knee = result["frames"]["0"]["lead_knee"]
        self.assertAlmostEqual(knee["low_deg"], 150.0, places=6)
        self.assertAlmostEqual(knee["high_deg"], 150.0, places=6)

    def test_ball_with_several_paired_frames_contributes_its_median(self):
        many = ball("a", [60, 70, 110], pairs=[[0, 0], [0, 1], [0, 2]])
        result = build([90], [many, ball("b", [100])])
        entry = result["frames"]["0"]["throwing_elbow"]
        self.assertAlmostEqual(entry["low_deg"], 70.0, places=6)
        self.assertAlmostEqual(entry["high_deg"], 100.0, places=6)

    def test_fewer_than_two_balls_gives_no_range(self):
        result = build([90, 90], [ball("a", [80, 80]), ball("b", [100], pairs=[[1, 0]])])
        entry = result["frames"]["0"]["throwing_elbow"]
        self.assertEqual(entry["ball_count"], 1)
        self.assertIsNone(entry["low_deg"])
        self.assertIsNone(entry["high_deg"])
        self.assertEqual(result["frames"]["1"]["throwing_elbow"]["ball_count"], 2)

    def test_ball_value_missing_when_reference_joint_missing(self):
        missing = ball("b", [100])
        point(missing["frames"][0], "RIGHT_WRIST")["coordinate_state"] = "missing"
        entry = build([90], [ball("a", [80]), missing])["frames"]["0"]["throwing_elbow"]
        self.assertEqual(entry["ball_count"], 1)

    def test_query_outside_image_is_reported(self):
        query = [arm(0)]
        point(query[0], "RIGHT_WRIST")["x_px"] = 500.0
        result = build_template_angle_ranges(query, [ball("a", [80]), ball("b", [100])], "RIGHT", [0])
        entry = result["frames"]["0"]["throwing_elbow"]
        self.assertIsNone(entry["query_deg"])
        self.assertEqual(entry["query_status"], "outside_source_image")
        self.assertEqual(entry["ball_count"], 2)

    def test_only_requested_frames_are_reported(self):
        result = build([90, 90, 90], [ball("a", [80] * 3), ball("b", [100] * 3)], needed=[2, 0, 2])
        self.assertEqual(sorted(result["frames"]), ["0", "2"])

    def test_rejects_unknown_side(self):
        with self.assertRaises(ValueError):
            build_template_angle_ranges([arm(0)], [ball("a", [80])], "UP", [0])


if __name__ == "__main__":
    unittest.main()
