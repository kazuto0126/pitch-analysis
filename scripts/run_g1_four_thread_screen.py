"""Compare one and four CPU threads on the fixed detector inputs."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from time import monotonic

import cv2

from pitch_analysis.native_person_box_transport import IsolatedDetectorTransport
from pitch_analysis.native_pose_io import BoundReader, read_json, reference, sha256, write_json
from scripts.directml_full_clip_watchdog import MIB, PRESTART_MINIMUM, _Windows, run_monitored
from scripts.run_g1_parallel_detector_screen import (
    DEADLINE_SECONDS, ROOT, SAMPLE_COUNT, _claim_inputs, _collect_samples, evaluate, profile,
)


OUT = ROOT / "analysis_results/g1_four_thread_detector_screen_20261118_01"
PLAN = ROOT / "docs/g1_four_thread_detector_screen_20261118.md"
WORKER = OUT / "worker_intra4.py"


def worker_variant(source):
    original = b"options.intra_op_num_threads = 1"
    if source.count(original) != 1 or source.count(b"options.inter_op_num_threads = 1") != 1:
        raise ValueError("Unexpected adopted worker thread options")
    return source.replace(original, b"options.intra_op_num_threads = 4")


def inputs():
    claim, refs, expected, runtime, paths = _claim_inputs()
    claim["source_refs"].extend((reference(ROOT, PLAN), reference(ROOT, Path(__file__))))
    claim["intra_op_threads"] = [1, 4]
    return claim, refs, expected, runtime, paths


def scan():
    claim, refs, expected, runtime, paths = inputs()
    saved = read_json(OUT / "claim.json")
    if (saved != {**claim, "worker_variant_ref": reference(ROOT, WORKER)}
            or not (OUT / "run.log").is_file()
            or WORKER.read_bytes() != worker_variant(paths["detector_worker_ref"].read_bytes())):
        raise ValueError("Expected the frozen, monitored four-thread trial")
    write_json(OUT / "scan_started.json", {"max_model_calls": 2 * SAMPLE_COUNT})
    cv2.setNumThreads(1)
    model_sha = runtime["detector_model_ref"]["sha256"]
    samples = _collect_samples(refs, expected, model_sha)

    def on_worker(script):
        @contextmanager
        def factory(directory, count):
            with IsolatedDetectorTransport(
                paths["runtime_ref"], script, paths["detector_model_ref"],
                expected_model_sha256=model_sha, max_calls=count, output_dir=directory,
            ) as worker:
                versions = worker.metadata["runtime"]
                if any(versions.get(key) != value for key, value in runtime["expected_runtime"].items()):
                    raise ValueError("CPU worker differs from the adopted runtime")
                yield worker
        return factory

    serial = profile(samples, 1, OUT / "intra1", on_worker(paths["detector_worker_ref"]))
    write_json(OUT / "intra1.json", serial)
    if not all(row["exact_output"] for row in serial["rows"]):
        write_json(OUT / "screen.json", {"status": "no_adoption", "reason": "serial_control_differed",
                                          "detector_calls": SAMPLE_COUNT, "pose_calls": 0})
        return
    candidate = profile(samples, 1, OUT / "intra4", on_worker(WORKER))
    write_json(OUT / "intra4.json", candidate)
    reader = BoundReader(ROOT, [*claim["source_refs"], saved["worker_variant_ref"]])
    for ref in [*claim["source_refs"], saved["worker_variant_ref"]]:
        reader.path(ref)
    write_json(OUT / "screen.json", {**evaluate(serial, candidate),
                                      "detector_calls": 2 * SAMPLE_COUNT, "pose_calls": 0})


def run():
    claim, _, _, _, paths = inputs()
    available = _Windows().available()
    if available < PRESTART_MINIMUM:
        return {"status": "deferred", "available_memory_mib": round(available / MIB, 2), "detector_calls": 0}
    OUT.mkdir(exist_ok=False)
    WORKER.write_bytes(worker_variant(paths["detector_worker_ref"].read_bytes()))
    write_json(OUT / "claim.json", {**claim, "worker_variant_ref": reference(ROOT, WORKER)})
    watched = run_monitored([sys.executable, "-B", "-m", "scripts.run_g1_four_thread_screen", "scan"],
                            cwd=ROOT, log_path=OUT / "run.log", deadline=monotonic() + DEADLINE_SECONDS)
    receipt = {"status": "stopped", "watchdog": watched, "claim_sha256": sha256(OUT / "claim.json")}
    if watched["exit_code"] == 0 and watched["stop_reason"] is None:
        receipt.update(read_json(OUT / "screen.json"))
    write_json(OUT / "result.json", receipt)
    return receipt


def preflight():
    claim, refs, expected, runtime, paths = inputs()
    samples = _collect_samples(refs, expected, runtime["detector_model_ref"]["sha256"])
    worker_variant(paths["detector_worker_ref"].read_bytes())
    return {"verified_original_frames": [row.frame_index for row in samples],
            "bound_refs": len(claim["source_refs"]), "detector_calls": 0,
            "available_memory_mib": round(_Windows().available() / MIB, 2)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "run", "scan"))
    mode = parser.parse_args().mode
    if mode == "scan":
        scan()
    else:
        print(json.dumps(preflight() if mode == "preflight" else run(), indent=2))
