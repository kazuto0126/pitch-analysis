from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import run_g1_shoe_motion_trial as runner


class ShoeMotionRunnerTests(TestCase):
    def test_trim_rebases_time_and_never_reads_a_pair_across_cut(self):
        fps = Fraction(30000, 1001)
        rows = [{"frame_index": index, "timestamp_ms": float(index * 1000 / fps)} for index in range(6)]
        speeds = [(None, None), (1, 1), (2, 2), (None, 3), (4, None), (5, 5)]
        bursts = [{"start_frame": 1, "end_frame": 2}]

        def assess(frames, *, fps_fraction):
            self.assertEqual([row["frame_index"] for row in frames], [0, 1, 2])
            self.assertEqual([row["timestamp_ms"] for row in frames],
                             [float(index * 1000 / fps) for index in range(3)])
            self.assertEqual(fps_fraction, str(fps))
            return {"throwing_side": "LEFT", "burst_candidates": bursts}

        def predict(view_speeds, candidates, *, fps, throwing_side):
            self.assertEqual(view_speeds, [(None, None), (None, 3), (4, None)])
            self.assertEqual(candidates, bursts)
            self.assertEqual(fps, Fraction(30000, 1001))
            self.assertEqual(throwing_side, "LEFT")
            return {"start": None, "end": None}

        result = runner.classify_view(rows, speeds, [2, 4], fps, assess=assess, predict=predict)
        self.assertEqual(result["shoe_pairs"], {"total": 2, "left": 1, "right": 1, "both": 0})
        self.assertEqual(rows[2]["frame_index"], 2)
        self.assertEqual(speeds[2], (2, 2))

    def test_holdout_requires_both_full_movies_and_all_four_retained_ends(self):
        data = {"fps": "30/1", "views": {"complete": [0, 99], "head_cut": [25, 99], "tail_cut": [0, 74]}}
        events = {"start": [20, 20], "end": [80, 80]}
        cases = {"left": data, "right": data}
        labels = {key: {"side": key.upper(), "events": events} for key in cases}
        predictions = {
            key: {"complete": {"start": 20, "end": 80}, "head_cut": {"start": None, "end": 55},
                  "tail_cut": {"start": 20, "end": None}}
            for key in cases
        }
        self.assertTrue(runner.score_stage("holdout", cases, labels, predictions)["passed"])
        predictions["left"]["tail_cut"]["end"] = 74
        result = runner.score_stage("holdout", cases, labels, predictions)
        self.assertFalse(result["passed"])
        self.assertEqual(result["false_complete"], {"count": 1, "total": 4})
        self.assertFalse(result["gates"]["tail_cut_left"])

    def test_failed_development_does_not_classify_holdout_or_load_its_labels(self):
        inputs = {"development": {}, "holdout": {}}
        calls = []

        def classify(stage, cases):
            calls.append(("predict", stage))
            return {}, 2263

        def labels(stage):
            calls.append(("read", stage))
            self.assertEqual(calls[0], ("predict", "development"))
            return {}

        with (
            TemporaryDirectory() as temp,
            patch.object(runner, "OUT", Path(temp)),
            patch.object(runner, "validate_cohort"),
            patch.object(runner, "score_stage", return_value={"passed": False}),
        ):
            results = runner.evaluate_stages(inputs, labels, classify=classify)
            self.assertEqual(list(results), ["development"])
            self.assertFalse((Path(temp) / "holdout.json").exists())
        self.assertEqual(calls, [("predict", "development"), ("read", "development")])

    def test_watchdog_stopped_result_cannot_be_adopted_even_if_stage_files_exist(self):
        log = {"exit_code": 0, "stop_reason": "working_set_limit_exceeded"}
        with (
            TemporaryDirectory() as temp,
            patch.object(runner, "OUT", Path(temp)),
            patch.object(runner, "_claim", return_value=({"max_seconds": 120, "max_working_set_mib": 384}, None)),
            patch.object(runner, "run_ball_trial", return_value=log),
        ):
            runner.write_json(Path(temp) / "development.json", {"decoded_frames": 2263, "evaluation": {"passed": True}})
            runner.write_json(Path(temp) / "holdout.json", {"decoded_frames": 455, "evaluation": {"passed": True}})
            summary = runner.run("sha")
            self.assertEqual(summary["status"], "stopped")
            self.assertEqual(summary["timing_and_memory"]["stop_reason"], "working_set_limit_exceeded")
            self.assertEqual(summary["decoded_frames"], 2718)
            with self.assertRaisesRegex(ValueError, "already been attempted"):
                runner.run("sha")
