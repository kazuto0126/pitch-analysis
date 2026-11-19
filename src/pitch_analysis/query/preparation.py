"""MP4-only automatic-query preparation through subject tracking, without pose.

This G1 entry is deliberately an intermediate stage: subject_prepared does not
mean a query was compared. It has no API for human boxes, events or acceptance.
"""
from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from time import sleep
import uuid

import cv2

from ..native_person_box_transport import IsolatedDetectorTransport
from ..native_person_boxes import prepare_detector_input, select_person_box
from ..native_pose_io import BoundReader, read_json, reference, sha256, write_json
from .input import inspect_query_video
from .subject import POLICY, select_automatic_subject


def _snapshot(path: Path, payload: dict) -> None:
    """Atomically publish a job update, even across a brief Windows read lock."""
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                prefix=f"{path.name}.", suffix=".pending", delete=False) as sink:
            temporary = Path(sink.name)
            json.dump(payload, sink, ensure_ascii=True, allow_nan=False, indent=2)
            sink.write("\n")
            sink.flush()
            os.fsync(sink.fileno())
        for attempt in range(5):
            try:
                os.replace(temporary, path)
                return
            except PermissionError as error:
                if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == 4:
                    raise
                sleep(.05)
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                # A stale staging file cannot block the next update.
                pass


def _load_runtime(root: Path, runtime_path: Path, *, include_pose: bool = False) -> tuple[dict, dict]:
    """Bind the existing model/runtime and its declared implementation files."""
    if not runtime_path.is_relative_to(root):
        raise ValueError("Query runtime configuration must be within project")
    runtime = read_json(runtime_path)
    if runtime.get("schema_version") != "seeded-skeleton-runtime-v1":
        raise ValueError("Expected the adopted skeleton runtime configuration")
    refs = runtime.get("source_refs", [])
    reader = BoundReader(root, refs)
    paths = {ref["path"]: reader.path(ref) for ref in refs}
    keys = ("runtime_ref", "detector_worker_ref", "detector_model_ref")
    if any(runtime.get(key) not in refs for key in keys):
        raise ValueError("All query detector/runtime sources must be bound")
    if include_pose:
        pose_keys = ("model_ref", "worker_ref")
        if any(runtime.get(key) not in refs for key in pose_keys):
            raise ValueError("The adopted pose model and worker must be source-bound")
        keys += pose_keys
    if runtime.get("final_detector_score_threshold") != POLICY["detector_score_threshold"]:
        raise ValueError("Adopted detector score must remain unchanged")
    if not isinstance(runtime.get("expected_runtime"), dict) or not runtime["expected_runtime"]:
        raise ValueError("Expected runtime versions are required")
    return runtime, {key: paths[runtime[key]["path"]] for key in keys}


def prepare_automatic_query(root, video_path, output, *,
                            runtime_config="config/seeded_skeleton_runtime.json",
                            detector_factory=None, inspector=None, detector_threads=1) -> dict:
    """Inspect one MP4, snapshot it, detect full frames and auto-select a subject.

    No metadata, seed, GT, native pose or review file is accepted. Detection is
    bounded to one call per source frame, with completed sessions of <=321
    calls. A failure keeps partial evidence and is never retried automatically.
    Dependency injection is for deterministic tests, not a CLI input option.
    """
    if type(detector_threads) is not int or detector_threads not in (1, 4):
        raise ValueError("detector_threads must be 1 or 4")
    root = Path(root).resolve(strict=True)
    output = Path(output)
    output = (root / output).resolve() if not output.is_absolute() else output.resolve()
    if output.exists() or not output.is_relative_to(root / "analysis_results"):
        raise ValueError("A fresh project analysis_results output is required")
    output.mkdir(parents=True, exist_ok=False)
    job = {
        "schema_version": "automatic-query-preparation-v1", "status": "processing",
        "query_id": "q_" + uuid.uuid4().hex,
        "stage": "technical_inspection", "evidence_status": "automatic_unreviewed",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "subject_policy": POLICY.copy(), "source": None, "source_ref": None,
        "technical_ref": None, "runtime_config_ref": None, "subject_selection_ref": None,
        "detector_calls_attempted": 0, "detector_calls_completed": 0,
        "detector_threads": detector_threads,
        "frames_detected": 0, "detector_sessions": 0, "pose_calls": 0,
        "reason_codes": [], "error": None, "automatic_retry": False,
        "human_intervention_required": False, "human_overlay_review": None,
        "throwing_side": None, "motion_window": None, "comparison": None,
        "reference_promotion": False, "pointwise_reliability": "unknown",
        "usable_for_analysis": None,
        "runner_implementation_sha256": sha256(Path(__file__).resolve()),
        "execution_mode": "injected_test_dependencies" if detector_factory or inspector else "adopted_runtime",
    }
    job_path = output / "job.json"
    _snapshot(job_path, job)
    try:
        report = (inspector or inspect_query_video)(video_path)
        write_json(output / "technical.json", report)
        job["technical_ref"] = reference(root, output / "technical.json")
        job["source"] = report["source"]
        if report["status"] != "ready_for_detection":
            job.update(status=report["status"], reason_codes=report["reason_codes"])
            return job
        source = Path(report["source"]["path"]).resolve(strict=True)
        local = output / "input.mp4"
        with source.open("rb") as original, local.open("xb") as sink:
            shutil.copyfileobj(original, sink)
        local_ref = reference(root, local)
        if local_ref["sha256"] != report["source"]["sha256"] or sha256(source) != report["source"]["sha256"]:
            raise ValueError("Query source changed while making its local snapshot")
        job["source_ref"] = local_ref
        runtime_path = Path(runtime_config)
        runtime_path = (root / runtime_path).resolve(strict=True) if not runtime_path.is_absolute() else runtime_path.resolve(strict=True)
        runtime, paths = _load_runtime(root, runtime_path)
        factory = detector_factory or IsolatedDetectorTransport
        if detector_threads == 4:
            from .cpu_detector import FourThreadDetectorTransport, configure_runtime
            runtime, paths, runtime_path = configure_runtime(root, runtime, paths, runtime_path, output)
            factory = detector_factory or FourThreadDetectorTransport
        job["runtime_config_ref"] = reference(root, runtime_path)
        facts = report["video"]
        width, height, count = facts["width"], facts["height"], facts["frame_count"]
        fps = Fraction(report["timebase"]["fps_fraction"])
        job.update(stage="full_frame_detection", source_frame_count=count)
        _snapshot(job_path, job)
        records = []
        capture = cv2.VideoCapture(str(local))
        attempted, completed = 0, 0
        try:
            if not capture.isOpened():
                raise ValueError("Query snapshot cannot be decoded")
            with (output / "person_boxes.jsonl").open("x", encoding="utf-8", newline="\n") as sink:
                for start in range(0, count, 321):
                    budget = min(321, count - start)
                    session_dir = output / "detector_worker" / f"segment_{job['detector_sessions']:03d}"
                    session_dir.mkdir(parents=True, exist_ok=False)
                    job["detector_sessions"] += 1
                    with ExitStack() as scope:
                        detector = scope.enter_context(factory(
                            paths["runtime_ref"], paths["detector_worker_ref"], paths["detector_model_ref"],
                            expected_model_sha256=runtime["detector_model_ref"]["sha256"],
                            max_calls=budget, output_dir=session_dir))
                        if any(detector.metadata.get("runtime", {}).get(key) != value
                               for key, value in runtime["expected_runtime"].items()):
                            raise ValueError("Query detector runtime differs from the adopted runtime")
                        try:
                            for index in range(start, start + budget):
                                okay, image = capture.read()
                                if not okay or image.shape != (height, width, 3):
                                    raise ValueError("Query decode dimensions/count changed during detection")
                                tensor, geometry = prepare_detector_input(image, [0, 0, width, height])
                                selected = select_person_box(detector.run(tensor), geometry, [0., 0., 1., 1.])
                                row = {"frame_index": index, "timestamp_ms": float(Fraction(index * 1000, 1) / fps),
                                       "decoded_bgr_sha256": hashlib.sha256(image.tobytes()).hexdigest(),
                                       "detector_input_geometry": geometry, **selected}
                                sink.write(json.dumps(row, allow_nan=False) + "\n")
                                sink.flush()
                                records.append(row)
                                job["frames_detected"] = len(records)
                        finally:
                            job["detector_calls_attempted"] = attempted + detector.calls_attempted
                            job["detector_calls_completed"] = completed + detector.calls_completed
                            _snapshot(job_path, job)
                        attempted += detector.calls_attempted
                        completed += detector.calls_completed
                if capture.read()[0]:
                    raise ValueError("Query contains extra frames after its validated timeline")
        finally:
            capture.release()
        if sha256(local) != report["source"]["sha256"]:
            raise ValueError("Query snapshot changed during detection")
        job["stage"] = "automatic_subject_selection"
        selection = select_automatic_subject(records, width=width, height=height, fps_fraction=str(fps))
        tracks = selection.pop("tracks")
        write_json(output / "subject_selection.json", selection)
        with (output / "subject_track.jsonl").open("x", encoding="utf-8", newline="\n") as sink:
            for track in tracks:
                sink.write(json.dumps(track, allow_nan=False) + "\n")
        job["subject_selection_ref"] = reference(root, output / "subject_selection.json")
        job["subject_track_ref"] = reference(root, output / "subject_track.jsonl")
        job["person_boxes_ref"] = reference(root, output / "person_boxes.jsonl")
        if selection["status"] == "subject_selected":
            job.update(status="subject_prepared", stage="awaiting_pose_implementation")
        else:
            job.update(status="insufficient_evidence", reason_codes=selection["reason_codes"])
        return job
    except Exception as exc:
        job.update(status="failed", reason_codes=["query_preparation_failed"],
                   error={"type": type(exc).__name__, "message": str(exc)})
        return job
    finally:
        job["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        _snapshot(job_path, job)
