"""One bounded CPU trial, from synthetic compatibility to the conditional holdout."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from scripts.preflight_g1_action_windows import ARCHIVE, DEV_LABEL_SHA, INPUT_SHA, ROOT, verify
from scripts.prepare_g1_action_runtime import MODEL, OUT


PLAN = ROOT / "docs/g1_action_window_plan_20261118.md"
PLAN_SHA = "408a13ae1b705082f08407791f728009685aed118b9c37551a69f1a26683aa08"
HOLDOUT_SHA = "bf2319892d691d3d7da15ad31e76be5861a30b9649c6b3a582d68d62308a18bd"
MODULES = (
    "run_g1_action_window_trial", "prepare_g1_action_runtime", "preflight_g1_action_windows",
    "g1_action_window_extract", "g1_action_window_score", "g1_action_window_monitor",
    "g1_boundary_appearance", "g1_boundary_appearance_score", "directml_full_clip_watchdog",
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(name, data):
    with (OUT / name).open("x", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, allow_nan=False, indent=2)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def freeze():
    from importlib.metadata import distributions, version

    verify(PLAN, PLAN_SHA)
    verify(ARCHIVE / "inputs.json", INPUT_SHA)
    verify(ARCHIVE / "development_scoring.json", DEV_LABEL_SHA)
    verify(ARCHIVE / "holdout_scoring.json", HOLDOUT_SHA)
    packages = {}
    for name, size, algo, expected, _url in read(OUT / "downloads.json"):
        path = OUT / "downloads" / name
        with path.open("rb") as stream:
            if path.stat().st_size != size or hashlib.file_digest(stream, algo).hexdigest() != expected:
                raise ValueError(f"Bad runtime or model archive: {name}")
        packages[name] = expected
    inputs = read(ARCHIVE / "inputs.json")
    for group in inputs.values():
        for case in group.values():
            for key in ("video", "pose"):
                ref = case[key]
                verify(ROOT / ref["path"], ref["sha256"])
    runtime = OUT / "runtime"
    installed = {d.metadata["Name"]: d.version for d in distributions(path=[str(runtime)])}
    claim = {
        "plan_sha256": PLAN_SHA, "input_manifest_sha256": INPUT_SHA,
        "labels_sha256": {"development": DEV_LABEL_SHA, "holdout": HOLDOUT_SHA},
        "python": sys.version, "opencv": version("opencv-contrib-python"), "packages": installed,
        "download_hashes": packages, "wall_seconds_cap": 180, "peak_working_set_mib_cap": 512,
        "scripts_sha256": {m: digest(ROOT / "scripts" / f"{m}.py") for m in MODULES},
    }
    save("freeze.json", claim)
    (OUT / "frozen_plan.md").write_bytes(PLAN.read_bytes())


def worker():
    # All native imports occur inside the monitored worker, with the trial wheels first.
    sys.path.insert(0, str(OUT / "runtime"))
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "2"
    import cv2
    import numpy as np
    import openvino as ov
    from scripts.g1_action_window_extract import extract_source
    from scripts.g1_action_window_score import score_development, score_holdout

    if not all(Path(m.__file__).resolve().is_relative_to(OUT / "runtime") for m in (ov, np)):
        raise RuntimeError("Worker did not load the isolated OpenVINO and NumPy")
    cv2.setNumThreads(1)
    core = ov.Core()
    models = []
    for stage in ("encoder", "decoder"):
        xml = OUT / "downloads" / f"{MODEL}-{stage}.xml"
        model = core.compile_model(str(xml), "CPU", {"NUM_STREAMS": "1", "INFERENCE_NUM_THREADS": "2"})
        models.append(model.create_infer_request())
    counts = {"synthetic": [0, 0], "development": [0, 0], "holdout": [0, 0]}
    limits = {"synthetic": (16, 1), "development": (1010, 326), "holdout": (285, 111)}
    stage = "synthetic"
    with (OUT / "calls.bin").open("xb", buffering=0) as ledger:
        def infer(index, value):
            if counts[stage][index] >= limits[stage][index]:
                raise RuntimeError(f"Exceeded {stage} input budget")
            counts[stage][index] += 1
            ledger.write({"synthetic": b"Ss", "development": b"Dd", "holdout": b"Hh"}[stage][index:index + 1])
            return next(iter(models[index].infer(value).values())).reshape(-1).copy()

        def encode(bgr):
            return infer(0, np.ascontiguousarray(bgr.transpose(2, 0, 1)[None], dtype=np.float32))

        def decode(features):
            return infer(1, features[None])

        seq = np.stack([encode(np.full((224, 224, 3), i * 8, dtype=np.uint8)) for i in range(16)])
        logits = decode(seq)
        if seq.shape != (16, 512) or logits.shape != (400,) or not np.isfinite(logits).all():
            raise ValueError("Synthetic compatibility failed")
        save("compatibility.json", {"openvino": ov.__version__, "numpy": np.__version__,
                                   "opencv": cv2.__version__, "encoder_shape": list(seq.shape),
                                   "decoder_shape": list(logits.shape), "device": str(core.get_property("CPU", "FULL_DEVICE_NAME"))})
        print("Synthetic window completed", flush=True)
        inputs = read(ARCHIVE / "inputs.json")
        training = read(ARCHIVE / "development_scoring.json")
        all_features = {}
        for stage in ("development", "holdout"):
            features = {}
            for name, case in inputs[stage].items():
                features[name], stats = extract_source(case, encode, decode)
                save(f"{stage}_{name}_counts.json", stats)
                print(f"{stage} {name}: {stats['encoded_frames']} frames, {stats['decoded_windows']} windows", flush=True)
            all_features[stage] = features
            if stage == "development":
                result = score_development(inputs[stage], training, features)
            else:
                result = score_holdout(inputs["development"], training, all_features["development"],
                                       inputs[stage], read(ARCHIVE / "holdout_scoring.json"), features)
            save(f"{stage}_scoring.json", result)
            if not result["passed"]:
                break


def run():
    from scripts.g1_action_window_monitor import monitor

    freeze()
    result = monitor([sys.executable, "-B", "-m", "scripts.run_g1_action_window_trial", "worker"], OUT)
    calls = (OUT / "calls.bin").read_bytes() if (OUT / "calls.bin").is_file() else b""
    result["calls_started"] = {k: [calls.count(b[:1]), calls.count(b[1:])] for k, b in
                               (("synthetic", b"Ss"), ("development", b"Dd"), ("holdout", b"Hh"))}
    decision = "stop_" + result["status"]
    if result["status"] == "completed":
        development = read(OUT / "development_scoring.json")
        if not development["passed"]:
            decision = "no_adoption_development"
        else:
            decision = "propose_integration" if read(OUT / "holdout_scoring.json")["passed"] else "no_adoption_holdout"
    result["decision"] = decision
    save("result.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("run", "worker"))
    stage_arg = parser.parse_args().stage
    if stage_arg == "worker":
        if not (OUT / "freeze.json").is_file() or (OUT / "calls.bin").exists():
            raise RuntimeError("A frozen, unstarted trial is required")
        worker()
    else:
        run()
