"""Native COCO17 inference for an automatic, unreviewed query.

This has its own envelope. The older native-pose manifest deliberately requires
human initialization, so this module neither fabricates a reviewer nor relaxes
that contract. Individual coordinates still use NativePoseFrame unchanged.
"""
from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re

import cv2

from ..native_pose import CAPABILITIES, NativePoseFrame
from ..native_pose_estimator import RTMPoseNativeEstimator
from ..native_pose_io import BoundReader, _loads, read_json, reference, sha256, write_json
from ..native_pose_transport import IsolatedOnnxTransport
from .preparation import _load_runtime, _snapshot
from .subject import select_automatic_subject


def _rows(path):
    rows = [_loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines()]
    if not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError("A complete nonempty JSONL timeline is required")
    return rows


def _prepared(root, folder):
    job_path = folder / "job.json"
    if not folder.is_relative_to(root / "analysis_results"):
        raise ValueError("Automatic query preparation must be within project analysis_results")
    prep = read_json(job_path)
    if (prep.get("schema_version") != "automatic-query-preparation-v1"
            or prep.get("status") != "subject_prepared"
            or prep.get("evidence_status") != "automatic_unreviewed"
            or re.fullmatch(r"q_[a-f0-9]{32}", prep.get("query_id", "")) is None
            or prep.get("human_overlay_review") is not None
            or prep.get("reference_promotion") is not False):
        raise ValueError("A completed automatic, unreviewed subject preparation is required")
    names = ("source_ref", "technical_ref", "runtime_config_ref", "person_boxes_ref",
             "subject_track_ref", "subject_selection_ref")
    refs = [reference(root, job_path), *(prep[key] for key in names)]
    reader = BoundReader(root, refs)
    paths = {key: reader.path(prep[key]) for key in names}
    technical = reader.json(prep["technical_ref"])
    if (technical.get("schema_version") != "automatic-query-technical-v1"
            or technical.get("status") != "ready_for_detection"
            or technical.get("source") != prep.get("source")
            or technical["source"]["sha256"] != prep["source_ref"]["sha256"]):
        raise ValueError("Technical evidence must bind the same ready query snapshot")
    facts = technical["video"]
    width, height, count = (facts[key] for key in ("width", "height", "frame_count"))
    if any(type(value) is not int or value <= 0 for value in (width, height, count)):
        raise ValueError("Positive native source dimensions and frame count are required")
    fps = Fraction(technical["timebase"]["fps_fraction"])
    if fps <= 0 or technical["timebase"].get("frame_index_base") != 0:
        raise ValueError("A zero-origin fractional source timebase is required")
    boxes = _rows(paths["person_boxes_ref"])
    tracks = _rows(paths["subject_track_ref"])
    # Recompute from detector facts, never trust an editable selected box or a
    # historical operator seed. This makes no new detector or pose calls.
    selection = select_automatic_subject(boxes, width=width, height=height,
                                         fps_fraction=str(fps))
    expected_tracks = selection.pop("tracks")
    if (len(boxes) != count or selection["status"] != "subject_selected"
            or tracks != expected_tracks or reader.json(prep["subject_selection_ref"]) != selection):
        raise ValueError("Automatic subject evidence differs from its fixed-policy replay")
    runtime, runtime_paths = _load_runtime(root, paths["runtime_config_ref"])
    runtime_reader = BoundReader(root, runtime["source_refs"])
    for key in ("model_ref", "worker_ref"):
        if runtime.get(key) not in runtime["source_refs"]:
            raise ValueError("The adopted pose model and worker must be source-bound")
        runtime_paths[key] = runtime_reader.path(runtime[key])
    refs.extend(runtime["source_refs"])
    # Bind runtime implementations as well as the local source and saved rows.
    bound = BoundReader(root, refs)
    for ref in refs:
        bound.path(ref)
    return prep, technical, boxes, tracks, runtime, runtime_paths, refs


def read_automatic_query_pose(root, folder):
    """Read a completed automatic envelope without accepting it as a reference."""
    root = Path(root).resolve(strict=True)
    folder = Path(folder)
    folder = (root / folder).resolve(strict=True) if not folder.is_absolute() else folder.resolve(strict=True)
    if not folder.is_relative_to(root / "analysis_results"):
        raise ValueError("Automatic native query must remain within project analysis_results")
    job = read_json(folder / "job.json")
    if (job.get("status") != "native_pose_prepared"
            or job.get("schema_version") != "automatic-query-pose-job-v1"
            or job.get("evidence_status") != "automatic_unreviewed"):
        raise ValueError("Only a completed automatic native query can be read")
    reader = BoundReader(root, [job["native_manifest_ref"], job["native_keypoints_ref"]])
    manifest = reader.json(job["native_manifest_ref"])
    rows = _rows(reader.path(job["native_keypoints_ref"]))
    if (manifest.get("schema_version") != "automatic-query-native-v1"
            or manifest.get("evidence_status") != "automatic_unreviewed"
            or manifest.get("quality_status") != "not_calibrated"
            or manifest.get("pointwise_reliability") != "unknown"
            or manifest.get("usable_for_analysis") is not None
            or manifest.get("human_overlay_review") is not None
            or manifest.get("reference_promotion") is not False
            or manifest.get("native_keypoints_ref") != job["native_keypoints_ref"]
            or manifest.get("query_id") != job["query_id"]
            or manifest.get("pitch_id") != job["query_id"]
            or manifest.get("topology") != "coco_17"
            or manifest.get("inference_mode") != "live_stateless_roi"
            or manifest.get("capabilities") != CAPABILITIES["coco_17"]):
        raise ValueError("Invalid automatic native query contract")
    refs = manifest["source_refs"]
    bound = BoundReader(root, refs)
    for ref in refs:
        bound.path(ref)
    video_ref = {key: manifest["video"][key] for key in ("path", "sha256")}
    if video_ref not in refs or manifest["subject_provenance"]["track_ref"] not in refs:
        raise ValueError("Automatic native video and subject provenance must be bound")
    fps = Fraction(manifest["timebase"]["fps_fraction"])
    if (fps <= 0 or manifest["timebase"]["frame_index_base"] != 0
            or float(fps) != manifest["video"]["fps"]
            or len(rows) != manifest["video"]["frame_count"]):
        raise ValueError("Automatic native timeline differs from its declared source")
    for index, row in enumerate(rows):
        NativePoseFrame(row)
        if (row["frame_index"] != index or row["pitch_id"] != manifest["query_id"]
                or row["backend"] != manifest["backend"]["name"] or row["topology"] != "coco_17"
                or row["source_video_sha256"] != video_ref["sha256"]
                or row["image_size"] != manifest["image_size"]
                or abs(row["timestamp_ms"] - float(Fraction(index * 1000) / fps)) > 1e-9
                or row["model_selection"].get("evidence_status") != "automatic_unreviewed"):
            raise ValueError("Automatic native frame does not match its source envelope")
    return manifest, rows


def write_automatic_query_pose(root, preparation_dir, output, *, pose_factory=None,
                               render_overlay=False) -> dict:
    """Run the adopted pose at most once per original frame, without review.

    A fresh output is required. On failure, retain partial coordinates, counters
    and the reason; never retry an uncertain call or mutate the preparation.
    """
    root = Path(root).resolve(strict=True)
    folder, output = Path(preparation_dir), Path(output)
    folder = (root / folder).resolve(strict=True) if not folder.is_absolute() else folder.resolve(strict=True)
    output = (root / output).resolve() if not output.is_absolute() else output.resolve()
    if output.exists() or not output.is_relative_to(root / "analysis_results"):
        raise ValueError("A fresh project analysis_results output is required")
    output.mkdir(parents=True, exist_ok=False)
    job = {"schema_version": "automatic-query-pose-job-v1", "status": "processing",
           "stage": "validating_automatic_preparation", "query_id": None,
           "evidence_status": "automatic_unreviewed", "reference_promotion": False,
           "human_overlay_review": None, "pointwise_reliability": "unknown",
           "usable_for_analysis": None, "comparison": None,
           "pose_calls_attempted": 0, "pose_calls_completed": 0, "frames_completed": 0,
           "new_detector_calls": 0, "automatic_retry": False, "reason_codes": [],
           "error": None, "failed_frame_index": None,
           "started_at_utc": datetime.now(timezone.utc).isoformat(),
           "execution_mode": "injected_test_dependencies" if pose_factory else "adopted_runtime",
           "runner_implementation_sha256": sha256(Path(__file__).resolve())}
    _snapshot(output / "job.json", job)
    pose = None
    try:
        prep, technical, boxes, tracks, runtime, paths, refs = _prepared(root, folder)
        if prep.get("execution_mode") != "adopted_runtime" and pose_factory is None:
            raise ValueError("Injected preparation cannot be presented as an adopted-runtime query")
        job.update(query_id=prep["query_id"], preparation_ref=reference(root, folder / "job.json"))
        width, height, count = (technical["video"][key] for key in ("width", "height", "frame_count"))
        fps = Fraction(technical["timebase"]["fps_fraction"])
        video_path = root / prep["source_ref"]["path"]
        frames = []
        worker_dir = output / "pose_worker"
        worker_dir.mkdir()
        job["stage"] = "native_pose_inference"
        _snapshot(output / "job.json", job)
        capture = cv2.VideoCapture(str(video_path))
        try:
            if not capture.isOpened():
                raise ValueError("Query snapshot cannot be decoded for native pose")
            with ExitStack() as stack, (output / "native.partial.jsonl").open("x", encoding="utf-8", newline="\n") as sink:
                for index, track in enumerate(tracks):
                    job["failed_frame_index"] = index
                    okay, image = capture.read()
                    if not okay or image.shape != (height, width, 3):
                        raise ValueError("Query native source frame count/dimensions changed")
                    pixel_sha = hashlib.sha256(image.tobytes()).hexdigest()
                    if pixel_sha != boxes[index]["decoded_bgr_sha256"]:
                        raise ValueError(f"Query decoded pixels differ from detection at frame {index}")
                    if pose is None:
                        pose = stack.enter_context((pose_factory or IsolatedOnnxTransport)(
                            paths["runtime_ref"], paths["worker_ref"], paths["model_ref"],
                            expected_model_sha256=runtime["model_ref"]["sha256"],
                            max_calls=count, output_dir=worker_dir))
                        if any(pose.metadata.get("runtime", {}).get(key) != value
                               for key, value in runtime["expected_runtime"].items()):
                            raise ValueError("Automatic pose runtime differs from the adopted runtime")
                        estimator = RTMPoseNativeEstimator(pose, crop_xyxy=(0, 0, width, height))
                    estimate = estimator.estimate(image, person_bbox_xyxy=track["selected_bbox_xyxy_px"])
                    frame = NativePoseFrame({
                        "schema_version": "native-keypoints-v1", "pitch_id": prep["query_id"],
                        "backend": "rtmpose_live_onnx", "topology": "coco_17", "frame_index": index,
                        "timestamp_ms": float(Fraction(index * 1000) / fps),
                        "source_video_sha256": prep["source_ref"]["sha256"], "decoded_bgr_sha256": pixel_sha,
                        "image_size": {"width": width, "height": height},
                        "coordinate_space": "original_image_pixels_xy", "quality_status": "not_calibrated",
                        "usable_for_analysis": None, "input_geometry": estimate.input_geometry,
                        "model_selection": {"source": "automatic full-frame initialization and mutual-IoU track",
                                            "evidence_status": "automatic_unreviewed",
                                            "inference_mode": "live_stateless_roi", "pose_not_run": False,
                                            "pose_not_run_reason": None, "coordinate_origin": "new_inference",
                                            "new_pose_call": True, "track_policy": track["track_policy"],
                                            "isolated_worker_attempt_index": pose.calls_completed,
                                            "person_box_selection": {key: track[key] for key in
                                                ("status", "eligible_count", "selected_output_index", "selected_bbox_xyxy_px")}},
                        "landmarks": estimate.landmarks})
                    row = frame.to_dict()
                    sink.write(json.dumps(row, allow_nan=False) + "\n")
                    sink.flush()
                    frames.append(row)
                    job.update(frames_completed=index + 1, pose_calls_attempted=pose.calls_attempted,
                               pose_calls_completed=pose.calls_completed)
                    _snapshot(output / "job.json", job)
                if capture.read()[0]:
                    raise ValueError("Query native source contains extra frames")
        finally:
            capture.release()
        for ref in refs:
            BoundReader(root, refs).path(ref)
        # The completed file is copied exclusively; a failure's partial file is
        # never accepted by a downstream reader as a finished native dataset.
        with (output / "native_keypoints.jsonl").open("xb") as sink:
            sink.write((output / "native.partial.jsonl").read_bytes())
        native_ref = reference(root, output / "native_keypoints.jsonl")
        manifest = {"schema_version": "automatic-query-native-v1", "query_id": prep["query_id"],
                    "pitch_id": prep["query_id"], "evidence_status": "automatic_unreviewed",
                    "inference_mode": "live_stateless_roi", "topology": "coco_17",
                    "backend": {"name": "rtmpose_live_onnx", "model_sha256": runtime["model_ref"]["sha256"],
                                "model_version": "rtmpose_m_body7_20230504",
                                "score_semantics": "minimum native SimCC axis maxima; not calibrated accuracy"},
                    "image_size": {"width": width, "height": height},
                    "video": {**prep["source_ref"], "frame_count": count, "fps": float(fps)},
                    "timebase": {"fps_fraction": f"{fps.numerator}/{fps.denominator}", "frame_index_base": 0,
                                 "timestamp_semantics": "frame_index * 1000 / Fraction(fps); zero origin"},
                    "capabilities": CAPABILITIES["coco_17"].copy(),
                    "quality_status": "not_calibrated", "pointwise_reliability": "unknown",
                    "usable_for_analysis": None, "human_overlay_review": None, "reference_promotion": False,
                    "subject_provenance": {"selection_ref": prep["subject_selection_ref"],
                                           "track_ref": prep["subject_track_ref"],
                                           "initialization": "automatic_full_frame_height_dominance_v1"},
                    "source_refs": list({ref["path"]: ref for ref in refs}.values()),
                    "native_keypoints_ref": native_ref,
                    "pose_calls_attempted": pose.calls_attempted, "pose_calls_completed": pose.calls_completed}
        write_json(output / "query_native_manifest.json", manifest)
        if render_overlay:
            from .overlay import write_query_overlay
            write_json(output / "overlay_validation.json", write_query_overlay(root, manifest, frames, output / "overlay.mp4"))
            job["overlay_ref"] = reference(root, output / "overlay.mp4")
        job.update(status="native_pose_prepared", stage="awaiting_motion_assessment", failed_frame_index=None,
                   native_manifest_ref=reference(root, output / "query_native_manifest.json"),
                   native_keypoints_ref=native_ref)
        return job
    except Exception as exc:
        job.update(status="failed", reason_codes=["automatic_query_pose_failed"],
                   error={"type": type(exc).__name__, "message": str(exc)})
        return job
    finally:
        if pose is not None:
            job.update(pose_calls_attempted=pose.calls_attempted, pose_calls_completed=pose.calls_completed)
        job["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        _snapshot(output / "job.json", job)
