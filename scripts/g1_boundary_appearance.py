"""Frozen single-trial appearance features and held-out boundary models."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor, isfinite

import cv2
import numpy as np


DESCRIPTOR_WIDTH = 2772
ENDPOINTS = ("preparation", "recovery")
HOG = cv2.HOGDescriptor((64, 96), (16, 16), (8, 8), (8, 8), 9)


def crop_descriptor(image, bbox):
    """Compute a reflection-invariant HOG row for one frame-local crop."""
    if bbox is None or len(bbox) != 4 or not all(isfinite(value) for value in bbox):
        return None
    left, top, right, bottom = bbox
    width = right - left
    height = bottom - top
    if width <= 0 or height <= 0:
        return None
    margin_x = 0.05 * width
    margin_y = 0.05 * height
    x0 = max(0, floor(left - margin_x))
    y0 = max(0, floor(top - margin_y))
    x1 = min(image.shape[1], ceil(right + margin_x))
    y1 = min(image.shape[0], ceil(bottom + margin_y))
    if x1 <= x0 or y1 <= y0:
        return None

    gray = image[y0:y1, x0:x1]
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    scale = min(64 / gray.shape[1], 96 / gray.shape[0])
    scaled_width = max(1, round(gray.shape[1] * scale))
    scaled_height = max(1, round(gray.shape[0] * scale))
    x = (64 - scaled_width) // 2
    y = (96 - scaled_height) // 2
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    canvas = np.zeros((96, 64), dtype=np.uint8)
    image_box = canvas[y:y + scaled_height, x:x + scaled_width]
    image_box[:] = cv2.resize(gray, (scaled_width, scaled_height), interpolation=interpolation)
    first = HOG.compute(canvas).reshape(-1)
    image_box[:] = cv2.resize(cv2.flip(gray, 1), (scaled_width, scaled_height), interpolation=interpolation)
    return (first + HOG.compute(canvas).reshape(-1)) * np.float32(0.5)


def window_features(descriptors, fps):
    """Return local centers and before/after/change features for one view."""
    if not isinstance(descriptors, np.ndarray):
        width = next((len(row) for row in descriptors if row is not None), DESCRIPTOR_WIDTH)
        descriptors = np.asarray([row if row is not None else [np.nan] * width for row in descriptors],
                                 dtype=np.float32).reshape(-1, width)
    if descriptors.ndim != 2:
        raise ValueError("Expected a matrix of frame descriptors")
    fps = Fraction(fps)
    if fps <= 0:
        raise ValueError("fps must be positive")
    radius = floor(fps / 8)
    width = descriptors.shape[1]
    centers = max(0, len(descriptors) - radius * 2) if radius >= 3 else 0
    matrix = np.empty((centers, width * 3), dtype=np.float32)
    indices = np.empty(centers, dtype=np.int64)
    if not centers:
        return matrix, indices

    usable = np.isfinite(descriptors).all(axis=1)
    minimum = max(3, ceil(Fraction(2 * radius, 3)))
    used = 0
    for index in range(radius, len(descriptors) - radius):
        before = slice(index - radius, index)
        after = slice(index + 1, index + radius + 1)
        pre_mask = usable[before]
        post_mask = usable[after]
        if pre_mask.sum() < minimum or post_mask.sum() < minimum:
            continue
        pre = np.median(descriptors[before][pre_mask], axis=0)
        post = np.median(descriptors[after][post_mask], axis=0)
        matrix[used, :width] = pre
        matrix[used, width:2 * width] = post
        matrix[used, 2 * width:] = post - pre
        indices[used] = index
        used += 1
    return matrix[:used], indices[:used]


@dataclass(frozen=True)
class BoundaryHead:
    mean: np.ndarray
    standard_deviation: np.ndarray
    coefficients: np.ndarray
    intercept: float


def _class_groups(training, target):
    groups = ([], [])
    for source in training:
        matrix = source["matrix"]
        indices = source["indices"]
        fps = Fraction(source["fps"])
        lo, hi = source[target]
        positive = (lo <= indices) & (indices <= hi)
        negative = indices % max(1, floor(fps / 10)) == 0
        exclusion_radius = floor(fps / 4)
        for endpoint in ENDPOINTS:
            lo, hi = source[endpoint]
            negative &= (indices < lo - exclusion_radius) | (hi + exclusion_radius < indices)
        for label, mask in enumerate((negative, positive)):
            if mask.any():
                groups[label].append(matrix[mask])
    return groups


def _fit_head(training, target):
    groups = _class_groups(training, target)
    if not all(groups):
        return None
    values = np.concatenate([group for label_groups in groups for group in label_groups], dtype=np.float64)
    sample_weights = np.concatenate([np.full(len(group), 0.5 / (len(label_groups) * len(group)))
                                     for label_groups in groups for group in label_groups])
    targets = np.concatenate([np.full(len(group), label, dtype=np.float64)
                              for label, label_groups in enumerate(groups) for group in label_groups])
    constant = values.min(axis=0) == values.max(axis=0)
    mean = sample_weights @ values
    values -= mean
    values[:, constant] = 0
    stddev = np.sqrt(np.einsum("i,ij,ij->j", sample_weights, values, values, optimize=False))
    stddev[stddev == 0] = 1
    values /= stddev
    intercept = float(sample_weights @ targets)
    root_weights = np.sqrt(sample_weights)
    values *= root_weights[:, None]
    # The dual system has one row per training sample, rather than per feature.
    gram = values @ values.T
    gram.flat[::len(gram) + 1] += 0.10
    dual = np.linalg.solve(gram, root_weights * (targets - intercept))
    coefficients = values.T @ dual
    return BoundaryHead(mean, stddev, coefficients, intercept)


def fit_boundary_heads(training):
    """Fit two independent, source-balanced L2 heads from full training clips."""
    return {endpoint: _fit_head(training, endpoint) for endpoint in ENDPOINTS}


def _select_boundary(indices, scores):
    active = np.flatnonzero(scores >= 0.5)
    if not len(active):
        return None, "no_candidate"
    breaks = np.flatnonzero(np.diff(indices[active]) != 1) + 1
    areas = np.split(active, breaks)
    peaks = [float(scores[area].max()) for area in areas]
    order = sorted(range(len(areas)), key=peaks.__getitem__, reverse=True)
    if len(order) > 1 and peaks[order[0]] < peaks[order[1]] + 0.10:
        return None, "ambiguous_regions"
    highest_area = areas[order[0]]
    tied = highest_area[scores[highest_area] == peaks[order[0]]]
    if len(tied) != 1:
        return None, "tied_peak"
    return int(indices[tied[0]]), None


def predict_view(heads, matrix, indices):
    """Report each selected local endpoint, with an ordered pair if supported."""
    result = {"preparation": None, "recovery": None, "complete": False, "reason_codes": []}
    for endpoint in ENDPOINTS:
        head = heads[endpoint]
        if head is None:
            result["reason_codes"].append(f"{endpoint}_insufficient_training")
        elif not len(indices):
            result["reason_codes"].append(f"{endpoint}_no_usable_windows")
        else:
            slope = head.coefficients / head.standard_deviation
            scores = matrix @ slope + (head.intercept - head.mean @ slope)
            result[endpoint], reason = _select_boundary(indices, scores)
            if reason:
                result["reason_codes"].append(f"{endpoint}_{reason}")
    if result["preparation"] is not None and result["recovery"] is not None:
        result["complete"] = result["preparation"] < result["recovery"]
        if not result["complete"]:
            result["reason_codes"].append("unordered_endpoints")
    return result
