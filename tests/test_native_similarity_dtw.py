"""Pure native DTW math, provenance, missing-data and contract checks."""
from copy import deepcopy
import math
import unittest

from pitch_analysis.analysis.native_similarity_dtw import GROUPS, align_native_features


SELECTED = ["shoulder", "elbow", "hip", "knee"]


def features(values, *, offset=0, side="RIGHT"):
    return {"schema_version": "native-similarity-features-v1", "throwing_side": side,
            "samples": [{"sample_index": i, "source_frame_index": offset + i * 2,
                         "timestamp_seconds": (offset + i * 2) / 60,
                         "groups": {group: [[value, 0.0], [value, 0.0]] for group in GROUPS}}
                        for i, value in enumerate(values)]}


def pairs(result):
    return [(step["left_sample_index"], step["right_sample_index"]) for step in result["path"]]


class NativeDtwMathTests(unittest.TestCase):
    def test_identity_preserves_raw_frame_and_timestamp_mapping_without_mutation(self):
        left = features([0, 1, 3], offset=12)
        right = features([0, 1, 3], offset=120)
        original = deepcopy((left, right))
        result = align_native_features(left, right, groups=SELECTED)
        self.assertEqual(result["status"], "aligned")
        self.assertEqual((result["distance"], result["sum_cost"], result["path_length"]), (0, 0, 3))
        self.assertEqual(pairs(result), [(0, 0), (1, 1), (2, 2)])
        self.assertEqual(result["path"][1]["left_source_frame_index"], 14)
        self.assertEqual(result["path"][1]["right_source_frame_index"], 122)
        self.assertEqual(result["path"][1]["right_timestamp_seconds"], 122 / 60)
        self.assertEqual(result["path"][1]["shared_groups"], SELECTED)
        self.assertEqual((left, right), original)

    def test_time_warp_repeats_source_sample_and_keeps_zero_distance(self):
        result = align_native_features(features([0, 1, 2]), features([0, 1, 1, 2]), groups=SELECTED)
        self.assertEqual(result["distance"], 0)
        self.assertEqual(pairs(result), [(0, 0), (1, 1), (1, 2), (2, 3)])
        self.assertEqual(result["path"][1]["left_source_frame_index"],
                         result["path"][2]["left_source_frame_index"])

    def test_hand_computed_cumulative_minimum_then_path_length_normalization(self):
        result = align_native_features(features([0, 3]), features([0, 1, 4]), groups=SELECTED)
        self.assertEqual(pairs(result), [(0, 0), (0, 1), (1, 2)])
        self.assertEqual([step["local_cost"] for step in result["path"]], [0, 1, 1])
        self.assertAlmostEqual(result["sum_cost"], 2)
        self.assertAlmostEqual(result["distance"], 2 / 3)

    def test_all_complete_groups_keep_hand_computed_weighted_distance(self):
        left, right = features([0, 3]), features([0, 1, 4])
        for sequence in (left, right):
            for sample in sequence["samples"]:
                for multiplier, group in enumerate(GROUPS, start=1):
                    for point in sample["groups"][group]:
                        point[0] *= multiplier
        result = align_native_features(left, right, groups=list(GROUPS))
        self.assertEqual(pairs(result), [(0, 0), (0, 1), (1, 2)])
        self.assertEqual([step["local_cost"] for step in result["path"]], [0, 3.5, 3.5])
        self.assertEqual(result["sum_cost"], 7)
        self.assertAlmostEqual(result["distance"], 7 / 3)

    def test_group_cost_is_two_joint_rms_and_groups_have_equal_weight(self):
        left, right = features([0]), features([0])
        right["samples"][0]["groups"]["shoulder"] = [[3, 4], [0, 0]]
        result = align_native_features(left, right, groups=SELECTED)
        self.assertAlmostEqual(result["group_summaries"]["shoulder"]["mean_distance"], math.sqrt(25 / 2))
        self.assertAlmostEqual(result["distance"], math.sqrt(25 / 2) / 4)

    def test_fixed_band_width_and_each_path_cell_are_in_position_band(self):
        result = align_native_features(features([0] * 10), features([0] * 14), groups=SELECTED)
        self.assertEqual(result["band"], {"ratio": .15, "width": 4,
                                          "left_sample_count": 10, "right_sample_count": 14})
        self.assertTrue(all(abs(i - j) <= 4 for i, j in pairs(result)))
        equal = align_native_features(features([0] * 10), features([0] * 10), groups=SELECTED)
        self.assertEqual(equal["band"]["width"], 2)

    def test_band_does_not_allow_unrestricted_zero_cost_warp(self):
        left, right = features([0, 0, 0, 0, 1, 1, 1, 1]), features([0, 1, 1, 1, 1, 1, 1, 1])
        result = align_native_features(left, right, groups=SELECTED)
        self.assertEqual(result["band"]["width"], 2)
        self.assertGreater(result["distance"], 0)

    def test_ties_prefer_diagonal_then_up_then_left(self):
        diagonal = align_native_features(features([0] * 3), features([0] * 3), groups=SELECTED)
        self.assertEqual(pairs(diagonal), [(0, 0), (1, 1), (2, 2)])
        # The center cell is unavailable: final up/left costs tie, so choose up.
        left, right = features([0, 0, 0]), features([0, 0, 0])
        left["samples"][1]["groups"]["wrist"] = None
        # Five chosen groups, with distinct missing groups at the intersection,
        # leave three shared groups there and four along either detour.
        chosen = ["shoulder", "elbow", "hip", "knee", "wrist"]
        right["samples"][1]["groups"]["elbow"] = None
        result = align_native_features(left, right, groups=chosen)
        self.assertEqual(pairs(result), [(0, 0), (0, 1), (1, 2), (2, 2)])


class NativeDtwMissingTests(unittest.TestCase):
    def test_exactly_four_shared_groups_are_usable_and_missing_stays_missing(self):
        for missing_arm in ("elbow", "wrist"):
            with self.subTest(missing_arm=missing_arm):
                left, right = features([0, 1]), features([0, 2])
                for sample in left["samples"]:
                    sample["groups"][missing_arm] = sample["groups"]["ankle"] = None
                before = deepcopy(left)
                result = align_native_features(left, right, groups=list(GROUPS))
                self.assertEqual(result["status"], "aligned")
                self.assertEqual(result["distance"], .5)
                self.assertEqual(left, before)
                self.assertTrue(all(len(step["shared_groups"]) == 4 for step in result["path"]))
                self.assertEqual(result["group_summaries"][missing_arm],
                                 {"cost_sum": 0, "valid_path_steps": 0,
                                  "total_path_steps": 2, "mean_distance": None})

    def test_missing_required_group_cannot_be_replaced_by_other_shared_groups(self):
        for missing in (("shoulder",), ("hip",), ("knee",), ("elbow", "wrist")):
            for side in ("left", "right"):
                with self.subTest(missing=missing, side=side):
                    left, right = features([0, 1, 2]), features([0, 1, 2])
                    sequence = left if side == "left" else right
                    for group in missing:
                        sequence["samples"][1]["groups"][group] = None
                    result = align_native_features(left, right, groups=list(GROUPS))
                    self.assertEqual(result["status"], "unavailable")
                    self.assertEqual(result["reason_codes"], ["insufficient_alignment"])
                    self.assertIsNone(result["distance"])
                    self.assertIsNone(result["sum_cost"])
                    self.assertEqual((result["path_length"], result["path"]), (0, []))

    def test_path_detours_around_four_shared_groups_without_elbow_or_wrist(self):
        left, right = features([0, 0, 0]), features([0, 0, 0])
        left["samples"][1]["groups"]["wrist"] = None
        right["samples"][1]["groups"]["elbow"] = None
        result = align_native_features(left, right, groups=list(GROUPS))
        self.assertEqual(result["status"], "aligned")
        self.assertEqual(result["distance"], 0)
        self.assertEqual(pairs(result), [(0, 0), (0, 1), (1, 2), (2, 2)])
        for step in result["path"]:
            self.assertTrue({"shoulder", "hip", "knee"} <= set(step["shared_groups"]))
            self.assertTrue({"elbow", "wrist"} & set(step["shared_groups"]))

    def test_group_denominators_count_only_path_steps_where_group_is_shared(self):
        left, right = features([0, 0]), features([1, 1])
        left["samples"][1]["groups"]["wrist"] = None
        result = align_native_features(left, right, groups=list(GROUPS))
        self.assertEqual(result["path_length"], 2)
        self.assertEqual(result["group_summaries"]["wrist"],
                         {"cost_sum": 1, "valid_path_steps": 1, "total_path_steps": 2, "mean_distance": 1})
        self.assertEqual(result["group_summaries"]["elbow"],
                         {"cost_sum": 2, "valid_path_steps": 2, "total_path_steps": 2, "mean_distance": 1})

    def test_no_path_with_fewer_than_four_shared_groups_is_null_not_zero(self):
        left, right = features([0, 1, 2]), features([0, 1, 2])
        left["samples"][1]["groups"]["elbow"] = None
        result = align_native_features(left, right, groups=SELECTED)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["reason_codes"], ["insufficient_alignment"])
        self.assertIsNone(result["distance"])
        self.assertIsNone(result["sum_cost"])
        self.assertEqual((result["path_length"], result["path"]), (0, []))

    def test_empty_sequences_are_unavailable(self):
        for a, b in (([], [0]), ([0], []), ([], [])):
            with self.subTest(a=a, b=b):
                result = align_native_features(features(a), features(b), groups=SELECTED)
                self.assertEqual(result["status"], "unavailable")
                self.assertIsNone(result["distance"])


class NativeDtwValidationTests(unittest.TestCase):
    def test_invalid_group_selection(self):
        for groups in (None, tuple(SELECTED), SELECTED + ["elbow"], ["shoulder", "hip", "knee"],
                       ["elbow", "wrist", "hip", "knee"], ["shoulder", "hip", "knee", "ankle"],
                       SELECTED + ["nose"], SELECTED + [None]):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                align_native_features(features([0]), features([0]), groups=groups)

    def test_invalid_or_missing_contract_fields(self):
        for field in ("sample_index", "source_frame_index", "timestamp_seconds", "groups"):
            left = features([0])
            del left["samples"][0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                align_native_features(left, features([0]), groups=SELECTED)
        for change in ({"schema_version": "old"}, {"samples": None}, {"samples": [None]}):
            left = {**features([0]), **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                align_native_features(left, features([0]), groups=SELECTED)

    def test_nonfinite_invalid_coordinates_and_implicit_missing_are_rejected(self):
        for pair in ([[math.nan, 0], [0, 0]], [[math.inf, 0], [0, 0]],
                     [[True, 0], [0, 0]], [[0, 0]], [[0, 0, 0], [0, 0]], "missing"):
            left = features([0])
            left["samples"][0]["groups"]["elbow"] = pair
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                align_native_features(left, features([0]), groups=SELECTED)
        left = features([0])
        del left["samples"][0]["groups"]["elbow"]
        with self.assertRaises(ValueError):
            align_native_features(left, features([0]), groups=SELECTED)

    def test_invalid_timeline_duplicate_or_reversed_fields_are_rejected(self):
        for field in ("sample_index", "source_frame_index", "timestamp_seconds"):
            for value in (-1, True, math.nan, math.inf):
                left = features([0, 1])
                left["samples"][1][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    align_native_features(left, features([0, 1]), groups=SELECTED)
        left = features([0, 1])
        left["samples"][1]["sample_index"] = 0
        with self.assertRaises(ValueError):
            align_native_features(left, features([0, 1]), groups=SELECTED)

    def test_repeated_source_frame_from_nearest_sampling_keeps_same_time_and_coordinates(self):
        left = features([0, 0, 1])
        left["samples"][1].update(source_frame_index=0, timestamp_seconds=0)
        result = align_native_features(left, deepcopy(left), groups=SELECTED)
        self.assertEqual(result["distance"], 0)
        self.assertEqual([step["left_source_frame_index"] for step in result["path"]], [0, 0, 4])
        for field in ("timestamp_seconds", "groups"):
            invalid = deepcopy(left)
            if field == "timestamp_seconds":
                invalid["samples"][1][field] = .01
            else:
                invalid["samples"][1][field]["elbow"] = None
            with self.subTest(field=field), self.assertRaises(ValueError):
                align_native_features(invalid, left, groups=SELECTED)

    def test_cross_side_and_invalid_sides_are_rejected_but_optional_side_is_supported(self):
        for side in ("LEFT", "right", "unknown", True):
            with self.subTest(side=side), self.assertRaises(ValueError):
                align_native_features(features([0]), features([0], side=side), groups=SELECTED)
        left, right = features([0]), features([0])
        del right["throwing_side"]
        self.assertEqual(align_native_features(left, right, groups=SELECTED)["status"], "aligned")


if __name__ == "__main__":
    unittest.main()
