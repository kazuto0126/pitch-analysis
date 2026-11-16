"""Synthetic checks of the preregistered G1 appearance trial gates."""

import unittest

from scripts.g1_boundary_appearance_score import evaluate


def _fixture():
    cases, predictions = {}, {}
    for side, count in (("RIGHT", 7), ("LEFT", 2)):
        for index in range(count):
            source = f"{side}_{index}"
            cases[source] = {
                "side": side,
                "fps": "60",
                "events": {"start": [40, 41], "end": [119, 121]},
                "views": {"complete": [0, 149], "head_cut": [60, 149], "tail_cut": [0, 110]},
            }
            predictions[source] = {
                "complete": {"start": 40, "end": 120},
                "head_cut": {"start": None, "end": 60},
                "tail_cut": {"start": 40, "end": None},
            }
    return cases, predictions


class AppearanceScoreTests(unittest.TestCase):
    def test_perfect_cohort_passes_and_converts_cut_frames_to_source_frames(self):
        cases, predictions = _fixture()
        result = evaluate(cases, predictions)
        self.assertTrue(result["passed"])
        self.assertEqual(result["complete"], {"RIGHT": {"matched": 7, "total": 7}, "LEFT": {"matched": 2, "total": 2}})
        self.assertEqual(result["false_complete"], {"count": 0, "total": 18})
        retained = result["views"][1]["endpoints"]["end"]
        self.assertEqual((retained["local_frame"], retained["source_frame"], retained["signed_error_frames"]), (60, 120, 0))

    def test_exact_time_tolerance_uses_native_fraction_and_interval_edge(self):
        cases, predictions = _fixture()
        predictions["RIGHT_0"]["complete"]["start"] = 50
        at_limit = evaluate(cases, predictions)["views"][0]["endpoints"]["start"]
        self.assertTrue(at_limit["matched"])
        self.assertEqual((at_limit["signed_error_frames"], at_limit["signed_error_seconds"]), (9, 0.15))
        cases["RIGHT_0"]["fps"] = "60000/1001"
        before_limit = evaluate(cases, predictions)["views"][0]["endpoints"]["start"]
        self.assertEqual(before_limit["status"], "mislocalized")
        self.assertAlmostEqual(before_limit["signed_error_seconds"], 0.15015)

    def test_retained_cut_requires_localization_and_no_complete_acceptance(self):
        cases, predictions = _fixture()
        predictions["RIGHT_0"]["head_cut"]["start"] = 12
        result = evaluate(cases, predictions)
        self.assertFalse(result["passed"])
        self.assertTrue(result["gates"]["head_cut_right"])
        self.assertFalse(result["gates"]["no_false_complete"])
        self.assertEqual(result["false_complete"], {"count": 1, "total": 18})
        cut = result["views"][1]
        self.assertTrue(cut["endpoints"]["end"]["matched"])
        self.assertEqual(cut["endpoints"]["start"]["status"], "predicted_absent_event")
        self.assertFalse(cut["retained_correct"])

    def test_retained_endpoint_minima_are_independent_by_side_and_cut(self):
        cases, predictions = _fixture()
        for index in range(2):
            predictions[f"RIGHT_{index}"]["head_cut"]["end"] = None
        self.assertTrue(evaluate(cases, predictions)["passed"])
        predictions["RIGHT_2"]["head_cut"]["end"] = None
        predictions["LEFT_0"]["tail_cut"]["start"] = None
        gates = evaluate(cases, predictions)["gates"]
        self.assertFalse(gates["head_cut_right"])
        self.assertTrue(gates["tail_cut_right"])
        self.assertTrue(gates["head_cut_left"])
        self.assertFalse(gates["tail_cut_left"])
        self.assertTrue(gates["no_false_complete"])

    def test_cut_must_omit_the_entire_removed_event_interval(self):
        cases, predictions = _fixture()
        cases["RIGHT_0"]["views"]["head_cut"] = [41, 149]
        with self.assertRaisesRegex(ValueError, "omit the other endpoint"):
            evaluate(cases, predictions)

    def test_predictions_are_bounded_to_the_local_view(self):
        cases, predictions = _fixture()
        predictions["LEFT_0"]["head_cut"]["end"] = 120
        with self.assertRaisesRegex(ValueError, "view-local frame"):
            evaluate(cases, predictions)


if __name__ == "__main__":
    unittest.main()
