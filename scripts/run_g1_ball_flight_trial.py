"""Freeze, scan and score the single G1 ball-flight trial using saved native data."""

from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from pitch_analysis.native_pose_io import BoundReader, read_json, reference, sha256, write_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis_results/g1_ball_flight_trial_20261115_01"
PLAN = ROOT / "docs/g1_ball_flight_trial_plan_20261115.md"
PHASE = ROOT / "analysis_results/g1_phase_sequence_preparation_20261112_01/phase_manifest.json"
VISUAL = ROOT / "analysis_results/g1_visual_completeness_preflight_20261108_01/input_preflight.json"
SLICE = (("complete", "complete"), ("head_cut", "missing_preparation"), ("tail_cut", "missing_follow_through"))
RIGHT = {"pitch_004": (74, 77), "supplement_001": (120, 123)}
LEFT = {
    "R04": {"views": ("R04", "R05", "R06"), "band": (91, 94), "fps": "30000/1001",
            "query": "analysis_results/g1_delivered_queries_20261030_01/queries/left_001/query"},
    "R10": {"views": ("R10", "R11", "R12"), "band": (65, 68), "fps": "24",
            "query": "analysis_results/g1_public_sources_20261029_01/cold_queries/public_left_001"},
}
STARNES = ROOT / "analysis_results/g1_directml_full_clip_20261115_02/cpu/single_pitch/pipeline/query"
CONTROLS = [[294, 319], [330, 334]]
MAX_FRAMES = 2075


def bound(ref):
    return BoundReader(ROOT, [ref]).path(ref)


def fixed_json(path, expected_sha):
    return read_json(bound({"path": path.relative_to(ROOT).as_posix(), "sha256": expected_sha}))


def source_from_query(path):
    prep = read_json(path / "preparation/job.json")
    pose = read_json(path / "pose/job.json")
    if prep["source_ref"]["path"] != (path / "preparation/input.mp4").relative_to(ROOT).as_posix():
        raise ValueError("Unexpected query video path")
    pose_ref = reference(ROOT, path / "pose/native_keypoints.jsonl")
    if pose["status"] != "native_pose_prepared" or prep["detector_calls_completed"] != pose["pose_calls_completed"]:
        raise ValueError("Saved query evidence is incomplete")
    return {"video": prep["source_ref"], "pose": pose_ref, "frame_count": pose["pose_calls_completed"]}


def definitions():
    phase = fixed_json(PHASE, "887ba02aeaac4f3217f1b8c78f21c8ae60b78d0a83966370f442a700a6fc6ee2")
    visual = fixed_json(VISUAL, "224854a47a20f5f20280cd1ba23af2d85b77e76d71efec6e2b3b47c602838586")
    archived_views = {row["id"]: row for row in visual["views"]}
    sources, views, targets, labels_to_bind = {}, [], {}, []
    for name, band in RIGHT.items():
        clip = next(clip for clip in phase["clips"] if clip["pitch_id"] == name)
        cuts = next(cuts for cuts in phase["event_derived_crops"] if cuts["pitch_id"] == name)
        gt_ref = clip["ground_truth_ref"]
        labels_to_bind.append(gt_ref)
        gt = read_json(bound(gt_ref))
        release = gt["labels"]["events"]["approximate_release"]["frame_range"]
        sources[name] = {"video": clip["source_video_ref"], "pose": clip["native_keypoints_ref"],
                         "frame_count": clip["frame_count"], "fps": clip["fps_fraction"]}
        targets[name] = {"visible_band": list(band), "release": [release["start_frame"], release["end_frame"]]}
        ranges = {**cuts, "complete": [0, clip["frame_count"] - 1]}
        views.extend({"id": f"{name}__{kind}", "source": name, "span": ranges[range_name]}
                     for kind, range_name in SLICE)
    for name, notes in LEFT.items():
        sources[name] = {**source_from_query(ROOT / notes["query"]), "fps": notes["fps"]}
        targets[name] = {"visible_band": list(notes["band"]), "release": None}
        for key in notes["views"]:
            archive = archived_views[key]
            labels_to_bind.extend([archive["review_video_ref"], archive["map_ref"]])
            views.append({"id": key, "source": name, "span": [archive["first"], archive["last"]]})
    sources["Starnes"] = {**source_from_query(STARNES), "fps": "30000/1001"}
    if sources["Starnes"]["video"]["sha256"] != "d8754c82a4b910e64423a6c3b3e09d74e36eca851799ddab96f95920ba9af8ab":
        raise ValueError("Starnes input differs from the reviewed original")
    targets["Starnes"] = {"visible_band": [263, 270], "release": None, "non_outbound_bands": CONTROLS}
    views.append({"id": "Starnes", "source": "Starnes", "span": [0, sources["Starnes"]["frame_count"] - 1]})
    labels_to_bind.extend(ref for ref in visual["refs"] if ref["path"].endswith("HSU_20261107/review_answers.json"))
    return {"sources": sources, "views": views}, {"targets": targets, "evidence": labels_to_bind}


def validate_views(inputs):
    views = inputs["views"]
    if (len(inputs["sources"]) != 5 or len(views) != 13 or len({view["id"] for view in views}) != 13
            or sum(view["span"][1] - view["span"][0] + 1 for view in views) != MAX_FRAMES):
        raise ValueError("Only the thirteen fixed views and their 2075 frames may be scanned")
    for view in views:
        start, end = view["span"]
        if not 0 <= start <= end < inputs["sources"][view["source"]]["frame_count"]:
            raise ValueError("A view exceeds its original timeline")


def freeze():
    inputs, scoring = definitions()
    validate_views(inputs)
    for source in inputs["sources"].values():
        video, pose = bound(source["video"]), bound(source["pose"])
        if len(anchors(pose, source["video"]["sha256"])) != source["frame_count"]:
            raise ValueError(f"Pose count does not match {video.name}")
    for ref in scoring["evidence"]:
        bound(ref)
    if OUT.exists():
        raise FileExistsError(OUT)
    tools = [Path(__file__).resolve(), ROOT / "scripts/g1_ball_flight_detector.py",
             ROOT / "scripts/g1_ball_flight_watchdog.py", ROOT / "scripts/directml_full_clip_watchdog.py"]
    with TemporaryDirectory(dir=OUT.parent, prefix=".g1_ball_flight_") as staging:
        stage = Path(staging)
        write_json(stage / "inputs.json", inputs)
        write_json(stage / "scoring.json", scoring)
        shutil.copyfile(PLAN, stage / "plan.md")
        refs = {name: {"path": (OUT / name).relative_to(ROOT).as_posix(), "sha256": sha256(stage / name)}
                for name in ("inputs.json", "scoring.json", "plan.md")}
        claim = {"inputs": refs["inputs.json"], "scoring": refs["scoring.json"],
                 "provenance": [*(reference(ROOT, file) for file in tools), refs["plan.md"]],
                 "max_seconds": 120, "max_working_set_mib": 384}
        write_json(stage / "claim.json", claim)
        stage.rename(OUT)
    return {"claim": str(OUT / "claim.json"), "sha256": sha256(OUT / "claim.json")}


def anchors(pose_path, video_sha):
    frames = []
    with pose_path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["source_video_sha256"] != video_sha or row["frame_index"] != len(frames):
                raise ValueError("Pose timeline is not bound to the original video")
            size = row["image_size"]
            box = row["model_selection"].get("person_box_selection", {}).get("selected_bbox_xyxy_px")
            if box is None:
                box = row["input_geometry"].get("sdk_geometry", {}).get("person_bbox_xyxy_px")
            if (not isinstance(box, list) or len(box) != 4 or any(not math.isfinite(x) for x in box)
                    or box[2] <= box[0] or box[3] <= box[1]):
                box = None
            wrists = {}
            for point in row["landmarks"]:
                if point["name"] not in {"LEFT_WRIST", "RIGHT_WRIST"} or point["coordinate_state"] != "model_observed":
                    continue
                x, y = point["x_px"], point["y_px"]
                if x is not None and y is not None and 0 <= x < size["width"] and 0 <= y < size["height"]:
                    wrists[point["name"].removesuffix("_WRIST")] = (x, y)
            frames.append((row["decoded_bgr_sha256"], box, wrists))
    return frames


def view_frames(cv2, video, pose_anchors, span):
    reader = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        start, stop = span
        if not reader.isOpened() or (start and not reader.set(cv2.CAP_PROP_POS_FRAMES, start)):
            raise ValueError("Could not seek to the first requested source frame")
        for index in range(start, stop + 1):
            ok, bgr = reader.read()
            expected, box, wrists = pose_anchors[index]
            if (not ok or int(reader.get(cv2.CAP_PROP_POS_FRAMES)) != index + 1
                    or hashlib.sha256(bgr).hexdigest() != expected):
                raise ValueError(f"Decoded source frame does not match saved pose evidence at {index}")
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            del bgr
            yield gray, box, wrists
    finally:
        reader.release()


def scan(input_sha):
    import cv2

    from scripts.g1_ball_flight_detector import detect

    cv2.setNumThreads(1)
    inputs = fixed_json(OUT / "inputs.json", input_sha)
    validate_views(inputs)
    ready = {}
    for source_id, source in inputs["sources"].items():
        video = bound(source["video"])
        pose_anchors = anchors(bound(source["pose"]), source["video"]["sha256"])
        if len(pose_anchors) != source["frame_count"]:
            raise ValueError("Changed pose frame count")
        ready[source_id] = (video, pose_anchors, Fraction(source["fps"]))
    with (OUT / "scans.jsonl").open("x", encoding="utf-8") as output:
        for view in inputs["views"]:
            start = monotonic()
            video, pose_anchors, fps = ready[view["source"]]
            count = view["span"][1] - view["span"][0] + 1
            with_frames = view_frames(cv2, video, pose_anchors, view["span"])
            seen = 0

            def counted_frames():
                nonlocal seen
                for frame in with_frames:
                    seen += 1
                    yield frame

            try:
                result = detect(counted_frames(), fps)
            finally:
                with_frames.close()
            if seen != count:
                raise ValueError("Detector did not scan the full bounded view")
            record = {"view_id": view["id"], "scanned_frames": seen, "scan_seconds": round(monotonic() - start, 4),
                      "detection": result}
            output.write(json.dumps(record, allow_nan=False) + "\n")
            output.flush()


def overlap(frames, band):
    return any(band[0] <= frame <= band[1] for frame in frames)


def score(inputs, scoring, observations):
    if list(observations) != [view["id"] for view in inputs["views"]]:
        raise ValueError("Trial receipts must cover each fixed view exactly once in order")
    full_by_source, results = {}, []
    for view in inputs["views"]:
        record = observations[view["id"]]
        detector = record["detection"]
        source = inputs["sources"][view["source"]]
        target = scoring["targets"][view["source"]]
        start, end = view["span"]
        frames = detector["track_frames"]
        if (record["scanned_frames"] != end - start + 1 or any(type(f) is not int or not 0 <= f <= end - start for f in frames)
                or sorted(set(frames)) != frames or detector["status"] not in {"unknown", "outbound"}
                or (detector["status"] == "outbound" and (len(frames) < 3 or detector["first_visible_frame"] != frames[0]))
                or (detector["status"] == "unknown" and (frames or detector["first_visible_frame"] is not None))):
            raise ValueError("Malformed detector result or frame indices")
        original = [start + f for f in frames]
        item = {"view_id": view["id"], "source": view["source"], "complete": end - start + 1 == source["frame_count"],
                "scanned_frames": record["scanned_frames"], "scan_seconds": record["scan_seconds"],
                "status": detector["status"], "reason_codes": detector["reason_codes"],
                "trajectory_source_frames": original, "overlaps_visible_band": overlap(original, target["visible_band"]),
                "false_control_bands": [band for band in target.get("non_outbound_bands", []) if overlap(original, band)]}
        if "first_overflow_frame" in detector:
            item["first_overflow_source_frame"] = start + detector["first_overflow_frame"]
        item["outcome"] = "matched" if item["overlaps_visible_band"] and not item["false_control_bands"] else (
            "wrong" if original else "unknown")
        if item["complete"]:
            full_by_source[view["source"]] = item
            if target["release"] is not None and original:
                first = original[0]
                first_gt, last_gt = target["release"]
                item["signed_offset_from_release_interval_frames"] = first - min(max(first, first_gt), last_gt)
        else:
            full = full_by_source[view["source"]]
            item["within_two_source_frames_of_original"] = bool(original and full["outcome"] == "matched"
                                                               and abs(original[0] - full["trajectory_source_frames"][0]) <= 2)
        results.append(item)
    full = [row for row in results if row["complete"]]
    cuts = [row for row in results if not row["complete"]]
    full_matches = sum(row["outcome"] == "matched" for row in full)
    consistent = sum(row["outcome"] == "matched" and row["within_two_source_frames_of_original"] for row in cuts)
    return {"passed": full_matches == 5 and consistent == 8, "matched_originals": full_matches,
            "consistent_cuts": consistent, "unknown_views": sum(row["outcome"] == "unknown" for row in results),
            "wrong_views": sum(row["outcome"] == "wrong" for row in results), "views": results}


def run(claim_sha):
    from scripts.g1_ball_flight_watchdog import run_ball_trial

    claim = fixed_json(OUT / "claim.json", claim_sha)
    for ref in [claim["inputs"], claim["scoring"], *claim["provenance"]]:
        bound(ref)
    if (OUT / "scans.jsonl").exists() or (OUT / "scan.log").exists():
        raise ValueError("The fixed one-run trial has already been attempted")
    watch = run_ball_trial([sys.executable, "-B", "-m", "scripts.run_g1_ball_flight_trial", "scan",
                            claim["inputs"]["sha256"]], cwd=ROOT, log_path=OUT / "scan.log",
                           max_seconds=claim["max_seconds"], max_working_set_mib=claim["max_working_set_mib"])
    result = {"claim_sha256": claim_sha, "timing_and_memory": watch, "new_model_calls": 0}
    if watch["exit_code"] != 0 or watch["stop_reason"] is not None:
        result["status"] = "stopped"
    else:
        inputs = read_json(bound(claim["inputs"]))
        scoring = read_json(bound(claim["scoring"]))
        rows = [json.loads(line) for line in (OUT / "scans.jsonl").read_bytes().splitlines()]
        indexed = {row["view_id"]: row for row in rows}
        if len(indexed) != len(rows):
            raise ValueError("Duplicate detector receipt")
        result["evaluation"] = score(inputs, scoring, indexed)
        result["status"] = "development_supported" if result["evaluation"]["passed"] else "no_adoption"
    write_json(OUT / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("freeze")
    subcommands.add_parser("run").add_argument("sha256")
    subcommands.add_parser("scan", help=argparse.SUPPRESS).add_argument("sha256")
    args = parser.parse_args()
    if args.command == "scan":
        scan(args.sha256)
    else:
        print(json.dumps(freeze() if args.command == "freeze" else run(args.sha256), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
