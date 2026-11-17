"""Screen two unmodified CPU detector workers against the frozen serial control."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha256 as digest
import json
import math
from pathlib import Path
import sys
from time import monotonic

import cv2
import numpy as np

from pitch_analysis.native_person_box_transport import IsolatedDetectorTransport
from pitch_analysis.native_person_boxes import prepare_detector_input
from pitch_analysis.native_pose_io import BoundReader, read_json, reference, sha256, write_json
from pitch_analysis.query.preparation import _load_runtime
from scripts.directml_full_clip_watchdog import MIB, PRESTART_MINIMUM, _Windows, run_monitored


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis_results/g1_parallel_detector_screen_20261117_01"
OLD_CLAIM = {
    "path": "analysis_results/g1_detector_thread_trial_20261108_01/claim.json",
    "sha256": "625bbe51b5b644813f11527844e4961f2e692b1c7c79460d763585e535a57724",
}
SOURCE = "analysis_results/g1_query_latency_20261108_01/query/preparation"
RUNTIME = ROOT / "config/seeded_skeleton_runtime.json"
SAMPLE_COUNT = 12
DECODED_FRAMES = 168
DEADLINE_SECONDS = 120
MINIMUM_PER_FRAME_SAVINGS = 0.272
MINIMUM_PROJECTED_SAVINGS = 99.422
PROJECTION_FRAMES = 367


@dataclass(frozen=True)
class Sample:
    frame_index: int
    tensor: np.ndarray
    tensor_sha256: str
    raw_bytes: bytes
    shapes: list
    dtypes: list


def _rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _source_evidence():
    old = BoundReader(ROOT, [OLD_CLAIM]).json(OLD_CLAIM)
    source_names = ("job.json", "input.mp4", "person_boxes.jsonl",
                    "detector_worker/segment_000/worker_calls.jsonl",
                    "detector_worker/segment_000/worker_outputs.bin")
    prior = {ref["path"]: ref for ref in old["refs"]}
    source_refs = {name: prior[f"{SOURCE}/{name}"] for name in source_names}
    frames = old["frames"]
    if len(frames) != SAMPLE_COUNT or frames != sorted(set(frames)) or not (0 <= frames[0] <= frames[-1] < DECODED_FRAMES):
        raise ValueError("The fixed screen requires the same 12 development frames")
    if [row["frame_index"] for row in old["input_frames"]] != frames:
        raise ValueError("Prior sample metadata does not match its frozen frames")
    expected = {row["frame_index"]: row for row in old["input_frames"]}
    return source_refs, expected


def _collect_samples(refs, expected, model_sha):
    reader = BoundReader(ROOT, refs.values())
    job = reader.json(refs["job.json"])
    if (job["source_ref"] != refs["input.mp4"] or job["person_boxes_ref"] != refs["person_boxes.jsonl"]
            or job["source_frame_count"] != DECODED_FRAMES):
        raise ValueError("Old query job does not bind the fixed source")
    boxes = _rows(reader.path(refs["person_boxes.jsonl"]))
    journal = _rows(reader.path(refs["detector_worker/segment_000/worker_calls.jsonl"]))
    raw = reader.path(refs["detector_worker/segment_000/worker_outputs.bin"]).read_bytes()
    if len(boxes) != DECODED_FRAMES or len(journal) != 2 * DECODED_FRAMES:
        raise ValueError("Old evidence does not cover the original timeline")
    capture = cv2.VideoCapture(str(reader.path(refs["input.mp4"])))
    samples = []
    try:
        if not capture.isOpened():
            raise ValueError("Cannot decode the fixed development source")
        for index in range(DECODED_FRAMES):
            ok, frame = capture.read()
            if not ok:
                raise ValueError(f"Saved MP4 ends before original frame {index}")
            if index not in expected:
                continue
            box = boxes[index]
            if box["frame_index"] != index or digest(frame).hexdigest() != box["decoded_bgr_sha256"]:
                raise ValueError(f"Decoded pixels differ for frame {index}")
            height, width = frame.shape[:2]
            tensor, geometry = prepare_detector_input(frame, [0, 0, width, height])
            tensor_sha = digest(np.ascontiguousarray(tensor, dtype="<f4")).hexdigest()
            start, done = journal[2 * index:2 * index + 2]
            if (geometry != box["detector_input_geometry"] or start["event"] != "started"
                    or done["event"] != "completed" or start["attempt_index"] != index + 1
                    or done["attempt_index"] != index + 1 or start["model_sha256"] != model_sha
                    or tensor_sha != start["input_sha256"] or tensor_sha != done["input_sha256"]
                    or tensor_sha != expected[index]["tensor_sha256"]):
                raise ValueError(f"Detector input or journal binding differs for frame {index}")
            offset, length = done["output_offset_bytes"], done["output_length_bytes"]
            if offset < 0 or length < 0 or offset + length > len(raw):
                raise ValueError(f"Old output slice is invalid for frame {index}")
            body = raw[offset:offset + length]
            if digest(body).hexdigest() != done["output_sha256"] or done["output_sha256"] != expected[index]["expected_output_sha256"]:
                raise ValueError(f"Old raw bytes differ for frame {index}")
            samples.append(Sample(index, tensor, tensor_sha, body, done["output_shapes"], done["dtypes"]))
        if capture.read()[0] or len(samples) != SAMPLE_COUNT:
            raise ValueError("Unexpected frame count in fixed MP4")
    finally:
        capture.release()
    return samples


def _claim_inputs():
    source_refs, expected = _source_evidence()
    runtime, paths = _load_runtime(ROOT, RUNTIME)
    dependencies = [
        Path(__file__), RUNTIME, ROOT / "scripts/directml_full_clip_watchdog.py",
        ROOT / "docs/g1_parallel_detector_screen_20261117.md",
        ROOT / "src/pitch_analysis/native_person_boxes.py", ROOT / "src/pitch_analysis/native_person_box_transport.py",
        ROOT / "src/pitch_analysis/query/preparation.py",
    ]
    refs = [OLD_CLAIM, *source_refs.values(), *runtime["source_refs"], *[reference(ROOT, path) for path in dependencies]]
    claim = {"source_refs": refs, "frames": list(expected), "stop_after_model_calls": 24,
             "pose_calls": 0, "deadline_seconds": DEADLINE_SECONDS}
    return claim, source_refs, expected, runtime, paths


def _validate_lane(directory, lane, returned):
    journal = _rows(directory / "worker_calls.jsonl")
    if len(journal) != 2 * len(returned):
        raise ValueError("CPU worker journal count does not match completed results")
    raw = (directory / "worker_outputs.bin").read_bytes()
    offset = 0
    result = []
    for i, (sample, arrays) in enumerate(returned, 1):
        body = (np.ascontiguousarray(arrays[0], dtype="<f4").tobytes()
                + np.ascontiguousarray(arrays[1], dtype="<i8").tobytes())
        start, done = journal[2 * i - 2:2 * i]
        output_sha = digest(body).hexdigest()
        shapes = [list(array.shape) for array in arrays]
        dtypes = [str(array.dtype) for array in arrays]
        if (start["event"] != "started" or done["event"] != "completed" or start["attempt_index"] != i
                or done["attempt_index"] != i or start["input_sha256"] != sample.tensor_sha256
                or done["input_sha256"] != sample.tensor_sha256 or done["output_sha256"] != output_sha
                or done["output_offset_bytes"] != offset or done["output_length_bytes"] != len(body)
                or done["output_shapes"] != shapes or done["dtypes"] != dtypes
                or body != raw[offset:offset + len(body)]):
            raise ValueError(f"Worker journal/output mismatch at frame {sample.frame_index}")
        offset += len(body)
        result.append({"frame_index": sample.frame_index, "lane": lane, "attempt_index": i,
                       "input_sha256": sample.tensor_sha256, "output_sha256": output_sha,
                       "exact_output": body == sample.raw_bytes and shapes == sample.shapes and dtypes == sample.dtypes})
    if offset != len(raw):
        raise ValueError("Unexpected extra worker output bytes")
    return result


def profile(samples, lane_count, directory, factory):
    lanes = [samples[lane::lane_count] for lane in range(lane_count)]
    directories = [directory / f"lane_{lane:02d}" for lane in range(lane_count)]
    output = [[] for _ in lanes]
    started = monotonic()
    with ExitStack() as stack:
        workers = [stack.enter_context(factory(path, len(lane))) for path, lane in zip(directories, lanes, strict=True)]
        # Register after workers, so the thread pool waits for in-flight calls on error before worker shutdown.
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=lane_count)) if lane_count > 1 else None
        ready = monotonic()
        if pool is None:
            output[0] = [(sample, workers[0].run(sample.tensor)) for sample in lanes[0]]
        else:
            for pair in zip(*lanes, strict=True):
                futures = [pool.submit(worker.run, sample.tensor) for worker, sample in zip(workers, pair, strict=True)]
                for track, sample, future in zip(output, pair, futures, strict=True):
                    track.append((sample, future.result()))
        completed = monotonic()
        if any(worker.calls_attempted != len(lane) or worker.calls_completed != len(lane)
               for worker, lane in zip(workers, lanes, strict=True)):
            raise ValueError("Worker call totals differ from the frozen lane schedule")
    closed = monotonic()
    rows = [row for lane, (path, returned) in enumerate(zip(directories, output, strict=True))
            for row in _validate_lane(path, lane, returned)]
    rows.sort(key=lambda row: row["frame_index"])
    if [row["frame_index"] for row in rows] != [sample.frame_index for sample in samples]:
        raise ValueError("Frame-ordered results differ from the fixed schedule")
    return {"startup_seconds": ready - started, "request_seconds": completed - ready,
            "shutdown_seconds": closed - completed, "calls": len(rows), "rows": rows}


def evaluate(serial, parallel):
    if any(arm["calls"] != SAMPLE_COUNT or len(arm["rows"]) != SAMPLE_COUNT for arm in (serial, parallel)):
        raise ValueError("Both settings must complete the fixed 12 model calls")
    if [row["frame_index"] for row in serial["rows"]] != [row["frame_index"] for row in parallel["rows"]]:
        raise ValueError("Settings did not process the same ordered source frames")
    seconds = [arm[key] for arm in (serial, parallel) for key in ("startup_seconds", "request_seconds", "shutdown_seconds")]
    if not all(math.isfinite(s) and s >= 0 for s in seconds):
        raise ValueError("Profile timings must be finite and nonnegative")
    per_frame = (serial["request_seconds"] - parallel["request_seconds"]) / SAMPLE_COUNT
    extra_lifecycle = max(0, parallel["startup_seconds"] + parallel["shutdown_seconds"]
                          - serial["startup_seconds"] - serial["shutdown_seconds"])
    projected = per_frame * PROJECTION_FRAMES - extra_lifecycle
    parity = all(row["exact_output"] for arm in (serial, parallel) for row in arm["rows"])
    speed_pass = per_frame >= MINIMUM_PER_FRAME_SAVINGS and projected >= MINIMUM_PROJECTED_SAVINGS
    return {"status": "eligible_for_isolated_whole_clip" if parity and speed_pass else "no_adoption",
            "exact_output_parity": parity, "mean_request_savings_seconds_per_frame": per_frame,
            "extra_lifecycle_seconds": extra_lifecycle, "projected_367_frame_savings_seconds": projected,
            "request_saving_gate_passed": speed_pass}


def scan():
    claim, source_refs, expected, runtime, paths = _claim_inputs()
    if read_json(OUT / "claim.json") != claim or not (OUT / "run.log").is_file():
        raise ValueError("The screen must start through the watchdog with matching inputs")
    write_json(OUT / "scan_started.json", {"max_model_calls": 24})
    cv2.setNumThreads(1)
    started = monotonic()
    samples = _collect_samples(source_refs, expected, runtime["detector_model_ref"]["sha256"])
    write_json(OUT / "prepared.json", {"decode_and_input_verification_seconds": monotonic() - started,
                                     "selected_frames": [sample.frame_index for sample in samples]})

    @contextmanager
    def factory(directory, count):
        with IsolatedDetectorTransport(paths["runtime_ref"], paths["detector_worker_ref"], paths["detector_model_ref"],
                                       expected_model_sha256=runtime["detector_model_ref"]["sha256"], max_calls=count,
                                       output_dir=directory) as worker:
            if any(worker.metadata["runtime"].get(key) != value for key, value in runtime["expected_runtime"].items()):
                raise ValueError("CPU worker differs from the current pinned runtime")
            yield worker

    serial = profile(samples, 1, OUT / "serial", factory)
    write_json(OUT / "serial.json", serial)
    if not all(row["exact_output"] for row in serial["rows"]):
        write_json(OUT / "screen.json", {"status": "no_adoption", "reason": "serial_control_differed",
                                          "detector_calls": SAMPLE_COUNT, "pose_calls": 0})
        return
    parallel = profile(samples, 2, OUT / "parallel", factory)
    write_json(OUT / "parallel.json", parallel)
    reader = BoundReader(ROOT, claim["source_refs"])
    for ref in claim["source_refs"]:
        reader.path(ref)
    write_json(OUT / "screen.json", {**evaluate(serial, parallel), "detector_calls": 24, "pose_calls": 0})


def run():
    claim, *_ = _claim_inputs()
    available = _Windows().available()
    if available < PRESTART_MINIMUM:
        return {"status": "deferred", "reason": "available_ram_below_1024_mib_before_start",
                "prestart_available_mib": round(available / MIB, 2), "detector_calls": 0,
                "pose_calls": 0, "claim_created": False}
    OUT.mkdir(exist_ok=False)
    write_json(OUT / "claim.json", claim)
    watched = run_monitored([sys.executable, "-B", "-m", "scripts.run_g1_parallel_detector_screen", "scan"],
                            cwd=ROOT, log_path=OUT / "run.log", deadline=monotonic() + DEADLINE_SECONDS)
    report = {"status": "stopped", "watchdog": watched, "claim_sha256": sha256(OUT / "claim.json")}
    if watched["exit_code"] == 0 and watched["stop_reason"] is None:
        report.update(read_json(OUT / "screen.json"))
    write_json(OUT / "result.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "run", "scan"))
    mode = parser.parse_args().mode
    if mode == "preflight":
        claim, refs, expected, runtime, _ = _claim_inputs()
        samples = _collect_samples(refs, expected, runtime["detector_model_ref"]["sha256"])
        available = _Windows().available()
        print(json.dumps({"frames": [sample.frame_index for sample in samples],
                          "bound_references": len(claim["source_refs"]), "model_calls": 0,
                          "available_memory_mib": round(available / MIB, 2),
                          "memory_allows_monitored_start": available >= PRESTART_MINIMUM}))
    elif mode == "scan":
        scan()
    else:
        print(json.dumps(run(), indent=2))


if __name__ == "__main__":
    main()
