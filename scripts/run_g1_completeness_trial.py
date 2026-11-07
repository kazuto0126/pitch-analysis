"""One frozen, resumable G1 sequence-completeness development evaluation.

Only existing native predictions are consumed. Pair caches contain pure feature
measurements; calibration is rebuilt separately for each held-out group. This
script never promotes a reference, edits GT, invokes a model or updates a gate.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import time
from unittest.mock import patch
import uuid

from pitch_analysis.analysis.native_input import load_native_analysis_input
from pitch_analysis.native_pose_io import BoundReader, read_json, reference, sha256, write_json
from pitch_analysis.query import completeness
from pitch_analysis.query.completeness_inputs import build_completeness_features
from pitch_analysis.query.pose import read_automatic_query_pose


ALLOWED_LABELS = {"complete", "missing_preparation", "missing_follow_through", "missing_both", "uncertain"}
REFERENCE_CLASS = "reference"
SELF_CLASS = "self_recorded_development"
CONTROL_CLASS = "event_control"
SOURCE_PEOPLE = {
    "delivered_right": "Drew Meschede", "delivered_left": "Hayes Hering",
    "public_right": "Baily Bethke", "public_left": "Zac Grand",
}


def canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _path(root, value, *, exists=True):
    path = Path(value)
    path = (root / path).resolve(strict=exists) if not path.is_absolute() else path.resolve(strict=exists)
    if not path.is_relative_to(root):
        raise ValueError("Trial inputs and outputs must remain inside this project")
    return path


def _bound(root, ref):
    return BoundReader(root, [ref]).path(ref)


def _write_once(path, value):
    if path.exists():
        existing = read_json(path)
        if existing != value:
            raise ValueError(f"Refusing to replace a different completed artifact: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, value)


def _score_label(label):
    if label == "complete":
        return "positive"
    if label in ("missing_preparation", "missing_follow_through", "missing_both"):
        return "negative"
    return "unscored"


def _validate_answers(inventory, answers):
    if (answers.get("status") != "completed" or not answers.get("reviewer")
            or not answers.get("reviewed_at_utc") or len(answers.get("answers", [])) != 12):
        raise ValueError("The twelve explicit human answers must be complete before this trial")
    expected = {f"{source['clip_id']}__{name}": (source["clip_id"], bounds)
                for source in inventory["development_query_views"] for name, bounds in source["views"].items()}
    result = {}
    for answer in answers["answers"]:
        key = answer.get("view_id")
        if key not in expected or key in result or answer.get("label") not in ALLOWED_LABELS:
            raise ValueError("Review answers must uniquely name the twelve frozen views")
        source_id, bounds = expected[key]
        if (answer.get("source_id") != source_id
                or [answer.get("source_start_frame"), answer.get("source_end_frame")] != bounds):
            raise ValueError("Human answers cannot silently change the frozen view ranges")
        result[key] = answer
    if set(result) != set(expected):
        raise ValueError("A frozen view is missing its explicit human answer")
    return result


def _implementation_refs(root):
    return {name: reference(root, root / path) for name, path in {
        "core": "src/pitch_analysis/query/completeness.py",
        "inputs": "src/pitch_analysis/query/completeness_inputs.py",
        "runner": "scripts/run_g1_completeness_trial.py",
        "native_features": "src/pitch_analysis/analysis/native_similarity.py",
        "native_dtw": "src/pitch_analysis/analysis/native_similarity_dtw.py",
    }.items()}


def _verify_freeze(root, freeze, inventory_path, answers_path, policy_path):
    if (freeze.get("schema_version") != "g1-completeness-execution-freeze-v1"
            or freeze.get("status") != "frozen"):
        raise ValueError("An explicit pre-execution freeze is required")
    for key, path in (("inventory_ref", inventory_path), ("answers_ref", answers_path), ("policy_ref", policy_path)):
        if freeze.get(key) != reference(root, path):
            raise ValueError(f"Frozen {key} differs from this execution's input")
    _bound(root, freeze["proposal_ref"])
    implementations = _implementation_refs(root)
    declared = freeze.get("implementation_refs", {})
    for name, ref in implementations.items():
        if declared.get(name) != ref:
            raise ValueError(f"Implementation was not frozen before evaluation: {name}")
    for ref in declared.values():
        _bound(root, ref)
    for ref in freeze.get("source_identity_refs", []):
        _bound(root, ref)
    if not freeze.get("source_identity_refs"):
        raise ValueError("Source-declared development-person identities must be bound")
    policy = read_json(policy_path)
    if policy != completeness.POLICY:
        raise ValueError("The frozen policy must equal the pure core's literal policy")
    return implementations


def _unavailable(error):
    return {"status": "unknown", "full_cost": None, "margin": None,
            "reason_codes": ["feature_preparation_unavailable"],
            "error": error, "new_inference_calls": 0}


class TrialStore:
    """Immutable feature/pair writes, with source-bound resume within one trial."""

    def __init__(self, root, output, identity):
        self.root, self.output, self.identity = root, output, identity
        self.bind = digest(identity)
        self.items = {}
        self.pairs = {}
        self.new_matches = 0
        self.reused_matches = 0

    def add(self, metadata, frames, fps, bounds):
        key = metadata["id"]
        spec = {"source_video_sha256": metadata["source_video_sha256"], "fps_fraction": fps,
                "window": bounds, "throwing_side": metadata["throwing_side"],
                "implementation_refs": self.identity["implementation_refs"]}
        feature_path = self.output / "features" / (digest({"id": key, "spec": spec}) + ".json")
        if feature_path.exists():
            saved = read_json(feature_path)
            if saved.get("binding") != spec:
                raise ValueError("An existing feature artifact has a different source binding")
        else:
            try:
                features = build_completeness_features(frames, fps_fraction=fps,
                                                       throwing_side=metadata["throwing_side"], window=bounds)
                error = None
            except (ValueError, KeyError, TypeError) as exc:
                features, error = None, {"type": type(exc).__name__, "message": str(exc)}
            saved = {"schema_version": "g1-completeness-feature-artifact-v1", "binding": spec,
                     "features": features, "error": error}
            _write_once(feature_path, saved)
        features = saved["features"]
        prepared = features is not None and features.get("status") == "features_prepared"
        item = {**metadata, "features": features,
                "feature_hash": digest(features if features is not None else {"unavailable_binding": spec}),
                "prepared": prepared,
                "feature_ref": reference(self.root, feature_path), "feature_error": saved.get("error"),
                "feature_status": None if features is None else features.get("status")}
        if key in self.items:
            raise ValueError("Trial item identities must be unique")
        self.items[key] = item

    def _pair_key(self, query, template):
        return digest({"query_features": query["feature_hash"], "template_features": template["feature_hash"],
                       "implementation_refs": self.identity["implementation_refs"],
                       "policy_ref": self.identity["policy_ref"]})

    def measure(self, query, template, index, total):
        key = self._pair_key(query, template)
        path = self.output / "pairs" / (key + ".json.gz")
        receipt_path = self.output / "pairs" / (key + ".receipt.json")
        start = time.perf_counter()
        if path.exists():
            if receipt_path.exists() and read_json(receipt_path)["result_ref"] != reference(self.root, path):
                raise ValueError("A completed pair artifact changed after it was saved")
            try:
                with gzip.open(path, "rt", encoding="utf-8") as stream:
                    payload = json.load(stream)
            except (EOFError, OSError, json.JSONDecodeError):
                # Preserve an interrupted, never-completed write; completed
                # artifacts with receipts are never renamed or recomputed.
                if receipt_path.exists():
                    raise ValueError("Completed pair cache is corrupt")
                archived = path.with_name(path.name + ".incomplete-" + uuid.uuid4().hex)
                path.rename(archived)
                payload = None
            if payload is not None:
                if (payload.get("pair_key") != key or payload.get("result_sha256") != digest(payload.get("result"))):
                    raise ValueError("Pair measurement cache failed its content binding")
                self.reused_matches += 1
        else:
            payload = None
        if payload is None:
            if not query["prepared"] or not template["prepared"]:
                result = _unavailable({"query_status": query["feature_status"],
                                       "template_status": template["feature_status"],
                                       "query_error": query["feature_error"], "template_error": template["feature_error"]})
            else:
                try:
                    result = completeness.match_sequence(query["features"], template["features"])
                except ValueError as exc:
                    result = {**_unavailable({"type": type(exc).__name__, "message": str(exc)}),
                              "reason_codes": ["feature_contract_unavailable"]}
            payload = {"schema_version": "g1-completeness-pure-pair-v1", "pair_key": key,
                       "query_feature_hash": query["feature_hash"], "template_feature_hash": template["feature_hash"],
                       "result_sha256": digest(result), "result": result,
                       "measurement_elapsed_seconds": time.perf_counter() - start,
                       "labels_read_by_match": False, "new_inference_calls": 0}
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(gzip.compress(canonical_bytes(payload), mtime=0))
            self.new_matches += 1
        receipt = {"schema_version": "g1-completeness-pair-receipt-v1", "pair_key": key,
                   "result_ref": reference(self.root, path), "result_sha256": payload["result_sha256"]}
        _write_once(receipt_path, receipt)
        summary = {field: payload["result"].get(field) for field in ("status", "full_cost", "margin", "reason_codes")}
        summary.update(pair_key=key, pair_ref=receipt["result_ref"],
                       measurement_elapsed_seconds=payload["measurement_elapsed_seconds"])
        self.pairs[(query["id"], template["id"])] = summary
        print(json.dumps({"pair": index, "total_pairs": total, "query": query["id"], "template": template["id"],
                          "status": summary["status"], "elapsed_seconds": round(time.perf_counter() - start, 4),
                          "cache_reused": self.reused_matches, "new_matches": self.new_matches}), flush=True)

    @contextmanager
    def cached_matcher(self):
        by_hash = {(q["feature_hash"], t["feature_hash"]): value for (qid, tid), value in self.pairs.items()
                   for q, t in [(self.items[qid], self.items[tid])]}
        def cached(query_features, template_features):
            key = (digest(query_features), digest(template_features))
            if key not in by_hash:
                raise ValueError("Assessment requested an unfrozen or unmeasured pure pair")
            row = by_hash[key]
            with gzip.open(_bound(self.root, row["pair_ref"]), "rt", encoding="utf-8") as stream:
                payload = json.load(stream)
            if digest(payload["result"]) != payload["result_sha256"]:
                raise ValueError("Cached measurement changed during assessment")
            return payload["result"]
        with patch.object(completeness, "match_sequence", side_effect=cached):
            yield


def _load_items(root, inventory, answers, store):
    controls = {(row["pitcher_id"], row["pitch_id"]): row for row in inventory["proposed_event_derived_controls"]}
    for record in inventory["reference_records"]:
        native_path = _bound(root, record["analysis_input_ref"])
        native = load_native_analysis_input(root, native_path.parent)
        frames = [frame.native.to_dict() for frame in native.iter_frames()]
        if (len(frames) != record["frame_count"]
                or native.manifest["pitch_id"] != record["pitch_id"]
                or frames[0]["source_video_sha256"] != record["source_video_sha256"]):
            raise ValueError("Reference inventory differs from its validated native source")
        fps = native.manifest["timebase"]["fps_fraction"]
        metadata = {"id": f"reference:{record['pitcher_id']}:{record['pitch_id']}", "kind": REFERENCE_CLASS,
                    "pitcher_id": record["pitcher_id"], "pitch_id": record["pitch_id"],
                    "source_group": f"pitcher:{record['pitcher_id']}", "throwing_side": record["throwing_side"],
                    "source_video_sha256": record["source_video_sha256"], "frame_count": len(frames),
                    "label": "complete" if record["proposal_template_eligible"] else "uncertain",
                    "template_eligible": record["proposal_template_eligible"],
                    "label_exclusion_reason": record.get("proposal_exclusion_reason"),
                    "input_ref": record["analysis_input_ref"]}
        store.add(metadata, frames, fps, None)
        control = controls.get((record["pitcher_id"], record["pitch_id"]))
        if control:
            _bound(root, control["event_ref"])
            for key, label in (("missing_preparation_view", "missing_preparation"),
                               ("missing_recovery_view", "missing_follow_through")):
                start, end = control[key]
                store.add({**metadata, "id": f"event_control:{record['pitcher_id']}:{record['pitch_id']}:{key}",
                           "kind": CONTROL_CLASS, "template_eligible": False, "label": label,
                           "event_ref": control["event_ref"]}, frames, fps,
                          {"start_frame": start, "end_frame": end, "end_inclusive": True})
    for source in inventory["development_query_views"]:
        job_path = _bound(root, source["existing_query_ref"])
        job = read_json(job_path)
        manifest, frames = read_automatic_query_pose(root, job_path.parent / "pose")
        if len(frames) != source["frame_count"]:
            raise ValueError("Saved query frame count differs from the frozen view source")
        for name, bounds in source["views"].items():
            key = f"{source['clip_id']}__{name}"
            answer = answers[key]
            if manifest["video"]["sha256"] != answer["source_video_sha256"]:
                raise ValueError("Human review names a different original video")
            store.add({"id": key, "kind": SELF_CLASS, "pitcher_id": None, "pitch_id": manifest["pitch_id"],
                       "source_group": source["clip_id"], "throwing_side": job["throwing_side"],
                       "source_video_sha256": manifest["video"]["sha256"], "frame_count": len(frames),
                       "label": answer["label"], "review_id": answer["review_id"], "template_eligible": False,
                       "source_declared_person": SOURCE_PEOPLE[source["clip_id"]],
                       "identity_basis": "source_declared_not_independently_verified",
                       "input_ref": source["existing_query_ref"]}, frames,
                      manifest["timebase"]["fps_fraction"],
                      {"start_frame": bounds[0], "end_frame": bounds[1], "end_inclusive": True})


def allowed_pair(query, template):
    return (query["throwing_side"] == template["throwing_side"]
            and query["source_video_sha256"] != template["source_video_sha256"]
            and (query["pitcher_id"] is None or query["pitcher_id"] != template["pitcher_id"]))


def split_fold(items, *, held_pitcher=None, held_source=None):
    """Split by the entire pitcher or entire self-recorded original source."""
    if (held_pitcher is None) == (held_source is None):
        raise ValueError("Exactly one whole source grouping must be held out")
    test = [row for row in items if (row["pitcher_id"] == held_pitcher if held_pitcher is not None
                                    else row["kind"] == SELF_CLASS and row["source_group"] == held_source)]
    test_hashes = {row["source_video_sha256"] for row in test}
    train = [row for row in items if row not in test and row["source_video_sha256"] not in test_hashes
             and (held_pitcher is None or row["pitcher_id"] != held_pitcher)]
    templates = [row for row in train if row["template_eligible"]]
    if {row["source_video_sha256"] for row in train} & test_hashes:
        raise ValueError("A held-out original source leaked into training")
    return train, templates, test


def _calibration_records(store, training, templates, side):
    positive, negative = [], []
    for query in training:
        if query["throwing_side"] != side:
            continue
        label = _score_label(query["label"])
        if label == "unscored":
            continue
        for template in templates:
            if allowed_pair(query, template):
                measurement = store.pairs[(query["id"], template["id"])]
                row = {"query_id": query["id"], "template_id": template["id"], "label": query["label"],
                       "throwing_side": side, "source_group": query["source_group"],
                       "source_video_sha256": query["source_video_sha256"],
                       "full_cost": measurement["full_cost"], "margin": measurement["margin"],
                       "pair_ref": measurement["pair_ref"], "measurement_status": measurement["status"]}
                (positive if label == "positive" else negative).append(row)
    return positive, negative


def _condense_prediction(store, query, result):
    result = deepcopy(result)
    result.pop("policy", None)
    trimmed = []
    for row in result.get("template_results", []):
        key = f"reference:{row['pitcher_id']}:{row['pitch_id']}"
        measurement = store.pairs.get((query["id"], key))
        trimmed.append({**{field: row.get(field) for field in ("pitcher_id", "pitch_id", "status", "reason_codes",
                                                              "full_cost", "margin", "support_status")},
                        "pair_ref": None if measurement is None else measurement["pair_ref"]})
    result["template_results"] = trimmed
    return {"query_id": query["id"], "kind": query["kind"], "pitcher_id": query["pitcher_id"],
            "source_group": query["source_group"], "throwing_side": query["throwing_side"], "label": query["label"],
            "score_class": _score_label(query["label"]), "feature_status": query["feature_status"],
            "feature_ref": query["feature_ref"], "result": result}


def execute_fold(store, fold_id, *, held_pitcher=None, held_source=None):
    training, templates, tests = split_fold(list(store.items.values()), held_pitcher=held_pitcher, held_source=held_source)
    sides = {row["throwing_side"] for row in tests}
    if len(sides) != 1:
        raise ValueError("A whole-group fold must retain one known throwing side")
    side = next(iter(sides))
    training = [row for row in training if row["throwing_side"] == side]
    templates = [row for row in templates if row["throwing_side"] == side]
    fold_dir = store.output / "folds" / fold_id
    fold_path = fold_dir / "fold.json"
    expected_binding = {"execution_identity_sha256": store.bind, "fold_id": fold_id,
                        "train_ids": sorted(row["id"] for row in training),
                        "test_ids": sorted(row["id"] for row in tests),
                        "template_ids": sorted(row["id"] for row in templates)}
    if fold_path.exists():
        saved = read_json(fold_path)
        if saved.get("binding") != expected_binding or saved.get("status") != "completed":
            raise ValueError("Cannot reuse a fold with different grouped inputs")
        _bound(store.root, saved["calibration_ref"])
        print(json.dumps({"fold": fold_id, "status": "completed_reused"}), flush=True)
        return saved
    positives, negatives = _calibration_records(store, training, templates, side)
    calibration_path = fold_dir / "calibration.json"
    if calibration_path.exists():
        calibration = read_json(calibration_path)
        if (calibration.get("binding") != expected_binding or calibration.get("positive_records") != positives
                or calibration.get("negative_records") != negatives):
            raise ValueError("Within-fold calibration resume inputs changed")
    else:
        calibration = {"schema_version": "g1-completeness-fold-calibration-v1", "binding": expected_binding,
                       "positive_records": positives, "negative_records": negatives,
                       "record_unit": "all_allowed_query_template_pairs_not_best_or_median",
                       "fit": completeness.fit_calibration(positives, negatives, throwing_side=side),
                       "test_truth_read_for_fit": False, "fit_reused_across_folds": False}
        _write_once(calibration_path, calibration)
    template_values = [{"pitcher_id": row["pitcher_id"], "pitch_id": row["pitch_id"], "features": row["features"]}
                       for row in templates if row["prepared"]]
    predictions = []
    with store.cached_matcher():
        for query in tests:
            if query["prepared"]:
                result = completeness.assess_completeness(query["features"], template_values, calibration["fit"])
            else:
                result = {**_unavailable(query["feature_error"]), "window": None, "template_results": []}
            predictions.append(_condense_prediction(store, query, result))
    fold = {"schema_version": "g1-completeness-fold-v1", "status": "completed", "binding": expected_binding,
            "held_pitcher": held_pitcher, "held_source": held_source, "throwing_side": side,
            "calibration_ref": reference(store.root, calibration_path), "calibration_status": calibration["fit"]["status"],
            "calibration_reason_codes": calibration["fit"]["reason_codes"], "predictions": predictions,
            "omitted_unprepared_templates": [row["id"] for row in templates if not row["prepared"]],
            "all_test_inputs_remain_in_denominator": True, "new_inference_calls": 0}
    _write_once(fold_path, fold)
    print(json.dumps({"fold": fold_id, "status": "completed", "test_count": len(tests),
                      "calibration_status": calibration["fit"]["status"]}), flush=True)
    return fold


def _supported(row):
    return row["result"]["status"] == "supported"


def _event_bounds(event):
    if event.get("frame_index") is not None:
        return event["frame_index"], event["frame_index"]
    value = event["frame_range"]
    return value["start_frame"], value["end_frame"]


def summarize_trial(inventory, folds):
    predictions = [row for fold in folds for row in fold["predictions"]]
    references = [row for row in predictions if row["kind"] == REFERENCE_CLASS]
    scorable = [row for row in references if row["score_class"] == "positive"]
    human = [row for row in predictions if row["kind"] == SELF_CLASS]
    controls = [row for row in predictions if row["kind"] == CONTROL_CLASS]
    per_pitcher = {}
    for row in scorable:
        value = per_pitcher.setdefault(row["pitcher_id"], {"total": 0, "supported": 0, "unknown": 0})
        value["total"] += 1
        value["supported" if _supported(row) else "unknown"] += 1
    per_side = {}
    for side in ("LEFT", "RIGHT"):
        rows = [row for row in human if row["throwing_side"] == side]
        pos = [row for row in rows if row["score_class"] == "positive"]
        neg = [row for row in rows if row["score_class"] == "negative"]
        per_side[side] = {"positive": len(pos), "positive_supported": sum(_supported(row) for row in pos),
                          "negative": len(neg), "negative_false_accept": sum(_supported(row) for row in neg),
                          "unscored": sum(row["score_class"] == "unscored" for row in rows),
                          "original_complete_supported": sum(_supported(row) for row in pos
                                                              if row["query_id"].endswith("__original"))}
    positive_count = sum(row["score_class"] == "positive" for row in human)
    positive_supported = sum(_supported(row) for row in human if row["score_class"] == "positive")
    human_false_accept = sum(_supported(row) for row in human if row["score_class"] == "negative")
    control_false_accept = sum(_supported(row) for row in controls)
    by_id = {row["query_id"]: row for row in references}
    event_checks = []
    for source in inventory["existing_event_records"]:
        if not source["bounded_event_controls_available"]:
            continue
        key = f"reference:{source['pitcher_id']}:{source['pitch_id']}"
        row = by_id[key]
        start = _event_bounds(source["events"]["preparation_start"])[0]
        end = _event_bounds(source["events"]["follow_through_end"])[1]
        window = row["result"].get("window")
        covered = (_supported(row) and window is not None
                   and window["start_frame"] <= start and window["end_frame"] >= end)
        event_checks.append({"query_id": key, "expected_start_at_or_before": start,
                             "expected_end_at_or_after": end, "predicted_window": window, "covered": covered})
    conditions = {
        "all_30_references_reported": len(references) == 30,
        "reference_supported_at_least_23_of_28": len(scorable) == 28 and sum(_supported(row) for row in scorable) >= 23,
        "each_of_six_pitchers_at_least_three_supported": len(per_pitcher) == 6 and all(row["supported"] >= 3 for row in per_pitcher.values()),
        "all_12_human_views_reported": len(human) == 12,
        "human_positive_supported_at_least_80_percent": positive_count > 0 and positive_supported >= math.ceil(.8 * positive_count),
        "human_each_side_original_complete_supported": all(row["original_complete_supported"] >= 1 for row in per_side.values()),
        "human_each_side_at_least_two_negative_views": all(row["negative"] >= 2 for row in per_side.values()),
        "human_negative_false_accept_at_most_one": human_false_accept <= 1,
        "event_controls_14_false_accept_at_most_one": len(controls) == 14 and control_false_accept <= 1,
        "event_windows_at_least_six_of_seven_covered": len(event_checks) == 7 and sum(row["covered"] for row in event_checks) >= 6,
        "every_fold_has_usable_separated_calibration": len(folds) == 10 and all(row["calibration_status"] == "calibrated" for row in folds),
    }
    return {"schema_version": "g1-completeness-trial-summary-v1",
            "decision": "READY_FOR_INTEGRATION" if all(conditions.values()) else "NO_ADOPTION",
            "decision_conditions": conditions, "failed_conditions": [name for name, value in conditions.items() if not value],
            "reference": {"reported": len(references), "positive_denominator": len(scorable),
                          "positive_supported": sum(_supported(row) for row in scorable),
                          "unscored": len(references) - len(scorable), "per_pitcher": per_pitcher},
            "human_views": {"reported": len(human), "positive": positive_count, "positive_supported": positive_supported,
                            "negative_false_accept": human_false_accept, "per_side": per_side},
            "event_controls": {"reported": len(controls), "negative_false_accept": control_false_accept},
            "event_window_checks": event_checks,
            "fold_calibration_status": {row["binding"]["fold_id"]: row["calibration_status"] for row in folds},
            "unknown_reasons": dict(Counter(reason for row in predictions for reason in row["result"].get("reason_codes", []))),
            "all_predictions": predictions, "g5_started": False, "product_integration_performed": False,
            "mvp_status": "NOT_EVALUATED", "new_inference_calls": 0,
            "new_canonical_gt_labels": 0, "human_completeness_review_labels": len(human),
            "pointwise_reliability": "unknown", "usable_for_analysis": None}


def run_trial(root, inventory_path, answers_path, freeze_path, policy_path, output_path):
    root = Path(root).resolve(strict=True)
    inventory_path, answers_path, freeze_path, policy_path = [_path(root, value) for value in
                                                            (inventory_path, answers_path, freeze_path, policy_path)]
    output = _path(root, output_path, exists=False)
    if not output.is_relative_to(root / "analysis_results"):
        raise ValueError("Trial outputs require a dedicated project analysis_results directory")
    freeze = read_json(freeze_path)
    implementations = _verify_freeze(root, freeze, inventory_path, answers_path, policy_path)
    inventory, answer_file = read_json(inventory_path), read_json(answers_path)
    answers = _validate_answers(inventory, answer_file)
    identity = {"schema_version": "g1-completeness-trial-identity-v1", "freeze_ref": reference(root, freeze_path),
                "inventory_ref": reference(root, inventory_path), "answers_ref": reference(root, answers_path),
                "policy_ref": reference(root, policy_path), "implementation_refs": implementations}
    output.mkdir(parents=True, exist_ok=True)
    _write_once(output / "execution_identity.json", identity)
    summary_path = output / "evaluation_summary.json"
    if summary_path.exists():
        saved = read_json(summary_path)
        if saved.get("execution_identity_sha256") != digest(identity):
            raise ValueError("A completed evaluation belongs to different frozen inputs")
        for ref in saved["fold_refs"]:
            _bound(root, ref)
        print(json.dumps({"status": "completed_reused", "decision": saved["decision"]}), flush=True)
        return saved
    store = TrialStore(root, output, identity)
    _load_items(root, inventory, answers, store)
    items = list(store.items.values())
    if len(items) != 56:
        raise ValueError("Frozen trial requires 30 references, 12 reviewed views and 14 event controls")
    templates = [row for row in items if row["template_eligible"]]
    if len(templates) != 28:
        raise ValueError("The proposal's 28 template candidates changed")
    pairs = [(query, template) for query in items for template in templates if allowed_pair(query, template)]
    _write_once(output / "measurement_manifest.json", {
        "schema_version": "g1-completeness-measurement-manifest-v1", "execution_identity_sha256": digest(identity),
        "items": [{key: row[key] for key in ("id", "kind", "pitcher_id", "source_group", "throwing_side",
                                              "source_video_sha256", "template_eligible", "feature_ref", "feature_status")}
                  for row in items], "pair_count": len(pairs),
        "pairs": [{"query_id": q["id"], "template_id": t["id"]} for q, t in pairs],
        "pair_cache_reads_labels": False, "calibration_record_unit": "all_allowed_query_template_pairs"})
    for index, (query, template) in enumerate(pairs, 1):
        store.measure(query, template, index, len(pairs))
    folds = []
    for pitcher in sorted({row["pitcher_id"] for row in templates}):
        folds.append(execute_fold(store, "pitcher_" + pitcher, held_pitcher=pitcher))
    for source in inventory["development_query_views"]:
        folds.append(execute_fold(store, "source_" + source["clip_id"], held_source=source["clip_id"]))
    summary = summarize_trial(inventory, folds)
    summary.update(execution_identity_sha256=digest(identity),
                   fold_refs=[reference(root, output / "folds" / fold["binding"]["fold_id"] / "fold.json") for fold in folds],
                   pair_count=len(pairs), completed_at_utc=datetime.now(timezone.utc).isoformat(),
                   new_pair_measurements_this_invocation=store.new_matches,
                   reused_pair_measurements_this_invocation=store.reused_matches,
                   identity_basis="source_declared_not_independently_verified",
                   search_limitation=completeness.POLICY["search_scope"])
    _verify_freeze(root, freeze, inventory_path, answers_path, policy_path)
    _write_once(summary_path, summary)
    print(json.dumps({"status": "completed", "decision": summary["decision"],
                      "failed_conditions": summary["failed_conditions"]}, ensure_ascii=False), flush=True)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--inventory", type=Path, default=Path("docs/dataset_selections/g1_completeness_proposal_20261106.json"))
    parser.add_argument("--answers", type=Path, default=Path("annotations/completeness_reviews/HSU_20261107/review_answers.json"))
    parser.add_argument("--freeze", type=Path, required=True)
    parser.add_argument("--policy", type=Path, default=Path("config/automatic_query/completeness_sequence_v1.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    run_trial(args.root, args.inventory, args.answers, args.freeze, args.policy, args.output)


if __name__ == "__main__":
    main()
