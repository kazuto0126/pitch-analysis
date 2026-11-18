import json
import unittest
from fractions import Fraction

import numpy as np

from scripts.g1_action_window_score import (
    BoundaryHead, HOLDOUT, LEFT, RIGHT, _class_rows, _predict, score_development, score_holdout,
)
from scripts.preflight_g1_action_windows import windows


def synthetic_group(names):
    cases, labels, features = {}, {}, {}
    for name in names:
        views = {"complete": [0, 60], "head_cut": [15, 60], "tail_cut": [0, 39]}
        cases[name] = {"views": views, "fps": "15"}
        side = "LEFT" if name in LEFT or name == "left_001" else "RIGHT"
        labels[name] = {"side": side, "events": {"start": [9, 9], "end": [45, 45]}}
        features[name] = {}
        for view, (first, last) in views.items():
            rows = []
            for w in windows(first, last, Fraction(15)):
                logits = np.zeros(400, dtype=np.float32)
                logits[:2] = (w[0] == 9, w[-1] == 45)
                rows.append((w[0], w[-1], logits))
            features[name][view] = rows
    return cases, labels, features


class ActionWindowScoreTests(unittest.TestCase):
    def test_synthetic_signals_yield_ordered_endpoints_and_local_cut_frames(self):
        dev = synthetic_group(RIGHT + LEFT)
        result = score_development(*dev)
        self.assertTrue(result["passed"])
        self.assertEqual(result["false_complete"], {"count": 0, "total": 18})
        cut = next(row for row in result["views"] if row["view"] == "head_cut")
        self.assertEqual(cut["endpoints"]["end"]["local_frame"], 30)
        self.assertEqual(cut["endpoints"]["end"]["source_frame"], 45)
        self.assertGreater(cut["selected_scores"]["end"], 0.5)
        hold = score_holdout(*dev, *synthetic_group(HOLDOUT))
        self.assertTrue(hold["passed"])
        self.assertEqual(hold["false_complete"], {"count": 0, "total": 4})
        json.dumps(hold, allow_nan=False)

    def test_training_ties_use_earliest_and_distances_exclude_both_events(self):
        rows = [(i, i + 20, i) for i in (0, 5, 8, 12, 15, 20, 23, 40)]
        events = {"start": [10, 10], "end": [20, 20]}
        neg, pos = _class_rows(rows, Fraction(20), events, "start")
        self.assertEqual(pos, [8])
        self.assertEqual(neg, [0, 40])
        _, pos = _class_rows([(5, 25, 1), (10, 30, None)], Fraction(20), events, "start")
        self.assertEqual(pos, [])

    def test_missing_window_breaks_a_candidate_region_and_peak_ties_abstain(self):
        head = BoundaryHead(np.zeros(1), np.ones(1), np.ones(1), 0)
        heads = {"start": head, "end": head}
        rows = [(10, 25, [.8]), (13, 28, None), (16, 31, [.75])]
        result = _predict(heads, rows, 10)
        self.assertIn("start_ambiguous_regions", result["reason_codes"])
        self.assertEqual(result["maximum_scores"]["start"], .8)
        self.assertIsNone(result["selected_scores"]["start"])
        rows[1] = (13, 28, [.8])
        self.assertIn("start_tied_peak", _predict(heads, rows, 10)["reason_codes"])

    def test_report_counts_unknowns_and_binds_every_scheduled_window(self):
        data, labels, features = synthetic_group(RIGHT + LEFT)
        for name in LEFT:
            for rows in features[name].values():
                rows[:] = [(first, last, None) for first, last, _ in rows]
        result = score_development(data, labels, features)
        self.assertFalse(result["passed"])
        self.assertEqual(result["complete"]["LEFT"], {"matched": 0, "total": 2})
        self.assertEqual(result["complete"]["RIGHT"], {"matched": 7, "total": 7})
        features[LEFT[0]]["complete"].pop()
        with self.assertRaisesRegex(ValueError, "fixed grid"):
            score_development(data, labels, features)
