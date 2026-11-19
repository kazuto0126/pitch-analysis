"""Orchestration uses fake features; no real encoding or video evaluation."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import run_g1_clip_encoder_trial as trial
from scripts import g1_clip_classifier as head


def fixture():
    groups = deepcopy(trial.APPROVED_GROUPS)
    initial = [f"R{i:02d}" for i in range(1, 13)] + ["C01", "C02", "C03"]
    conditional = [f"L{i:02d}" for i in range(1, 5)]
    labels = {}
    for i in range(1, 13):
        labels[f"R{i:02d}"] = {"label": trial.CLASSES[(i-1) % 3], "side": "RIGHT" if i <= 3 or 7 <= i <= 9 else "LEFT"}
    for i, label in enumerate(trial.CLASSES, 1):
        labels[f"C{i:02d}"] = {"label": label, "side": "RIGHT"}
    for ident in conditional:
        labels[ident] = {"label": "complete" if ident in ("L01", "L02") else
                         "missing_follow_through" if ident == "L03" else "missing_preparation", "side": "LEFT"}
    claim = {"groups": groups, "initial_ids": initial, "conditional_ids": conditional}
    return claim, labels


class ClipEncoderTrialTests(unittest.TestCase):
    def test_group_freeze_keeps_same_pitcher_and_youtube_source_together(self):
        claim, labels = fixture()
        mapping = trial.validate_split(claim, [{"id": i, **v} for i, v in labels.items()])
        self.assertEqual(mapping["C01"], mapping["C03"])
        self.assertEqual(mapping["L01"], mapping["L03"])
        broken = deepcopy(claim)
        broken["groups"]["yamamoto"] = ["C01"]
        broken["groups"]["extra"] = ["C03"]
        with self.assertRaises(ValueError):
            trial.validate_split(broken, [{"id": i, **v} for i, v in labels.items()])

    def test_failed_initial_stage_never_collects_conditional_features(self):
        claim, _ = fixture()
        collected, published = [], []
        def collect(stage, ids):
            collected.append((stage, list(ids)))
            return dict.fromkeys(ids)
        result = trial.execute_stages(claim, collect, lambda *_: {"passed": False},
                                      lambda stage, result: published.append(stage))
        self.assertEqual(result["decision"], "no_adoption_initial")
        self.assertEqual(collected, [("initial", claim["initial_ids"])])
        self.assertEqual(published, ["initial"])

    def test_both_gates_must_pass_before_proposing_integration(self):
        claim, _ = fixture()
        seen = []
        result = trial.execute_stages(claim, lambda stage, ids: dict.fromkeys(ids),
                                      lambda stage, vectors: seen.append((stage, len(vectors))) or {"passed": True},
                                      lambda *_: None)
        self.assertEqual(seen, [("initial", 15), ("conditional", 19)])
        self.assertEqual(result["decision"], "propose_integration")

    def test_fixed_gates_keep_unknown_complete_views_in_denominator(self):
        claim, labels = fixture()
        rows = [{"id": i, "status": labels[i]["label"]} for i in claim["initial_ids"]]
        self.assertTrue(trial.initial_gate(rows))
        rows[0]["status"] = "unknown"
        self.assertFalse(trial.initial_gate(rows))
        rows[0]["status"] = "complete"
        rows[1]["status"] = "complete"
        self.assertTrue(trial.initial_gate(rows))
        rows[2]["status"] = "complete"
        self.assertFalse(trial.initial_gate(rows))
        self.assertFalse(trial.initial_gate(rows[:-1]))
        left = [{"id": i, "status": labels[i]["label"]} for i in claim["conditional_ids"]]
        self.assertTrue(trial.conditional_gate(left))
        left[0]["status"] = "unknown"
        self.assertFalse(trial.conditional_gate(left))

    def test_test_ids_and_their_labels_never_enter_their_own_fitted_fold(self):
        claim, labels = fixture()
        root = Path(__file__).resolve().parents[1]
        fitted = []
        def fit(rows):
            fitted.append(deepcopy(rows))
            return {"train_ids": [r["id"] for r in rows]}
        def predict(model, vector):
            self.assertNotIn(vector[0], model["train_ids"])
            return {"status": "unknown", "scores": dict.fromkeys(trial.CLASSES), "reason_codes": []}
        with tempfile.TemporaryDirectory(dir=root / "analysis_results") as directory, \
                patch.object(head, "fit_classifier", side_effect=fit), \
                patch.object(head, "predict", side_effect=predict), patch.object(head, "dump_model", side_effect=lambda m: m):
            result = trial.evaluate_stage("initial", {i: [i] for i in claim["initial_ids"]}, claim, labels, Path(directory))
        self.assertEqual(len(fitted), 6)
        self.assertEqual(len(result["rows"]), 15)
        self.assertEqual(result["training_errors"], [])
        self.assertTrue(all(not r["id"].startswith("L") for rows in fitted for r in rows))
        self.assertEqual(sum(sum(row.values()) for row in result["confusion"].values()), 15)

    def test_unavailable_training_cannot_pass_as_a_correct_negative_refusal(self):
        claim, labels = fixture()
        root = Path(__file__).resolve().parents[1]
        def fit(rows):
            ids = {row["id"] for row in rows}
            if "C02" not in ids:
                raise ValueError("synthetic unavailable training class")
            return {"train_ids": list(ids)}
        def predict(model, vector):
            return {"status": labels[vector[0]]["label"], "scores": dict.fromkeys(trial.CLASSES, .5), "reason_codes": []}
        with tempfile.TemporaryDirectory(dir=root / "analysis_results") as directory, \
                patch.object(head, "fit_classifier", side_effect=fit), \
                patch.object(head, "predict", side_effect=predict), patch.object(head, "dump_model", side_effect=lambda m: m):
            result = trial.evaluate_stage("initial", {i: [i] for i in claim["initial_ids"]}, claim, labels, Path(directory))
        self.assertTrue(trial.initial_gate(result["rows"]))
        self.assertFalse(result["passed"])
        self.assertEqual(result["training_errors"][0]["group"], "ohtani")
        self.assertEqual(len(result["rows"]), 15)

    def test_missing_test_features_remain_a_reported_unknown_view(self):
        claim, labels = fixture()
        vectors = {i: [i] for i in claim["initial_ids"]}
        vectors["C01"] = None
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root / "analysis_results") as directory, \
                patch.object(head, "fit_classifier", return_value={}), \
                patch.object(head, "dump_model", return_value={}), \
                patch.object(head, "predict", return_value={"status": "unknown", "scores": dict.fromkeys(trial.CLASSES),
                                                           "reason_codes": ["missing_features"]}):
            result = trial.evaluate_stage("initial", vectors, claim, labels, Path(directory))
        self.assertEqual(result["feature_missing"], 1)
        self.assertEqual(len(result["rows"]), 15)
        self.assertEqual(next(r for r in result["rows"] if r["id"] == "C01")["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
