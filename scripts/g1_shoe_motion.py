"""Background-relative image motion for the bounded G1 shoe trial."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import math
from pathlib import Path
from typing import Callable

import cv2
import numpy as np


SIDES = ("LEFT", "RIGHT")
TORSO_POINTS = ("LEFT_SHOULDER", "RIGHT_SHOULDER", "LEFT_HIP", "RIGHT_HIP")
LK_OPTIONS = {
    "winSize": (15, 15), "maxLevel": 2,
    "criteria": (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 20, 0.03),
}


@dataclass(frozen=True)
class FrameGeometry:
    ankles: tuple[tuple[float, float] | None, tuple[float, float] | None]
    torso: float | None
    person_box: tuple[float, float, float, float] | None


def frame_geometry(row: dict) -> FrameGeometry:
    width, height = row["image_size"]["width"], row["image_size"]["height"]
    points = {}
    for point in row["landmarks"]:
        if point["coordinate_state"] != "model_observed":
            continue
        x, y = point["x_px"], point["y_px"]
        if x is not None and y is not None and 0 <= x < width and 0 <= y < height:
            points[point["name"]] = (x, y)
    torso = None
    if all(name in points for name in TORSO_POINTS):
        a, b, c, d = (points[name] for name in TORSO_POINTS)
        length = math.hypot((a[0] + b[0] - c[0] - d[0]) / 2, (a[1] + b[1] - c[1] - d[1]) / 2)
        if length > 0:
            torso = length
    box = row["model_selection"].get("person_box_selection", {}).get("selected_bbox_xyxy_px")
    if box is None:
        box = row["input_geometry"].get("sdk_geometry", {}).get("person_bbox_xyxy_px")
    if (box is None or len(box) != 4 or not all(math.isfinite(value) for value in box)
            or not (box[0] < box[2] and box[1] < box[3])):
        box = None
    return FrameGeometry((points.get("LEFT_ANKLE"), points.get("RIGHT_ANKLE")),
                         torso, tuple(box) if box is not None else None)


def _rectangle(center, radius, width, height):
    x, y = center
    return (max(0, math.floor(x - radius)), max(0, math.floor(y - radius)),
            min(width, math.ceil(x + radius) + 1), min(height, math.ceil(y + radius) + 1))


def _corners(image, rectangle, limit, mask=None):
    x0, y0, x1, y1 = rectangle
    if min(x1 - x0, y1 - y0) < 3:
        return np.empty((0, 2), dtype=np.float32)
    found = cv2.goodFeaturesToTrack(image[y0:y1, x0:x1], maxCorners=limit,
                                    qualityLevel=0.01, minDistance=3, blockSize=3, mask=mask)
    if found is None:
        return np.empty((0, 2), dtype=np.float32)
    return found.reshape(-1, 2) + np.asarray((x0, y0), dtype=np.float32)


def _inside_box(points, box):
    x0, y0, x1, y1 = box
    return ((x0 <= points[:, 0]) & (points[:, 0] < x1)
            & (y0 <= points[:, 1]) & (points[:, 1] < y1))


def _background(image, ankle, radius, boxes):
    height, width = image.shape
    area = _rectangle(ankle, radius, width, height)
    x0, y0, x1, y1 = area
    y, x = np.ogrid[y0:y1, x0:x1]
    mask = ((x - ankle[0]) ** 2 + (y - ankle[1]) ** 2 <= radius ** 2).astype(np.uint8)
    for left, top, right, bottom in boxes:
        start_x, end_x = max(x0, math.ceil(left)), min(x1, math.ceil(right))
        start_y, end_y = max(y0, math.ceil(top)), min(y1, math.ceil(bottom))
        if start_x < end_x and start_y < end_y:
            mask[start_y - y0:end_y - y0, start_x - x0:end_x - x0] = 0
    return _corners(image, area, 32, mask)


def _round_trip(before, after, points):
    """Return verified correspondent pixels with indices into the input array."""
    x0 = max(0, math.floor(points[:, 0].min()) - 32)
    y0 = max(0, math.floor(points[:, 1].min()) - 32)
    x1 = min(before.shape[1], math.ceil(points[:, 0].max()) + 33)
    y1 = min(before.shape[0], math.ceil(points[:, 1].max()) + 33)
    origin = np.asarray((x0, y0), dtype=np.float32)
    first = points - origin
    before_crop, after_crop = before[y0:y1, x0:x1], after[y0:y1, x0:x1]
    forward, status, _ = cv2.calcOpticalFlowPyrLK(before_crop, after_crop, first, None, **LK_OPTIONS)
    if forward is None or status is None:
        return np.empty((0,), dtype=int), np.empty((0, 2), dtype=np.float32)
    forward = forward.reshape(-1, 2)
    good = status.ravel().astype(bool) & np.isfinite(forward).all(axis=1)
    good &= _inside_box(forward, (0, 0, x1 - x0, y1 - y0))
    indices = np.flatnonzero(good)
    if not len(indices):
        return indices, forward[indices]
    forward = forward[indices]
    back, status, _ = cv2.calcOpticalFlowPyrLK(after_crop, before_crop, forward, None, **LK_OPTIONS)
    if back is None or status is None:
        return indices[:0], forward[:0]
    back = back.reshape(-1, 2)
    keep = status.ravel().astype(bool) & (np.linalg.norm(back - first[indices], axis=1) <= 1)
    return indices[keep], forward[keep] + origin


def _ankle_speed(before, after, ankle_before, ankle_after, torso, boxes, fps):
    if ankle_before is None or ankle_after is None:
        return None, "ankle_unavailable"
    height, width = before.shape
    radius = torso * 0.10
    shoe = _corners(before, _rectangle(ankle_before, radius, width, height), 16)
    shoe = shoe[(np.abs(shoe - ankle_before) <= radius).all(axis=1)]
    if len(shoe) < 4:
        return None, "insufficient_shoe_corners"
    background = _background(before, ankle_before, torso * 1.5, boxes)
    if len(background) < 8:
        return None, "insufficient_background_corners"

    points = np.concatenate((shoe, background))
    indices, next_points = _round_trip(before, after, points)
    is_shoe = indices < len(shoe)
    shoe_ok = is_shoe & (np.abs(next_points - ankle_after) <= radius).all(axis=1)
    background_ok = ~is_shoe & ~_inside_box(next_points, boxes[0]) & ~_inside_box(next_points, boxes[1])
    if np.count_nonzero(shoe_ok) < 4:
        return None, "insufficient_verified_shoe_tracks"
    if np.count_nonzero(background_ok) < 8:
        return None, "insufficient_verified_background_tracks"
    displacement = next_points - points[indices]
    shoe_delta = np.median(displacement[shoe_ok], axis=0)
    background_delta = np.median(displacement[background_ok], axis=0)
    return float(np.linalg.norm(shoe_delta - background_delta) * float(fps) / torso), "tracked"


def pair_speed(before, after, earlier: FrameGeometry, later: FrameGeometry, fps: Fraction):
    """Use only this pair. Missing image evidence never becomes zero motion."""
    if earlier.torso is None or later.torso is None:
        return (None, None), ("torso_unavailable",) * 2
    if earlier.person_box is None or later.person_box is None:
        return (None, None), ("background_mask_unavailable",) * 2
    torso = (earlier.torso + later.torso) / 2
    boxes = (earlier.person_box, later.person_box)
    left, right = (_ankle_speed(before, after, a, b, torso, boxes, fps)
                   for a, b in zip(earlier.ankles, later.ankles, strict=True))
    return (left[0], right[0]), (left[1], right[1])


def extract_speed_rows(video: Path, frames: list[dict], fps: Fraction, *, checkpoint: Callable[[], None]):
    """Decode each source frame once, retaining only adjacent grayscale images."""
    if not frames or fps <= 0:
        raise ValueError("Expected a nonempty source timeline and a positive frame rate")
    cv2.setNumThreads(1)
    cap = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    speeds, reasons = [(None, None)], [["no_previous_frame"] * 2]
    before = earlier = None
    source = frames[0]["source_video_sha256"]
    try:
        if not cap.isOpened() or int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) != len(frames):
            raise ValueError("Video decode count differs from saved source timeline")
        for index, row in enumerate(frames):
            checkpoint()
            ok, bgr = cap.read()
            if (not ok or int(cap.get(cv2.CAP_PROP_POS_FRAMES)) != index + 1
                    or row["frame_index"] != index or row["source_video_sha256"] != source
                    or hashlib.sha256(bgr).hexdigest() != row["decoded_bgr_sha256"]):
                raise ValueError(f"Decoded source frame does not match saved pose evidence at {index}")
            after = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            del bgr
            later = frame_geometry(row)
            if before is not None:
                row_speed, row_reasons = pair_speed(before, after, earlier, later, fps)
                speeds.append(row_speed)
                reasons.append(list(row_reasons))
            before, earlier = after, later
        checkpoint()
    finally:
        cap.release()
    return speeds, {
        "decoded_frames": len(frames), "evaluated_pairs": len(frames) - 1,
        "reasons_by_frame": reasons,
        "tracked_pairs_by_side": {side: sum(row[i] is not None for row in speeds) for i, side in enumerate(SIDES)},
        "both_tracked_pairs": sum(left is not None and right is not None for left, right in speeds),
    }
