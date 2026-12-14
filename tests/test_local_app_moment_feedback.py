"""Arm-toward-camera check and trunk tilt from synthetic native XY only; no models or videos."""

import math
import unittest

from pitch_analysis.local_app.angle_evidence import (
    FORESHORTENED_BELOW, arm_ratio, arm_toward_camera, build_angle_evidence, trunk_tilt,
)
from pitch_analysis.local_app.template_angle_ranges import build_template_angle_ranges
from test_local_app_template_measures import frame, point


def body(index=0, *, arm=1.0, elbow=90.0, lean=0.0):
    """RIGHT-handed rear view: hips centred at (70, 90), torso 50 px, leaning `lean` degrees
    toward image right; throwing arm segments 30*arm px with the given elbow angle."""
    sx, sy = 70 + 50 * math.sin(math.radians(lean)), 90 - 50 * math.cos(math.radians(lean))
    e = math.radians(elbow)
    ex, ey = sx + 20 + 30 * arm, sy
    return frame(index,
                 LEFT_HIP=(55, 90), RIGHT_HIP=(85, 90),
                 LEFT_SHOULDER=(sx - 20, sy), RIGHT_SHOULDER=(sx + 20, sy),
                 RIGHT_ELBOW=(ex, ey),
                 RIGHT_WRIST=(ex - 30 * arm * math.cos(e), ey - 30 * arm * math.sin(e)),
                 LEFT_KNEE=(55, 95), LEFT_ANKLE=(55, 99))


class TrunkTiltTests(unittest.TestCase):
    def test_upright_is_zero(self):
        value, status = trunk_tilt(body(lean=0), "RIGHT")
        self.assertAlmostEqual(value, 0.0, places=6)
        self.assertEqual(status, "calculated_from_model_xy")

    def test_positive_toward_throwing_side_and_mirrored_for_left_handers(self):
        self.assertAlmostEqual(trunk_tilt(body(lean=14), "RIGHT")[0], 14.0, places=6)
        self.assertAlmostEqual(trunk_tilt(body(lean=14), "LEFT")[0], -14.0, places=6)
        self.assertAlmostEqual(trunk_tilt(body(lean=-8), "RIGHT")[0], -8.0, places=6)

    def test_missing_joint_is_reported(self):
        value = body()
        point(value, "LEFT_SHOULDER")["coordinate_state"] = "missing"
        self.assertEqual(trunk_tilt(value, "RIGHT"), (None, "missing_coordinates"))


class ArmTowardCameraTests(unittest.TestCase):
    def test_threshold_is_fixed(self):
        self.assertEqual(FORESHORTENED_BELOW, 0.75)

    def test_ratio_is_arm_length_over_torso(self):
        self.assertAlmostEqual(arm_ratio(body(arm=1.0), "RIGHT"), 60 / 50, places=6)
        self.assertAlmostEqual(arm_ratio(body(arm=0.5), "RIGHT"), 30 / 50, places=6)

    def test_flags_frames_well_below_the_clip_peak(self):
        frames = [body(0, arm=1.0), body(1, arm=0.8), body(2, arm=0.7), body(3, arm=1.0)]
        point(frames[3], "RIGHT_WRIST")["coordinate_state"] = "missing"
        self.assertEqual(arm_toward_camera(frames, "RIGHT"), {0: False, 1: False, 2: True, 3: None})

    def test_a_single_misplaced_frame_does_not_flag_the_whole_clip(self):
        frames = [body(i, arm=1.0) for i in range(11)]
        wrist = point(frames[10], "RIGHT_WRIST")
        wrist["x_px"], wrist["y_px"] = 20.0, 95.0  # one misplaced wrist: arm looks ~2.4x longer
        self.assertGreater(arm_ratio(frames[10], "RIGHT"), 2 * arm_ratio(frames[0], "RIGHT"))
        flags = arm_toward_camera(frames, "RIGHT")
        self.assertEqual([flags[i] for i in range(10)], [False] * 10)


class AngleTableTests(unittest.TestCase):
    def test_table_has_signed_trunk_tilt_row(self):
        result = build_angle_evidence([body(0, lean=10)], [body(0, lean=-5)], [[0, 0]], "RIGHT")
        row = result["measurements"][0]["trunk_tilt"]
        self.assertAlmostEqual(row["query_deg"], 10.0, places=6)
        self.assertAlmostEqual(row["reference_deg"], -5.0, places=6)
        self.assertAlmostEqual(row["difference_deg"], 15.0, places=6)
        self.assertEqual(row["query_status"], "calculated_from_model_xy")


class TemplateRangeFeedbackTests(unittest.TestCase):
    def build(self):
        query = [body(0, arm=1.0, lean=3), body(1, arm=0.5, lean=3)]
        a = {"pitch_id": "a", "frames": [body(0, arm=1.0, lean=0), body(1, arm=0.5, lean=0)],
             "pairs": [[0, 0], [1, 1]]}
        b = {"pitch_id": "b", "frames": [body(0, arm=1.0, lean=6), body(1, arm=1.0, lean=6)],
             "pairs": [[0, 0], [1, 1]]}
        return build_template_angle_ranges(query, [a, b], "RIGHT", [0, 1])

    def test_schema_version_and_trunk_range(self):
        result = self.build()
        self.assertEqual(result["schema_version"], "template-angle-ranges-v2")
        tilt = result["frames"]["0"]["trunk_tilt"]
        self.assertAlmostEqual(tilt["query_deg"], 3.0, places=6)
        self.assertAlmostEqual(tilt["low_deg"], 0.0, places=6)
        self.assertAlmostEqual(tilt["high_deg"], 6.0, places=6)
        self.assertEqual(tilt["ball_count"], 2)

    def test_elbow_marks_query_and_excludes_template_balls_toward_camera(self):
        result = self.build()
        clear = result["frames"]["0"]["throwing_elbow"]
        self.assertIs(clear["query_arm_toward_camera"], False)
        self.assertEqual((clear["ball_count"], clear["toward_camera_ball_count"]), (2, 0))
        hidden = result["frames"]["1"]["throwing_elbow"]
        self.assertIs(hidden["query_arm_toward_camera"], True)
        self.assertEqual((hidden["ball_count"], hidden["toward_camera_ball_count"]), (1, 1))
        self.assertIsNone(hidden["low_deg"])


if __name__ == "__main__":
    unittest.main()
