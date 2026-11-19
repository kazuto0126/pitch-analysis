"""Source-bound neutral image inputs for the one-shot small visual trial."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np

from pitch_analysis.native_pose_io import BoundReader, sha256, write_json


def _sample_indices(first, last):
    if type(first) is not int or type(last) is not int or not 0 <= first <= last:
        raise ValueError("An inclusive nonnegative original-frame interval is required")
    return [first + (2 * k * (last - first) + 15) // 30 for k in range(16)]


def _native_samples(path, video_sha, indices):
    selected, count, image_size = {}, 0, None
    wanted = set(indices)
    with path.open(encoding="utf-8-sig") as stream:
        for index, line in enumerate(stream):
            row = json.loads(line)
            size = row["image_size"]
            if (row["frame_index"] != index or row["source_video_sha256"] != video_sha
                    or not isinstance(size, dict) or set(size) != {"width", "height"}
                    or any(type(size[k]) is not int or size[k] <= 0 for k in ("width", "height"))
                    or image_size is not None and size != image_size):
                raise ValueError("Native source identity, frame index or dimensions differ")
            image_size = size
            if index in wanted:
                box = row.get("input_geometry", {}).get("sdk_geometry", {}).get("person_bbox_xyxy_px")
                digest = row.get("decoded_bgr_sha256")
                if (not isinstance(box, list) or len(box) != 4
                        or not all(type(v) in (int, float) and math.isfinite(v) for v in box)
                        or box[2] <= box[0] or box[3] <= box[1]
                        or not isinstance(digest, str) or len(digest) != 64
                        or any(c not in "0123456789abcdef" for c in digest)):
                    raise ValueError(f"Missing native box or decoded-pixel SHA at source frame {index}")
                selected[index] = {"box": box, "decoded_bgr_sha256": digest}
            count += 1
    if not count or wanted != set(selected):
        raise ValueError("Native evidence does not cover every sample frame")
    return selected, count, image_size


def _shared_roi(samples, indices, size):
    boxes = [samples[i]["box"] for i in indices]
    union = [min(v[0] for v in boxes), min(v[1] for v in boxes),
             max(v[2] for v in boxes), max(v[3] for v in boxes)]
    dx, dy = .1 * (union[2] - union[0]), .1 * (union[3] - union[1])
    if not all(math.isfinite(v) for v in (*union, dx, dy)):
        raise ValueError("Nonfinite union ROI")
    roi = [max(0, math.floor(union[0] - dx)), max(0, math.floor(union[1] - dy)),
           min(size["width"], math.ceil(union[2] + dx)), min(size["height"], math.ceil(union[3] + dy))]
    if roi[2] <= roi[0] or roi[3] <= roi[1]:
        raise ValueError("The sample-box union does not intersect the source image")
    return roi


def _letterbox(image, roi):
    x0, y0, x1, y1 = roi
    crop = image[y0:y1, x0:x1]
    height, width = crop.shape[:2]
    scale = min(512 / width, 512 / height)
    resized_width = min(512, max(1, math.floor(width * scale + .5)))
    resized_height = min(512, max(1, math.floor(height * scale + .5)))
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(crop, (resized_width, resized_height), interpolation=interpolation)
    left, top = (512 - resized_width) // 2, (512 - resized_height) // 2
    padded = np.zeros((512, 512, 3), dtype=np.uint8)
    padded[top:top + resized_height, left:left + resized_width] = resized
    return padded, {"resized_size": [resized_width, resized_height], "offset_xy": [left, top],
                    "interpolation": "INTER_AREA" if scale < 1 else "INTER_LINEAR"}


def extract_samples(root: Path, view: dict, output: Path) -> dict:
    """Extract 16 images into a fresh folder, preserving only technical evidence.

    No identity, side, label or human-event field is read or copied. PNG files
    use neutral sample filenames; their pixels retain the source orientation.
    An error leaves partial files without a completed input_evidence.json.
    """
    root = Path(root).resolve(strict=True)
    output = Path(output)
    output = (root / output).resolve() if not output.is_absolute() else output.resolve()
    if not output.is_relative_to(root) or output.exists():
        raise ValueError("Sample extraction requires a fresh project-contained output folder")
    first, last = view["first_source_frame"], view["last_source_frame_inclusive"]
    indices = _sample_indices(first, last)
    if view["sample_source_indices"] != indices:
        raise ValueError("Sample indices differ from the fixed 16-position half-up rule")
    refs = [view["source_video_ref"], view["native_keypoints_ref"]]
    reader = BoundReader(root, refs)
    video, native = [reader.path(ref) for ref in refs]
    try:
        samples, frame_count, size = _native_samples(native, refs[0]["sha256"], indices)
        roi = _shared_roi(samples, indices, size)
        if roi != view["proposed_shared_roi_xyxy_px"]:
            raise ValueError("Recomputed sample-box union ROI differs from the frozen preflight")
        output.mkdir(parents=True, exist_ok=False)
        occurrences = defaultdict(list)
        for index, source_index in enumerate(indices):
            occurrences[source_index].append(index)
        paths, evidence_rows = [None] * 16, [None] * 16
        capture = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
        try:
            if not capture.isOpened() or capture.get(cv2.CAP_PROP_N_THREADS) != 1:
                raise ValueError("The source requires a single-threaded FFmpeg decoder")
            for source_index in range(frame_count):
                okay, image = capture.read()
                if (not okay or image.dtype != np.uint8
                        or image.shape != (size["height"], size["width"], 3)):
                    raise ValueError(f"Source decoding ended or dimensions changed at frame {source_index}")
                if source_index not in occurrences:
                    continue
                original_sha = hashlib.sha256(image.tobytes()).hexdigest()
                if original_sha != samples[source_index]["decoded_bgr_sha256"]:
                    raise ValueError(f"Decoded pixels differ at source frame {source_index}")
                padded, geometry = _letterbox(image, roi)
                success, encoded = cv2.imencode(".png", padded)
                if not success:
                    raise ValueError("Could not encode a sample PNG")
                # OpenCV accepts BGR and writes a correctly ordered RGB PNG.
                data = encoded.tobytes()
                for index in occurrences[source_index]:
                    target = output / f"{index:02d}.png"
                    with target.open("xb") as stream:
                        stream.write(data)
                    paths[index] = target
                    evidence_rows[index] = {"sample_index": index, "source_frame_index": source_index,
                                            "decoded_bgr_sha256": original_sha, "filename": target.name,
                                            "png_sha256": sha256(target), **geometry}
            if capture.read()[0]:
                raise ValueError("Source contains more decoded frames than its bound native evidence")
        finally:
            capture.release()
        if any(path is None for path in paths):
            raise ValueError("Not all 16 samples were extracted")
        evidence = {"schema_version": "g1-small-visual-inputs-v1", "source_video_sha256": refs[0]["sha256"],
                    "native_keypoints_sha256": refs[1]["sha256"], "source_image_size": size,
                    "source_frame_count": frame_count, "decoder_threads": 1, "output_size": [512, 512],
                    "shared_roi_xyxy_px": roi, "padding_fraction": .1,
                    "orientation": "source_unchanged", "png_color_order": "RGB", "samples": evidence_rows}
    finally:
        changes = []
        for ref in refs:
            try:
                reader.path(ref)
            except (OSError, ValueError) as error:
                changes.append(str(error))
        if changes:
            raise ValueError("Bound sources changed during sample extraction: " + "; ".join(changes))
    write_json(output / "input_evidence.json", evidence)
    return {"image_paths": paths, "evidence": evidence}
