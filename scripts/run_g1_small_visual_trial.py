"""Run the approved portable CPU visual trial once; never resume inference."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from pitch_analysis.native_pose_io import BoundReader, read_json, reference, write_json
from scripts.prepare_g1_small_visual_runtime import ASSETS, OUT as ASSET_ROOT, ROOT, sha
from scripts.g1_small_visual_protocol import PROMPT, RESPONSE_SCHEMA, make_request, parse_response, score_stage

PLAN = ROOT / "docs/g1_small_visual_model_plan_20261119.md"
PLAN_SHA = "08e8331e915cb369dd89cbd0bb2bef836524c6b46adc4e6323b2e199d75e422b"
OUT = ASSET_ROOT
PEAK_MIB = 1024
AMENDMENT = ROOT / "docs/g1_small_visual_resource_amendment_20261119.md"
AMENDMENT_SHA = "e5ea075ccb64e6eb4b9081615d6761159da51b1d7c8f4802d3d99ad65b2fe860"
PREVIOUS_RESULT_SHA = "37218f2ffd5653b061c580504031aa38142a1f4341468b80c17ce94da030c1be"
PREFLIGHT = {"path": "analysis_results/g1_small_vlm_preflight_20261119_01/preflight.json",
             "sha256": "75eca72dec5e51967f9ad8d9039fe4f1a4db0b3c7b5a74c82b09e98bc4edbcff"}
INITIAL = tuple(f"R{i:02}" for i in range(1, 13)) + tuple(f"C{i:02}" for i in range(1, 4))
LEFT = tuple(f"L{i:02}" for i in range(1, 5))
MODULES = ("prepare_g1_small_visual_runtime", "g1_small_visual_inputs", "g1_small_visual_protocol",
           "g1_small_visual_monitor", "run_g1_small_visual_trial", "directml_full_clip_watchdog")
TECHNICAL_KEYS = ("source_video_ref", "native_keypoints_ref", "first_source_frame", "last_source_frame_inclusive",
                  "sample_source_indices", "proposed_shared_roi_xyxy_px", "fps_fraction")
CREATE_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def local_request(request, *, timeout):
    # Local image requests must never follow a system or environment proxy.
    return build_opener(ProxyHandler({})).open(request, timeout=timeout)


def configure_resource_amendment():
    """Enable only the explicitly approved second attempt, reusing its assets."""
    global OUT, PEAK_MIB
    if sha(AMENDMENT) != AMENDMENT_SHA or sha(ASSET_ROOT / "result.json") != PREVIOUS_RESULT_SHA:
        raise ValueError("The approved amendment or sealed first result has changed")
    previous = read_json(ASSET_ROOT / "result.json")
    if (previous["decision"] != "stopped_memory_cap"
            or previous["calls"]["synthetic"] != {"requests_started": 1, "responses_completed": 0}
            or any(previous["calls"][stage]["requests_started"] for stage in ("initial", "left"))):
        raise ValueError("The single resource follow-up requires the original uncompleted synthetic trial")
    OUT = ASSET_ROOT.with_name("g1_small_visual_model_trial_20261119_02")
    PEAK_MIB = 1536


def freeze():
    if sha(PLAN) != PLAN_SHA:
        raise ValueError("The approved proposal has changed")
    OUT.mkdir(exist_ok=True)
    write_json(OUT / "trial_claim.json", {"approved_plan_sha256": PLAN_SHA,
                                        "approval": "User approved this single CPU trial",
                                        "resource_amendment": PEAK_MIB == 1536,
                                        "recorded_at_utc": datetime.now(timezone.utc).isoformat()})
    assets = read_json(ASSET_ROOT / "assets.json")
    if assets["status"] != "portable_assets_verified":
        raise ValueError("Approved assets are not ready")
    refs = [PREFLIGHT, {"path": str(PLAN.relative_to(ROOT)).replace("\\", "/"), "sha256": PLAN_SHA},
            reference(ROOT, ASSET_ROOT / "assets.json")]
    if PEAK_MIB == 1536:
        refs.extend([reference(ROOT, AMENDMENT), reference(ROOT, ASSET_ROOT / "result.json")])
        (OUT / "frozen_resource_amendment.md").write_bytes(AMENDMENT.read_bytes())
    for name, _url, expected in ASSETS:
        path = ASSET_ROOT / "downloads" / name
        if sha(path) != expected:
            raise ValueError(f"An approved asset has changed: {name}")
        refs.append(reference(ROOT, path))
    refs.extend(assets["runtime_files"])
    preflight = BoundReader(ROOT, [PREFLIGHT]).json(PREFLIGHT)
    refs.extend([*preflight["verified_refs"], preflight["checker_ref"]])
    refs.extend(reference(ROOT, ROOT / "scripts" / (name + ".py")) for name in MODULES)
    reader = BoundReader(ROOT, refs)
    for ref in refs:
        reader.path(ref)
    if (preflight["view_count"] != 19 or preflight["views_with_all_sample_bboxes"] != 19
            or preflight["class_counts"] != {"complete": 7, "missing_preparation": 6, "missing_follow_through": 6}):
        raise ValueError("The frozen development set is incomplete")
    views = {row["id"]: row for row in preflight["views"]}
    if set(views) != set(INITIAL + LEFT):
        raise ValueError("Unexpected development view IDs")
    config = {"server_ref": reference(ROOT, ROOT / assets["server_relative_path"]),
              "model_ref": reference(ROOT, ASSET_ROOT / "downloads" / ASSETS[0][0]),
              "projector_ref": reference(ROOT, ASSET_ROOT / "downloads" / ASSETS[1][0])}
    cases = OUT / "cases"
    cases.mkdir(exist_ok=False)
    for ident in ("synthetic", *INITIAL, *LEFT):
        folder = cases / ident
        folder.mkdir()
        item = {**config, "synthetic": ident == "synthetic"}
        if ident != "synthetic":
            item["technical_view"] = {key: views[ident][key] for key in TECHNICAL_KEYS}
        write_json(folder / "input.json", item)
        refs.append(reference(ROOT, folder / "input.json"))
    write_json(OUT / "prompt.json", {"prompt": PROMPT, "response_schema": RESPONSE_SCHEMA,
                                    "temperature": 0, "seed": 0, "max_tokens": 128,
                                    "cold_model_process_per_view": True})
    refs.append(reference(ROOT, OUT / "prompt.json"))
    write_json(OUT / "scoring_labels.json", {ident: views[ident]["label"] for ident in INITIAL + LEFT})
    refs.append(reference(ROOT, OUT / "scoring_labels.json"))
    (OUT / "frozen_plan.md").write_bytes(PLAN.read_bytes())
    snapshots = OUT / "frozen_sources"
    snapshots.mkdir()
    for name in MODULES:
        (snapshots / (name + ".py")).write_bytes((ROOT / "scripts" / (name + ".py")).read_bytes())
    write_json(OUT / "freeze.json", {"refs": refs, "python": sys.version,
                                   "model_request_budget": {"synthetic": 1, "initial": 15, "left": 4},
                                   "seconds_per_case": 30, "seconds_total": 600, "peak_working_set_mib": PEAK_MIB,
                                   "new_detector_calls": 0, "new_rtmpose_calls": 0, "gt_changes": 0})
    return config


def _verify_freeze():
    freeze_data = read_json(OUT / "freeze.json")
    reader = BoundReader(ROOT, freeze_data["refs"])
    for ref in freeze_data["refs"]:
        reader.path(ref)


def _synthetic_images(folder):
    import cv2
    import numpy as np
    folder.mkdir(exist_ok=False)
    paths = []
    for i in range(16):
        path = folder / f"{i:02}.png"
        okay, encoded = cv2.imencode(".png", np.full((512, 512, 3), i * 8, dtype=np.uint8))
        if not okay:
            raise ValueError("Synthetic image encoding failed")
        with path.open("xb") as stream:
            stream.write(encoded.tobytes())
        paths.append(path)
    return paths


def server_command(config, port):
    reader = BoundReader(ROOT, [config[k] for k in ("server_ref", "model_ref", "projector_ref")])
    return [str(reader.path(config["server_ref"])), "--model", str(reader.path(config["model_ref"])),
            "--mmproj", str(reader.path(config["projector_ref"])), "--n-gpu-layers", "0",
            "--no-mmproj-offload", "--threads", "4", "--threads-batch", "4", "--parallel", "1",
            "--ctx-size", "4096", "--batch-size", "128", "--ubatch-size", "128", "--no-warmup",
            "--host", "127.0.0.1", "--port", str(port), "--alias", "g1-small-visual", "--jinja"]


def worker(ident):
    if ident not in ("synthetic", *INITIAL, *LEFT):
        raise ValueError("Unknown frozen case")
    folder = OUT / "cases" / ident
    write_json(folder / "case_started.json", {"cold_start": True, "model_request_budget": 1})
    config = read_json(folder / "input.json")
    process = None
    try:
        if config["synthetic"]:
            images = _synthetic_images(folder / "images")
        else:
            from scripts.g1_small_visual_inputs import extract_samples
            images = extract_samples(ROOT, config["technical_view"], folder / "images")["image_paths"]
        request_data = json.dumps(make_request(images), ensure_ascii=True, allow_nan=False).encode("utf-8")
        with (folder / "request.json").open("xb") as stream:
            stream.write(request_data)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        command = server_command(config, port)
        write_json(folder / "server_command.json", {"command": command})
        prefix = f"http://127.0.0.1:{port}"
        with (folder / "server.log").open("xb") as log:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       creationflags=CREATE_FLAGS)
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"Portable model server exited before readiness: {process.returncode}")
                try:
                    with local_request(prefix + "/health", timeout=.25) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError, OSError):
                    sleep(.025)
            write_json(folder / "request_started.json", {"attempt": 1,
                       "request_sha256": hashlib.sha256(request_data).hexdigest(), "image_count": 16})
            request = Request(prefix + "/v1/chat/completions", data=request_data,
                              headers={"Content-Type": "application/json"})
            try:
                with local_request(request, timeout=30) as response:
                    raw = response.read()
            except HTTPError as error:
                with (folder / "http_error.bin").open("xb") as stream:
                    stream.write(error.read())
                raise
            with (folder / "raw_response.json").open("xb") as stream:
                stream.write(raw)
            write_json(folder / "response_completed.json", {"attempt": 1, "http_status": 200})
            parsed = parse_response(json.loads(raw))
            write_json(folder / "prediction.json", parsed)
    except Exception as error:
        write_json(folder / "failure.json", {"type": type(error).__name__, "message": str(error)})
        raise
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1)


def call_counts():
    result = {}
    for stage, ids in (("synthetic", ("synthetic",)), ("initial", INITIAL), ("left", LEFT)):
        result[stage] = {"requests_started": sum((OUT / "cases" / i / "request_started.json").exists() for i in ids),
                         "responses_completed": sum((OUT / "cases" / i / "response_completed.json").exists() for i in ids)}
    return result


def execute_cases(config):
    from scripts.g1_small_visual_monitor import monitor_case
    start = monotonic()
    deadline = start + 600
    monitors, stages = {}, {}
    result = {"decision": "stopped", "stage": "synthetic", "monitors": monitors, "stage_results": stages}
    try:
        # Help/version do not load weights or perform warmup/inference.
        for option in ("--version", "--help"):
            output = subprocess.run([str(ROOT / config["server_ref"]["path"]), option],
                                    capture_output=True, timeout=5, creationflags=CREATE_FLAGS)
            with (OUT / ("server_version.txt" if option == "--version" else "server_help.txt")).open("xb") as stream:
                stream.write(output.stdout + output.stderr)
            if output.returncode != 0:
                raise RuntimeError(f"Portable runtime failed {option}")
        for stage, ids in (("synthetic", ("synthetic",)), ("initial", INITIAL), ("left", LEFT)):
            result["stage"] = stage
            outputs = {}
            for ident in ids:
                _verify_freeze()
                folder = OUT / "cases" / ident
                print(f"Starting {stage}/{ident}", flush=True)
                command = [sys.executable, "-B", "-m", "scripts.run_g1_small_visual_trial",
                           "worker", "--case", ident]
                if PEAK_MIB == 1536:
                    command.append("--resource-amendment")
                monitored = monitor_case(command, folder, root=ROOT, deadline=deadline, peak_mib=PEAK_MIB)
                monitors[ident] = monitored
                write_json(folder / "monitor.json", monitored)
                print(json.dumps({"case": ident, **monitored}), flush=True)
                if monitored["status"] != "completed":
                    result.update(decision="stopped_" + monitored["status"], failed_case=ident)
                    return result
                outputs[ident] = read_json(folder / "prediction.json")
                _verify_freeze()
            if stage == "synthetic":
                if outputs["synthetic"]["status"] != "unknown":
                    result["decision"] = "no_adoption_synthetic"
                    return result
            else:
                labels = read_json(OUT / "scoring_labels.json")
                scored = score_stage(outputs, labels, stage)
                stages[stage] = scored
                write_json(OUT / (stage + "_scoring.json"), scored)
                if not scored["passed"]:
                    result["decision"] = "no_adoption_" + stage
                    return result
        result["decision"] = "propose_integration"
        return result
    except Exception as error:
        result.update(decision="stopped_error", error={"type": type(error).__name__, "message": str(error)})
        return result
    finally:
        result.update(elapsed_seconds=monotonic() - start, calls=call_counts(), peak_working_set_mib=PEAK_MIB,
                      new_detector_calls=0, new_rtmpose_calls=0, gt_changes=0)


def run():
    if (OUT / "trial_claim.json").exists() or (OUT / "result.json").exists():
        raise FileExistsError("An earlier trial attempt exists; automatic rerun refused")
    try:
        config = freeze()
        result = execute_cases(config)
    except Exception as error:
        result = {"decision": "stopped_preflight", "error": {"type": type(error).__name__, "message": str(error)},
                  "calls": call_counts(), "new_detector_calls": 0, "new_rtmpose_calls": 0, "gt_changes": 0}
    write_json(OUT / "result.json", result)
    print(json.dumps(result, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "worker"))
    parser.add_argument("--case")
    parser.add_argument("--resource-amendment", action="store_true",
                        help="The explicitly approved single 1536 MiB follow-up; no new asset downloads")
    args = parser.parse_args()
    if args.resource_amendment:
        configure_resource_amendment()
    if args.mode == "worker":
        worker(args.case)
    else:
        if args.case is not None:
            parser.error("--case is only for the monitored worker")
        run()
