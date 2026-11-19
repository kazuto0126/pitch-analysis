"""MP4-only automatic query through native pose and motion evidence.

This G1 checkpoint ends before similarity. No successful stage here is a
comparison, a reference promotion, or a calibrated point-accuracy assertion.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import time

from ..native_pose_io import reference, sha256, write_json
from .motion import assess_query_motion
from .boundaries import assess_query_boundaries
from . import boundaries as boundary_module
from .pose import read_automatic_query_pose, write_automatic_query_pose
from .preparation import _snapshot, prepare_automatic_query


def run_automatic_query(root, video_path, output, *, render_overlay=True,
                        detector_factory=None, pose_factory=None, inspector=None, detector_threads=1):
    """Advance one fresh query automatically; refuse rather than ask for a box."""
    if type(detector_threads) is not int or detector_threads not in (1, 4):
        raise ValueError("detector_threads must be 1 or 4")
    root, output = Path(root).resolve(strict=True), Path(output)
    output = (root / output).resolve() if not output.is_absolute() else output.resolve()
    if output.exists() or not output.is_relative_to(root / "analysis_results"):
        raise ValueError("A fresh project analysis_results output is required")
    output.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    job = {"schema_version": "automatic-query-job-v1", "status": "processing",
           "stage": "preparation", "query_id": None, "evidence_status": "automatic_unreviewed",
           "started_at_utc": datetime.now(timezone.utc).isoformat(),
           "human_intervention_required": False, "human_overlay_review": None,
           "reference_promotion": False, "pointwise_reliability": "unknown", "usable_for_analysis": None,
           "throwing_side": None, "motion_window": None, "comparison": None,
           "detector_calls_attempted": 0, "detector_calls_completed": 0,
           "pose_calls_attempted": 0, "pose_calls_completed": 0,
           "reason_codes": [], "error": None, "automatic_retry": False,
           "runner_implementation_sha256": sha256(Path(__file__).resolve()),
           "execution_mode": "injected_test_dependencies" if any(
               (detector_factory, pose_factory, inspector)) else "adopted_runtime"}
    _snapshot(output / "job.json", job)
    try:
        detector_options = {"detector_threads": detector_threads} if detector_threads != 1 else {}
        prep = prepare_automatic_query(root, video_path, output / "preparation",
                                       detector_factory=detector_factory, inspector=inspector,
                                       **detector_options)
        job.update(query_id=prep["query_id"], preparation_ref=reference(root, output / "preparation" / "job.json"),
                   detector_calls_attempted=prep["detector_calls_attempted"],
                   detector_calls_completed=prep["detector_calls_completed"])
        if prep["status"] != "subject_prepared":
            job.update(status=prep["status"], reason_codes=prep["reason_codes"], error=prep.get("error"))
            return job
        job["stage"] = "native_pose"
        _snapshot(output / "job.json", job)
        pose = write_automatic_query_pose(root, output / "preparation", output / "pose",
                                          pose_factory=pose_factory, render_overlay=render_overlay)
        job.update(pose_ref=reference(root, output / "pose" / "job.json"),
                   pose_calls_attempted=pose["pose_calls_attempted"], pose_calls_completed=pose["pose_calls_completed"])
        if pose["status"] != "native_pose_prepared":
            job.update(status=pose["status"], reason_codes=pose["reason_codes"], error=pose.get("error"))
            return job
        job["stage"] = "automatic_motion_assessment"
        _snapshot(output / "job.json", job)
        manifest, rows = read_automatic_query_pose(root, output / "pose")
        motion = assess_query_motion(rows, fps_fraction=manifest["timebase"]["fps_fraction"])
        write_json(output / "motion.json", motion)
        boundary = assess_query_boundaries(rows, fps_fraction=manifest["timebase"]["fps_fraction"])
        boundary["implementation_sha256"] = sha256(Path(boundary_module.__file__))
        write_json(output / "boundaries.json", boundary)
        job.update(motion_ref=reference(root, output / "motion.json"), throwing_side=motion["throwing_side"],
                   motion_window=motion["motion_window"], reason_codes=motion["reason_codes"],
                   boundary_ref=reference(root, output / "boundaries.json"),
                   automatic_boundary_status=boundary["status"], boundary_assessment_used_for_distance=False)
        if motion["status"] == "motion_assessed":
            job.update(status="motion_prepared", stage="awaiting_similarity_implementation")
        else:
            job["status"] = "insufficient_evidence"
        return job
    except Exception as exc:
        job.update(status="failed", reason_codes=["automatic_query_failed"],
                   error={"type": type(exc).__name__, "message": str(exc)})
        return job
    finally:
        job["elapsed_seconds"] = time.perf_counter() - started
        job["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        _snapshot(output / "job.json", job)
