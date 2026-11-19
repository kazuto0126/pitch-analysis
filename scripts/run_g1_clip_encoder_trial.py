"""One approved clip-level experiment; never imports or changes product workflows."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from importlib.metadata import distributions
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis_results/g1_clip_encoder_trial_20261119_01"
ASSETS = ROOT / "analysis_results/g1_action_window_trial_20261118_01"
PLAN = ROOT / "docs/g1_clip_classifier_proposal_20261119.md"
PLAN_SHA = "39809291d67805461513be848d24527e8d88417ae521254977e108ea84822fa6"
CLASSES = ("complete", "missing_preparation", "missing_follow_through")
TECHNICAL_KEYS = ("id", "source_video_ref", "native_keypoints_ref", "first_source_frame",
                  "last_source_frame_inclusive", "fps_fraction")
MODULES = ("run_g1_clip_encoder_trial", "g1_clip_classifier", "g1_clip_encoder_inputs",
           "g1_clip_encoder_monitor", "directml_full_clip_watchdog", "g1_small_visual_inputs")
APPROVED_GROUPS = {"drew": ["R01", "R02", "R03"], "hayes": ["R04", "R05", "R06"],
                   "baily": ["R07", "R08", "R09"], "zac": ["R10", "R11", "R12"],
                   "yamamoto": ["C01", "C03"], "ohtani": ["C02"],
                   "skubal": ["L01", "L03", "L04"], "kershaw": ["L02"]}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(path, algorithm="sha256"):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def verify_ref(ref):
    path = (ROOT / ref["path"]).resolve(strict=True)
    if not path.is_relative_to(ROOT) or digest(path) != ref["sha256"]:
        raise ValueError(f"Frozen file changed: {ref['path']}")
    return path


def file_ref(path):
    path = Path(path).resolve(strict=True)
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path)}


def validate_split(claim, views):
    groups = claim["groups"]
    if groups != APPROVED_GROUPS:
        raise ValueError("Related sources must use the approved eight groups")
    flat = [ident for group in groups.values() for ident in group]
    ids = {view["id"] for view in views}
    if len(ids) != 19 or len(flat) != 19 or len(set(flat)) != 19 or set(flat) != ids:
        raise ValueError("The approved 19-view grouping must be complete and disjoint")
    initial, conditional = claim["initial_ids"], claim["conditional_ids"]
    if (len(initial) != 15 or len(conditional) != 4 or set(initial) & set(conditional)
            or set(initial) | set(conditional) != ids):
        raise ValueError("Expected the frozen 15 plus 4 stage split")
    if any(set(group) & set(initial) and set(group) & set(conditional) for group in groups.values()):
        raise ValueError("Related source groups cannot straddle the conditional stage")
    by_id = {view["id"]: view for view in views}
    for group in groups.values():
        tested = set(group) & set(initial)
        if tested and {by_id[i]["label"] for i in set(initial) - tested} != set(CLASSES):
            raise ValueError("A frozen fold lacks a training class")
    return {ident: group for group, members in groups.items() for ident in members}


def freeze():
    # The source grouping was claimed before implementing the classifier.
    claim = read(OUT / "split_claim.json")
    if digest(PLAN) != PLAN_SHA or claim["plan_sha256"] != PLAN_SHA or digest(OUT / "frozen_plan.md") != PLAN_SHA:
        raise ValueError("The approved plan must remain unchanged")
    if claim["input_ref"] != {"path": "analysis_results/g1_small_vlm_preflight_20261119_01/preflight.json",
                              "sha256": "75eca72dec5e51967f9ad8d9039fe4f1a4db0b3c7b5a74c82b09e98bc4edbcff"}:
        raise ValueError("The approved input manifest must remain fixed")
    preflight = read(verify_ref(claim["input_ref"]))
    views = preflight["views"]
    validate_split(claim, views)
    if claim["limits"] != {"synthetic_encoder": 1, "initial_encoder": 240, "conditional_encoder": 64,
                           "working_set_mib": 512, "wall_seconds": 180,
                           "prestart_available_mib": 1024, "running_available_mib": 512}:
        raise ValueError("Approved budgets differ")
    with (OUT / "trial_claim.json").open("x", encoding="utf-8") as stream:
        json.dump({"plan_sha256": PLAN_SHA, "attempts": 1, "created_at_utc":
                   datetime.now(timezone.utc).isoformat()}, stream)
    weights = []
    for name, size, algorithm, expected, _url in read(ASSETS / "downloads.json"):
        if "-encoder." not in name:
            continue
        path = ASSETS / "downloads" / name
        if path.stat().st_size != size or digest(path, algorithm) != expected:
            raise ValueError(f"Encoder artifact changed: {name}")
        weights.append(file_ref(path))
    if len(weights) != 2:
        raise ValueError("Exactly the existing encoder XML and BIN are required")
    runtime = ASSETS / "runtime"
    packages = {d.metadata["Name"]: d.version for d in distributions(path=[str(runtime)])}
    if packages.get("openvino") != "2024.6.0" or packages.get("numpy") != "2.1.3":
        raise ValueError("The approved isolated runtime is missing")
    runtime_refs = [file_ref(path) for path in sorted(runtime.rglob("*"))
                    if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"]
    implementation = [file_ref(ROOT / "scripts" / f"{name}.py") for name in MODULES]
    implementation += [file_ref(ROOT / "src/pitch_analysis" / name)
                       for name in ("native_pose_io.py", "native_pose.py")]
    protected = {ref["path"]: ref for ref in preflight["verified_refs"]}
    for path in (ROOT / "src/pitch_analysis").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix in {".py", ".json"}:
            protected[path.relative_to(ROOT).as_posix()] = file_ref(path)
    release = ROOT / "analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json"
    protected[release.relative_to(ROOT).as_posix()] = file_ref(release)
    for ref in protected.values():
        verify_ref(ref)
    save(OUT / "technical_views.json", [{key: view[key] for key in TECHNICAL_KEYS} for view in views])
    save(OUT / "labels.json", {view["id"]: {"label": view["label"], "side": view["side"]} for view in views})
    save(OUT / "freeze.json", {"schema_version": "g1-clip-encoder-freeze-v1", "plan_sha256": PLAN_SHA,
                              "split_ref": file_ref(OUT / "split_claim.json"), "input_ref": claim["input_ref"],
                              "technical_ref": file_ref(OUT / "technical_views.json"),
                              "labels_ref": file_ref(OUT / "labels.json"), "weights": weights,
                              "runtime_refs": runtime_refs, "packages": packages,
                              "protected_refs": list(protected.values()),
                              "implementation_refs": implementation, "limits": claim["limits"]})


def initial_gate(rows):
    states = {row["id"]: row["status"] for row in rows}
    expected = {f"R{i:02d}" for i in range(1, 13)} | {"C01", "C02", "C03"}
    complete = {"R01", "R04", "R07", "R10"}
    return (set(states) == expected and len(rows) == 15
            and all(state in (*CLASSES, "unknown") for state in states.values())
            and all(states[i] == "complete" for i in complete)
            and sum(states[i] == "complete" for i in expected if i.startswith("R") and i not in complete) <= 1
            and states["C01"] == "complete" and all(states[i] != "complete" for i in ("C02", "C03")))


def conditional_gate(rows):
    states = {row["id"]: row["status"] for row in rows}
    return (set(states) == {"L01", "L02", "L03", "L04"} and len(rows) == 4
            and all(state in (*CLASSES, "unknown") for state in states.values())
            and all(states[i] == "complete" for i in ("L01", "L02"))
            and all(states[i] != "complete" for i in ("L03", "L04")))


def execute_stages(claim, collect, evaluate, publish):
    """Never extract conditional views after a failed initial decision."""
    features = {}
    results = {}
    for stage, key in (("initial", "initial_ids"), ("conditional", "conditional_ids")):
        features.update(collect(stage, claim[key]))
        results[stage] = evaluate(stage, features)
        publish(stage, results[stage])
        if not results[stage]["passed"]:
            decision = "stopped_training_unavailable" if results[stage].get("training_errors") else "no_adoption_" + stage
            return {"decision": decision, "stages": results}
    return {"decision": "propose_integration", "stages": results}


def evaluate_stage(stage, vectors, claim, labels, output):
    from scripts.g1_clip_classifier import dump_model, fit_classifier, predict
    group_for = {i: g for g, members in claim["groups"].items() for i in members}
    initial = set(claim["initial_ids"])
    wanted = initial if stage == "initial" else set(claim["conditional_ids"])
    rows, training_errors = [], []
    for group, members in claim["groups"].items():
        tested = sorted(set(members) & wanted)
        if not tested:
            continue
        training = sorted(initial - set(members))
        available = [i for i in training if vectors.get(i) is not None]
        model = None
        unavailable = None
        try:
            model = fit_classifier([{"id": i, "group": group_for[i], "label": labels[i]["label"],
                                     "features": vectors[i]} for i in available])
        except ValueError as exc:
            unavailable = str(exc)
            training_errors.append({"group": group, "error": unavailable})
        fold = output / f"{stage}_fold_{group}"
        if model is not None:
            save(fold / "classifier.json", dump_model(model))
        predictions = []
        for ident in tested:
            predictions.append({"id": ident, **(predict(model, vectors.get(ident)) if model is not None else
                                {"status": "unknown", "scores": dict.fromkeys(CLASSES),
                                 "reason_codes": ["training_unavailable"]})})
        # Save raw test predictions before adding their expected labels to the report.
        save(fold / "predictions.json", {"training_ids": training, "available_training_ids": available,
                                         "held_out_group": group, "training_error": unavailable,
                                         "predictions": predictions})
        for prediction in predictions:
            ident = prediction["id"]
            rows.append({**prediction, "expected": labels[ident]["label"], "side": labels[ident]["side"],
                         "group": group, "feature_missing": vectors.get(ident) is None})
    counts = {truth: {predicted: 0 for predicted in (*CLASSES, "unknown")} for truth in CLASSES}
    for row in rows:
        counts[row["expected"]][row["status"]] += 1
    summaries = {}
    for side in ("RIGHT", "LEFT"):
        side_rows = [r for r in rows if r["side"] == side]
        summaries[side] = {"views": len(side_rows), "complete_total": sum(r["expected"] == "complete" for r in side_rows),
                           "complete_accepted": sum(r["expected"] == r["status"] == "complete" for r in side_rows),
                           "truncated_total": sum(r["expected"] != "complete" for r in side_rows),
                           "truncated_false_accept": sum(r["expected"] != "complete" and r["status"] == "complete" for r in side_rows),
                           "unknown": sum(r["status"] == "unknown" for r in side_rows)}
    gate = initial_gate if stage == "initial" else conditional_gate
    return {"stage": stage, "passed": gate(rows) and not training_errors,
            "training_errors": training_errors, "rows": rows, "confusion": counts,
            "by_side": summaries, "feature_missing": sum(r["feature_missing"] for r in rows)}


def worker():
    freeze_data = read(OUT / "freeze.json")
    for key in ("split_ref", "input_ref", "technical_ref", "labels_ref"):
        verify_ref(freeze_data[key])
    for ref in [*freeze_data["implementation_refs"], *freeze_data["weights"], *freeze_data["runtime_refs"]]:
        verify_ref(ref)
    if digest(PLAN) != PLAN_SHA:
        raise ValueError("Plan changed after freezing")
    save(OUT / "worker_claim.json", {"attempt": 1, "new_detector_calls": 0, "new_pose_calls": 0})
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    sys.path.insert(0, str(ASSETS / "runtime"))
    import cv2
    import numpy as np
    import openvino as ov
    from scripts.g1_clip_classifier import aggregate
    from scripts.g1_clip_encoder_inputs import extract_view
    runtime = (ASSETS / "runtime").resolve()
    if not all(Path(module.__file__).resolve().is_relative_to(runtime) for module in (np, ov)):
        raise RuntimeError("Isolated NumPy and OpenVINO must load first")
    if np.__version__ != "2.1.3" or ov.__version__.split("-")[0] != "2024.6.0":
        raise RuntimeError("Isolated runtime version changed")
    cv2.setNumThreads(1)
    core = ov.Core()
    model = core.compile_model(str(ASSETS / "downloads/action-recognition-0001-encoder.xml"), "CPU",
                               {"NUM_STREAMS": "1", "INFERENCE_NUM_THREADS": "2"})
    request = model.create_infer_request()
    state = {"stage": "synthetic", "view": None, "sample": 0}
    calls = Counter()
    limits = {"synthetic": 1, "initial": 240, "conditional": 64}
    with (OUT / "calls.jsonl").open("x", encoding="utf-8", buffering=1) as ledger:
        def encode(image):
            stage = state["stage"]
            if calls[stage] >= limits[stage]:
                raise RuntimeError(f"Encoder call budget exhausted: {stage}")
            calls[stage] += 1
            entry = {**state, "stage_call": calls[stage]}
            ledger.write(json.dumps({**entry, "event": "started"}) + "\n")
            vector = np.asarray(next(iter(request.infer(np.ascontiguousarray(
                image.transpose(2, 0, 1)[None], dtype=np.float32)).values())), dtype=np.float32).reshape(-1).copy()
            ledger.write(json.dumps({**entry, "event": "completed"}) + "\n")
            state["sample"] += 1
            return vector

        synthetic = encode(np.zeros((224, 224, 3), dtype=np.uint8))
        if synthetic.shape != (512,) or not np.isfinite(synthetic).all():
            raise ValueError("Synthetic encoder must return 512 finite values")
        save(OUT / "synthetic.json", {"shape": list(synthetic.shape), "values": synthetic.tolist(),
                                      "openvino": ov.__version__, "numpy": np.__version__, "opencv": cv2.__version__,
                                      "device": str(core.get_property("CPU", "FULL_DEVICE_NAME")),
                                      "complete_prediction": None})
        claim = read(OUT / "split_claim.json")
        technical = {view["id"]: view for view in read(OUT / "technical_views.json")}
        labels = read(OUT / "labels.json")
        context = {"freeze_sha256": digest(OUT / "freeze.json"), "weights": freeze_data["weights"],
                   "packages": freeze_data["packages"], "preprocessing": "BGR shared ROI 10% letterbox224"}

        def collect(stage, identifiers):
            state["stage"] = stage
            vectors = {}
            for ident in identifiers:
                state.update(view=ident, sample=0)
                extracted = extract_view(ROOT, technical[ident], OUT / "features" / ident, encode,
                                         runtime_context=context)
                vectors[ident] = None if extracted["features"] is None else aggregate(extracted["features"])
                print(f"{stage} {ident}: {calls[stage]} cumulative encoder calls", flush=True)
            return vectors

        result = execute_stages(claim, collect,
                                lambda stage, vectors: evaluate_stage(stage, vectors, claim, labels, OUT / "folds"),
                                lambda stage, value: save(OUT / f"{stage}_scoring.json", value))
        save(OUT / "worker_result.json", result)
        print(json.dumps({"decision": result["decision"], "calls_completed": dict(calls)}), flush=True)


def run():
    from scripts.g1_clip_encoder_monitor import monitor_case
    freeze()
    monitor = monitor_case([sys.executable, "-B", "-m", "scripts.run_g1_clip_encoder_trial", "worker"],
                           OUT / "monitor", root=ROOT, seconds=180, peak_mib=512)
    events = [json.loads(line) for line in (OUT / "calls.jsonl").read_text(encoding="utf-8").splitlines()
              if line.strip()] if (OUT / "calls.jsonl").exists() else []
    counts = {stage: {event: sum(e["stage"] == stage and e["event"] == event for e in events)
                      for event in ("started", "completed")} for stage in ("synthetic", "initial", "conditional")}
    worker_result = read(OUT / "worker_result.json") if (OUT / "worker_result.json").is_file() else None
    decision = (worker_result["decision"] if monitor["status"] == "completed" and worker_result
                else "stopped_" + monitor["status"])
    result = {"schema_version": "g1-clip-encoder-result-v1", "decision": decision, "monitor": monitor,
              "calls": counts, "stage_results": {stage: read(OUT / f"{stage}_scoring.json")
                                                  for stage in ("initial", "conditional")
                                                  if (OUT / f"{stage}_scoring.json").is_file()},
              "download_bytes": 0, "new_detector_calls": 0, "new_rtmpose_calls": 0,
              "new_human_labels": 0, "ground_truth_changes": 0, "formal_pipeline_changes": 0}
    save(OUT / "result.json", result)
    frozen = read(OUT / "freeze.json")
    protected = [*frozen["protected_refs"], *frozen["weights"], *frozen["implementation_refs"],
                 frozen["split_ref"], frozen["input_ref"], frozen["labels_ref"], frozen["technical_ref"]]
    changed = []
    for ref in protected:
        try:
            verify_ref(ref)
        except (OSError, ValueError) as exc:
            changed.append({"path": ref["path"], "error": str(exc)})
    save(OUT / "post_run_checks.json", {"checked_refs": len(protected), "changed": changed,
                                       "new_detector_calls": 0, "new_rtmpose_calls": 0})
    print(json.dumps({k: v for k, v in result.items() if k != "stage_results"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("run", "worker"))
    args = parser.parse_args()
    if args.stage == "run":
        run()
    else:
        worker()
