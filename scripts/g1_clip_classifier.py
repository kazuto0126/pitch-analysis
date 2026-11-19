"""Frozen three-class ridge head for the approved offline clip trial.

This module reads no files and accepts no held-out labels at prediction time.
Scores are unrestricted linear responses, not probabilities.
"""

from collections import Counter
from copy import deepcopy
import json

import numpy as np


LABELS = ("complete", "missing_preparation", "missing_follow_through")
FEATURE_COUNT = 1536
RIDGE_ALPHA = .10
STDDEV_CUTOFF = 1e-12
MINIMUM_SCORE = .50
MINIMUM_MARGIN = .10
SCHEMA_VERSION = "g1-clip-ridge-classifier-v1"


def _numeric(value):
    try:
        array = np.asarray(value)
        if array.dtype.kind not in "fiu":
            raise ValueError("Expected real numerical features")
        return array.astype(np.float64, copy=True)
    except (TypeError, OverflowError) as exc:
        raise ValueError("Expected real numerical features") from exc


def aggregate(frame_features):
    """Concatenate the first-four, middle-eight and last-four frame means."""
    values = _numeric(frame_features)
    if values.shape != (16, 512) or not np.isfinite(values).all():
        raise ValueError("Expected a complete finite (16, 512) feature matrix")
    with np.errstate(over="ignore", invalid="ignore"):
        result = np.concatenate([values[:4].mean(axis=0), values[4:12].mean(axis=0),
                                 values[12:].mean(axis=0)])
    if not np.isfinite(result).all():
        raise ValueError("Aggregated features are not finite")
    return result


def fit_classifier(rows):
    """Fit only supplied training rows with frozen class/group balancing.

    The dual system is n_training_rows squared; no feature-square matrix is
    built. The scaler uses population variance and the same row weights as
    the centered ridge objective, including its unpenalized intercept.
    """
    rows = list(rows)
    if not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError("Nonempty training rows are required")
    try:
        ids = [row["id"] for row in rows]
        groups = [row["group"] for row in rows]
        labels = [row["label"] for row in rows]
        if (any(not isinstance(value, str) or not value.strip() for value in [*ids, *groups])
                or len(set(ids)) != len(ids) or any(label not in LABELS for label in labels)):
            raise ValueError("Unique training IDs, source groups and fixed labels are required")
        vectors = [_numeric(row["features"]) for row in rows]
    except KeyError as exc:
        raise ValueError("Training rows require id, group, label and features") from exc
    if set(labels) != set(LABELS):
        raise ValueError("All three training classes are required")
    if any(vector.shape != (FEATURE_COUNT,) or not np.isfinite(vector).all() for vector in vectors):
        raise ValueError("Every training row must have a finite 1536-vector")
    values = np.stack(vectors)
    counts = Counter(zip(labels, groups))
    class_groups = {label: {group for current, group in zip(labels, groups) if current == label}
                    for label in LABELS}
    weights = np.asarray([1. / (3 * len(class_groups[label]) * counts[label, group])
                          for label, group in zip(labels, groups)], dtype=np.float64)
    targets = np.eye(3, dtype=np.float64)[[LABELS.index(label) for label in labels]]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        mean = np.average(values, weights=weights, axis=0)
        centered = values - mean
        deviation = np.sqrt(np.average(centered ** 2, weights=weights, axis=0))
    if not np.isfinite(mean).all() or not np.isfinite(deviation).all():
        raise ValueError("Training standardization is not finite")
    active = np.flatnonzero(deviation > STDDEV_CUTOFF)
    if not len(active):
        raise ValueError("No usable training feature columns")
    standardized = centered[:, active] / deviation[active]
    z_center = np.average(standardized, weights=weights, axis=0)
    y_center = np.average(targets, weights=weights, axis=0)
    roots = np.sqrt(weights)
    x_weighted = (standardized - z_center) * roots[:, None]
    y_weighted = (targets - y_center) * roots[:, None]
    gram = x_weighted @ x_weighted.T
    gram.flat[::len(rows) + 1] += RIDGE_ALPHA
    try:
        dual = np.linalg.solve(gram, y_weighted)
    except np.linalg.LinAlgError as exc:
        raise ValueError("The training ridge system could not be solved") from exc
    coefficients = x_weighted.T @ dual
    intercept = y_center - z_center @ coefficients
    if not np.isfinite(coefficients).all() or not np.isfinite(intercept).all():
        raise ValueError("The fitted classifier is not finite")
    return {"schema_version": SCHEMA_VERSION, "labels": LABELS, "feature_count": FEATURE_COUNT,
            "ridge_alpha": RIDGE_ALPHA, "stddev_cutoff": STDDEV_CUTOFF,
            "minimum_score": MINIMUM_SCORE, "minimum_margin": MINIMUM_MARGIN,
            "mean": mean, "standard_deviation": deviation, "active_features": active,
            "coefficients": coefficients, "intercept": intercept,
            "standardized_center": z_center, "target_center": y_center,
            "training_weights": weights, "train_ids": ids, "train_groups": groups,
            "training_labels": labels}


def _model_arrays(model):
    try:
        if (model["schema_version"] != SCHEMA_VERSION or tuple(model["labels"]) != LABELS
                or model["feature_count"] != FEATURE_COUNT
                or any(model[key] != expected for key, expected in (
                    ("ridge_alpha", RIDGE_ALPHA), ("stddev_cutoff", STDDEV_CUTOFF),
                    ("minimum_score", MINIMUM_SCORE), ("minimum_margin", MINIMUM_MARGIN)))):
            raise ValueError("The model does not use the frozen classifier policy")
        mean = _numeric(model["mean"])
        deviation = _numeric(model["standard_deviation"])
        active = np.asarray(model["active_features"])
        coefficients = _numeric(model["coefficients"])
        intercept = _numeric(model["intercept"])
        if (mean.shape != (FEATURE_COUNT,) or deviation.shape != (FEATURE_COUNT,)
                or active.ndim != 1 or active.dtype.kind not in "iu" or not len(active)
                or not np.array_equal(active, np.flatnonzero(deviation > STDDEV_CUTOFF))
                or coefficients.shape != (len(active), 3) or intercept.shape != (3,)
                or (deviation < 0).any()
                or any(not np.isfinite(value).all() for value in (mean, deviation, coefficients, intercept))):
            raise ValueError("Invalid classifier arrays")
    except (KeyError, TypeError) as exc:
        raise ValueError("Invalid classifier model") from exc
    return mean, deviation, active, coefficients, intercept


def predict(model, features):
    """Predict from a vector alone; missing scores stay null, never fabricated."""
    mean, deviation, active, coefficients, intercept = _model_arrays(model)
    unknown = {"status": "unknown", "scores": {label: None for label in LABELS}, "reason_codes": []}
    if features is None:
        return {**unknown, "reason_codes": ["missing_features"]}
    try:
        vector = _numeric(features)
    except ValueError:
        return {**unknown, "reason_codes": ["invalid_features"]}
    if vector.shape != (FEATURE_COUNT,):
        return {**unknown, "reason_codes": ["invalid_feature_shape"]}
    if not np.isfinite(vector).all():
        return {**unknown, "reason_codes": ["nonfinite_features"]}
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        scores = ((vector[active] - mean[active]) / deviation[active]) @ coefficients + intercept
    if not np.isfinite(scores).all():
        return {**unknown, "reason_codes": ["nonfinite_scores"]}
    ordered = np.argsort(scores)
    winner, runner_up = ordered[-1], ordered[-2]
    reasons = []
    if scores[winner] < MINIMUM_SCORE:
        reasons.append("top_score_below_threshold")
    # Compare by addition to retain the inclusive boundary without subtractive
    # rounding of values such as 0.60 minus 0.50.
    if scores[winner] < scores[runner_up] + MINIMUM_MARGIN:
        reasons.append("ambiguous_class_scores")
    return {"status": "unknown" if reasons else LABELS[winner],
            "scores": {label: float(value) for label, value in zip(LABELS, scores)},
            "reason_codes": reasons}


def dump_model(model):
    """Return a detached JSON-safe model, including row-aligned audit metadata."""
    _model_arrays(model)
    result = {key: value.tolist() if isinstance(value, np.ndarray) else deepcopy(value)
              for key, value in model.items()}
    json.dumps(result, allow_nan=False)
    return result
