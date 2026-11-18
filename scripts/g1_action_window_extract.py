"""Extract RGB action features from the frozen views in one pass over a source."""

import hashlib
import json
import math

import cv2
import numpy as np

from scripts.preflight_g1_action_windows import ROOT, verify, windows


def pitcher_crop(bgr, box):
    """Return the centered, undistorted BGR crop or None when the box is missing."""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    if not all(type(v) in (int, float) and math.isfinite(v) for v in box):
        return None
    left, top, right, bottom = box
    h, w = bgr.shape[:2]
    if min(w, right) <= max(0, left) or min(h, bottom) <= max(0, top):
        return None
    dx, dy = 0.05 * (right - left), 0.05 * (bottom - top)
    x0, x1 = max(0, math.floor(left - dx)), min(w, math.ceil(right + dx))
    y0, y1 = max(0, math.floor(top - dy)), min(h, math.ceil(bottom + dy))
    crop = bgr[y0:y1, x0:x1]
    scale = 224 / max(crop.shape[:2])
    width = max(1, round(crop.shape[1] * scale))
    height = max(1, round(crop.shape[0] * scale))
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    x, y = (224 - width) // 2, (224 - height) // 2
    output = np.zeros((224, 224, 3), dtype=np.uint8)
    output[y:y + height, x:x + width] = cv2.resize(crop, (width, height), interpolation=interpolation)
    return output


def _feature_vector(values, width):
    vector = np.asarray(values, dtype=np.float32)
    if vector.shape != (width,) or not np.isfinite(vector).all():
        raise ValueError(f"Expected {width} finite feature values")
    # The inference request may reuse its output buffer on the next call.
    return vector.copy()


def extract_source(case, encode_frame, decode_window):
    """Map views to ordered (source first, source last, logits or None) triples."""
    count = case["frame_count"]
    views = {}
    for name, (first, last) in case["views"].items():
        if not 0 <= first <= last < count:
            raise ValueError(f"View {name} is outside the source")
        views[name] = windows(first, last, case["fps"])
    unique = sorted({window for view in views.values() for window in view})
    needed = {i for window in unique for i in window}
    video, pose = case["video"], case["pose"]
    video_path, pose_path = ROOT / video["path"], ROOT / pose["path"]
    verify(video_path, video["sha256"])
    verify(pose_path, pose["sha256"])
    features = {}
    reader = cv2.VideoCapture(str(video_path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        if not reader.isOpened():
            raise ValueError(f"Could not open video: {video_path}")
        with pose_path.open(encoding="utf-8") as stream:
            for i in range(count):
                line = stream.readline()
                if not line:
                    raise ValueError(f"Missing pose record at original frame {i}")
                row = json.loads(line)
                if row["frame_index"] != i or row["source_video_sha256"] != video["sha256"]:
                    raise ValueError(f"Pose source or frame index differs at {i}")
                ok, bgr = reader.read()
                if not ok or int(reader.get(cv2.CAP_PROP_POS_FRAMES)) != i + 1:
                    raise ValueError(f"Could not decode original frame {i}")
                size = row["image_size"]
                if (bgr.shape != (size["height"], size["width"], 3)
                        or hashlib.sha256(bgr).hexdigest() != row["decoded_bgr_sha256"]):
                    raise ValueError(f"Decoded BGR differs from saved evidence at {i}")
                if i in needed:
                    geometry = (row.get("input_geometry") or {}).get("sdk_geometry") or {}
                    crop = pitcher_crop(bgr, geometry.get("person_bbox_xyxy_px"))
                    if crop is not None:
                        features[i] = _feature_vector(encode_frame(crop), 512)
            if stream.readline() or reader.grab():
                raise ValueError("Source or pose exceeds the declared frame count")
    finally:
        reader.release()

    logits = {}
    for window in unique:
        if all(i in features for i in window):
            sequence = np.stack([features[i] for i in window])
            logits[window] = _feature_vector(decode_window(sequence), 400)
    result = {
        name: [(w[0], w[-1], logits.get(w)) for w in sample_windows]
        for name, sample_windows in views.items()
    }
    return result, {
        "decoded_source_frames": count,
        "sampled_source_frames": len(needed),
        "encoded_frames": len(features),
        "missing_box_frames": sorted(needed - features.keys()),
        "logical_windows": sum(len(sample_windows) for sample_windows in views.values()),
        "unique_windows": len(unique),
        "decoded_windows": len(logits),
        "missing_windows": len(unique) - len(logits),
    }
