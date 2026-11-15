"""Automatic support evidence stays distinct from event truth and comparison."""
from copy import deepcopy
from fractions import Fraction
from contextlib import redirect_stdout
from io import StringIO
import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch
import test_query_motion as fixture
import test_query_comparison as saved_fixture
from pitch_analysis.query.boundaries import POLICY, assess_query_boundaries, write_query_boundary_assessment
from pitch_analysis.native_pose_io import read_json


class BoundaryMathTests(unittest.TestCase):
    def test_single_activity_has_context_without_claiming_gt_or_changing_inputs(self):
        rows=fixture.native_motion()
        before=deepcopy(rows)
        result=assess_query_boundaries(rows,fps_fraction="30")
        self.assertEqual(result["status"],"bracketed_activity",result["reason_codes"])
        self.assertEqual(result["throwing_side"],"RIGHT")
        self.assertEqual(len(result["burst_candidates"]),1)
        self.assertIsNotNone(result["prefix_context"])
        self.assertIsNotNone(result["recovery_context"])
        self.assertIsNone(result["motion_completeness_confirmed"])
        self.assertFalse(result["human_ground_truth"])
        self.assertFalse(result["suggested_window_used_for_distance"])
        self.assertEqual(rows,before)
        result["policy"]["development_revision"]=99
        self.assertEqual(POLICY["development_revision"],1)

    def test_translation_and_scale_leave_boundaries_unchanged(self):
        first=assess_query_boundaries(fixture.native_motion(),fps_fraction="30")
        second=assess_query_boundaries(fixture.native_motion(translation=(120.,-75.),scale=2.5),fps_fraction="30")
        self.assertEqual(first["suggested_window"],second["suggested_window"])
        self.assertEqual(first["status"],second["status"])

    def test_left_right_signal_swap_keeps_context(self):
        left=assess_query_boundaries(fixture.native_motion(left=60.,right=5.),fps_fraction="30")
        right=assess_query_boundaries(fixture.native_motion(),fps_fraction="30")
        self.assertEqual(left["throwing_side"],"LEFT")
        self.assertEqual(left["suggested_window"],right["suggested_window"])

    def test_static_and_two_bursts_do_not_manufacture_one_complete_pitch(self):
        static=assess_query_boundaries(fixture.native_motion(intervals=()),fps_fraction="30")
        double=assess_query_boundaries(fixture.native_motion(seconds=5,intervals=((.5,1.5),(3,4))),fps_fraction="30")
        self.assertEqual(static["status"],"unresolved")
        self.assertIsNone(static["suggested_window"])
        self.assertEqual(double["reason_codes"],["multiple_arm_activity_bursts"])
        self.assertIsNone(double["suggested_window"])

    def test_clip_cut_during_activity_remains_unresolved(self):
        result=assess_query_boundaries(fixture.native_motion(seconds=1,intervals=((0,1),)),fps_fraction="30")
        self.assertEqual(result["status"],"unresolved")
        self.assertIsNone(result["suggested_window"])

    def test_missing_legs_are_not_inferred_from_arm_motion(self):
        rows=fixture.native_motion()
        for row in rows:
            fixture.missing(row,["LEFT_ANKLE"])
        result=assess_query_boundaries(rows,fps_fraction="30")
        self.assertEqual(result["status"],"unresolved")
        self.assertIn("no_initial_support_context",result["reason_codes"])
        self.assertTrue(all(value is None for value in result["signal_evidence"]["support_posture_by_frame"]))

    def test_fractional_and_low_fps_preserve_source_frame_time(self):
        for rate in ("24","30000/1001","60"):
            with self.subTest(rate=rate):
                result=assess_query_boundaries(fixture.native_motion(fps=rate),fps_fraction=rate)
                self.assertEqual(result["status"],"bracketed_activity",result["reason_codes"])
                window=result["suggested_window"]
                self.assertEqual(Fraction(window["end_seconds_fraction"]),Fraction(window["end_frame"])/Fraction(rate))

    def test_scores_and_metadata_do_not_override_native_signal(self):
        rows=fixture.native_motion()
        expected=assess_query_boundaries(rows,fps_fraction="30")
        for row in rows:
            row["model_selection"].update(throwing_side="LEFT",release_frame=1)
            for point in row["landmarks"]:
                point["native_score"]=.00001
        self.assertEqual(assess_query_boundaries(rows,fps_fraction="30"),expected)

    def test_timeline_error_fails_instead_of_retiming(self):
        rows=fixture.native_motion();rows[4]["timestamp_ms"]+=5
        with self.assertRaises(ValueError):
            assess_query_boundaries(rows,fps_fraction="30")

    def test_later_small_arm_and_leg_motion_does_not_extend_first_recovery(self):
        rows=fixture.native_motion(seconds=6)
        for row in rows[90:]:
            for point in row['landmarks']:
                if point['name'].endswith(('KNEE','ANKLE')):
                    point['x_px']+=8*math.sin(row['frame_index']/8)
                elif point['name'].endswith(('ELBOW','WRIST')):
                    point['x_px']+=math.sin(row['frame_index']/8)
        result=assess_query_boundaries(rows,fps_fraction='30')
        self.assertEqual(result['status'],'bracketed_activity',result['reason_codes'])
        self.assertLess(result['suggested_window']['end_frame'],90)


class SavedBoundaryTests(unittest.TestCase):
    def setUp(self):
        saved_fixture.QueryDistanceTests.setUp(self)
    make_query=saved_fixture.QueryDistanceTests.make_query
    snapshot=saved_fixture.QueryDistanceTests.snapshot

    def test_saved_query_assessment_is_exclusive_and_inference_free(self):
        before=self.snapshot(self.query_dir)
        with patch('pitch_analysis.query.pose.IsolatedOnnxTransport',side_effect=AssertionError('no inference')):
            result=write_query_boundary_assessment(self.root,self.query_dir,self.output)
        self.assertEqual(result,read_json(self.output/'boundaries.json'))
        self.assertEqual(result['new_inference_calls'],0)
        self.assertEqual(self.snapshot(self.query_dir),before)
        with self.assertRaises(ValueError):
            write_query_boundary_assessment(self.root,self.query_dir,self.output)

    def test_tampered_source_is_refused_without_output(self):
        with (self.query_dir/'pose/native_keypoints.jsonl').open('a') as sink:sink.write('\n')
        with self.assertRaises(ValueError):
            write_query_boundary_assessment(self.root,self.query_dir,self.output)
        self.assertFalse(self.output.exists())

    def test_early_query_refusal_reports_missing_pose_and_original_reason(self):
        source = self.query_dir / "job.json"
        job = read_json(source)
        job.update(status="insufficient_evidence", reason_codes=["ambiguous_foreground_subjects"])
        job.pop("pose_ref")
        job.pop("motion_ref")
        source.write_text(json.dumps(job), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, r"pose and motion evidence.*ambiguous_foreground_subjects"):
            write_query_boundary_assessment(self.root, self.query_dir, self.output)
        self.assertFalse(self.output.exists())


class BoundaryCliTests(unittest.TestCase):
    def test_completed_unresolved_assessment_is_not_presented_as_failure_or_comparison(self):
        from pitch_analysis.cli import main
        result={'status':'unresolved','reason_codes':['no_recovery_support_context'],'suggested_window':None}
        with patch('sys.argv',['pitch-analysis','assess-query-boundaries','saved','--output','new']), \
                patch('pitch_analysis.query.boundaries.write_query_boundary_assessment',return_value=result) as call, \
                redirect_stdout(StringIO()) as stream:
            main()
        call.assert_called_once_with(Path.cwd(),'saved','new')
        self.assertIn('"used_for_distance": false',stream.getvalue())
        self.assertIn('"status": "unresolved"',stream.getvalue())

    def test_invalid_source_is_nonzero(self):
        from pitch_analysis.cli import main
        with patch('sys.argv',['pitch-analysis','assess-query-boundaries','saved','--output','new']), \
                patch('pitch_analysis.query.boundaries.write_query_boundary_assessment',side_effect=ValueError('changed SHA')), \
                redirect_stdout(StringIO()),self.assertRaises(SystemExit) as caught:
            main()
        self.assertEqual(caught.exception.code,1)


if __name__=='__main__':unittest.main()
