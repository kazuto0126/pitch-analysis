"""Ghost-skeleton overlay coordinates from synthetic native XY only; no models or videos."""

import unittest

from pitch_analysis.local_app.skeleton_overlay import BONES, JOINTS, build_skeleton_overlay
from test_local_app_template_measures import frame, point


def person(index, hip=(70, 90), torso=50, dx=0):
    """Upright figure: hips centred at `hip`, shoulders `torso` px above, knee offset `dx`."""
    hx, hy = hip
    return frame(index,
                 LEFT_HIP=(hx - 10, hy), RIGHT_HIP=(hx + 10, hy),
                 LEFT_SHOULDER=(hx - 15, hy - torso), RIGHT_SHOULDER=(hx + 15, hy - torso),
                 LEFT_KNEE=(hx - 10 + dx, hy + 5), RIGHT_KNEE=(hx + 10, hy + 5))


class SkeletonOverlayTests(unittest.TestCase):
    def test_contract(self):
        result = build_skeleton_overlay([person(0)], [person(0)], [[0, 0]])
        self.assertEqual(result["schema_version"], "skeleton-overlay-v1")
        self.assertIs(result["used_in_distance"], False)
        self.assertEqual(result["coordinate_space"], "query_image_pixels_xy")
        self.assertEqual(result["bones"], [list(bone) for bone in BONES])
        self.assertEqual(len(result["pairs"]), 1)
        self.assertNotIn("NOSE", JOINTS)

    def test_query_points_are_kept_in_query_pixels(self):
        result = build_skeleton_overlay([person(0, hip=(100, 80))], [person(0)], [[0, 0]])
        self.assertEqual(result["pairs"][0]["query"]["LEFT_HIP"], [90.0, 80.0])

    def test_template_is_moved_to_the_query_hips_and_scaled_by_torso(self):
        query = [person(0, hip=(100, 80), torso=40)]
        reference = [person(0, hip=(50, 90), torso=20, dx=4)]
        ghost = build_skeleton_overlay(query, reference, [[0, 0]])["pairs"][0]["template"]
        # reference hip centre (50, 90) -> query hip centre (100, 80); scale 40 / 20 = 2.
        self.assertEqual(ghost["LEFT_HIP"], [80.0, 80.0])
        self.assertEqual(ghost["LEFT_SHOULDER"], [70.0, 40.0])
        self.assertEqual(ghost["LEFT_KNEE"], [88.0, 90.0])

    def test_pairs_follow_the_given_order_and_repeats(self):
        query = [person(0, hip=(60, 90)), person(1, hip=(80, 90))]
        reference = [person(0), person(1)]
        result = build_skeleton_overlay(query, reference, [[1, 0], [1, 1], [0, 1]])
        self.assertEqual([p["query_frame"] for p in result["pairs"]], [1, 1, 0])
        self.assertEqual([p["reference_frame"] for p in result["pairs"]], [0, 1, 1])

    def test_missing_points_are_left_out_and_no_torso_means_no_ghost(self):
        reference = [person(0)]
        point(reference[0], "LEFT_HIP")["coordinate_state"] = "missing"
        query = [person(0)]
        point(query[0], "RIGHT_KNEE")["coordinate_state"] = "missing"
        pair = build_skeleton_overlay(query, reference, [[0, 0]])["pairs"][0]
        self.assertNotIn("RIGHT_KNEE", pair["query"])
        self.assertIsNone(pair["template"])

    def test_absent_frames_give_empty_entries(self):
        pair = build_skeleton_overlay([person(0)], [person(0)], [[0, 7]])["pairs"][0]
        self.assertIsNone(pair["template"])
        self.assertIn("LEFT_HIP", pair["query"])


if __name__ == "__main__":
    unittest.main()
