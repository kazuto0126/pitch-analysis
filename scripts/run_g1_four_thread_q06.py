"""Run the approved Q06 CPU detector comparison once, with a fresh query."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from time import monotonic

from pitch_analysis.native_pose_io import BoundReader, read_json, reference, sha256, write_json
from pitch_analysis.query.comparison import run_query_with_distances
from pitch_analysis.query.pose import IsolatedOnnxTransport
from pitch_analysis.query.preparation import _load_runtime, IsolatedDetectorTransport
from scripts.directml_full_clip_watchdog import MIB, PRESTART_MINIMUM, _Windows, run_monitored
from scripts.run_directml_full_clip import CATALOG, CONFIG, QUALIFICATION, ROOT, release_reader
from scripts.run_g1_four_thread_screen import OUT as SCREEN, worker_variant


OUT = ROOT / "analysis_results/g1_four_thread_q06_20261119_01"
BASELINE = ROOT / "analysis_results/prototype_independent_run_20261107_01/Q06/pipeline"
VIDEO = ROOT / "analysis_results/prototype_independent_20261107_01/nonbroadcast_review/Q06.mp4"
PLAN = ROOT / "docs/g1_four_thread_q06_plan_20261119.md"
VIDEO_SHA = "a5898055dfe77960e716da64da6ebb479097b16b123a5fe217743c23fe4b6aec"
SCREEN_SHA = "ba9534a795d371c759bee41a1c06e34bc8122371f60f9bbfd8c557bd8a3644c6"
WORKER = SCREEN / "worker_intra4.py"
COUNT = 367
DEADLINE = 330
TARGET = 300
BASELINE_FILES = [
    "job.json", "query/job.json", "query/motion.json", "query/boundaries.json",
    "query/preparation/job.json", "query/preparation/technical.json", "query/preparation/input.mp4",
    "query/preparation/person_boxes.jsonl", "query/preparation/subject_track.jsonl",
    "query/preparation/subject_selection.json",
    "query/pose/job.json", "query/pose/query_native_manifest.json", "query/pose/native_keypoints.jsonl",
    "query/pose/overlay_validation.json", "query/pose/overlay.mp4",
    "distances/job.json", "distances/comparison.json", "distances/query_features.json",
]
for lane in ("preparation/detector_worker/segment_000", "preparation/detector_worker/segment_001", "pose/pose_worker"):
    BASELINE_FILES.extend(f"query/{lane}/{name}" for name in ("worker_calls.jsonl", "worker_outputs.bin"))


def freeze_inputs():
    screen_ref = reference(ROOT, SCREEN / "result.json")
    screen = read_json(SCREEN / "result.json")
    video_ref = reference(ROOT, VIDEO)
    if screen_ref["sha256"] != SCREEN_SHA or screen["status"] != "eligible_for_isolated_whole_clip":
        raise ValueError("The once-run screen no longer matches the qualified result")
    if video_ref["sha256"] != VIDEO_SHA or sha256(BASELINE / "query/preparation/input.mp4") != VIDEO_SHA:
        raise ValueError("Q06 source differs from its saved CPU input")
    runtime, paths = _load_runtime(ROOT, CONFIG, include_pose=True)
    if WORKER.read_bytes() != worker_variant(paths["detector_worker_ref"].read_bytes()):
        raise ValueError("Expected the screened worker with only intra-op changed")
    release_reader()
    files = [PLAN, CONFIG, CATALOG, QUALIFICATION, WORKER, Path(__file__),
             ROOT / "scripts/g1_four_thread_q06_checks.py", ROOT / "scripts/directml_full_clip_checks.py",
             ROOT / "scripts/directml_full_clip_watchdog.py", ROOT / "scripts/run_g1_four_thread_screen.py",
             ROOT / "scripts/run_directml_full_clip.py"]
    files.extend(ROOT / f"src/pitch_analysis/query/{name}.py" for name in
                 ("input", "subject", "preparation", "pose", "overlay", "motion", "boundaries", "workflow", "comparison"))
    files.extend(BASELINE / name for name in BASELINE_FILES)
    return {"source_ref": video_ref, "screen_result_ref": screen_ref, "detector_frame_budget": COUNT,
            "pose_frame_budget": COUNT, "time_gate_seconds": TARGET, "watchdog_seconds": DEADLINE,
            "refs": [*runtime["source_refs"], *[reference(ROOT, path) for path in files]]}


def scan():
    claim = read_json(OUT / "claim.json")
    if not (OUT / "run.log").is_file():
        raise ValueError("The complete run requires the resource monitor")
    refs = [claim["source_ref"], claim["screen_result_ref"], *claim["refs"]]
    reader = BoundReader(ROOT, refs)
    for ref in refs:
        reader.path(ref)
    if claim["source_ref"]["sha256"] != VIDEO_SHA:
        raise ValueError("Wrong frozen Q06 source")
    write_json(OUT / "scan_started.json", {"detector_frame_budget": COUNT, "pose_frame_budget": COUNT})
    detector_budgets, pose_budgets = [], []

    def detector_factory(python, worker, model, **options):
        detector_budgets.append(options["max_calls"])
        if detector_budgets != [321, 46][:len(detector_budgets)]:
            raise ValueError("Unexpected detector session budget")
        return IsolatedDetectorTransport(python, WORKER, model, **options)

    def pose_factory(*args, **options):
        pose_budgets.append(options["max_calls"])
        if pose_budgets != [COUNT]:
            raise ValueError("Unexpected pose session budget")
        return IsolatedOnnxTransport(*args, **options)

    start = monotonic()
    reuse = release_reader()
    ready = monotonic()
    result = run_query_with_distances(
        ROOT, VIDEO, CATALOG, OUT / "pipeline", reference_reuse=reuse,
        detector_factory=detector_factory, pose_factory=pose_factory,
    )
    elapsed = monotonic() - ready
    stages = {}
    for stage in ("query/preparation", "query/pose", "distances"):
        path = OUT / "pipeline" / stage / "job.json"
        if path.is_file():
            job = read_json(path)
            if job.get("finished_at_utc"):
                stages[stage] = (datetime.fromisoformat(job["finished_at_utc"])
                                 - datetime.fromisoformat(job["started_at_utc"])).total_seconds()
    write_json(OUT / "arm.json", {"status": result["status"], "reason_codes": result["reason_codes"],
                                  "error": result["error"], "reference_startup_seconds": ready - start,
                                  "submission_to_result_seconds": elapsed, "stage_seconds": stages})


def calls():
    report = {}
    for label, dirs in (
        ("detector", (OUT / "pipeline/query/preparation/detector_worker").glob("segment_*/worker_calls.jsonl")),
        ("pose", (OUT / "pipeline/query/pose/pose_worker").glob("worker_calls.jsonl")),
    ):
        records = []
        for path in dirs:
            lines = path.read_bytes().splitlines(keepends=True)
            # A watchdog stop can leave an incomplete last journal line.
            records.extend(json.loads(line) for line in lines if line.endswith(b"\n"))
        report[label] = {event: sum(row["event"] == event for row in records) for event in ("started", "completed")}
    return report


def run():
    from scripts.g1_four_thread_q06_checks import compare_q06

    available = _Windows().available()
    if available < PRESTART_MINIMUM:
        return {"status": "deferred", "available_mib": round(available / MIB, 2)}
    claim = freeze_inputs()
    OUT.mkdir(exist_ok=False)
    write_json(OUT / "claim.json", claim)
    monitored = run_monitored([sys.executable, "-B", "-m", "scripts.run_g1_four_thread_q06",
                               "--output-name", OUT.name, "scan"],
                               cwd=ROOT, log_path=OUT / "run.log", deadline=monotonic() + DEADLINE)
    result = {"decision": "stopped", "watchdog": monitored, "calls": calls(),
              "claim_sha256": sha256(OUT / "claim.json")}
    if (OUT / "arm.json").is_file():
        arm = read_json(OUT / "arm.json")
        result.update(arm)
        if monitored["stop_reason"] is None and monitored["exit_code"] == 0:
            result["decision"] = "no_adoption"
            result["time_gate_passed"] = arm["submission_to_result_seconds"] <= TARGET
            if arm["status"] == "initial_distances_prepared":
                try:
                    result["checks"] = compare_q06(ROOT, BASELINE, OUT / "pipeline")
                    if result["time_gate_passed"] and result["checks"]["passed"]:
                        result["decision"] = "eligible_for_optional_local_setting"
                except (ValueError, TypeError, KeyError, OSError) as error:
                    result["checks"] = {"passed": False, "error": str(error)}
    write_json(OUT / "result.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-name", default=OUT.name)
    parser.add_argument("mode", choices=("preflight", "run", "scan"))
    args = parser.parse_args()
    if not re.fullmatch(r"g1_four_thread_q06_20261119_\d{2}", args.output_name):
        parser.error("Expected g1_four_thread_q06_20261119_NN")
    OUT = ROOT / "analysis_results" / args.output_name
    mode = args.mode
    if mode == "scan":
        scan()
    elif mode == "run":
        print(json.dumps(run(), ensure_ascii=False, indent=2))
    else:
        claim = freeze_inputs()
        print(json.dumps({"source": claim["source_ref"], "refs": len(claim["refs"]), "model_calls": 0}))
