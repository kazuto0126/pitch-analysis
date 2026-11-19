"""Synthetic mathematical tests; no image model, real clip or real label fit."""

from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import numpy as np

from scripts import g1_clip_classifier as classifier


def training_rows():
    labels = [*([classifier.LABELS[0]] * 3), *([classifier.LABELS[1]] * 4), *([classifier.LABELS[2]] * 3)]
    groups = ["a", "a", "b", "a", "c", "c", "d", "b", "d", "d"]
    rng = np.random.default_rng(413)
    small = rng.normal(size=(10, 3))
    matrix = np.full((10, classifier.FEATURE_COUNT), 7., dtype=np.float64)
    matrix[:, :3] = small
    return [{"id": f"synthetic-{i}", "group": group, "label": label, "features": vector}
            for i, (group, label, vector) in enumerate(zip(groups, labels, matrix))]


class ClipClassifierTests(unittest.TestCase):
    def test_aggregation_preserves_temporal_bins_and_requires_all_frames(self):
        values = np.arange(16, dtype=np.float64)[:, None] + np.arange(512, dtype=np.float64)[None, :]
        before = values.copy()
        actual = classifier.aggregate(values)
        expected = np.concatenate([np.arange(512) + mean for mean in (1.5, 7.5, 13.5)])
        self.assertEqual(actual.shape, (1536,))
        np.testing.assert_array_equal(actual, expected)
        np.testing.assert_array_equal(values, before)
        bad = np.zeros((16, 512))
        bad[7, 12] = np.nan
        for value in (None, np.zeros((15, 512)), np.zeros((16, 511)), np.zeros(8192), bad):
            with self.subTest(shape=np.shape(value)), self.assertRaises(ValueError):
                classifier.aggregate(value)

    def test_weighted_centered_dual_matches_three_dimensional_primal_objective(self):
        rows = training_rows()
        with patch.object(classifier.np.linalg, "solve", wraps=np.linalg.solve) as solve:
            model = classifier.fit_classifier(rows)
        self.assertEqual(solve.call_count, 1)
        self.assertEqual(solve.call_args.args[0].shape, (10, 10), "Never solve a feature-square system")
        expected = np.asarray([1/12, 1/12, 1/6, 1/9, 1/18, 1/18, 1/9, 1/6, 1/12, 1/12])
        np.testing.assert_allclose(model["training_weights"], expected, atol=0, rtol=1e-15)
        self.assertAlmostEqual(float(expected.sum()), 1.)
        for label in classifier.LABELS:
            indices = [i for i, row in enumerate(rows) if row["label"] == label]
            self.assertAlmostEqual(float(model["training_weights"][indices].sum()), 1/3)
        raw = np.stack([row["features"] for row in rows])[:, :3]
        mean = np.average(raw, weights=expected, axis=0)
        std = np.sqrt(np.average((raw - mean) ** 2, weights=expected, axis=0))
        np.testing.assert_allclose(model["mean"][:3], mean, rtol=1e-14, atol=1e-14)
        np.testing.assert_allclose(model["standard_deviation"][:3], std, rtol=1e-14, atol=1e-14)
        np.testing.assert_array_equal(model["active_features"], [0, 1, 2])
        z = (raw - mean) / std
        targets = np.eye(3)[[classifier.LABELS.index(row["label"]) for row in rows]]
        z_center, y_center = np.average(z, weights=expected, axis=0), np.average(targets, weights=expected, axis=0)
        x, y = z - z_center, targets - y_center
        primal = np.linalg.solve(x.T @ (expected[:, None] * x) + .1 * np.eye(3),
                                 x.T @ (expected[:, None] * y))
        np.testing.assert_allclose(model["coefficients"], primal, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(model["intercept"], y_center - z_center @ primal, rtol=1e-12, atol=1e-12)

    def test_prediction_never_refits_training_scaler_and_accepts_no_test_label(self):
        rows = training_rows()
        model = classifier.fit_classifier(rows)
        before = classifier.dump_model(model)
        held_out = np.full(1536, 1e8)
        result = classifier.predict(model, held_out)
        self.assertTrue(all(np.isfinite(value) for value in result["scores"].values()))
        self.assertEqual(classifier.dump_model(model), before)
        self.assertEqual(model["train_ids"], [row["id"] for row in rows])
        self.assertEqual(model["train_groups"], [row["group"] for row in rows])
        with self.assertRaises(TypeError):
            classifier.predict(model, held_out, label="complete")

    def test_inclusive_decision_limits_ties_and_unclipped_linear_scores(self):
        model = classifier.fit_classifier(training_rows())
        model["coefficients"] = np.zeros_like(model["coefficients"])
        vector = np.full(1536, 7.)
        for scores, status, reason in (
                ([.5, .4, -.2], "complete", None), ([.6, .5, -.2], "complete", None),
                ([.49, .1, -.2], "unknown", "top_score_below_threshold"),
                ([.8, .8, .1], "unknown", "ambiguous_class_scores"),
                ([2., .1, -3.], "complete", None),
                ([.1, 1.5, -.5], "missing_preparation", None),
                ([-.5, .1, 1.5], "missing_follow_through", None)):
            with self.subTest(scores=scores):
                model["intercept"] = np.asarray(scores)
                result = classifier.predict(model, vector)
                self.assertEqual(result["status"], status)
                self.assertEqual(list(result["scores"].values()), scores)
                self.assertEqual(result["reason_codes"], [] if reason is None else [reason])

    def test_missing_and_nonfinite_features_are_unknown_without_invented_scores(self):
        model = classifier.fit_classifier(training_rows())
        for vector in (None, np.zeros(1535), np.full(1536, np.nan), np.full(1536, np.inf),
                       {"features": np.zeros(1536), "label": "complete"}):
            with self.subTest(type=type(vector).__name__):
                result = classifier.predict(model, vector)
                self.assertEqual(result["status"], "unknown")
                self.assertEqual(result["scores"], dict.fromkeys(classifier.LABELS))
                self.assertTrue(result["reason_codes"])
                json.dumps(result, allow_nan=False)

    def test_insufficient_classes_invalid_vectors_and_duplicate_ids_fail_the_entire_fit(self):
        missing = training_rows()[:7]
        duplicate = training_rows()
        duplicate[1]["id"] = duplicate[0]["id"]
        nonfinite = training_rows()
        nonfinite[2]["features"][7] = np.inf
        wrong_shape = training_rows()
        wrong_shape[4]["features"] = np.zeros(20)
        for rows in ([], missing, duplicate, nonfinite, wrong_shape):
            with self.subTest(count=len(rows)), self.assertRaises(ValueError):
                classifier.fit_classifier(rows)

    def test_constant_and_sub_cutoff_columns_are_omitted_not_artificially_scaled(self):
        rows = training_rows()
        for i, row in enumerate(rows):
            row["features"][3] = (i - 5) * 1e-14
        model = classifier.fit_classifier(rows)
        np.testing.assert_array_equal(model["active_features"], [0, 1, 2])
        for row in rows:
            row["features"] = np.full(1536, 7.)
        with self.assertRaisesRegex(ValueError, "No usable training feature"):
            classifier.fit_classifier(rows)

    def test_json_model_roundtrip_retains_predictions_and_detaches_audit_data(self):
        rows = training_rows()
        model = classifier.fit_classifier(rows)
        dumped = classifier.dump_model(model)
        restored = json.loads(json.dumps(dumped, allow_nan=False))
        self.assertEqual(restored["train_ids"], [row["id"] for row in rows])
        self.assertEqual(restored["train_groups"], [row["group"] for row in rows])
        self.assertEqual(classifier.predict(restored, rows[0]["features"]), classifier.predict(model, rows[0]["features"]))
        saved = deepcopy(model["training_weights"])
        dumped["training_weights"][0] = 0
        np.testing.assert_array_equal(model["training_weights"], saved)


if __name__ == "__main__":
    unittest.main()
