"""Template difference segments from synthetic native XY; no models or videos."""

import math
import unittest

from pitch_analysis.local_app.template_differences import (MAX_SEGMENTS, MINIMUM_BALLS, MINIMUM_EXCESS_DEG,
                                                          build_template_differences)
from test_local_app_template_measures import frame, point


def pose(index, elbow=0.0, shoulder=0.0):
    """RIGHT-handed frame with exact elbow height and shoulder tilt in degrees."""
    return frame(index,
                 LEFT_SHOULDER=(20, 50), RIGHT_SHOULDER=(60, 50 + 40 * math.tan(math.radians(shoulder))),
                 RIGHT_ELBOW=(100, 50 + 40 * math.tan(math.radians(shoulder))
                              - 40 * math.tan(math.radians(elbow))))


def ball(pitch_id, elbows, pairs=None, shoulder=0.0):
    frames = [pose(i, elbow=value, shoulder=shoulder) for i, value in enumerate(elbows)]
    return {"pitch_id": pitch_id, "frames": frames,
            "pairs": pairs if pairs is not None else [[i, i] for i in range(len(elbows))]}


def build(query_elbows, balls, display="b0"):
    query = [pose(i, elbow=value) for i, value in enumerate(query_elbows)]
    return build_template_differences(query, balls, "RIGHT", pitcher_id="p", pitcher_name="範本",
                                      display_pitch_id=display)


class TemplateDifferenceTests(unittest.TestCase):
    def test_constants_match_spec(self):
        self.assertEqual(MINIMUM_EXCESS_DEG, {"shoulder_tilt": 5.0, "elbow_height": 10.0})
        self.assertEqual((MINIMUM_BALLS, MAX_SEGMENTS), (2, 3))

    def test_value_inside_reference_range_is_not_a_difference(self):
        result = build([15], [ball("b0", [0]), ball("b1", [10]), ball("b2", [20])])
        self.assertEqual(result["segments"], [])
        self.assertEqual(result["judged_frame_count"], 1)
        self.assertEqual(result["reference_ball_count"], 3)
        self.assertEqual((result["used_in_distance"], result["pointwise_reliability"]), (False, "unknown"))

    def test_excess_must_exceed_threshold(self):
        balls = [ball("b0", [0]), ball("b1", [5]), ball("b2", [10])]
        self.assertEqual(build([19.9], balls)["segments"], [])
        (segment,) = build([22], balls)["segments"]
        self.assertEqual((segment["measure"], segment["direction"]), ("elbow_height", "above"))
        self.assertAlmostEqual(segment["excess_deg"], 12, places=6)
        self.assertAlmostEqual(segment["reference_max_deg"], 10, places=6)

    def test_fewer_than_two_valid_balls_is_not_judged(self):
        partial = ball("b1", [40])
        point(partial["frames"][0], "RIGHT_SHOULDER")["coordinate_state"] = "missing"
        result = build([-40], [ball("b0", [40]), partial])
        self.assertEqual((result["status"], result["reason"], result["pitcher_id"]),
                         ("unavailable", "no_judgeable_frames", "p"))
        self.assertNotIn("segments", result)

    def test_no_judgeable_frame_is_never_reported_as_no_difference(self):
        query = [pose(0, elbow=-40)]
        point(query[0], "RIGHT_SHOULDER")["coordinate_state"] = "missing"
        result = build_template_differences(query, [ball("b0", [40]), ball("b1", [40])], "RIGHT",
                                            pitcher_id="p", pitcher_name="範本", display_pitch_id="b0")
        self.assertEqual((result["status"], result["reason"]), ("unavailable", "no_judgeable_frames"))

    def test_missing_query_point_is_not_judged_even_when_references_exist(self):
        query = [pose(0, elbow=-40)]
        point(query[0], "RIGHT_ELBOW")["coordinate_state"] = "missing"
        result = build_template_differences(query, [ball("b0", [40]), ball("b1", [40])], "RIGHT",
                                            pitcher_id="p", pitcher_name="範本", display_pitch_id="b0")
        self.assertEqual([s["measure"] for s in result["segments"]], [])
        self.assertEqual(result["judged_frame_count"], 1)  # shoulder tilt was still judged

    def test_one_to_many_pairs_use_per_ball_median(self):
        many = ball("b1", [0, 0, 30], pairs=[[0, 0], [0, 1], [0, 2]])
        (segment,) = build([20], [ball("b0", [0]), many])["segments"]
        self.assertAlmostEqual(segment["reference_max_deg"], 0, places=6)

    def test_consecutive_frames_merge_and_direction_change_splits(self):
        balls = [ball("b0", [0] * 4), ball("b1", [5] * 4)]
        first, second = build([30, 40, 30, -30], balls)["segments"]
        self.assertEqual((first["start_query_frame"], first["end_query_frame"], first["direction"]), (0, 2, "above"))
        self.assertEqual(first["representative_query_frame"], 1)
        self.assertEqual((second["start_query_frame"], second["end_query_frame"], second["direction"]),
                         (3, 3, "below"))

    def test_top_three_by_excess(self):
        query = [20, 5, 30, 5, 40, 5, 49]
        result = build(query, [ball("b0", [0] * 7), ball("b1", [5] * 7)])
        self.assertEqual([s["representative_query_frame"] for s in result["segments"]], [6, 4, 2])

    def test_representative_reference_frame_is_lower_median_of_display_pairs(self):
        three = ball("b0", [0] * 7, pairs=[[0, 4], [0, 5], [0, 6]])
        two = ball("b0", [0] * 7, pairs=[[0, 4], [0, 5]])
        other = ball("b1", [0])
        self.assertEqual(build([30], [three, other])["segments"][0]["representative_reference_frame"], 5)
        self.assertEqual(build([30], [two, other])["segments"][0]["representative_reference_frame"], 4)

    def test_rejects_unknown_display_pitch(self):
        with self.assertRaises(ValueError):
            build([0], [ball("b0", [0]), ball("b1", [0])], display="nope")


if __name__ == "__main__":
    unittest.main()
