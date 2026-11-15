"""One local development run of the fixed G1 CPU/DirectML comparison plan."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from time import monotonic
from unittest.mock import patch

from pitch_analysis import native_person_box_transport as transport
from pitch_analysis.analysis.pinned_reference_reuse import PinnedReferenceReuse
from pitch_analysis.native_pose_io import BoundReader, read_json, reference, sha256, write_json
from pitch_analysis.query import pose, preparation
from pitch_analysis.query.comparison import run_query_with_distances
from pitch_analysis.query.input import inspect_query_video


ROOT = Path(__file__).resolve().parents[1]
HANDOFF = ROOT.parent / "pitch-query-handoff/g1_directml_full_clip_20261115"
OUT = ROOT / "analysis_results/g1_directml_full_clip_20261115_01"
SCREEN = ROOT / "analysis_results/g1_detector_directml_trial_20261113_01"
DML_PYTHON = SCREEN / "venv/Scripts/python.exe"
WORKER = ROOT / "scripts/directml_full_clip_worker.py"
CONFIG = ROOT / "config/seeded_skeleton_runtime.json"
CATALOG = ROOT / "analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json"
CATALOG_SHA = "b54d78f843f5db26cbea4a037fd5fdf1da08601303962ac9a072d4ba6905134d"
QUALIFICATION = ROOT / "analysis_results/g1_reference_qualification_20261115_01/qualification.json"
QUALIFICATION_SHA = "b845f76521cea1c6e18971060262052f3851779a798508da0c0654ff5cd79f7a"
CASES = {"single_pitch": (322, 420), "ambiguous_foreground": (1, 240)}
BACKENDS = ("cpu", "directml")
MAX_SECONDS = 25 * 60
ORIGINAL_VALIDATE = transport._validate_metadata
ORIGINAL_LOAD_RUNTIME = preparation._load_runtime


def bound(ref):
    path = BoundReader(ROOT, [ref]).path(ref)
    if path != ROOT / ref["path"]:
        raise ValueError(f"Trial evidence redirected: {ref['path']}")
    return path


def release_reader():
    ref = {"path": CATALOG.relative_to(ROOT).as_posix(), "sha256": CATALOG_SHA}
    return PinnedReferenceReuse(ROOT, ref, read_json(bound(ref)), QUALIFICATION, QUALIFICATION_SHA)


def check_environment():
    runtime = read_json(CONFIG)
    for ref in runtime["source_refs"]:
        bound(ref)
    release_reader()
    device_probe = SCREEN / "device.py"
    if sha256(device_probe) != "d6aa224af8bbb0ddd20603d3bda831759e49c134fcf9804f5d0dce0e5a568b9c":
        raise ValueError("The screened DXGI probe changed")
    hardware = json.loads(subprocess.check_output([sys.executable, "-B", str(device_probe)], timeout=15))
    if (not any(row["index"] == 0 and row["d3d12"] and row["vendor_id"] == "0x1002"
                and row["device_id"] == "0x1638" for row in hardware["adapters"])
            or not any(row["driver_version"] == "31.0.21923.1000" for row in hardware["drivers"])):
        raise ValueError("Expected the Radeon adapter and driver from the screening run")
    snippet = ("import json, onnxruntime as o, numpy as n; "
               "print(json.dumps([o.__version__, n.__version__, o.get_available_providers()]))")
    packages = json.loads(subprocess.check_output([str(DML_PYTHON), "-I", "-B", "-c", snippet], timeout=15))
    if packages != ["1.24.4", "2.2.6", ["DmlExecutionProvider", "CPUExecutionProvider"]]:
        raise ValueError("DirectML environment differs from the screening run")
    return {"hardware": hardware, "runtime": packages, "model_sessions": 0}


def inspect_handoff():
    rows = {}
    for case, (minimum, maximum) in CASES.items():
        file = HANDOFF / f"{case}.mp4"
        if not file.is_file():
            rows[case] = {"status": "missing", "path": str(file)}
            continue
        report = inspect_query_video(file)
        count = report["video"].get("frame_count", 0)
        rows[case] = {"status": report["status"], "source": report["source"], "frame_count": count,
                      "fps_fraction": report["timebase"]["fps_fraction"], "reason_codes": report["reason_codes"]}
        if report["status"] == "ready_for_detection" and not minimum <= count <= maximum:
            rows[case].update(status="outside_trial_frame_range", expected_frame_range=[minimum, maximum])
    return {"sources": rows, "source_notes_present": (HANDOFF / "README.md").is_file()}


def freeze(expected_shas, output_dir=OUT):
    environment = check_environment()
    intake = inspect_handoff()
    rows = intake["sources"]
    if not intake["source_notes_present"] or any(row["status"] != "ready_for_detection" for row in rows.values()):
        raise ValueError("Both technically ready MP4s and their README are required to freeze the trial")
    actual = [rows[case]["source"]["sha256"] for case in CASES]
    if actual != expected_shas or len(set(actual)) != len(CASES):
        raise ValueError("Input bytes must match the two distinct reviewed MP4s")
    catalog_hashes = {row["source_video_sha256"] for row in read_json(CATALOG)["records"]}
    screen_hashes = {read_json(ROOT / f"analysis_results/g1_controlled_capture_baseline_20261112_01/{side}/preparation/job.json")
                     ["source_ref"]["sha256"] for side in ("right_001", "left_001")}
    prototype = ROOT / "analysis_results/prototype_independent_run_20261107_01"
    prototype_hashes = {read_json(prototype / f"Q{i:02}/result.json")["input_ref"]["sha256"] for i in range(1, 13)}
    if set(actual) & (catalog_hashes | screen_hashes | prototype_hashes):
        raise ValueError("A reviewed MP4 is identical to reference, screening, or prototype evaluation material")
    output_dir.mkdir(exist_ok=False)
    input_dir = output_dir / "inputs"
    input_dir.mkdir()
    for case in CASES:
        source = HANDOFF / f"{case}.mp4"
        target = input_dir / source.name
        shutil.copyfile(source, target)
        ref = reference(ROOT, target)
        if ref["sha256"] != rows[case]["source"]["sha256"] or sha256(source) != ref["sha256"]:
            raise ValueError(f"{case} changed during the read-only intake")
        rows[case]["snapshot"] = ref
        rows[case]["expected_outcome"] = "initial_distances_prepared" if case == "single_pitch" else "ambiguous_foreground_subjects"
    notes = input_dir / "README.md"
    shutil.copyfile(HANDOFF / notes.name, notes)
    if sha256(notes) != sha256(HANDOFF / notes.name):
        raise ValueError("Source notes changed during intake")
    tool_names = ("run_directml_full_clip.py", "directml_full_clip_worker.py",
                  "directml_full_clip_watchdog.py", "directml_full_clip_checks.py")
    files = [ROOT / "scripts" / name for name in tool_names]
    files.extend([CONFIG, CATALOG, QUALIFICATION, DML_PYTHON, notes,
                  ROOT / "docs/g1_detector_directml_full_clip_plan_20261115.md"])
    runtime_libs = DML_PYTHON.parents[1] / "Lib/site-packages/onnxruntime/capi"
    files.extend(sorted(runtime_libs.glob("*.dll")))
    files.extend(sorted(runtime_libs.glob("*.pyd")))
    runtime = read_json(CONFIG)
    claim = {"schema_version": "g1-directml-full-clip-claim-v1", "created_at": datetime.now().astimezone().isoformat(),
             "environment": environment, "cases": rows,
             "sources": [reference(ROOT, path) for path in files] + runtime["source_refs"],
             "max_detector_calls": 1320, "max_pose_calls": 840, "max_seconds": MAX_SECONDS}
    write_json(output_dir / "claim.json", claim)
    return claim


def validate_trial_handshake(value, model_sha):
    runtime = value.get("runtime", {})
    if (value.get("providers") != ["DmlExecutionProvider", "CPUExecutionProvider"]
            or runtime.get("onnxruntime") != "1.24.4" or type(value.get("worker_pid")) is not int
            or value["worker_pid"] <= 0):
        raise transport.DetectorTransportError("DirectML worker handshake differs")
    # Reuse the production validator for fields shared between providers. The
    # true version and provider remain in worker.metadata and the arm receipt.
    ORIGINAL_VALIDATE({**value, "providers": ["CPUExecutionProvider"],
                       "runtime": {**runtime, "onnxruntime": "1.23.2"}}, model_sha)


def directml_preparation_runtime(root, path):
    runtime, paths = ORIGINAL_LOAD_RUNTIME(root, path)
    return {**runtime, "expected_runtime": {**runtime["expected_runtime"], "onnxruntime": "1.24.4"}}, paths


class DirectMLTransport(transport.IsolatedDetectorTransport):
    def __enter__(self):
        with patch.object(transport, "_validate_metadata", validate_trial_handshake):
            super().__enter__()
        try:
            write_json(self.output_dir / "trial_runtime.json", self.metadata)
        except OSError:
            self.close()
            raise
        return self


def directml_factory(cpu_python, cpu_worker, model, **kwargs):
    return DirectMLTransport(DML_PYTHON, WORKER, model, **kwargs)


def load_claim(digest, output_dir=OUT):
    path = output_dir / "claim.json"
    ref = {"path": path.relative_to(ROOT).as_posix(), "sha256": digest}
    claim = read_json(bound(ref))
    if (claim.get("schema_version") != "g1-directml-full-clip-claim-v1"
            or set(claim.get("cases", {})) != set(CASES)):
        raise ValueError("A frozen claim for the two fixed cases is required")
    for item in claim["sources"]:
        bound(item)
    for case, row in claim["cases"].items():
        lo, hi = CASES[case]
        if not lo <= row["frame_count"] <= hi:
            raise ValueError("Frozen case exceeds the per-input trial budget")
        bound(row["snapshot"])
    return claim


def run_arm(backend, case, digest, output_dir=OUT):
    claim = load_claim(digest, output_dir)
    sample = bound(claim["cases"][case]["snapshot"])
    parent = output_dir / backend / case
    parent.mkdir(parents=True, exist_ok=False)
    start = monotonic()
    reuse = release_reader()
    ready = monotonic()
    if backend == "cpu":
        result = run_query_with_distances(ROOT, sample, CATALOG, parent / "pipeline", reference_reuse=reuse)
    else:
        # Only this child process expects the alternate detector runtime.
        # Pose has its own import of the original loader and retains the original worker.
        with patch.dict(os.environ, {"PITCH_TRIAL_DEVICE_ID": "0"}), patch.object(
                preparation, "_load_runtime", directml_preparation_runtime):
            result = run_query_with_distances(ROOT, sample, CATALOG, parent / "pipeline", reference_reuse=reuse,
                                              detector_factory=directml_factory, pose_factory=pose.IsolatedOnnxTransport)
    report = {"backend": backend, "case": case, "claim_sha256": digest,
              "reference_startup_seconds": ready - start, "submission_to_result_seconds": monotonic() - ready,
              "result_ref": reference(ROOT, parent / "pipeline/job.json"), "status": result["status"]}
    report["stage_seconds"] = {}
    stages = {"preparation": "query/preparation", "native_pose": "query/pose", "distances": "distances"}
    for name, path in stages.items():
        receipt = parent / "pipeline" / path / "job.json"
        if receipt.is_file():
            job = read_json(receipt)
            if job.get("finished_at_utc"):
                report["stage_seconds"][name] = (datetime.fromisoformat(job["finished_at_utc"]) -
                                                  datetime.fromisoformat(job["started_at_utc"])).total_seconds()
    write_json(parent / "arm.json", report)
    return report


def execute(digest, output_dir=OUT):
    from directml_full_clip_checks import compare_results
    from directml_full_clip_watchdog import run_monitored

    claim = load_claim(digest, output_dir)
    if check_environment() != claim["environment"]:
        raise ValueError("The local DirectML environment differs from the frozen trial")
    logs = output_dir / "logs"
    logs.mkdir(exist_ok=False)
    trials, checks = {}, {}
    deadline = monotonic() + MAX_SECONDS
    for case in CASES:
        for backend in BACKENDS:
            label = f"{case}-{backend}"
            trials[label] = run_monitored(
                [sys.executable, "-B", str(Path(__file__).resolve()), "--output-name", output_dir.name,
                 "arm", backend, case, digest],
                cwd=ROOT, log_path=logs / f"{label}.log", deadline=deadline)
            if trials[label]["stop_reason"] or trials[label]["exit_code"] != 0:
                return {"status": "stopped", "at": label, "trials": trials, "comparisons": checks}
        dirs = {backend: output_dir / backend / case for backend in BACKENDS}
        checks[case] = compare_results(ROOT, dirs["cpu"] / "pipeline", dirs["directml"] / "pipeline",
                                       expected_frames=claim["cases"][case]["frame_count"],
                                       expected_ambiguity=case == "ambiguous_foreground")
        dml = read_json(dirs["directml"] / "arm.json")
        checks[case]["dml_submission_to_result_seconds"] = dml["submission_to_result_seconds"]
        if case == "single_pitch":
            checks[case]["time_limit_passed"] = dml["submission_to_result_seconds"] <= 300
            checks[case]["passed"] = checks[case]["passed"] and checks[case]["time_limit_passed"]
        if not checks[case]["passed"]:
            return {"status": "no_adoption", "at": case, "trials": trials, "comparisons": checks}
    return {"status": "awaiting_overlay_review", "trials": trials, "comparisons": checks}


def trial_output(name):
    if not re.fullmatch(r"g1_directml_full_clip_\d{8}_\d{2}", name):
        raise argparse.ArgumentTypeError("Use g1_directml_full_clip_YYYYMMDD_NN")
    path = OUT.parent / name
    if path.resolve() != path:
        raise argparse.ArgumentTypeError("Trial output may not redirect to another directory")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-name", type=trial_output, default=OUT.name,
                        help="local trial directory name under analysis_results")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight", help="read-only environment and handoff inspection, no model calls")
    freeze_parser = commands.add_parser("freeze", help="copy explicitly reviewed inputs and pin the trial")
    freeze_parser.add_argument("sha256", nargs=2, metavar="SHA256", help="single pitch then ambiguity control")
    run_parser = commands.add_parser("run", help="run a frozen local trial once")
    arm_parser = commands.add_parser("arm", help=argparse.SUPPRESS)
    arm_parser.add_argument("backend", choices=BACKENDS)
    arm_parser.add_argument("case", choices=CASES)
    for command in (run_parser, arm_parser):
        command.add_argument("claim_sha256")
    args = parser.parse_args()
    out = args.output_name
    if args.command == "preflight":
        result = {"environment": check_environment(), "handoff": inspect_handoff()}
    elif args.command == "freeze":
        freeze(args.sha256, out)
        claim = out / "claim.json"
        result = {"claim": str(claim), "sha256": sha256(claim)}
    elif args.command == "arm":
        result = run_arm(args.backend, args.case, args.claim_sha256, out)
    else:
        try:
            result = execute(args.claim_sha256, out)
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            if not (out / "logs").is_dir() or (out / "result.json").exists():
                raise
            result = {"status": "failed", "error": str(error)}
        write_json(out / "result.json", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
