"""Freeze and run the single G1 shoe-motion trial on saved development sources."""

from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from pitch_analysis.native_pose_io import BoundReader, read_json, reference, sha256, write_json
from scripts.g1_boundary_appearance_score import evaluate, VIEWS
from scripts.g1_ball_flight_watchdog import run_ball_trial
from scripts.run_g1_boundary_appearance_trial import annotated_range


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis_results/g1_shoe_motion_trial_20261117_02"
PLAN = ROOT / "docs/g1_shoe_motion_plan_20261117.md"
PRIOR_CASES = {
    "path": "analysis_results/g1_boundary_appearance_trial_20261117_01/cases.json",
    "sha256": "aa7f369e29b1610198da2474dd050604f11164af9653070b9130f59ffb19da37",
}
HOLDOUT_REVIEW = {
    "path": "docs/dataset_selections/g1_controlled_boundary_review_20261117.json",
    "sha256": "5ce468356c1955efffee4fee53439552cbf2858df5aca126d6b75782b70f74ab",
}
MAX_SECONDS = 120
MAX_WORKING_SET_MIB = 384
COHORTS = {
    "development": (Counter(RIGHT=7, LEFT=2), 2263, 5155),
    "holdout": (Counter(RIGHT=1, LEFT=1), 455, 1026),
}
EVENTS = {"start": "preparation_start", "end": "follow_through_end"}
DEPENDENCIES = (
    "scripts/run_g1_shoe_motion_trial.py",
    "scripts/g1_shoe_motion.py",
    "scripts/g1_shoe_motion_sequence.py",
    "scripts/g1_boundary_appearance_score.py",
    "scripts/g1_ball_flight_watchdog.py",
    "scripts/directml_full_clip_watchdog.py",
    "scripts/run_g1_boundary_appearance_trial.py",
    "scripts/run_g1_ball_flight_trial.py",
    "src/pitch_analysis/query/boundaries.py",
    "src/pitch_analysis/query/motion.py",
    "src/pitch_analysis/native_pose.py",
    "src/pitch_analysis/native_pose_io.py",
)


def validate_cohort(stage, inputs, labels):
    sides, decoded, logical = COHORTS[stage]
    if set(inputs) != set(labels) or Counter(item["side"] for item in labels.values()) != sides:
        raise ValueError(f"Source count or side differs for {stage}")
    if len({item["video"]["sha256"] for item in inputs.values()}) != len(inputs):
        raise ValueError(f"Duplicate originals in {stage}")
    if sum(item["frame_count"] for item in inputs.values()) != decoded:
        raise ValueError(f"Decoded-frame total differs for {stage}")
    logical_count = 0
    empty = {}
    for name, item in inputs.items():
        if not name.isidentifier():
            raise ValueError(f"Invalid original identifier: {name}")
        views = item["views"]
        if set(views) != set(VIEWS) or views["complete"] != [0, item["frame_count"] - 1]:
            raise ValueError(f"Expected three fixed views of {name}")
        if any(not 0 <= first <= last < item["frame_count"] for first, last in views.values()):
            raise ValueError(f"View outside its original timeline: {name}")
        logical_count += sum(last - first + 1 for first, last in views.values())
        empty[name] = {view: {"start": None, "end": None} for view in VIEWS}
    if logical_count != logical:
        raise ValueError(f"View-frame total differs for {stage}")
    # The existing scorer checks that each cropped view contains one entire
    # annotated endpoint and excludes the entire range of the other.
    evaluate({name: {**item, **labels[name]} for name, item in inputs.items()}, empty)


def assemble_cases():
    reader = BoundReader(ROOT, (PRIOR_CASES, HOLDOUT_REVIEW))
    previous = reader.json(PRIOR_CASES)
    worklist = reader.json(HOLDOUT_REVIEW)
    inputs = {stage: {} for stage in COHORTS}
    labels = {stage: {} for stage in COHORTS}
    label_refs = [PRIOR_CASES, HOLDOUT_REVIEW]
    for name, case in previous.items():
        ref = case["ground_truth"]
        source = BoundReader(ROOT, (ref,)).json(ref)
        source_video = source["source_video"]
        events = {label: annotated_range(source["labels"]["events"][event]) for label, event in EVENTS.items()}
        if (source_video["sha256"] != case["video"]["sha256"]
                or source_video["total_frames"] != case["frame_count"]
                or source_video["frame_index_base"] != 0 or events != case["events"]):
            raise ValueError(f"Manual boundary binding changed for {name}")
        inputs["development"][name] = {key: case[key] for key in ("frame_count", "fps", "video", "pose", "views")}
        labels["development"][name] = {"side": case["side"], "events": events}
        label_refs.append(ref)
    if (worklist["development_control_policy"]["scope"] != "held_out_development_only"
            or worklist["review_provenance"]["frame_index_base"] != 0):
        raise ValueError("Holdout review scope or frame origin changed")
    for item in worklist["items"]:
        name = item["case"]
        if item["review_status"] != "human_reviewed" or name in inputs["holdout"]:
            raise ValueError(f"Missing or duplicate holdout review for {name}")
        inputs["holdout"][name] = {
            "frame_count": item["frame_count"], "fps": item["fps_fraction"],
            "video": item["video_ref"], "pose": item["native_keypoints_ref"],
            "views": item["development_views"],
        }
        labels["holdout"][name] = {
            "side": item["side"],
            "events": {label: annotated_range(item["events"][event]) for label, event in EVENTS.items()},
        }
    if set(inputs["development"]) & set(inputs["holdout"]):
        raise ValueError("Development and holdout source IDs overlap")
    hashes = [item["video"]["sha256"] for stage in inputs.values() for item in stage.values()]
    if len(hashes) != len(set(hashes)):
        raise ValueError("Development and holdout original videos overlap")
    for stage in COHORTS:
        validate_cohort(stage, inputs[stage], labels[stage])
    return inputs, labels, label_refs


def read_pose(path, case):
    with path.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    fps = Fraction(case["fps"])
    if len(rows) != case["frame_count"]:
        raise ValueError(f"Incorrect number of pose records in {path}")
    for index, row in enumerate(rows):
        if (row["frame_index"] != index or row["source_video_sha256"] != case["video"]["sha256"]
                or row["topology"] != "coco_17"
                or abs(Fraction(str(row["timestamp_ms"])) - Fraction(index * 1000, 1) / fps) >= 1):
            raise ValueError(f"Pose frame {index} differs from the original source timeline")
    return rows


def freeze():
    if OUT.exists():
        raise FileExistsError(OUT)
    inputs, labels, label_refs = assemble_cases()
    source_refs = [item[key] for stage in inputs.values() for item in stage.values() for key in ("video", "pose")]
    reader = BoundReader(ROOT, source_refs)
    for stage in inputs.values():
        for case in stage.values():
            reader.path(case["video"])
            read_pose(reader.path(case["pose"]), case)
    with TemporaryDirectory(dir=OUT.parent, prefix=".g1_shoe_motion_") as temporary:
        stage = Path(temporary)
        write_json(stage / "inputs.json", inputs)
        for cohort, scoring in labels.items():
            write_json(stage / f"{cohort}_scoring.json", scoring)
        shutil.copyfile(PLAN, stage / "plan.md")
        outputs = {
            name: {"path": (OUT / name).relative_to(ROOT).as_posix(), "sha256": sha256(stage / name)}
            for name in ("inputs.json", "development_scoring.json", "holdout_scoring.json", "plan.md")
        }
        claim = {"files": outputs, "evidence_refs": label_refs,
                 "dependencies": [reference(ROOT, ROOT / path) for path in DEPENDENCIES],
                 "max_seconds": MAX_SECONDS, "max_working_set_mib": MAX_WORKING_SET_MIB}
        write_json(stage / "claim.json", claim)
        stage.rename(OUT)
    return {"claim_sha256": sha256(OUT / "claim.json")}


def _claim(expected_sha):
    ref = {"path": (OUT / "claim.json").relative_to(ROOT).as_posix(), "sha256": expected_sha}
    claim = BoundReader(ROOT, (ref,)).json(ref)
    if (claim["max_seconds"], claim["max_working_set_mib"]) != (MAX_SECONDS, MAX_WORKING_SET_MIB):
        raise ValueError("Frozen run resource limits differ from the plan")
    refs = [*claim["files"].values(), *claim["dependencies"], *claim["evidence_refs"]]
    reader = BoundReader(ROOT, refs)
    for source in refs:
        reader.path(source)
    return claim, reader


def classify_view(rows, speeds, span, fps, *, assess, predict):
    first, last = span
    source_rows = rows[first:last + 1]
    if len(source_rows) != last - first + 1 or len(rows) != len(speeds):
        raise ValueError("View rows differ from its original span")
    frame_rows = [
        {**row, "frame_index": local, "timestamp_ms": float(Fraction(local * 1000, 1) / fps)}
        for local, row in enumerate(source_rows)
    ]
    # A pair ending at the first frame came from outside a trimmed view.
    view_speeds = [(None, None), *speeds[first + 1:last + 1]]
    boundaries = assess(frame_rows, fps_fraction=str(fps))
    result = predict(view_speeds, boundaries["burst_candidates"],
                     fps=fps, throwing_side=boundaries["throwing_side"])
    return {
        **result,
        "throwing_side": boundaries["throwing_side"],
        "arm_bursts": boundaries["burst_candidates"],
        "shoe_pairs": {
            "total": last - first,
            "left": sum(left is not None for left, _ in view_speeds),
            "right": sum(right is not None for _, right in view_speeds),
            "both": sum(left is not None and right is not None for left, right in view_speeds),
        },
    }


def classify_stage(stage, cases, *, checkpoint, extract, assess, predict):
    source_refs = [item[key] for item in cases.values() for key in ("video", "pose")]
    reader = BoundReader(ROOT, source_refs)
    predictions, seen = {}, 0
    for name, case in cases.items():
        checkpoint()
        started = monotonic()
        video = reader.path(case["video"])
        frames = read_pose(reader.path(case["pose"]), case)
        fps = Fraction(case["fps"])
        print(json.dumps({"stage": stage, "source": name, "event": "source_started"}), flush=True)
        speeds, diagnostics = extract(video, frames, fps, checkpoint=checkpoint)
        if len(speeds) != len(frames) or diagnostics["decoded_frames"] != len(frames):
            raise ValueError(f"Decoded frame count differs for {name}")
        seen += diagnostics["decoded_frames"]
        by_view = {}
        for label, span in case["views"].items():
            checkpoint()
            by_view[label] = classify_view(frames, speeds, span, fps, assess=assess, predict=predict)
        predictions[name] = by_view
        write_json(OUT / f"{stage}_{name}.json", {"stage": stage, "source": name,
                                                  "seconds": round(monotonic() - started, 5),
                                                  "tracking": diagnostics, "predictions": by_view})
        print(json.dumps({"stage": stage, "source": name, "event": "source_finished",
                          "decoded_frames": diagnostics["decoded_frames"],
                          "tracked_pairs_by_side": diagnostics["tracked_pairs_by_side"]}), flush=True)
    if seen != COHORTS[stage][1]:
        raise ValueError(f"Decoded-frame total differs for {stage}")
    return predictions, seen


def score_stage(stage, cases, labels, predictions):
    data = evaluate({name: {**item, **labels[name]} for name, item in cases.items()}, predictions)
    if stage == "holdout":
        expected = {"matched": 1, "total": 1}
        gates = {f"complete_{side.lower()}": bucket == expected for side, bucket in data["complete"].items()}
        for view, counts in data["retained"].items():
            gates.update({f"{view}_{side.lower()}": bucket == expected for side, bucket in counts.items()})
        gates["no_false_complete"] = data["false_complete"] == {"count": 0, "total": 4}
        data.update(gates=gates, passed=all(gates.values()))
    return data


def evaluate_stages(inputs, labels_after_prediction, *, classify):
    results = {}
    for stage in COHORTS:
        predictions, decoded = classify(stage, inputs[stage])
        labels = labels_after_prediction(stage)
        validate_cohort(stage, inputs[stage], labels)
        evaluation = score_stage(stage, inputs[stage], labels, predictions)
        result = {"decoded_frames": decoded, "evaluation": evaluation}
        write_json(OUT / f"{stage}.json", result)
        results[stage] = result
        if not evaluation["passed"]:
            break
    return results


def scan(expected_sha):
    import cv2
    from pitch_analysis.query.boundaries import assess_query_boundaries
    from scripts.g1_shoe_motion import extract_speed_rows
    from scripts.g1_shoe_motion_sequence import predict_endpoints

    claim, reader = _claim(expected_sha)
    if not (OUT / "run.log").is_file():
        raise ValueError("A trial watchdog must claim the execution before scanning")
    write_json(OUT / "scan_started.json", {"claim_sha256": expected_sha})
    cv2.setNumThreads(1)
    deadline = monotonic() + claim["max_seconds"]

    def checkpoint():
        if monotonic() >= deadline:
            raise TimeoutError("The shoe-motion trial exceeded its worker deadline")

    def classify(stage, inputs):
        return classify_stage(stage, inputs, checkpoint=checkpoint, extract=extract_speed_rows,
                              assess=assess_query_boundaries, predict=predict_endpoints)

    inputs = reader.json(claim["files"]["inputs.json"])
    evaluate_stages(inputs, lambda stage: reader.json(claim["files"][f"{stage}_scoring.json"]),
                    classify=classify)


def run(expected_sha):
    claim, _ = _claim(expected_sha)
    if any((OUT / name).exists() for name in ("run.log", "scan_started.json", "result.json")):
        raise ValueError("The frozen video trial has already been attempted")
    command = [sys.executable, "-B", "-m", "scripts.run_g1_shoe_motion_trial", "scan", expected_sha]
    limits = {key: claim[key] for key in ("max_seconds", "max_working_set_mib")}
    with patch.dict(os.environ, dict.fromkeys(("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"), "1")):
        watch = run_ball_trial(command, cwd=ROOT, log_path=OUT / "run.log", **limits)
    result = {"status": "stopped", "claim_sha256": expected_sha, "timing_and_memory": watch,
              "new_model_calls": 0, "completed_stages": {}}
    for stage in COHORTS:
        path = OUT / f"{stage}.json"
        if path.is_file():
            result["completed_stages"][stage] = read_json(path)
    if watch["exit_code"] == 0 and watch["stop_reason"] is None:
        evaluated = result["completed_stages"]
        expected = {"development", "holdout"} if evaluated["development"]["evaluation"]["passed"] else {"development"}
        if set(evaluated) != expected:
            raise ValueError("Evaluation stages differ from the frozen gate")
        result["status"] = ("development_supported" if all(stage["evaluation"]["passed"] for stage in evaluated.values())
                            else "no_adoption")
    write_json(OUT / "result.json", result)
    summary = {key: value for key, value in result.items() if key != "completed_stages"}
    summary.update(evaluated_stages=list(result["completed_stages"]),
                   decoded_frames=sum(stage["decoded_frames"] for stage in result["completed_stages"].values()))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("freeze")
    commands.add_parser("run").add_argument("claim_sha256")
    commands.add_parser("scan", help=argparse.SUPPRESS).add_argument("claim_sha256")
    args = parser.parse_args()
    if args.command == "scan":
        scan(args.claim_sha256)
    else:
        print(json.dumps(freeze() if args.command == "freeze" else run(args.claim_sha256), indent=2))


if __name__ == "__main__":
    main()
