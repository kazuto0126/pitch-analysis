"""Synthetic completeness checks; no footage, annotation files or model calls."""
from copy import deepcopy
from fractions import Fraction
import hashlib
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from pitch_analysis.analysis.native_similarity import GROUPS
from pitch_analysis.query.completeness import (
    POLICY,
    assess_completeness,
    fit_calibration,
    match_sequence,
)


SIGNATURE = [0., 2., 7., 3., 11., 5., 13., 17., 19., 23.]


def sequence(values=None, *, side="RIGHT", start=0, source_indices=None,
             fps="30/1", clip_id="synthetic"):
    """Build already-normalized features with distinct, deliberately simple poses."""
    values = list(SIGNATURE if values is None else values)
    indices = list(range(start, start + len(values))) if source_indices is None else list(source_indices)
    if len(values) != len(indices):
        raise ValueError("Fixture values and source indices must have equal lengths")
    samples = []
    for sample_index, (source_index, value) in enumerate(zip(indices, values)):
        groups = {}
        for number, group in enumerate(GROUPS):
            # Bilateral hip centre remains the origin; the other groups distinguish poses.
            x = 0. if group == "hip" else value * (number + 1) / 10
            y = number / 10
            groups[group] = [[x - .2, y], [x + .2, y + .1]]
        time = Fraction(source_index, 1) / Fraction(fps)
        samples.append({"sample_index": sample_index,
                        "source_frame_index": source_index,
                        "timestamp_seconds_fraction": str(time),
                        "timestamp_seconds": float(time),
                        "groups": groups})
    raw = [{"source_frame_index": index, "groups": list(GROUPS)}
           for index in range(indices[0], indices[-1] + 1)]
    return {"schema_version": "native-similarity-features-v1",
            "clip_id": clip_id, "throwing_side": side, "fps_fraction": fps,
            "source_video_sha256": "a" * 64,
            "original_frame_count": indices[-1] + 1,
            "window": {"start_frame": indices[0], "end_frame": indices[-1],
                       "end_inclusive": True, "raw_frame_count": len(raw)},
            "samples": samples, "sample_count": len(samples),
            "unique_sampled_source_frames": len(set(indices)),
            "eligible_groups": list(GROUPS),
            "raw_group_availability": raw,
            "pointwise_reliability": "unknown", "usable_for_analysis": None}


def template(pitcher="reference_a", *, features=None, pitch_id="one"):
    features = sequence() if features is None else deepcopy(features)
    features["source_video_sha256"] = hashlib.sha256(f"{pitcher}/{pitch_id}".encode()).hexdigest()
    return {"pitcher_id": pitcher, "pitch_id": pitch_id,
            "features": features}


def calibrated(side="RIGHT"):
    # These are synthetic training records, not hand-entered production boundaries.
    return fit_calibration(
        [{"full_cost": .2, "margin": 0., "throwing_side": side}] * 3,
        [{"full_cost": 2., "margin": -2., "throwing_side": side}] * 3,
        throwing_side=side,
    )


def candidates(result):
    return result["full"].get("candidates", [])


class CompletenessCalibrationTests(unittest.TestCase):
    def test_percentiles_and_separation_are_calculated_from_training_records(self):
        result = fit_calibration(
            [{"full_cost": 0., "margin": 10.}, {"full_cost": 10., "margin": 20.}],
            [{"full_cost": 20., "margin": 0.}, {"full_cost": 20., "margin": 2.}],
            throwing_side="RIGHT")
        self.assertEqual(result["status"], "calibrated")
        self.assertAlmostEqual(result["full_cost_max"], 9.5)
        self.assertAlmostEqual(result["margin_min"], 6.4)
        self.assertEqual(result["throwing_side"], "RIGHT")

    def test_missing_either_label_class_remains_unknown(self):
        positive = [{"full_cost": 1., "margin": 1.}]
        negative = [{"full_cost": 3., "margin": -1.}]
        for pos, neg in ((positive, []), ([], negative), ([], [])):
            with self.subTest(positive=bool(pos), negative=bool(neg)):
                self.assertEqual(fit_calibration(pos, neg, throwing_side="LEFT")["status"], "unknown")

    def test_equal_or_overlapping_margin_distributions_are_not_separated(self):
        for bad_margin in (1., 2.):
            with self.subTest(negative_margin=bad_margin):
                result = fit_calibration([{ "full_cost": 1., "margin": 1.}],
                                         [{"full_cost": 2., "margin": bad_margin}],
                                         throwing_side="RIGHT")
                self.assertEqual(result["status"], "unknown")

    def test_unknown_measurements_do_not_supply_a_missing_class(self):
        result = fit_calibration([{"full_cost": 1., "margin": 1.}],
                                 [{"full_cost": None, "margin": None}],
                                 throwing_side="RIGHT")
        self.assertEqual(result["status"], "unknown")

    def test_nonfinite_calibration_values_are_rejected(self):
        for value in (math.nan, math.inf, -math.inf):
            for key in ("full_cost", "margin"):
                with self.subTest(key=key, value=value):
                    record = {"full_cost": 1., "margin": 1.}
                    record[key] = value
                    with self.assertRaises(ValueError):
                        fit_calibration([record], [{"full_cost": 2., "margin": -1.}],
                                        throwing_side="RIGHT")

    def test_opposite_hand_training_record_is_rejected(self):
        with self.assertRaises(ValueError):
            fit_calibration([{"full_cost": 1., "margin": 1., "throwing_side": "LEFT"}],
                            [{"full_cost": 2., "margin": -1.}], throwing_side="RIGHT")

    def test_calibration_does_not_mutate_training_records(self):
        positive = [{"full_cost": .1, "margin": .5}]
        negative = [{"full_cost": 1., "margin": -.5}]
        before = deepcopy((positive, negative))
        fit_calibration(positive, negative, throwing_side="LEFT")
        self.assertEqual((positive, negative), before)


class CompletenessSequenceTests(unittest.TestCase):
    def test_padding_is_open_only_on_the_query_side(self):
        query = sequence([1000., 1001.] + SIGNATURE + [1002., 1003.], start=40)
        result = match_sequence(query, sequence())
        self.assertEqual(result["status"], "matched", result.get("reason_codes"))
        self.assertAlmostEqual(result["full_cost"], 0.)
        exact = [candidate for candidate in candidates(result)
                 if candidate["window"]["start_frame"] == 42
                 and candidate["window"]["end_frame"] == 51]
        self.assertTrue(exact, result)
        for candidate in exact:
            self.assertEqual({pair["template_sample_index"] for pair in candidate["path"]}, set(range(10)))

    def test_every_reported_step_includes_all_intermediate_pair_costs(self):
        query = sequence([0., 2., 7., 3., 100., 11., 5., 13., 17., 19., 23.])
        result = match_sequence(query, sequence())
        for candidate in candidates(result):
            pairs = candidate["path"]
            query_indices = {pair["query_sample_index"] for pair in pairs}
            template_indices = {pair["template_sample_index"] for pair in pairs}
            self.assertEqual(query_indices, set(range(min(query_indices), max(query_indices) + 1)))
            self.assertEqual(template_indices, set(range(10)))
            if 4 in query_indices:
                self.assertGreater(candidate["cost"], 0.)
        self.assertTrue(candidates(result), result)

    def test_missing_required_joint_cannot_be_a_zero_cost_match(self):
        query = sequence()
        for row in query["samples"]:
            row["groups"]["shoulder"] = None
        for row in query["raw_group_availability"]:
            row["groups"].remove("shoulder")
        result = match_sequence(query, sequence())
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["full_cost"])

    def test_absent_both_arm_groups_cannot_be_replaced_by_the_legs(self):
        query = sequence()
        for row in query["samples"]:
            row["groups"]["elbow"] = None
            row["groups"]["wrist"] = None
        for row in query["raw_group_availability"]:
            row["groups"] = [group for group in GROUPS if group not in ("elbow", "wrist")]
        result = match_sequence(query, sequence())
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["full_cost"])

    def test_raw_frame_evidence_is_required_even_when_every_sample_has_coordinates(self):
        query = sequence()
        del query["raw_group_availability"]
        result = match_sequence(query, sequence())
        self.assertEqual(result["status"], "unknown")
        self.assertIn("raw_group_evidence_unavailable", result["reason_codes"])

    def test_incomplete_raw_evidence_is_not_filled_from_samples(self):
        query = sequence()
        query["raw_group_availability"].pop(3)
        result = match_sequence(query, sequence())
        self.assertEqual(result["status"], "unknown")

    def test_missing_raw_shoulders_are_not_hidden_by_resampled_coverage(self):
        query = sequence(source_indices=list(range(0, 20, 2)), fps="60/1")
        for raw in query["raw_group_availability"]:
            if raw["source_frame_index"] % 2:
                raw["groups"].remove("shoulder")
        result = match_sequence(query, sequence())
        self.assertFalse(any(candidate.get("band_support") for candidate in candidates(result)))

    def test_duplicate_source_frames_cannot_supply_all_three_bands(self):
        query = sequence([0.] * 5 + [23.] * 5, source_indices=[0] * 5 + [1] * 5)
        result = match_sequence(query, sequence())
        self.assertFalse(any(candidate.get("band_support") for candidate in candidates(result)))

    def test_template_must_cover_its_entire_sequence(self):
        # An exact match of the middle cannot omit expensive template ends.
        result = match_sequence(sequence(), sequence([1000., 1001.] + SIGNATURE + [1002., 1003.]))
        if result["full_cost"] is not None:
            self.assertGreater(result["full_cost"], 0.)
        for candidate in candidates(result):
            self.assertEqual({pair["template_sample_index"] for pair in candidate["path"]}, set(range(14)))

    def test_reversed_motion_is_not_an_exact_forward_match(self):
        result = match_sequence(sequence(list(reversed(SIGNATURE))), sequence())
        self.assertTrue(result["full_cost"] is None or result["full_cost"] > 0.)

    def test_competitor_costs_are_not_reported_as_biomechanical_events(self):
        result = match_sequence(sequence(), sequence())
        self.assertIn("prefix_removed", result)
        self.assertIn("suffix_removed", result)
        self.assertNotIn("approximate_release", result)
        self.assertNotIn("foot_plant", result)

    def test_nonfinite_coordinate_is_rejected(self):
        query = sequence()
        query["samples"][2]["groups"]["elbow"][0][0] = math.nan
        with self.assertRaises(ValueError):
            match_sequence(query, sequence())

    def test_nonmonotonic_source_indices_are_rejected(self):
        query = sequence()
        query["samples"][3]["source_frame_index"] = 1
        with self.assertRaises(ValueError):
            match_sequence(query, sequence())

    def test_one_source_frame_cannot_have_conflicting_coordinates(self):
        query = sequence([0., 1.] + SIGNATURE[2:], source_indices=[0, 0] + list(range(1, 9)))
        with self.assertRaises(ValueError):
            match_sequence(query, sequence())

    def test_match_does_not_mutate_features_or_global_policy(self):
        query, reference = sequence(), sequence()
        before, policy = deepcopy((query, reference)), deepcopy(POLICY)
        match_sequence(query, reference)
        self.assertEqual((query, reference), before)
        self.assertEqual(POLICY, policy)


class CompletenessAssessmentTests(unittest.TestCase):
    def test_two_distinct_same_hand_pitchers_can_support_the_known_sequence(self):
        result = assess_completeness(sequence(), [template("a"), template("b")], calibrated())
        self.assertEqual(result["status"], "supported", result.get("reason_codes"))
        self.assertEqual(set(result["supporting_pitchers"]), {"a", "b"})
        self.assertEqual((result["window"]["start_frame"], result["window"]["end_frame"]), (0, 9))

    def test_multiple_clips_of_one_pitcher_do_not_replace_a_second_pitcher(self):
        result = assess_completeness(sequence(), [template("a", pitch_id="one"),
                                                 template("a", pitch_id="two")], calibrated())
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["window"])

    def test_opposite_hand_template_cannot_supply_the_second_vote(self):
        result = assess_completeness(sequence(), [template("a"),
                                                 template("b", features=sequence(side="LEFT"))], calibrated())
        self.assertEqual(result["status"], "unknown")

    def test_query_copies_cannot_supply_template_votes_even_with_different_pitcher_ids(self):
        references = [template("a"), template("b")]
        for item in references:
            item["features"]["source_video_sha256"] = "a" * 64
        result = assess_completeness(sequence(), references, calibrated())
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["window"])

    def test_opposite_hand_calibration_stays_unknown(self):
        result = assess_completeness(sequence(), [template("a"), template("b")], calibrated("LEFT"))
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["window"])

    def test_unseparated_training_cannot_be_overridden_by_a_perfect_match(self):
        calibration = fit_calibration([], [], throwing_side="RIGHT")
        result = assess_completeness(sequence(), [template("a"), template("b")], calibration)
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["window"])

    def test_static_query_does_not_become_a_full_motion_by_warping(self):
        result = assess_completeness(sequence([0.] * 20), [template("a"), template("b")], calibrated())
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["window"])

    def test_two_disjoint_perfect_sequences_are_not_resolved_by_the_earliest_one(self):
        query = sequence(SIGNATURE + [1000.] * 3 + SIGNATURE)
        result = assess_completeness(query, [template("a"), template("b")], calibrated())
        self.assertEqual(result["status"], "unknown")
        self.assertIn("multiple_candidate_sequences", result["reason_codes"])
        self.assertIsNone(result["window"])

    def test_overlapping_but_inconsistent_windows_do_not_form_a_consensus(self):
        query = sequence(SIGNATURE + SIGNATURE)
        references = [template("a"), template("b", features=sequence(SIGNATURE + SIGNATURE))]
        result = assess_completeness(query, references, calibrated())
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["window"])

    def test_strict_margin_boundary_is_not_a_supported_match(self):
        query = sequence()
        measurements = match_sequence(query, sequence())
        calibration = calibrated()
        calibration["margin_min"] = measurements["margin"]
        result = assess_completeness(query, [template("a"), template("b")], calibration)
        self.assertEqual(result["status"], "unknown")

    def test_source_frame_times_are_preserved_without_a_container_shift(self):
        query = sequence([1000.] + SIGNATURE + [1001.], start=21, fps="30000/1001")
        result = assess_completeness(query, [template("a"), template("b")], calibrated())
        self.assertEqual(result["status"], "supported", result.get("reason_codes"))
        window = result["window"]
        self.assertEqual((window["start_frame"], window["end_frame"]), (22, 31))
        if "start_seconds_fraction" in window:
            self.assertEqual(Fraction(window["start_seconds_fraction"]), Fraction(22 * 1001, 30000))
        if "end_seconds_fraction" in window:
            self.assertEqual(Fraction(window["end_seconds_fraction"]), Fraction(31 * 1001, 30000))

    def test_success_keeps_joint_accuracy_and_human_acceptance_unknown(self):
        result = assess_completeness(sequence(), [template("a"), template("b")], calibrated())
        self.assertEqual(result["pointwise_reliability"], "unknown")
        self.assertIsNone(result["usable_for_analysis"])
        self.assertIsNone(result.get("precise_biomechanical_events"))
        self.assertNotEqual(result.get("evidence_status"), "human_accepted")
        self.assertEqual(result.get("new_inference_calls", 0), 0)

    def test_assessment_is_pure_and_cannot_read_annotation_or_model_files(self):
        query, references, calibration = sequence(), [template("a"), template("b")], calibrated()
        before = deepcopy((query, references, calibration))
        with patch("builtins.open", side_effect=AssertionError("No file access")), \
                patch.object(Path, "open", side_effect=AssertionError("No file access")):
            result = assess_completeness(query, references, calibration)
        self.assertEqual(result["status"], "supported", result.get("reason_codes"))
        self.assertEqual((query, references, calibration), before)


if __name__ == "__main__":
    unittest.main()
