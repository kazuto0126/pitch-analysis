"""Isolated DirectML detector worker for the bounded G1 development trial."""
from __future__ import annotations

from contextlib import redirect_stdout
import hashlib
import importlib.util
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import platform
import sys


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "scripts/native_person_box_onnx_worker.py"
ORIGINAL_SHA = "2a1f330d69aec8850f2a4af14d4af220086834806ba0bb65bfb50830a40ae089"
MODEL_SHA = "3dea6513388889f0fff4b77bf7a26013600321b9eb9ceb0e9a400a82572f5f23"
MAX_TRIAL_CALLS = 321


def load_original():
    with ORIGINAL.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ORIGINAL_SHA:
            raise ValueError("Frozen detector worker SHA-256 changed")
    spec = importlib.util.spec_from_file_location("original_detector", ORIGINAL)
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    return original


def create_session(args, folder, original):
    import onnxruntime as ort

    device_id = os.environ.get("PITCH_TRIAL_DEVICE_ID")
    if not device_id or not device_id.isascii() or not device_id.isdecimal():
        raise ValueError("DirectML requires an explicit nonnegative DXGI adapter ID")
    providers = [
        ("DmlExecutionProvider", {"device_id": int(device_id)}), "CPUExecutionProvider",
    ]
    runtime = {"python": platform.python_version(), "python_executable_sha256": original.sha(sys.executable),
               "numpy": version("numpy"), "onnxruntime": version("onnxruntime-directml")}
    if runtime["numpy"] != "2.2.6" or runtime["onnxruntime"] != "1.24.4" or ort.__version__ != "1.24.4":
        raise ValueError("Trial runtime differs from the frozen configuration")

    expected_providers = ["DmlExecutionProvider", "CPUExecutionProvider"]
    if not set(expected_providers) <= set(ort.get_available_providers()):
        raise ValueError("Trial execution provider is unavailable")

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.enable_mem_pattern = False
    options.add_session_config_entry("session.record_ep_graph_assignment_info", "1")

    # ORT can print an initialization fallback notice. Keep the binary protocol clear.
    with redirect_stdout(sys.stderr):
        graph = ort.InferenceSession(str(args.model), sess_options=options, providers=providers)
    graph.disable_fallback()
    if graph.get_providers() != expected_providers:
        raise ValueError("ORT changed the trial execution providers")
    original.validate_metadata(graph.get_inputs(), graph.get_outputs())
    assignment = [{"provider": part.ep_name, "ops": [node.op_type for node in part.get_nodes()]}
                  for part in graph.get_provider_graph_assignment_info()]
    convolution_counts = {}
    for part in assignment:
        provider = part["provider"]
        convolution_counts[provider] = convolution_counts.get(provider, 0) + part["ops"].count("Conv")
    if convolution_counts != {"DmlExecutionProvider": 107, "CPUExecutionProvider": 0}:
        raise ValueError(f"Model convolution assignment differs from the approved screen: {convolution_counts}")
    with (folder / "graph_assignment.json").open("x", encoding="utf-8") as stream:
        json.dump(assignment, stream)
    return graph, runtime


def serve(args, input_stream, output_stream, original):
    if not 1 <= args.max_calls <= MAX_TRIAL_CALLS:
        raise ValueError("Trial detector call budget must be between 1 and 321")
    if args.expected_model_sha256 != MODEL_SHA or original.sha(args.model) != MODEL_SHA:
        raise ValueError("Detector model differs from the frozen trial weight")
    folder = Path(args.output_dir).resolve(strict=True)
    np = original.np
    with (folder / "worker_calls.jsonl").open("x", encoding="utf-8", newline="\n") as journal, \
         (folder / "worker_outputs.bin").open("xb") as outputs_file:
        graph, runtime = create_session(args, folder, original)
        original.write_packet(output_stream, {
            "type": "ready", "model_sha256": MODEL_SHA, "runtime": runtime,
            "inputs": [original.metadata(item) for item in graph.get_inputs()],
            "outputs": [original.metadata(item) for item in graph.get_outputs()],
            "providers": graph.get_providers(), "threads": {"intra_op": 1, "inter_op": 1},
            "synthetic_detector_calls": 0, "worker_pid": os.getpid(),
        })
        calls = 0
        while True:
            try:
                header, body = original.read_packet(input_stream)
            except EOFError:
                break
            if header.get("type") != "run" or header.get("attempt_index") != calls + 1:
                raise ValueError("Unknown/repeated worker request")
            if calls >= args.max_calls:
                raise ValueError("Approved model call limit reached")
            input_sha = hashlib.sha256(body).hexdigest()
            if (header.get("dtype") != "float32" or header.get("shape") != list(original.INPUT_SHAPE)
                    or len(body) != math.prod(original.INPUT_SHAPE) * 4 or header.get("input_sha256") != input_sha):
                raise ValueError("Input tensor contract/checksum differs")
            tensor = np.frombuffer(body, dtype="<f4").reshape(original.INPUT_SHAPE)
            if not np.isfinite(tensor).all():
                raise ValueError("Input tensor must be finite")
            calls += 1
            original.append_journal(journal, {"event": "started", "attempt_index": calls,
                                            "input_sha256": input_sha, "model_sha256": MODEL_SHA})
            native = graph.run(["dets", "labels"], {"input": tensor})
            original.validate_outputs(native)
            output = (np.ascontiguousarray(native[0], dtype="<f4").tobytes()
                      + np.ascontiguousarray(native[1], dtype="<i8").tobytes())
            shapes = [list(array.shape) for array in native]
            output_sha = hashlib.sha256(output).hexdigest()
            offset = outputs_file.tell()
            outputs_file.write(output)
            outputs_file.flush()
            os.fsync(outputs_file.fileno())
            result = {"attempt_index": calls, "input_sha256": input_sha,
                      "output_sha256": output_sha, "dtypes": list(original.OUTPUT_DTYPES)}
            original.append_journal(journal, {**result, "event": "completed", "output_offset_bytes": offset,
                                             "output_length_bytes": len(output), "output_shapes": shapes})
            original.write_packet(output_stream, {**result, "type": "result", "shapes": shapes}, output)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    original = load_original()
    original.serve = lambda args, source, target: serve(args, source, target, original)
    original.main()
