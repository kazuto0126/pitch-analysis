"""Durable per-view image features for the bounded clip-classifier trial."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
import os
from pathlib import Path

import cv2
import numpy as np

from pitch_analysis.native_pose_io import BoundReader, sha256, write_json
from scripts.g1_small_visual_inputs import _sample_indices


def _native_evidence(path, source_sha, indices):
    wanted, selected, size = set(indices), {}, None
    with path.open(encoding="utf-8-sig") as stream:
        for index, line in enumerate(stream):
            row = json.loads(line)
            current_size = row["image_size"]
            if (type(row["frame_index"]) is not int or row["frame_index"] != index
                    or row["source_video_sha256"] != source_sha
                    or not isinstance(current_size, dict) or set(current_size) != {"width", "height"}
                    or any(type(current_size[k]) is not int or current_size[k] <= 0 for k in current_size)
                    or size is not None and current_size != size):
                raise ValueError("Native source SHA, original-frame indices or dimensions disagree")
            size = current_size
            if index in wanted:
                pixel_sha = row.get("decoded_bgr_sha256")
                if pixel_sha is not None and (not isinstance(pixel_sha, str) or len(pixel_sha) != 64
                                              or any(c not in "0123456789abcdef" for c in pixel_sha)):
                    raise ValueError("Invalid saved decoded-pixel SHA")
                geometry = row.get("input_geometry")
                sdk = geometry.get("sdk_geometry") if isinstance(geometry, dict) else None
                box = sdk.get("person_bbox_xyxy_px") if isinstance(sdk, dict) else None
                selected[index] = {"box": box, "decoded_bgr_sha256": pixel_sha}
    missing = sorted(wanted - set(selected))
    missing += [i for i in sorted(selected) if selected[i]["decoded_bgr_sha256"] is None]
    boxes_missing = [i for i, row in selected.items() if not isinstance(row["box"], list)
                     or len(row["box"]) != 4
                     or not all(type(v) in (int, float) and math.isfinite(v) for v in row["box"])
                     or row["box"][2] <= row["box"][0] or row["box"][3] <= row["box"][1]]
    return selected, size, sorted(set(missing)), sorted(boxes_missing)


def _roi(samples, indices, size):
    boxes = [samples[i]["box"] for i in indices]
    union = [min(b[0] for b in boxes), min(b[1] for b in boxes),
             max(b[2] for b in boxes), max(b[3] for b in boxes)]
    dx, dy = .1 * (union[2] - union[0]), .1 * (union[3] - union[1])
    if not all(math.isfinite(v) for v in (*union, dx, dy)):
        return None
    result = [max(0, math.floor(union[0] - dx)), max(0, math.floor(union[1] - dy)),
              min(size["width"], math.ceil(union[2] + dx)), min(size["height"], math.ceil(union[3] + dy))]
    return result if result[2] > result[0] and result[3] > result[1] else None


def _letterbox_224(image, roi):
    x0, y0, x1, y1 = roi
    crop = image[y0:y1, x0:x1]
    h, w = crop.shape[:2]
    scale = min(224 / w, 224 / h)
    width, height = max(1, min(224, math.floor(w*scale+.5))), max(1, min(224, math.floor(h*scale+.5)))
    mode = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(crop, (width, height), interpolation=mode)
    left, top = (224-width)//2, (224-height)//2
    result = np.zeros((224, 224, 3), np.uint8)
    result[top:top+height, left:left+width] = resized
    return result, {"resized_size": [width, height], "offset_xy": [left, top],
                    "interpolation": "INTER_AREA" if scale < 1 else "INTER_LINEAR"}


def _append(stream, row):
    stream.write(json.dumps(row, allow_nan=False, sort_keys=True)+"\n")
    stream.flush()
    os.fsync(stream.fileno())


def _extract(video, native, output, indices, refs, encode, context):
    samples, size, missing, boxes_missing = _native_evidence(native, refs[0]["sha256"], indices)
    evidence = {"schema_version": "g1-clip-encoder-inputs-v1", "status": "unknown", "reason_codes": [],
                "source_video_sha256": refs[0]["sha256"], "native_keypoints_sha256": refs[1]["sha256"],
                "sample_source_indices": indices, "source_image_size": size,
                "runtime_context": context, "encode_calls_attempted": 0, "encode_calls_completed": 0,
                "features_saved": 0, "missing_sample_frames": missing, "missing_box_frames": boxes_missing,
                "encoder_input_shape": [224, 224, 3], "encoder_input_color": "BGR", "decoder_threads": 1,
                "orientation": "source_unchanged", "samples": []}
    if missing or boxes_missing:
        evidence["reason_codes"] = ["missing_native_sample" if missing else "missing_person_box"]
        return None, evidence
    roi = _roi(samples, indices, size)
    evidence["shared_roi_xyxy_px"] = roi
    if roi is None:
        evidence["reason_codes"] = ["sample_box_union_outside_source"]
        return None, evidence
    occurrences = defaultdict(list)
    for index, frame in enumerate(indices):
        occurrences[frame].append(index)
    features = [None]*16
    capture = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        if not capture.isOpened() or capture.get(cv2.CAP_PROP_N_THREADS) != 1:
            raise ValueError("A single-threaded FFmpeg decoder is required")
        with (output / "features.jsonl").open("x", encoding="utf-8", newline="\n") as journal:
            for source_index in range(indices[-1]+1):
                okay, image = capture.read()
                if not okay:
                    evidence["reason_codes"] = ["source_decode_missing_sample"]
                    evidence["missing_sample_frames"] = [i for i in sorted(occurrences) if i >= source_index]
                    return None, evidence
                if image.dtype != np.uint8 or image.shape != (size["height"], size["width"], 3):
                    raise ValueError(f"Decoded source dimensions disagree at original frame {source_index}")
                if source_index not in occurrences:
                    continue
                pixel_sha = hashlib.sha256(image.tobytes()).hexdigest()
                if pixel_sha != samples[source_index]["decoded_bgr_sha256"]:
                    raise ValueError(f"Decoded-pixel SHA differs at original frame {source_index}")
                padded, geometry = _letterbox_224(image, roi)
                input_sha = hashlib.sha256(padded.tobytes()).hexdigest()
                for sample_index in occurrences[source_index]:
                    evidence["encode_calls_attempted"] += 1
                    # Copy immediately: OpenVINO can reuse one output buffer.
                    raw = np.asarray(encode(padded)).copy(order="C")
                    evidence["encode_calls_completed"] += 1
                    valid = raw.shape == (512,) and raw.dtype == np.float32 and bool(np.isfinite(raw).all())
                    target = output / f"{sample_index:02d}.npy"
                    if not raw.dtype.hasobject:
                        with target.open("xb") as stream:
                            np.save(stream, raw, allow_pickle=False)
                            stream.flush()
                            os.fsync(stream.fileno())
                        evidence["features_saved"] += 1
                    row = {"schema_version": "g1-clip-encoder-sample-v1", "sample_index": sample_index,
                           "source_frame_index": source_index, "source_video_sha256": refs[0]["sha256"],
                           "native_keypoints_sha256": refs[1]["sha256"], "decoded_bgr_sha256": pixel_sha,
                           "shared_roi_xyxy_px": roi, "input_shape": [224, 224, 3], "input_color": "BGR",
                           "input_sha256": input_sha, **geometry, "runtime_context": context,
                           "feature_shape": list(raw.shape), "feature_dtype": str(raw.dtype), "feature_valid": valid,
                           "feature_file": None if raw.dtype.hasobject else target.name,
                           "feature_sha256": None if raw.dtype.hasobject else sha256(target)}
                    _append(journal, row)
                    evidence["samples"].append(row)
                    if not valid:
                        evidence["reason_codes"] = ["invalid_encoder_feature"]
                        return None, evidence
                    features[sample_index] = raw
    finally:
        capture.release()
    evidence.update(status="features_extracted", reason_codes=[])
    return np.stack(features), evidence


def extract_view(root, technical_view, fresh_output, encode, *, runtime_context=None):
    """Read only source refs and inclusive bounds; save each response before the next call.

    Missing native sample/box/feature evidence returns an unknown view. Changed
    hashes, original-frame identity or pixels raise and leave completed raw
    feature files plus their JSONL records. No inference retry is performed.
    """
    root = Path(root).resolve(strict=True)
    output = Path(fresh_output)
    output = (root / output).resolve() if not output.is_absolute() else output.resolve()
    if output.exists() or not output.is_relative_to(root):
        raise ValueError("A fresh project-contained output is required")
    first, last = technical_view["first_source_frame"], technical_view["last_source_frame_inclusive"]
    indices = _sample_indices(first, last)
    refs = [technical_view["source_video_ref"], technical_view["native_keypoints_ref"]]
    reader = BoundReader(root, refs)
    video, native = [reader.path(ref) for ref in refs]
    context = json.loads(json.dumps(runtime_context or {}, allow_nan=False))
    output.mkdir(parents=True, exist_ok=False)
    try:
        matrix, evidence = _extract(video, native, output, indices, refs, encode, context)
    finally:
        changed = []
        for ref in refs:
            try:
                reader.path(ref)
            except (ValueError, OSError) as error:
                changed.append(str(error))
        if changed:
            raise ValueError("Bound sources changed during feature extraction: "+"; ".join(changed))
    if matrix is not None:
        target = output / "features.npz"
        with target.open("xb") as stream:
            np.savez(stream, features=matrix)
            stream.flush()
            os.fsync(stream.fileno())
        evidence["matrix_file"] = target.name
        evidence["matrix_sha256"] = sha256(target)
    write_json(output / "input_evidence.json", evidence)
    return {"features": matrix, "evidence": evidence}
