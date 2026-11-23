"""Template difference measures use synthetic native XY only; no models or videos."""

import math
import unittest

from pitch_analysis.local_app.template_measures import MEASURES, measure


NAMES = ("NOSE", "LEFT_EYE", "RIGHT_EYE", "LEFT_EAR", "RIGHT_EAR", "LEFT_SHOULDER",
         "RIGHT_SHOULDER", "LEFT_ELBOW", "RIGHT_ELBOW", "LEFT_WRIST", "RIGHT_WRIST",
         "LEFT_HIP", "RIGHT_HIP", "LEFT_KNEE", "RIGHT_KNEE", "LEFT_ANKLE", "RIGHT_ANKLE")


def frame(index=0, **points):
    """points: NAME=(x, y); unspecified joints sit at (20, 20)."""
    landmarks = [{"name": name, "index": i, "coordinate_state": "model_observed", "x_px": 20., "y_px": 20.,
                  "native_score": -100., "visibility": None, "presence": None, "missing_reason": None}
                 for i, name in enumerate(NAMES)]
    for item in landmarks:
        if item["name"] in points:
            item["x_px"], item["y_px"] = map(float, points[item["name"]])
    return {"frame_index": index, "image_size": {"width": 200, "height": 100}, "landmarks": landmarks}


def point(value, name):
    return next(item for item in value["landmarks"] if item["name"] == name)


class TemplateMeasureTests(unittest.TestCase):
    def test_measure_names(self):
        self.assertEqual(MEASURES, ("shoulder_tilt", "elbow_height"))

    def test_shoulder_tilt_sign_is_relative_to_throwing_side(self):
        value = frame(RIGHT_SHOULDER=(60, 30), LEFT_SHOULDER=(20, 20))
        right, status = measure(value, "RIGHT", "shoulder_tilt")
        self.assertEqual(status, "calculated_from_model_xy")
        self.assertAlmostEqual(right, math.degrees(math.atan2(10, 40)))
        left, _ = measure(value, "LEFT", "shoulder_tilt")
        self.assertAlmostEqual(left, -math.degrees(math.atan2(10, 40)))

    def test_elbow_height_is_mirror_invariant(self):
        expected = math.degrees(math.atan2(20, 30))
        above, _ = measure(frame(RIGHT_SHOULDER=(50, 50), RIGHT_ELBOW=(80, 30)), "RIGHT", "elbow_height")
        mirrored, _ = measure(frame(RIGHT_SHOULDER=(150, 50), RIGHT_ELBOW=(120, 30)), "RIGHT", "elbow_height")
        below, _ = measure(frame(RIGHT_SHOULDER=(50, 50), RIGHT_ELBOW=(80, 70)), "RIGHT", "elbow_height")
        self.assertAlmostEqual(above, expected)
        self.assertAlmostEqual(mirrored, expected)
        self.assertAlmostEqual(below, -expected)

    def test_left_handed_elbow_uses_left_joints(self):
        value = frame(LEFT_SHOULDER=(50, 50), LEFT_ELBOW=(20, 20), RIGHT_SHOULDER=(150, 50), RIGHT_ELBOW=(150, 90))
        self.assertAlmostEqual(measure(value, "LEFT", "elbow_height")[0], 45.0)

    def test_missing_outside_and_degenerate_points(self):
        value = frame(RIGHT_SHOULDER=(50, 50), RIGHT_ELBOW=(80, 30))
        point(value, "RIGHT_ELBOW")["coordinate_state"] = "missing"
        self.assertEqual(measure(value, "RIGHT", "elbow_height"), (None, "missing_coordinates"))
        value = frame(RIGHT_SHOULDER=(50, 50), RIGHT_ELBOW=(200, 30))
        self.assertEqual(measure(value, "RIGHT", "elbow_height"), (None, "outside_source_image"))
        value = frame(RIGHT_SHOULDER=(50, 50), RIGHT_ELBOW=(50.3, 50.4))
        self.assertEqual(measure(value, "RIGHT", "elbow_height"), (None, "degenerate_geometry"))
        self.assertEqual(measure(None, "RIGHT", "shoulder_tilt"), (None, "missing_coordinates"))

    def test_shoulder_tilt_not_judged_when_shoulders_overlap_on_screen(self):
        # Torso (mid-shoulder to mid-hip) is 40 px; 0.3 x 40 = 12 px minimum separation.
        hips = dict(LEFT_HIP=(50, 80), RIGHT_HIP=(54, 80))
        narrow = frame(LEFT_SHOULDER=(46, 40), RIGHT_SHOULDER=(56, 40), **hips)
        self.assertEqual(measure(narrow, "RIGHT", "shoulder_tilt"), (None, "shoulders_overlap"))
        wide = frame(LEFT_SHOULDER=(44, 40), RIGHT_SHOULDER=(60, 44), **hips)
        self.assertAlmostEqual(measure(wide, "RIGHT", "shoulder_tilt")[0], math.degrees(math.atan2(4, 16)))
        # Overlap only gates shoulder tilt; elbow height still uses its own points.
        self.assertEqual(measure(narrow, "RIGHT", "elbow_height")[1], "calculated_from_model_xy")

    def test_shoulder_tilt_needs_both_hips_for_the_overlap_check(self):
        value = frame(LEFT_SHOULDER=(20, 20), RIGHT_SHOULDER=(60, 30))
        point(value, "LEFT_HIP")["coordinate_state"] = "missing"
        self.assertEqual(measure(value, "RIGHT", "shoulder_tilt"), (None, "missing_coordinates"))

    def test_rejects_unknown_side_or_kind(self):
        with self.assertRaises(ValueError):
            measure(frame(), "BOTH", "elbow_height")
        with self.assertRaises(ValueError):
            measure(frame(), "RIGHT", "knee")


if __name__ == "__main__":
    unittest.main()
