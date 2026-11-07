"""Bounded sequence evidence for completeness, separate from pose and old gates.

This module reads feature values, never videos, files, human labels or events.
It searches minimum-mean semiglobal paths and conservatively checks their
original-frame evidence. It does not claim to enumerate higher-cost paths that
could satisfy the band constraints when every minimum-cost path fails them.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import math

from ..analysis.native_similarity import GROUPS, sufficient_groups
from ..analysis.native_similarity_dtw import _cell, _validate_features


POLICY = {
    "version": "automatic_native_sequence_completeness_v1",
    "development_revision": 0,
    "feature_schema": "native-similarity-features-v1",
    "sampling_hz": 30,
    "nearest_frame_tie": "earlier_source_frame",
    "group_distance": "bilateral_xy_euclidean_divided_by_sqrt_2",
    "group_weights": {name: 1.0 for name in GROUPS},
    "minimum_group_raw_coverage": 0.8,
    "minimum_comparable_groups": 4,
    "required_groups": ["shoulder", "hip", "knee"],
    "required_arm_groups_any": ["elbow", "wrist"],
    "template_band_fractions": [0.2, 0.6, 0.2],
    "partial_template_removed_fraction": 0.2,
    "partial_cut_rounding": "floor_sample_count",
    "band_outer_sample_count": "ceil_sample_count_times_0_2",
    "minimum_query_distinct_template_fraction": 0.5,
    "alignment_steps": [[1, 1], [1, 2], [2, 1]],
    "alignment_objective": "minimum_mean_of_all_actual_pair_costs",
    "query_endpoints": "open",
    "template_endpoints": "closed",
    "search_scope": "global_minimum_mean_paths_then_band_checks",
    "higher_cost_band_feasible_paths_searched": False,
    "equivalent_path_handling": "retain_distinct_windows_canonical_internal_path",
    "solver": "dinkelbach_minimum_adjusted_sum",
    "solver_tolerance": 1e-12,
    "maximum_solver_iterations": 64,
    "maximum_samples_per_sequence": 900,
    "max_equivalent_states": 1_000_000,
    "max_candidate_windows": 4096,
    "minimum_supporting_pitchers": 2,
    "minimum_window_intersection_over_union": 0.8,
    "full_cost_positive_percentile": 0.95,
    "positive_margin_percentile": 0.1,
    "negative_margin_percentile": 0.9,
    "percentile_algorithm": "sorted_linear_interpolation",
    "full_cost_comparison": "less_than_or_equal",
    "margin_comparison": "strictly_greater",
    "coordinate_interpolation": False,
    "human_event_input": False,
    "pointwise_reliability": "unknown",
}

_TOL = POLICY["solver_tolerance"]


class _ResourceLimit(Exception):
    pass


@dataclass(slots=True)
class _Node:
    total: float
    length: int
    start: int
    previous: _Node | None
    pairs: tuple[tuple[int, int], ...]


def _finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower, upper = math.floor(position), math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _validate(features, label):
    samples = _validate_features(features, label)
    window = features.get("window")
    if not isinstance(window, dict):
        raise ValueError(f"{label}: an inclusive original-frame window is required")
    start, end = window.get("start_frame"), window.get("end_frame")
    if (type(start) is not int or type(end) is not int or start < 0 or end < start
            or window.get("end_inclusive") is not True):
        raise ValueError(f"{label}: invalid inclusive source window")
    if any(not start <= row["source_frame_index"] <= end for row in samples):
        raise ValueError(f"{label}: samples must remain inside the source window")
    return samples


def _raw_availability(features):
    rows = features.get("raw_group_availability")
    if rows is None:
        return None
    if not isinstance(rows, list):
        raise ValueError("raw_group_availability must be a complete original-frame list")
    start, end = features["window"]["start_frame"], features["window"]["end_frame"]
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("raw_group_availability entries must be objects")
        index, groups = row.get("source_frame_index"), row.get("groups")
        if (type(index) is not int or index in result or not start <= index <= end
                or not isinstance(groups, list)
                or not all(isinstance(name, str) and name in GROUPS for name in groups)
                or len(groups) != len(set(groups))):
            raise ValueError("raw group evidence must contain unique source indices and canonical groups")
        result[index] = set(groups)
    if len(result) != end - start + 1:
        return None
    for row in features["samples"]:
        observed = {name for name, value in row["groups"].items() if value is not None}
        if observed != result[row["source_frame_index"]]:
            raise ValueError("raw availability must agree with normalized sampled group availability")
    return result


def _base_result(schema):
    return {"schema_version": schema, "policy": deepcopy(POLICY),
            "status": "unknown", "reason_codes": [],
            "pointwise_reliability": "unknown", "usable_for_analysis": None,
            "human_ground_truth": False, "precise_biomechanical_events": None,
            "new_inference_calls": 0}


def _trace(node):
    steps = []
    while node is not None:
        steps.append(node.pairs)
        node = node.previous
    return [pair for step in reversed(steps) for pair in step]


def _minimum_adjusted_paths(costs, ratio):
    """Minimize sum(c-r) exactly over valid steps, retaining equivalent starts."""
    n, m = len(costs), len(costs[0])
    columns = []
    created = 0
    for j in range(m):
        current = [None] * n
        previous = columns[-1] if columns else None
        previous_two = columns[-2] if len(columns) > 1 else None
        for i in range(n):
            if costs[i][j] is None:
                continue
            possibilities = []
            if j == 0:
                possibilities.append(_Node(costs[i][j], 1, i, None, ((i, j),)))
            else:
                if i > 0 and previous[i - 1] is not None:
                    for node in previous[i - 1][1].values():
                        possibilities.append(_Node(node.total + costs[i][j], node.length + 1,
                                                   node.start, node, ((i, j),)))
                if j > 1 and i > 0 and costs[i][j - 1] is not None and previous_two[i - 1] is not None:
                    for node in previous_two[i - 1][1].values():
                        possibilities.append(_Node(node.total + costs[i][j - 1] + costs[i][j],
                                                   node.length + 2, node.start, node,
                                                   ((i, j - 1), (i, j))))
                if i > 1 and costs[i - 1][j] is not None and previous[i - 2] is not None:
                    for node in previous[i - 2][1].values():
                        possibilities.append(_Node(node.total + costs[i - 1][j] + costs[i][j],
                                                   node.length + 2, node.start, node,
                                                   ((i - 1, j), (i, j))))
            if not possibilities:
                continue
            best = min(node.total - ratio * node.length for node in possibilities)
            equivalent = {}
            for node in possibilities:
                if abs(node.total - ratio * node.length - best) <= _TOL:
                    # Same start/end: deterministic canonical internal path.
                    old = equivalent.get(node.start)
                    if old is None or node.total / node.length < old.total / old.length - _TOL:
                        equivalent[node.start] = node
            created += len(equivalent)
            if created >= POLICY["max_equivalent_states"]:
                raise _ResourceLimit
            current[i] = (best, equivalent)
        columns.append(current)
        if len(columns) > 2:
            columns.pop(0)
    terminal = columns[-1]
    available = [item[0] for item in terminal if item is not None]
    if not available:
        return []
    best = min(available)
    return [(end, node) for end, item in enumerate(terminal) if item is not None
            and abs(item[0] - best) <= _TOL for node in item[1].values()]


def _minimum_mean_paths(costs):
    if not costs or not costs[0]:
        return {"status": "unknown", "reason_codes": ["empty_sequence"], "candidates": []}
    ratio = 0.0
    for iteration in range(POLICY["maximum_solver_iterations"]):
        try:
            terminals = _minimum_adjusted_paths(costs, ratio)
        except _ResourceLimit:
            return {"status": "unknown", "reason_codes": ["matching_ambiguity_resource_limit"],
                    "candidates": [], "solver_iterations": iteration + 1}
        if not terminals:
            return {"status": "unknown", "reason_codes": ["no_closed_template_path"],
                    "candidates": [], "solver_iterations": iteration + 1}
        best = min(node.total / node.length for _, node in terminals)
        residual = min(abs(node.total - ratio * node.length) for _, node in terminals)
        if residual <= _TOL:
            candidates = []
            for end, node in terminals:
                if abs(node.total / node.length - best) <= _TOL:
                    candidates.append({"start_sample": node.start, "end_sample": end,
                                       "cost": node.total / node.length, "sum_cost": node.total,
                                       "path_length": node.length, "pairs": _trace(node)})
            if len(candidates) >= POLICY["max_candidate_windows"]:
                return {"status": "unknown", "reason_codes": ["matching_ambiguity_resource_limit"],
                        "candidates": [], "solver_iterations": iteration + 1}
            return {"status": "matched", "reason_codes": [], "cost": best,
                    "candidates": candidates, "solver_iterations": iteration + 1}
        ratio = best
    return {"status": "unknown", "reason_codes": ["mean_path_solver_did_not_converge"],
            "candidates": [], "solver_iterations": POLICY["maximum_solver_iterations"]}


def _coverage(raw, start, end):
    denominator = end - start + 1
    counts = {group: sum(group in raw[index] for index in range(start, end + 1))
              for group in GROUPS}
    eligible = [group for group in GROUPS
                if counts[group] / denominator >= POLICY["minimum_group_raw_coverage"]]
    return {"start_frame": start, "end_frame": end, "raw_frame_denominator": denominator,
            "group_raw_frames": counts,
            "group_raw_coverage": {name: count / denominator for name, count in counts.items()},
            "eligible_groups": eligible}


def _bands(query, template, pairs, query_raw, template_raw):
    qs, ts = query["samples"], template["samples"]
    outer = math.ceil(len(ts) * POLICY["template_band_fractions"][0])
    cuts = (0, outer, len(ts) - outer, len(ts))
    if cuts[1] >= cuts[2] or query_raw is None or template_raw is None:
        return [], False
    mapped = []
    for a, b in zip(cuts, cuts[1:]):
        rows = [(i, j) for i, j in pairs if a <= j < b]
        qids = sorted({qs[i]["source_frame_index"] for i, _ in rows})
        tids = sorted({ts[j]["source_frame_index"] for _, j in rows})
        if not qids or not tids:
            return [], False
        mapped.append((a, b, qids, tids))
    ordered = all(mapped[index][2][-1] < mapped[index + 1][2][0] for index in (0, 1))
    bands = []
    for index, (a, b, qids, tids) in enumerate(mapped):
        qstart = qids[0] if index == 0 else (mapped[index - 1][2][-1] + qids[0]) // 2 + 1
        qend = qids[-1] if index == 2 else (qids[-1] + mapped[index + 1][2][0]) // 2
        tstart = (template["window"]["start_frame"] if a == 0
                  else (ts[a - 1]["source_frame_index"] + ts[a]["source_frame_index"]) // 2 + 1)
        tend = (template["window"]["end_frame"] if b == len(ts)
                else (ts[b - 1]["source_frame_index"] + ts[b]["source_frame_index"]) // 2)
        if qstart > qend or tstart > tend:
            return [], False
        qcoverage, tcoverage = _coverage(query_raw, qstart, qend), _coverage(template_raw, tstart, tend)
        common = [name for name in GROUPS if name in qcoverage["eligible_groups"]
                  and name in tcoverage["eligible_groups"]]
        distinct = len(qids) >= math.ceil(len(tids) * POLICY["minimum_query_distinct_template_fraction"])
        bands.append({"name": ("head", "middle", "tail")[index],
                      "query_unique_source_frames": len(qids), "template_unique_source_frames": len(tids),
                      "query_raw": qcoverage, "template_raw": tcoverage,
                      "eligible_common_groups": common, "distinct_source_support": distinct,
                      "supported": sufficient_groups(common) and distinct and ordered})
    return bands, all(row["supported"] for row in bands)


def _slice_template(template, start, end):
    samples = template["samples"][start:end]
    result = {**template, "samples": samples}
    if samples:
        result["window"] = {"start_frame": samples[0]["source_frame_index"],
                            "end_frame": samples[-1]["source_frame_index"], "end_inclusive": True}
    return result


def _match_hypothesis(query, template, query_raw, template_raw, *, check_bands):
    qs, ts = query["samples"], template["samples"]
    costs = []
    for q in qs:
        row = []
        for t in ts:
            value = _cell(q, t, list(GROUPS))
            row.append(None if value is None else value[0])
        costs.append(row)
    result = _minimum_mean_paths(costs)
    if result["status"] != "matched":
        return result
    converted, seen = [], set()
    for candidate in result["candidates"]:
        pairs = candidate.pop("pairs")
        start = qs[candidate.pop("start_sample")]["source_frame_index"]
        end = qs[candidate.pop("end_sample")]["source_frame_index"]
        if (start, end) in seen:
            continue
        seen.add((start, end))
        candidate["window"] = {"start_frame": start, "end_frame": end, "end_inclusive": True}
        candidate["path"] = [{"query_sample_index": qs[i]["sample_index"],
                              "template_sample_index": ts[j]["sample_index"],
                              "query_source_frame_index": qs[i]["source_frame_index"],
                              "template_source_frame_index": ts[j]["source_frame_index"]}
                             for i, j in pairs]
        if check_bands:
            candidate["bands"], candidate["band_support"] = _bands(query, template, pairs, query_raw, template_raw)
        else:
            candidate["bands"], candidate["band_support"] = [], None
        converted.append(candidate)
    result["candidates"] = converted
    return result


def match_sequence(query_features: dict, template_features: dict) -> dict:
    """Match one same-hand template, retaining incomplete competing hypotheses.

    Contract mistakes raise ValueError. Missing original-frame evidence, no
    valid path, solver/resource limits and unsupported bands remain unknown.
    Inputs are never mutated; higher-cost band-feasible paths are not searched.
    """
    qs, ts = _validate(query_features, "query"), _validate(template_features, "template")
    result = _base_result("automatic-query-sequence-match-v1")
    result.update(full_cost=None, margin=None, full=None, prefix_removed=None, suffix_removed=None,
                  throwing_side=query_features.get("throwing_side"))
    if query_features.get("throwing_side") not in ("LEFT", "RIGHT"):
        result["reason_codes"] = ["throwing_side_unavailable"]
        return result
    if query_features["throwing_side"] != template_features.get("throwing_side"):
        result["reason_codes"] = ["cross_side_template_not_supported"]
        return result
    if max(len(qs), len(ts)) > POLICY["maximum_samples_per_sequence"]:
        result["reason_codes"] = ["sequence_sample_limit_exceeded"]
        return result
    query_raw, template_raw = _raw_availability(query_features), _raw_availability(template_features)
    if query_raw is None or template_raw is None:
        result["reason_codes"] = ["raw_group_evidence_unavailable"]
        return result
    full = _match_hypothesis(query_features, template_features, query_raw, template_raw, check_bands=True)
    cut = math.floor(len(ts) * POLICY["partial_template_removed_fraction"])
    prefix = _match_hypothesis(query_features, _slice_template(template_features, cut, len(ts)),
                               query_raw, template_raw, check_bands=False)
    suffix = _match_hypothesis(query_features, _slice_template(template_features, 0, len(ts) - cut),
                               query_raw, template_raw, check_bands=False)
    result.update(full=full, prefix_removed=prefix, suffix_removed=suffix)
    if any(item["status"] != "matched" for item in (full, prefix, suffix)):
        result["reason_codes"] = sorted({reason for item in (full, prefix, suffix)
                                         for reason in item.get("reason_codes", [])})
        return result
    result["full_cost"] = full["cost"]
    result["margin"] = min(prefix["cost"], suffix["cost"]) - full["cost"]
    if not any(candidate["band_support"] for candidate in full["candidates"]):
        result["reason_codes"] = ["minimum_cost_paths_lack_band_evidence"]
        return result
    result.update(status="matched", reason_codes=[])
    return result


def fit_calibration(positive_records: list[dict], negative_records: list[dict], *, throwing_side: str) -> dict:
    """Fit the one specified rule; callers alone enforce source-group splits."""
    if throwing_side not in ("LEFT", "RIGHT"):
        raise ValueError("calibration requires an explicit throwing side")
    if not isinstance(positive_records, list) or not isinstance(negative_records, list):
        raise ValueError("calibration records must be lists")
    result = _base_result("automatic-query-completeness-calibration-v1")
    result.update(throwing_side=throwing_side, full_cost_max=None, margin_min=None,
                  counts={"positive_total": len(positive_records), "negative_total": len(negative_records)})
    usable = []
    for label, records in (("positive", positive_records), ("negative", negative_records)):
        rows = []
        for row in records:
            if not isinstance(row, dict):
                raise ValueError("every calibration record must be an object")
            if row.get("throwing_side", throwing_side) != throwing_side:
                raise ValueError("calibration cannot mix throwing sides")
            for key in ("full_cost", "margin"):
                if row.get(key) is not None and not _finite(row[key]):
                    raise ValueError("calibration scores must be finite numbers or null")
            if row.get("full_cost") is not None and row["full_cost"] < 0:
                raise ValueError("matching costs cannot be negative")
            if row.get("full_cost") is not None and row.get("margin") is not None:
                rows.append(row)
        usable.append(rows)
        result["counts"][label + "_usable"] = len(rows)
        result["counts"][label + "_unavailable"] = len(records) - len(rows)
    positives, negatives = usable
    if not positives or not negatives:
        result["reason_codes"] = ["calibration_class_unavailable"]
        return result
    cost = _percentile([row["full_cost"] for row in positives], POLICY["full_cost_positive_percentile"])
    positive = _percentile([row["margin"] for row in positives], POLICY["positive_margin_percentile"])
    negative = _percentile([row["margin"] for row in negatives], POLICY["negative_margin_percentile"])
    result.update(full_cost_max=cost, positive_margin_p10=positive, negative_margin_p90=negative)
    if not positive > negative:
        result["reason_codes"] = ["calibration_margins_not_separated"]
        return result
    result.update(status="calibrated", margin_min=(positive + negative) / 2, reason_codes=[])
    return result


def _iou(left, right):
    intersection = max(0, min(left["end_frame"], right["end_frame"])
                       - max(left["start_frame"], right["start_frame"]) + 1)
    union = max(left["end_frame"], right["end_frame"]) - min(left["start_frame"], right["start_frame"]) + 1
    return intersection / union


def assess_completeness(query_features: dict, templates: list[dict], calibration: dict) -> dict:
    """Require same-hand support from two distinct pitchers without a ranking."""
    _validate(query_features, "query")
    if not isinstance(templates, list) or not isinstance(calibration, dict):
        raise ValueError("templates must be a list and calibration an object")
    result = _base_result("automatic-query-completeness-v1")
    side = query_features.get("throwing_side")
    result.update(throwing_side=side, window=None, supporting_pitchers=[], template_results=[])
    if side not in ("LEFT", "RIGHT"):
        result["reason_codes"] = ["throwing_side_unavailable"]
        return result
    if calibration.get("status") != "calibrated":
        result["reason_codes"] = ["calibration_unavailable"]
        return result
    if calibration.get("throwing_side") != side:
        result["reason_codes"] = ["calibration_throwing_side_mismatch"]
        return result
    cost_max, margin_min = calibration.get("full_cost_max"), calibration.get("margin_min")
    if not _finite(cost_max) or cost_max < 0 or not _finite(margin_min):
        raise ValueError("calibrated finite thresholds are required")
    supported = []
    for template in templates:
        if (not isinstance(template, dict) or not isinstance(template.get("pitcher_id"), str)
                or not template["pitcher_id"] or not isinstance(template.get("pitch_id"), str)
                or not template["pitch_id"] or not isinstance(template.get("features"), dict)):
            raise ValueError("templates require pitcher_id, pitch_id and feature values")
        features = template["features"]
        source = query_features.get("source_video_sha256")
        if source is not None and source == features.get("source_video_sha256"):
            item = {"status": "unknown", "reason_codes": ["same_source_template_excluded"]}
        else:
            item = match_sequence(query_features, features)
        item = {**item, "pitcher_id": template["pitcher_id"], "pitch_id": template["pitch_id"]}
        result["template_results"].append(item)
        if item.get("status") != "matched":
            continue
        if item["full_cost"] > cost_max or not item["margin"] > margin_min:
            item["support_status"] = "outside_calibration"
            continue
        item["support_status"] = "within_calibration"
        for candidate in item["full"]["candidates"]:
            if candidate["band_support"]:
                supported.append({"pitcher_id": template["pitcher_id"], "pitch_id": template["pitch_id"],
                                  "window": candidate["window"]})
                if len(supported) >= POLICY["max_candidate_windows"]:
                    result["reason_codes"] = ["matching_ambiguity_resource_limit"]
                    return result
    if len({row["pitcher_id"] for row in supported}) < POLICY["minimum_supporting_pitchers"]:
        result["reason_codes"] = ["insufficient_distinct_pitcher_support"]
        return result
    consistent = []
    for i, left in enumerate(supported):
        for right in supported[i + 1:]:
            if (left["pitcher_id"] != right["pitcher_id"]
                    and _iou(left["window"], right["window"]) >= POLICY["minimum_window_intersection_over_union"]):
                consistent.extend((left, right))
    if not consistent:
        result["reason_codes"] = ["template_window_disagreement"]
        return result
    windows = {(row["window"]["start_frame"], row["window"]["end_frame"]) for row in consistent}
    starts, ends = [item[0] for item in windows], [item[1] for item in windows]
    if max(starts) > min(ends):
        result["reason_codes"] = ["multiple_candidate_sequences"]
        return result
    intersection, union = min(ends) - max(starts) + 1, max(ends) - min(starts) + 1
    if intersection / union < POLICY["minimum_window_intersection_over_union"]:
        result["reason_codes"] = ["template_window_disagreement"]
        return result
    result.update(status="supported", reason_codes=[],
                  window={"start_frame": min(starts), "end_frame": max(ends), "end_inclusive": True},
                  supporting_pitchers=sorted({row["pitcher_id"] for row in consistent}),
                  supporting_templates=sorted({(row["pitcher_id"], row["pitch_id"]) for row in consistent}),
                  window_intersection_over_union=intersection / union)
    return result
