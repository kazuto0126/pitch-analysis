"""Inventory the frozen G1 frame windows without decoding video or loading a model."""

import hashlib
import json
import math
from fractions import Fraction
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "analysis_results/g1_shoe_motion_trial_20261117_02"
INPUT_SHA = "c000e9180358644a8559679477648cac34669f6ff033ee37e689a847188aaf95"
DEV_LABEL_SHA = "fa66b842035a38b0f963dc76a584408e0ca7cd67fb5357dcc287a3c917102dd8"


def verify(path, expected):
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")


def windows(first, last, fps):
    """16 points at 15 Hz, starting every 3 samples, including the last full window."""
    fps = Fraction(fps)
    if fps < 15 or first < 0 or last < first:
        raise ValueError("Expected a valid inclusive frame range at 15 FPS or higher")
    grid = [
        first + math.ceil(i * fps / 15 - Fraction(1, 2))
        for i in range(math.floor((last - first) * 15 / fps) + 1)
    ]
    if len(grid) < 16:
        return []
    starts = list(range(0, len(grid) - 15, 3))
    if starts[-1] != len(grid) - 16:
        starts.append(len(grid) - 16)
    return [tuple(grid[i : i + 16]) for i in starts]


def event_distance(frame, interval):
    return max(interval[0] - frame, frame - interval[1], 0)


def inventory(case, events):
    fps = Fraction(case["fps"])
    count = case["frame_count"]
    for ref in (case["video"], case["pose"]):
        verify(ROOT / ref["path"], ref["sha256"])
    views = {}
    unique = set()
    for name, (first, last) in case["views"].items():
        if not 0 <= first <= last < count:
            raise ValueError(f"Invalid view {name}: {first}, {last}")
        samples = windows(first, last, fps)
        unique.update(samples)
        row = {"windows": len(samples)}
        if events is not None:
            offsets = {}
            for event, edge in (("start", 0), ("end", -1)):
                lo, hi = events[event]
                if first <= lo and hi <= last:
                    gap = min((event_distance(w[edge], (lo, hi)) for w in samples), default=None)
                    offsets[event] = None if gap is None else round(float(1000 * gap / fps), 3)
            row["retained_event_grid_error_ms"] = offsets
        views[name] = row
    frames = {f for window in unique for f in window}
    boxed = set()
    with (ROOT / case["pose"]["path"]).open(encoding="utf-8") as source:
        for line in source:
            obs = json.loads(line)
            i = obs["frame_index"]
            if i not in frames:
                continue
            geometry = (obs.get("input_geometry") or {}).get("sdk_geometry") or {}
            box = geometry.get("person_bbox_xyxy_px")
            if obs["source_video_sha256"] != case["video"]["sha256"]:
                raise ValueError(f"Wrong video for pose frame {i}")
            if box and len(box) == 4 and all(math.isfinite(v) for v in box):
                if box[2] > box[0] and box[3] > box[1]:
                    boxed.add(i)
    result = {
        "views": views,
        "logical_windows": sum(row["windows"] for row in views.values()),
        "unique_windows": len(unique),
        "unique_frames": len(frames),
        "missing_box_frames": sorted(frames - boxed),
    }
    if events is not None:
        result["start_within_first_second"] = events["start"][0] <= fps
        result["end_within_last_second"] = count - 1 - events["end"][1] <= fps
    return result


def main():
    inputs_path = ARCHIVE / "inputs.json"
    labels_path = ARCHIVE / "development_scoring.json"
    verify(inputs_path, INPUT_SHA)
    verify(labels_path, DEV_LABEL_SHA)
    inputs = json.loads(inputs_path.read_text(encoding="utf-8"))
    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    report = {}
    for group, cases in inputs.items():
        report[group] = {
            name: inventory(case, labels[name]["events"] if group == "development" else None)
            for name, case in cases.items()
        }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
