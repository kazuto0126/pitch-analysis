"""Common-mask, complete-roster native similarity aggregation without file access."""
from copy import deepcopy
from hashlib import sha256
from fractions import Fraction
import unittest
from unittest.mock import patch

from pitch_analysis.analysis.native_similarity import GROUPS, POLICY
from pitch_analysis.analysis.native_similarity_comparison import compare_native_query


def digest(label):
    return sha256(label.encode()).hexdigest()


def features(value=0., *, source="query", side="RIGHT", eligible=None):
    return {"schema_version": "native-similarity-features-v1", "status": "features_prepared",
            "policy": deepcopy(POLICY), "throwing_side": side, "source_video_sha256": digest(source),
            "eligible_groups": list(GROUPS if eligible is None else eligible),
            "samples": [{"sample_index": i, "source_frame_index": i * 2, "timestamp_seconds": i / 30,
                         "groups": {group: [[value, 0.], [value, 0.]] for group in GROUPS}}
                        for i in range(3)]}


def roster():
    return [{"id": f"p{i}", "display_name": f"Pitcher {i}", "throws": "RIGHT" if i < 3 else "LEFT"}
            for i in range(6)]


def reference(person, index, value=0., *, eligible=None):
    source = f"{person}-{index}"
    side = "RIGHT" if person < 3 else "LEFT"
    return {"pitcher_id": f"p{person}", "pitch_id": f"pitch_{index}", "throwing_side": side,
            "source_video_sha256": digest(source),
            "features": features(value, source=source, side=side, eligible=eligible)}


def complete_references():
    return [reference(person, index, person + 1.) for person in range(6) for index in range(3)]


class NativeComparisonAggregationTests(unittest.TestCase):
    def test_six_rows_same_side_only_and_every_reference_reported_without_io_or_mutation(self):
        query, refs, people = features(), complete_references(), roster()
        before = deepcopy((query, refs, people))
        with patch("builtins.open", side_effect=AssertionError("pure API must not open files")):
            result = compare_native_query(query, refs, people)
        self.assertEqual(result["status"], "compared")
        self.assertEqual(len(result["pitchers"]), 6)
        self.assertEqual([row["pitcher_id"] for row in result["pitchers"]], [f"p{i}" for i in range(6)])
        self.assertEqual([row["status"] for row in result["pitchers"]], ["compared"] * 3 + ["not_applicable"] * 3)
        self.assertEqual(len(result["reference_comparisons"]), 18)
        self.assertEqual(result["counts"]["alignment_attempts"], 9)
        self.assertEqual(result["counts"]["other_side_references"], 9)
        for row, expected in zip(result["ranking"], [1., 2., 3.], strict=True):
            self.assertAlmostEqual(row["distance"], expected)
        for row in result["pitchers"]:
            self.assertEqual(row["pointwise_reliability"], "unknown")
            self.assertIsNone(row["usable_for_analysis"])
        alignment = result["reference_comparisons"][0]["alignment"]
        self.assertEqual(alignment["path_length"], 3)
        self.assertEqual(alignment["path"][2]["left_source_frame_index"], 4)
        self.assertEqual(alignment["group_summaries"]["wrist"]["valid_path_steps"], 3)
        self.assertEqual((query, refs, people), before)

    def test_median_with_three_clips_resists_outlier_and_per_group_medians_are_explicit(self):
        refs = complete_references()
        refs[:3] = [reference(0, i, value) for i, value in enumerate([1., 3., 100.])]
        result = compare_native_query(features(), refs, roster())
        first = result["pitchers"][0]
        self.assertEqual(first["valid_reference_count"], 3)
        self.assertAlmostEqual(first["distance"], 3.)
        for value in first["per_group_median_distances"].values():
            self.assertAlmostEqual(value, 3.)
        self.assertEqual(first["per_group_valid_reference_counts"], {group: 3 for group in GROUPS})

    def test_under_three_valid_clips_has_no_player_distance_or_partial_ranking(self):
        refs = [ref for ref in complete_references() if not (ref["pitcher_id"] == "p2" and ref["pitch_id"] == "pitch_2")]
        result = compare_native_query(features(), refs, roster())
        self.assertEqual(result["status"], "incomplete_reference_coverage")
        self.assertIsNone(result["ranking"])
        self.assertEqual(result["pitchers"][0]["distance"], 1.)
        self.assertEqual(result["pitchers"][2]["valid_reference_count"], 2)
        self.assertEqual(result["pitchers"][2]["status"], "insufficient_reference_pitches")
        self.assertIsNone(result["pitchers"][2]["distance"])
        self.assertTrue(all(row["rank"] is None for row in result["pitchers"]))

    def test_equal_distance_ties_share_competition_rank_and_keep_roster_order(self):
        refs = [reference(person, index, 1. if person < 2 else 2.) for person in range(3) for index in range(3)]
        people = roster()
        people[0], people[1] = people[1], people[0]
        result = compare_native_query(features(), refs, people)
        self.assertEqual([(row["pitcher_id"], row["rank"]) for row in result["ranking"]],
                         [("p1", 1), ("p0", 1), ("p2", 3)])

    def test_left_query_only_compares_left_references(self):
        result = compare_native_query(features(side="LEFT"), complete_references(), roster())
        self.assertEqual([row["pitcher_id"] for row in result["ranking"]], ["p3", "p4", "p5"])
        self.assertEqual(result["counts"]["aligned_references"], 9)

    def test_empty_bank_keeps_all_roster_rows_and_null_ranking(self):
        result = compare_native_query(features(), [], roster())
        self.assertEqual(result["status"], "incomplete_reference_coverage")
        self.assertEqual(len(result["pitchers"]), 6)
        self.assertEqual(result["counts"]["total_references"], 0)
        self.assertIsNone(result["ranking"])


class NativeComparisonEvidenceTests(unittest.TestCase):
    def test_query_source_is_excluded_before_global_mask_and_reference_count(self):
        refs = complete_references()
        source = refs[0]["source_video_sha256"]
        query = features()
        query["source_video_sha256"] = source
        refs[0]["features"]["eligible_groups"] = ["shoulder"]
        result = compare_native_query(query, refs, roster())
        self.assertEqual(result["reference_comparisons"][0]["reason_codes"], ["same_source_as_query"])
        self.assertIsNone(result["reference_comparisons"][0]["alignment"])
        self.assertEqual(result["counts"]["self_source_exclusions"], 1)
        self.assertEqual(result["global_groups"], list(GROUPS))
        self.assertEqual(result["pitchers"][0]["valid_reference_count"], 2)
        self.assertIsNone(result["ranking"])

    def test_all_ready_clips_define_one_global_mask_without_cherry_picking(self):
        refs = complete_references()
        refs[0]["features"]["eligible_groups"].remove("ankle")
        refs[3]["features"]["eligible_groups"].remove("wrist")
        # An opposite-hand clip cannot remove a same-hand feature.
        refs[9]["features"]["eligible_groups"] = ["shoulder"]
        result = compare_native_query(features(), refs, roster())
        self.assertEqual(result["global_groups"], ["shoulder", "elbow", "hip", "knee"])
        self.assertEqual(result["status"], "compared")
        for comparison in result["reference_comparisons"][:9]:
            self.assertEqual(comparison["alignment"]["groups"], result["global_groups"])

    def test_bad_global_intersection_produces_no_distances_even_for_otherwise_good_players(self):
        refs = complete_references()
        refs[0]["features"]["eligible_groups"].remove("elbow")
        refs[3]["features"]["eligible_groups"].remove("wrist")
        result = compare_native_query(features(), refs, roster())
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["global_groups"], ["shoulder", "hip", "knee", "ankle"])
        self.assertIn("insufficient_global_group_coverage", result["reason_codes"])
        self.assertEqual(result["counts"]["alignment_attempts"], 0)
        self.assertTrue(all(row["distance"] is None for row in result["pitchers"]))
        self.assertTrue(all(row["alignment"] is None for row in result["reference_comparisons"]))

    def test_query_coverage_also_limits_every_comparison_mask(self):
        query = features(eligible=["shoulder", "wrist", "hip", "knee"])
        result = compare_native_query(query, complete_references(), roster())
        self.assertEqual(result["global_groups"], query["eligible_groups"])
        self.assertEqual(result["status"], "compared")
        for comparison in result["reference_comparisons"][:9]:
            self.assertEqual(comparison["alignment"]["groups"], query["eligible_groups"])

    def test_unprepared_reference_is_reported_and_excluded_from_mask(self):
        refs = complete_references()
        refs[0]["features"].update(status="insufficient_evidence", eligible_groups=[])
        result = compare_native_query(features(), refs, roster())
        self.assertEqual(result["global_groups"], list(GROUPS))
        self.assertEqual(result["counts"]["unprepared_references"], 1)
        self.assertEqual(result["reference_comparisons"][0]["reason_codes"], ["reference_features_not_prepared"])
        self.assertEqual(result["status"], "incomplete_reference_coverage")

    def test_unprepared_query_is_not_compared(self):
        query = features()
        query["status"] = "insufficient_evidence"
        result = compare_native_query(query, complete_references(), roster())
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIn("query_features_not_prepared", result["reason_codes"])
        self.assertEqual(result["counts"]["alignment_attempts"], 0)
        self.assertIsNone(result["ranking"])

    def test_sparse_path_failure_remains_visible_and_cannot_count_towards_three(self):
        refs = complete_references()
        for group in ("shoulder", "elbow", "wrist"):
            refs[0]["features"]["samples"][1]["groups"][group] = None
        result = compare_native_query(features(), refs, roster())
        failed = result["reference_comparisons"][0]
        self.assertEqual(failed["status"], "unavailable")
        self.assertEqual(failed["reason_codes"], ["insufficient_alignment"])
        self.assertIsNone(failed["alignment"]["distance"])
        self.assertEqual(result["counts"]["unalignable_references"], 1)
        self.assertEqual(result["counts"]["aligned_references"], 8)
        self.assertIsNone(result["ranking"])

    def test_group_median_denominator_does_not_treat_missing_as_zero(self):
        refs = complete_references()
        for sample in refs[0]["features"]["samples"]:
            sample["groups"]["wrist"] = None
        result = compare_native_query(features(), refs, roster())
        first = result["pitchers"][0]
        self.assertEqual(first["valid_reference_count"], 3)
        self.assertEqual(first["per_group_valid_reference_counts"]["wrist"], 2)
        self.assertEqual(first["per_group_median_distances"]["wrist"], 1.)


class NativeComparisonValidationTests(unittest.TestCase):
    def test_duplicate_reference_source_even_under_different_pitcher_is_rejected(self):
        refs = complete_references()
        refs[3]["source_video_sha256"] = refs[0]["source_video_sha256"]
        refs[3]["features"]["source_video_sha256"] = refs[0]["source_video_sha256"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            compare_native_query(features(), refs, roster())


    def test_featureless_excluded_reference_is_visible_without_changing_distances(self):
        refs=complete_references()
        original=compare_native_query(features(),refs,roster())
        refs.append({'pitcher_id':'p0','pitch_id':'no_window','throwing_side':'RIGHT',
                     'source_video_sha256':digest('no_window'),'features':None,
                     'status':'excluded','reason_codes':['multiple_activity_windows']})
        result=compare_native_query(features(),refs,roster())
        self.assertEqual(result['counts']['total_references'],19)
        self.assertEqual(result['counts']['missing_feature_references'],1)
        self.assertEqual(result['pitchers'][0]['reference_count'],4)
        self.assertEqual(result['pitchers'][0]['feature_ready_reference_count'],3)
        self.assertEqual(result['pitchers'][0]['valid_reference_count'],3)
        self.assertEqual(result['ranking'],original['ranking'])
        self.assertEqual(result['pitchers'][0]['distance'],original['pitchers'][0]['distance'])
        excluded=result['reference_comparisons'][-1]
        self.assertIsNone(excluded['alignment'])
        self.assertIsNone(excluded['feature_evidence'])
        self.assertIn('multiple_activity_windows',excluded['reason_codes'])

    def test_accidental_feature_absence_is_not_silently_ignored(self):
        for change in ({'features':None},{'features':None,'status':'excluded','reason_codes':[]}):
            refs=complete_references();refs[0].update(change)
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'absent features'):
                compare_native_query(features(),refs,roster())

    def test_four_group_comparison_still_explains_all_six_groups(self):
        result=compare_native_query(features(eligible=['shoulder','elbow','hip','knee']),complete_references(),roster())
        self.assertEqual(result['status'],'compared')
        self.assertEqual(set(result['common_group_evidence']),set(GROUPS))
        for row in result['pitchers']:
            self.assertEqual(set(row['per_group_evidence']),set(GROUPS))
        excluded=result['pitchers'][0]['per_group_evidence']['wrist']
        self.assertIsNone(excluded['median_distance'])
        self.assertEqual(excluded['status'],'excluded_from_common_mask')
        self.assertIn('query_group_coverage_insufficient',excluded['reason_codes'])
        self.assertEqual(result['pitchers'][3]['per_group_evidence']['wrist']['reason_codes'],['different_throwing_side'])

    def test_resampled_duplicates_cannot_become_raw_coverage_denominator(self):
        query=features()
        order=[0,1,2,2,3,4]
        sample=deepcopy(query['samples'][0])
        query.update(original_frame_count=5,fps_fraction='24/1',sample_count=6,unique_sampled_source_frames=5,
                     window={'start_frame':0,'end_frame':4,'end_inclusive':True,'raw_frame_count':5,'duration_seconds':1/6},
                     groups={group:{'raw_coordinate_frames':4,'normalized_raw_frames':4,'raw_frame_denominator':5,
                                    'coordinate_coverage':.8,'normalized_coverage':.8} for group in GROUPS})
        query['samples']=[{**deepcopy(sample),'sample_index':i,'source_frame_index':frame,
                           'timestamp_seconds':float(Fraction(frame,24))} for i,frame in enumerate(order)]
        result=compare_native_query(query,complete_references(),roster())
        evidence=result['query_feature_evidence']
        self.assertEqual(evidence['comparison_sample_count'],6)
        self.assertEqual(evidence['unique_sampled_source_frames'],5)
        self.assertEqual(evidence['window']['duration_seconds'],1/6)
        self.assertEqual(evidence['groups']['wrist']['raw_frame_denominator'],5)
        self.assertEqual(evidence['groups']['wrist']['normalized_coverage'],.8)
        # Minimal mathematical fixtures have no measured original denominators.
        self.assertIsNone(result['reference_comparisons'][0]['feature_evidence']['groups']['wrist']['raw_frame_denominator'])

    def test_duplicate_pitch_identity_is_rejected(self):
        refs = complete_references()
        refs[1]["pitch_id"] = refs[0]["pitch_id"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            compare_native_query(features(), refs, roster())

    def test_policy_mismatch_is_rejected_even_on_unprepared_or_opposite_side_reference(self):
        for target in (0, 9):
            refs = complete_references()
            refs[target]["features"]["policy"]["sampling_hz"] = 29
            refs[target]["features"]["status"] = "insufficient_evidence"
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "policy"):
                compare_native_query(features(), refs, roster())
        query = features()
        del query["policy"]
        with self.assertRaisesRegex(ValueError, "policy"):
            compare_native_query(query, [], roster())

    def test_roster_must_have_unique_six_with_three_of_each_hand(self):
        for change in ("missing", "duplicate", "side", "name"):
            people = roster()
            if change == "missing":
                people.pop()
            elif change == "duplicate":
                people[1]["id"] = people[0]["id"]
            elif change == "side":
                people[0]["throws"] = "LEFT"
            else:
                people[0]["display_name"] = ""
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare_native_query(features(), [], people)

    def test_reference_provenance_mismatch_and_unknown_pitcher_are_rejected(self):
        for field, value in (("throwing_side", "LEFT"), ("source_video_sha256", digest("different")),
                             ("pitcher_id", "unknown"), ("pitch_id", "")):
            refs = complete_references()
            refs[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare_native_query(features(), refs, roster())

    def test_missing_or_noncanonical_comparison_fields_are_rejected(self):
        for field, value in (("source_video_sha256", "bad"), ("throwing_side", None),
                             ("eligible_groups", ["shoulder", "shoulder"]),
                             ("eligible_groups", ["nose"]), ("status", "assumed_ready")):
            query = features()
            query[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                compare_native_query(query, [], roster())


if __name__ == "__main__":
    unittest.main()
