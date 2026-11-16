"""Synthetic checks for the frozen G1 appearance trial."""

import unittest

import numpy as np

from scripts.g1_boundary_appearance import (
    BoundaryHead,
    _class_groups,
    crop_descriptor,
    fit_boundary_heads,
    predict_view,
    window_features,
)


class AppearanceFeatureTests(unittest.TestCase):
    def test_crop_descriptor_shape_and_reflection_invariance(self):
        image = np.random.default_rng(2).integers(0, 256, (130, 131, 3), dtype=np.uint8)
        direct = crop_descriptor(image, (17, 6, 73, 115))
        mirror = crop_descriptor(image[:, ::-1], (131 - 73, 6, 131 - 17, 115))
        self.assertEqual(direct.shape, (2772,))
        self.assertEqual(direct.dtype, np.float32)
        self.assertTrue(np.any(direct))
        np.testing.assert_array_equal(direct, mirror)

    def test_outside_or_missing_crop_is_missing(self):
        image = np.zeros((100, 80), dtype=np.uint8)
        self.assertIsNone(crop_descriptor(image, None))
        self.assertIsNone(crop_descriptor(image, (100, 0, 107, 10)))
        self.assertIsNone(crop_descriptor(image, (0, 0, 0, 5)))
        self.assertIsNotNone(crop_descriptor(image, (-2, -2, 45, 95)))

    def test_window_excludes_center_and_respects_cut_edges(self):
        descriptors = np.arange(12, dtype=np.float32)[:, None]
        descriptors[6] = np.nan
        matrix, indices = window_features(descriptors[3:10], 24)
        np.testing.assert_array_equal(indices, [3])
        np.testing.assert_array_equal(matrix, [[4, 8, 4]])
        matrix, indices = window_features(descriptors[4:10], 24)
        self.assertEqual(len(indices), 0)
        self.assertEqual(matrix.shape, (0, 3))

    def test_window_requires_three_and_two_thirds_on_both_sides(self):
        descriptors = [np.array([float(i)]) for i in range(13)]
        descriptors[0] = descriptors[1] = None
        _, indices = window_features(descriptors, 48)
        np.testing.assert_array_equal(indices, [6])
        descriptors[2] = None
        _, indices = window_features(descriptors, 48)
        self.assertEqual(len(indices), 0)


class AppearanceHeadTests(unittest.TestCase):
    def test_negative_stride_and_both_event_exclusion(self):
        indices = np.arange(21, dtype=np.int64)
        source = {"matrix": indices[:, None], "indices": indices, "fps": 24,
                  "preparation": (7, 8), "recovery": (13, 13)}
        negative, positive = _class_groups([source], "preparation")
        np.testing.assert_array_equal(negative[0].ravel(), [0, 20])
        np.testing.assert_array_equal(positive[0].ravel(), [7, 8])

    def test_dual_fit_agrees_with_source_balanced_primal(self):
        sources = []
        for size, shift in ((29, 0.0), (36, 0.4)):
            indices = np.arange(size, dtype=np.int64)
            matrix = np.stack((indices / 10 + shift, np.cos(indices * 0.7), np.ones(size)), axis=1)
            sources.append({"matrix": matrix, "indices": indices, "fps": 24,
                            "preparation": (7, 8), "recovery": (16, 16)})
        head = fit_boundary_heads(sources)["preparation"]
        negative, positive = _class_groups(sources, "preparation")
        groups = negative + positive
        data = np.concatenate(groups)
        weights = np.concatenate([np.full(len(group), 0.25 / len(group)) for group in groups])
        targets = np.concatenate([np.zeros(sum(map(len, negative))), np.ones(sum(map(len, positive)))])
        mean = weights @ data
        centered = data - mean
        std = np.sqrt(weights @ (centered ** 2))
        std[std < 1e-10] = 1
        standardized = centered / std
        gram = (standardized.T * weights) @ standardized + 0.10 * np.eye(data.shape[1])
        target_mean = weights @ targets
        primal = np.linalg.solve(gram, standardized.T @ (weights * (targets - target_mean)))
        np.testing.assert_allclose(head.coefficients, primal, atol=1e-12)
        self.assertEqual(head.standard_deviation[-1], 1)

    def test_prediction_handles_disjoint_ambiguity_tied_peak_and_order(self):
        head_a = BoundaryHead(np.zeros(2), np.ones(2), np.array([1.0, 0.0]), 0)
        head_b = BoundaryHead(np.zeros(2), np.ones(2), np.array([0.0, 1.0]), 0)
        heads = {"preparation": head_a, "recovery": head_b}
        idx = np.array([2, 3, 4, 8, 9])
        values = np.array([[.75, .1], [.7, .2], [.1, .3], [.69, .6], [.1, .8]])
        result = predict_view(heads, values, idx)
        self.assertIsNone(result["preparation"])
        self.assertIn("preparation_ambiguous_regions", result["reason_codes"])
        self.assertEqual(result["recovery"], 9)
        values[0, 0] = .7
        values[3, 0] = .1
        result = predict_view(heads, values, idx)
        self.assertIn("preparation_tied_peak", result["reason_codes"])
        values[0, 0] = .8
        self.assertTrue(predict_view(heads, values, idx)["complete"])
        self.assertFalse(predict_view(heads, values[:, ::-1], idx)["complete"])

    def test_absent_training_class_returns_unknown(self):
        heads = fit_boundary_heads([])
        result = predict_view(heads, np.ones((1, 2)), np.array([3]))
        self.assertEqual(heads, {"preparation": None, "recovery": None})
        self.assertFalse(result["complete"])
        self.assertEqual(result["reason_codes"], ["preparation_insufficient_training", "recovery_insufficient_training"])


if __name__ == "__main__":
    unittest.main()
