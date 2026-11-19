"""Aligned display angles use synthetic native XY only; no models or videos."""

from copy import deepcopy
import math
import unittest

from pitch_analysis.geometry import joint_angle
from pitch_analysis.local_app.angle_evidence import build_angle_evidence


NAMES = ("NOSE", "LEFT_EYE", "RIGHT_EYE", "LEFT_EAR", "RIGHT_EAR", "LEFT_SHOULDER",
         "RIGHT_SHOULDER", "LEFT_ELBOW", "RIGHT_ELBOW", "LEFT_WRIST", "RIGHT_WRIST",
         "LEFT_HIP", "RIGHT_HIP", "LEFT_KNEE", "RIGHT_KNEE", "LEFT_ANKLE", "RIGHT_ANKLE")


def frame(index):
    points = [{"name": name, "index": i, "coordinate_state": "model_observed", "x_px": 20., "y_px": 20.,
               "native_score": -100., "visibility": None, "presence": None, "missing_reason": None}
              for i, name in enumerate(NAMES)]
    result = {"frame_index": index, "image_size": {"width": 200, "height": 100}, "landmarks": points}
    set_joint(result, "RIGHT", "elbow", [(30, 10), (40, 10), (50, 10)])
    set_joint(result, "LEFT", "elbow", [(10, 10), (20, 10), (20, 20)])
    set_joint(result, "LEFT", "knee", [(10, 40), (20, 40), (20, 50)])
    set_joint(result, "RIGHT", "knee", [(40, 40), (50, 40), (45, 40)])
    return result


def point(frame, name):
    return next(item for item in frame["landmarks"] if item["name"] == name)


def set_joint(frame, side, joint, coordinates):
    names = ("SHOULDER", "ELBOW", "WRIST") if joint == "elbow" else ("HIP", "KNEE", "ANKLE")
    for name, (x, y) in zip(names, coordinates, strict=True):
        point(frame, side + "_" + name).update(x_px=x, y_px=y)


class AlignedAnglesTests(unittest.TestCase):
    def one(self, query=None, reference=None, side="RIGHT"):
        return build_angle_evidence([query if query is not None else frame(0)],
                                   [reference if reference is not None else frame(0)], [[0, 0]], side)["measurements"][0]

    def test_known_zero_ninety_and_straight_angles_keep_real_zero_and_differences(self):
        for coordinates, angle in (([(10, 20), (20, 20), (15, 20)], 0.),
                                   ([(10, 20), (20, 20), (20, 30)], 90.),
                                   ([(10, 20), (20, 20), (30, 20)], 180.)):
            with self.subTest(angle=angle):
                query = frame(0)
                set_joint(query, "RIGHT", "elbow", coordinates)
                row = self.one(query)
                self.assertEqual(row["throwing_elbow"], {
                    "query_deg": angle, "reference_deg": 180., "difference_deg": 180. - angle,
                    "query_status": "calculated_from_model_xy", "reference_status": "calculated_from_model_xy"})

    def test_rectangular_source_uses_pixel_geometry_and_never_rounds_results(self):
        query = frame(0)
        coordinates = [(10, 10), (60, 10), (110, 60)]
        set_joint(query, "RIGHT", "elbow", coordinates)
        actual = self.one(query)["throwing_elbow"]["query_deg"]
        self.assertAlmostEqual(actual, 135.)
        wrongly_normalized = joint_angle(*[(x / 200, y / 100) for x, y in coordinates])
        self.assertGreater(abs(actual - wrongly_normalized), 10)
        coordinates[-1] = (119, 47)
        set_joint(query, "RIGHT", "elbow", coordinates)
        actual = self.one(query)["throwing_elbow"]
        expected = joint_angle(*coordinates)
        self.assertNotEqual(round(expected, 3), expected)
        self.assertEqual(actual["query_deg"], expected)
        self.assertEqual(actual["difference_deg"], abs(expected - actual["reference_deg"]))

    def test_throwing_side_selects_same_arm_and_opposite_leg_without_mirroring(self):
        left, right = self.one(side="LEFT"), self.one(side="RIGHT")
        self.assertEqual((left["throwing_elbow"]["query_deg"], left["lead_knee"]["query_deg"]), (90., 0.))
        self.assertEqual((right["throwing_elbow"]["query_deg"], right["lead_knee"]["query_deg"]), (180., 90.))

    def test_only_observed_coordinates_count_and_missing_does_not_imply_occlusion(self):
        for state in ("missing", "interpolated", "human_estimated", "occluded", None):
            with self.subTest(state=state):
                query = frame(0)
                point(query, "RIGHT_WRIST").update(coordinate_state=state, missing_reason="occluded")
                row = self.one(query)["throwing_elbow"]
                self.assertIsNone(row["query_deg"])
                self.assertIsNone(row["difference_deg"])
                self.assertEqual(row["query_status"], "missing_coordinates")
                self.assertEqual(row["reference_status"], "calculated_from_model_xy")
        query = frame(0)
        query["landmarks"] = [p for p in query["landmarks"] if p["name"] != "RIGHT_ELBOW"]
        self.assertEqual(self.one(query)["throwing_elbow"]["query_status"], "missing_coordinates")

    def test_outside_source_and_nonfinite_or_boolean_coordinates_remain_missing(self):
        for x, y in ((-.01, 10), (200, 10), (10, 100)):
            query = frame(0)
            point(query, "RIGHT_WRIST").update(x_px=x, y_px=y)
            row = self.one(query)["throwing_elbow"]
            self.assertEqual(row["query_status"], "outside_source_image")
            self.assertIsNone(row["difference_deg"])
        for value in (None, True, False, math.inf, -math.inf, math.nan, "20"):
            for coordinate in ("x_px", "y_px"):
                with self.subTest(value=value, coordinate=coordinate):
                    query = frame(0)
                    point(query, "RIGHT_WRIST")[coordinate] = value
                    row = self.one(query)["throwing_elbow"]
                    self.assertEqual(row["query_status"], "missing_coordinates")
                    self.assertIsNone(row["query_deg"])

    def test_zero_length_rays_are_degenerate_and_not_zero_angles(self):
        query, reference = frame(0), frame(0)
        set_joint(query, "RIGHT", "elbow", [(20, 20), (20, 20), (30, 20)])
        set_joint(reference, "LEFT", "knee", [(10, 40), (20, 40), (20, 40)])
        row = self.one(query, reference)
        self.assertEqual(row["throwing_elbow"]["query_status"], "degenerate_geometry")
        self.assertEqual(row["lead_knee"]["reference_status"], "degenerate_geometry")
        self.assertIsNone(row["throwing_elbow"]["query_deg"])
        self.assertIsNone(row["lead_knee"]["difference_deg"])

    def test_original_ids_and_all_repeated_non_diagonal_pairs_are_preserved(self):
        pairs = [[4, 20], [4, 21], [4, 21], [9, 21], [99, 999]]
        query, reference = [frame(9), frame(4)], [frame(21), frame(20)]
        set_joint(query[1], "RIGHT", "elbow", [(10, 20), (20, 20), (20, 30)])
        result = build_angle_evidence(query, reference, pairs, "RIGHT")
        self.assertEqual([[r["query_frame"], r["reference_frame"]] for r in result["measurements"]], pairs)
        self.assertEqual([r["throwing_elbow"]["query_deg"] for r in result["measurements"]], [90., 90., 90., 180., None])
        self.assertEqual(result["measurements"][-1]["lead_knee"]["reference_status"], "missing_coordinates")

    def test_metadata_scores_and_inputs_do_not_become_reliability_or_distance_data(self):
        query, reference = frame(0), frame(0)
        for p in query["landmarks"]:
            p.update(native_score=math.nan, visibility=0., presence=0., source_record={"occluded": True})
        before = deepcopy(query)
        result = build_angle_evidence([query], [reference], [[0, 0]], "RIGHT")
        self.assertEqual(result["schema_version"], "aligned-model-xy-angles-v1")
        self.assertEqual(result["coordinate_space"], "original_image_pixels_xy")
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertIs(result["used_in_distance"], False)
        self.assertEqual(result["measurements"][0]["throwing_elbow"]["query_deg"], 180.)
        self.assertEqual(query, before)

    def test_ambiguous_original_ids_and_malformed_pairs_are_rejected(self):
        for side in (None, "unknown", "right", True):
            with self.subTest(side=side), self.assertRaises(ValueError):
                self.one(side=side)
        for index in (True, -1, "0", 0.):
            query = frame(index)
            with self.subTest(index=index), self.assertRaises(ValueError):
                build_angle_evidence([query], [], [], "RIGHT")
        for pairs in (None, "0,0", {0: 0}, [[0]], [[0, 0, 0]], [[True, 0]], [[0, -1]], [[0, .5]], [None]):
            with self.subTest(pairs=pairs), self.assertRaises(ValueError):
                build_angle_evidence([frame(0)], [frame(0)], pairs, "RIGHT")
        with self.assertRaisesRegex(ValueError, "unique"):
            build_angle_evidence([frame(0), frame(0)], [], [], "RIGHT")
        query = frame(0)
        query["landmarks"].append(deepcopy(query["landmarks"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate landmark"):
            build_angle_evidence([query], [], [], "RIGHT")


if __name__ == "__main__":
    unittest.main()
