"""Fit and evaluate the fixed G1 action-window heads on source-disjoint folds."""

from fractions import Fraction

import numpy as np

from scripts.g1_boundary_appearance import BoundaryHead, _select_boundary
from scripts.g1_boundary_appearance_score import ENDPOINTS, TOLERANCE_SECONDS, VIEWS, evaluate
from scripts.preflight_g1_action_windows import event_distance, windows


YAMAMOTO = ("pitch_002", "pitch_004")
OHTANI = tuple(f"supplement_{i:03}" for i in range(1, 6))
RIGHT = YAMAMOTO + OHTANI
LEFT = ("R04", "R10")
HOLDOUT = ("left_001", "right_001")
FOLDS = ((OHTANI, YAMAMOTO), (YAMAMOTO, OHTANI), (RIGHT, LEFT))


def _bind(inputs, features, expected_sources):
    if set(inputs) != set(features) or set(inputs) != set(expected_sources):
        raise ValueError("Unexpected source set for the frozen trial")
    bound = {}
    for name, case in inputs.items():
        if set(case["views"]) != set(VIEWS) or set(features[name]) != set(VIEWS):
            raise ValueError(f"Missing or unexpected view for {name}")
        bound[name] = {}
        for view in VIEWS:
            rows = features[name][view]
            grid = windows(*case["views"][view], Fraction(case["fps"]))
            if [(first, last) for first, last, _ in rows] != [(w[0], w[-1]) for w in grid]:
                raise ValueError(f"Window list differs from the fixed grid for {name}/{view}")
            checked = []
            for first, last, feature in rows:
                if feature is not None:
                    feature = np.asarray(feature)
                    if feature.shape not in ((400,), (1, 400)) or not np.isfinite(feature).all():
                        raise ValueError(f"Invalid model feature for {name}/{view}/{first}")
                    feature = feature.reshape(400)
                checked.append((first, last, feature))
            bound[name][view] = checked
    return bound


def _class_rows(rows, fps, events, endpoint):
    """Choose the nearest usable positive and all eligible negatives from one full clip."""
    edge = 0 if endpoint == "start" else 1
    available = [row for row in rows if row[2] is not None]
    negatives = [
        row[2] for row in available
        if all(event_distance(row[edge], interval) > fps / 4 for interval in events.values())
    ]
    if not available:
        return negatives, []
    closest = min(available, key=lambda row: (event_distance(row[edge], events[endpoint]), row[edge]))
    error = event_distance(closest[edge], events[endpoint])
    positives = [closest[2]] if error <= fps * TOLERANCE_SECONDS else []
    return negatives, positives


def _fit(inputs, labels, features, names, endpoint):
    groups = ([], [])
    for name in names:
        rows = features[name]["complete"]
        selected = _class_rows(rows, Fraction(inputs[name]["fps"]), labels[name]["events"], endpoint)
        for by_source, samples in zip(groups, selected):
            if samples:
                by_source.append(samples)
    if not all(groups):
        return None
    vectors, weights, targets = [], [], []
    for label, sources in enumerate(groups):
        for samples in sources:
            vectors.extend(samples)
            weights.extend([0.5 / (len(sources) * len(samples))] * len(samples))
            targets.extend([label] * len(samples))
    matrix = np.asarray(vectors, dtype=np.float64)
    weights = np.asarray(weights)
    constant = matrix.min(axis=0) == matrix.max(axis=0)
    mean = weights @ matrix
    matrix -= mean
    matrix[:, constant] = 0
    std = np.sqrt(np.einsum("i,ij,ij->j", weights, matrix, matrix))
    std[std == 0] = 1
    intercept = float(weights @ targets)
    root = np.sqrt(weights)
    matrix /= std
    matrix *= root[:, None]
    gram = matrix @ matrix.T
    gram.flat[::len(gram) + 1] += 0.10
    dual = np.linalg.solve(gram, root * (np.asarray(targets) - intercept))
    return BoundaryHead(mean, std, matrix.T @ dual, intercept)


def _predict(heads, rows, first):
    usable = np.array([i for i, row in enumerate(rows) if row[2] is not None], dtype=int)
    matrix = np.asarray([rows[i][2] for i in usable])
    result = {"reason_codes": [], "usable_windows": len(usable), "total_windows": len(rows),
              "selected_scores": {}, "maximum_scores": {}}
    for edge, endpoint in enumerate(ENDPOINTS):
        head = heads[endpoint]
        result[endpoint] = None
        result["selected_scores"][endpoint] = result["maximum_scores"][endpoint] = None
        if head is None:
            reason = "insufficient_training"
        elif not len(usable):
            reason = "no_usable_windows"
        else:
            slope = head.coefficients / head.standard_deviation
            scores = matrix @ slope + (head.intercept - head.mean @ slope)
            result["maximum_scores"][endpoint] = float(scores.max())
            # Adjacency is by scheduled window ordinal. An absent window breaks a region.
            winner, reason = _select_boundary(usable, scores)
            if winner is not None:
                result[endpoint] = int(rows[winner][edge] - first)
                result["selected_scores"][endpoint] = float(scores[np.searchsorted(usable, winner)])
        if reason:
            result["reason_codes"].append(f"{endpoint}_{reason}")
    if result["start"] is not None and result["end"] is not None and result["start"] >= result["end"]:
        result["reason_codes"].append("unordered_endpoints")
    return result


def _predict_fold(train_inputs, train_labels, train_features, train, inputs, features, test):
    if set(train) & set(test):
        raise ValueError("A test source is present in its training fold")
    heads = {e: _fit(train_inputs, train_labels, train_features, train, e) for e in ENDPOINTS}
    return {name: {view: _predict(heads, features[name][view], inputs[name]["views"][view][0])
                   for view in VIEWS} for name in test}


def _report(inputs, labels, predictions):
    if set(inputs) != set(labels):
        raise ValueError("Unexpected label set for the evaluation stage")
    result = evaluate({name: {**case, **labels[name]} for name, case in inputs.items()}, predictions)
    for row in result["views"]:
        prediction = predictions[row["source"]][row["view"]]
        for field in ("reason_codes", "usable_windows", "total_windows", "selected_scores", "maximum_scores"):
            row[field] = prediction[field]
    return result


def score_development(inputs, labels, features_by_source):
    features = _bind(inputs, features_by_source, RIGHT + LEFT)
    predictions = {}
    for train, test in FOLDS:
        predictions.update(_predict_fold(inputs, labels, features, train, inputs, features, test))
    return _report(inputs, labels, predictions)


def score_holdout(development_inputs, development_labels, development_features,
                  holdout_inputs, holdout_labels, holdout_features):
    """Apply the seven-right-source fit to Edling and Cook after the development gate."""
    development = _bind(development_inputs, development_features, RIGHT + LEFT)
    holdout = _bind(holdout_inputs, holdout_features, HOLDOUT)
    predictions = _predict_fold(development_inputs, development_labels, development, RIGHT,
                                holdout_inputs, holdout, HOLDOUT)
    result = _report(holdout_inputs, holdout_labels, predictions)
    expected = {"matched": 1, "total": 1}
    gates = {f"complete_{side.lower()}": counts == expected for side, counts in result["complete"].items()}
    for view, sides in result["retained"].items():
        gates.update({f"{view}_{side.lower()}": counts == expected for side, counts in sides.items()})
    gates["no_false_complete"] = result["false_complete"] == {"count": 0, "total": 4}
    result.update(gates=gates, passed=all(gates.values()))
    return result
