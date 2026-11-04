"""Masked native-XY DTW with source-frame provenance and explicit missing data.

This is an engineering distance between already normalized feature sequences,
not a calibrated similarity score or a pointwise reliability judgement.  The
minimum cumulative-cost path is divided by its length only after alignment.
"""
from __future__ import annotations

import math


FEATURE_SCHEMA = "native-similarity-features-v1"
GROUPS = ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
BAND_RATIO = 0.15
MIN_SHARED_GROUPS = 4


def _number(value: object) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _validate_groups(groups: list[str]) -> None:
    if (not isinstance(groups, list) or not all(isinstance(group, str) for group in groups)
            or len(groups) != len(set(groups)) or not set(groups) <= set(GROUPS)
            or len(groups) < MIN_SHARED_GROUPS
            or not {"shoulder", "hip", "knee"} <= set(groups)
            or not {"elbow", "wrist"} & set(groups)):
        raise ValueError("groups must be unique canonical groups including shoulder, hip, knee and elbow or wrist")


def _validate_features(features: dict, label: str) -> list[dict]:
    if not isinstance(features, dict) or features.get("schema_version") != FEATURE_SCHEMA:
        raise ValueError(f"{label}: expected {FEATURE_SCHEMA}")
    side = features.get("throwing_side")
    if side is not None and side not in ("LEFT", "RIGHT"):
        raise ValueError(f"{label}: throwing_side must be LEFT, RIGHT or null")
    samples = features.get("samples")
    if not isinstance(samples, list):
        raise ValueError(f"{label}: samples must be a list")
    previous = None
    for position, sample in enumerate(samples):
        context = f"{label}.samples[{position}]"
        if not isinstance(sample, dict):
            raise ValueError(f"{context}: sample must be an object")
        for field in ("sample_index", "source_frame_index"):
            if type(sample.get(field)) is not int or sample[field] < 0:
                raise ValueError(f"{context}: {field} must be a nonnegative integer")
        time = sample.get("timestamp_seconds")
        if not _number(time) or time < 0:
            raise ValueError(f"{context}: timestamp_seconds must be finite and nonnegative")
        if previous is not None and (sample["sample_index"] <= previous["sample_index"]
                                     or sample["source_frame_index"] < previous["source_frame_index"]
                                     or time < previous["timestamp_seconds"]):
            raise ValueError(f"{context}: sample indices must increase and source timelines must not decrease")
        values = sample.get("groups")
        if not isinstance(values, dict) or set(values) != set(GROUPS):
            raise ValueError(f"{context}: groups must explicitly contain the six canonical groups; use null for missing")
        for group, pair in values.items():
            if pair is None:
                continue
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(not isinstance(point, list) or len(point) != 2
                           or not all(_number(value) for value in point) for point in pair)):
                raise ValueError(f"{context}.{group}: expected two finite XY points or null")
        if (previous is not None and sample["source_frame_index"] == previous["source_frame_index"]
                and (time != previous["timestamp_seconds"] or values != previous["groups"])):
            raise ValueError(f"{context}: a repeated source frame must retain its timestamp and coordinates")
        previous = sample
    return samples


def _cell(left: dict, right: dict, groups: list[str]) -> tuple[float, dict[str, float]] | None:
    distances = {}
    for group in groups:
        a, b = left["groups"][group], right["groups"][group]
        if a is None or b is None:
            continue
        distance = math.hypot(*(a[joint][axis] - b[joint][axis]
                                for joint in range(2) for axis in range(2))) / math.sqrt(2)
        if not math.isfinite(distance):
            raise ValueError("group distance is not finite")
        distances[group] = distance
    if (len(distances) < MIN_SHARED_GROUPS
            or not {"shoulder", "hip", "knee"} <= distances.keys()
            or not {"elbow", "wrist"} & distances.keys()):
        return None
    return math.fsum(value / len(distances) for value in distances.values()), distances


def align_native_features(left: dict, right: dict, *, groups: list[str]) -> dict:
    """Align feature samples without filling, mutating or scoring their missing data.

    Invalid contracts raise ``ValueError``. Valid inputs with no complete path
    return ``unavailable`` with null distance and cumulative cost. Equal-cost
    predecessors prefer diagonal, then up, then left. Sample positions govern
    the fixed band; source frame indices and timestamps are preserved verbatim.
    """
    _validate_groups(groups)
    a, b = _validate_features(left, "left"), _validate_features(right, "right")
    sides = (left.get("throwing_side"), right.get("throwing_side"))
    if all(side is not None for side in sides) and sides[0] != sides[1]:
        raise ValueError("cross-side alignment is not supported")
    n, m = len(a), len(b)
    width = max(abs(n - m), math.ceil(max(n, m) * BAND_RATIO))
    result = {
        "schema_version": "native-similarity-dtw-v1",
        "status": "unavailable", "distance": None, "path_length": 0, "sum_cost": None,
        "groups": list(groups), "path": [],
        "group_summaries": {group: {"cost_sum": 0.0, "valid_path_steps": 0,
                                    "total_path_steps": 0, "mean_distance": None} for group in groups},
        "band": {"ratio": BAND_RATIO, "width": width, "left_sample_count": n, "right_sample_count": m},
        "reason_codes": ["insufficient_alignment"],
    }
    if not n or not m:
        return result

    costs = [[math.inf] * (m + 1) for _ in range(n + 1)]
    predecessors = {}
    costs[0][0] = 0.0
    for i in range(1, n + 1):
        for j in range(max(1, i - width), min(m, i + width) + 1):
            cell = _cell(a[i - 1], b[j - 1], groups)
            if cell is None:
                continue
            previous = min(((i - 1, j - 1), (i - 1, j), (i, j - 1)),
                           key=lambda position: costs[position[0]][position[1]])
            prior_cost = costs[previous[0]][previous[1]]
            if not math.isfinite(prior_cost):
                continue
            cumulative = prior_cost + cell[0]
            if not math.isfinite(cumulative):
                raise ValueError("cumulative distance is not finite")
            costs[i][j] = cumulative
            predecessors[i, j] = previous
    if (n, m) not in predecessors:
        return result

    positions = []
    i, j = n, m
    while i or j:
        positions.append((i - 1, j - 1))
        i, j = predecessors[i, j]
    positions.reverse()
    path = []
    for i, j in positions:
        local_cost, distances = _cell(a[i], b[j], groups)
        path.append({"left_sample_index": a[i]["sample_index"], "right_sample_index": b[j]["sample_index"],
                     "left_source_frame_index": a[i]["source_frame_index"],
                     "right_source_frame_index": b[j]["source_frame_index"],
                     "left_timestamp_seconds": a[i]["timestamp_seconds"],
                     "right_timestamp_seconds": b[j]["timestamp_seconds"],
                     "local_cost": local_cost, "shared_groups": list(distances)})
        for group, distance in distances.items():
            summary = result["group_summaries"][group]
            summary["cost_sum"] += distance
            summary["valid_path_steps"] += 1
    for summary in result["group_summaries"].values():
        summary["total_path_steps"] = len(path)
        if summary["valid_path_steps"]:
            summary["mean_distance"] = summary["cost_sum"] / summary["valid_path_steps"]
    result.update(status="aligned", distance=costs[n][m] / len(path), path_length=len(path),
                  sum_cost=costs[n][m], path=path, reason_codes=[])
    return result
