"""Single-pass experimental outbound baseball evidence from grayscale frames."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor, hypot, isfinite, pi

import cv2
import numpy as np


MAX_CANDIDATES = 32
WRIST_AGE_SECONDS = Fraction(12, 100)
TRACK_AGE_SECONDS = Fraction(20, 100)
LINK_AGE_SECONDS = Fraction(9, 100)


@dataclass(frozen=True)
class _Point:
    frame: int
    x: float
    y: float


@dataclass(frozen=True)
class _Wrist:
    frame: int
    side: str
    x: float
    y: float
    height: float


@dataclass(frozen=True)
class _Track:
    wrist: _Wrist
    points: tuple[_Point, ...]


def _height(box):
    if box is not None and all(isfinite(value) for value in box):
        if box[2] > box[0] and box[3] > box[1]:
            return box[3] - box[1]
    return None


def _radial(point, wrist):
    return hypot(point.x - wrist.x, point.y - wrist.y)


def _add_wrists(recent, positions, height, index, shape):
    if height is None:
        return False
    added = False
    for side, (x, y) in positions.items():
        if side in ("LEFT", "RIGHT") and 0 <= x < shape[1] and 0 <= y < shape[0]:
            recent.append(_Wrist(index, side, x, y, height))
            added = True
    return added


def _blobs(gray, previous, regions, height, index):
    if not regions or height is None:
        return []
    x0 = max(0, floor(min(x - r for x, _, r in regions)))
    y0 = max(0, floor(min(y - r for _, y, r in regions)))
    x1 = min(gray.shape[1], ceil(max(x + r for x, _, r in regions)) + 1)
    y1 = min(gray.shape[0], ceil(max(y + r for _, y, r in regions)) + 1)
    window = np.s_[y0:y1, x0:x1]
    delta = cv2.subtract(gray[window], previous[window])
    _, mask = cv2.threshold(delta, 15, 255, cv2.THRESH_BINARY)
    _, component_labels, stats, centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
    del component_labels
    w = stats[:, cv2.CC_STAT_WIDTH]
    h = stats[:, cv2.CC_STAT_HEIGHT]
    area = stats[:, cv2.CC_STAT_AREA]
    min_area = pi * (max(2, 0.006 * height) / 2) ** 2
    max_area = pi * (0.065 * height / 2) ** 2
    eligible = (area >= min_area) & (area <= max_area) & (np.maximum(w, h) <= 3 * np.minimum(w, h))
    eligible[0] = False
    points = []
    for local_x, local_y in centers[eligible]:
        x, y = float(local_x + x0), float(local_y + y0)
        if any((x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2 for cx, cy, radius in regions):
            points.append(_Point(index, x, y))
            if len(points) > MAX_CANDIDATES:
                break
    return points


def _can_link(a, b, height, link_age):
    return (0 < b.frame - a.frame <= link_age
            and hypot(b.x - a.x, b.y - a.y) <= 0.45 * height)


def _incoming(history, first, wrist, link_age):
    for later in reversed(history):
        if first.frame - later.frame > link_age:
            break
        later_distance = _radial(later, wrist)
        if not _can_link(later, first, wrist.height, link_age):
            continue
        if any(_radial(earlier, wrist) > max(later_distance, 0.15 * wrist.height)
               and _can_link(earlier, later, wrist.height, link_age) for earlier in history):
            return True
    return False


def _advance(active, points, wrists, history, link_age):
    continued = set()
    next_tracks = []
    for track in active:
        wrist = track.wrist
        tail = track.points[-1]
        matches = [p for p in points if _can_link(tail, p, wrist.height, link_age)
                   and _radial(p, wrist) > _radial(tail, wrist)]
        if matches:
            for point in matches:
                next_tracks.append(_Track(wrist, (*track.points, point)))
                continued.add((wrist.side, point))
            if len(next_tracks) > MAX_CANDIDATES:
                return next_tracks
        else:
            next_tracks.append(track)
    for point in points:
        for side in ("LEFT", "RIGHT"):
            if (side, point) in continued:
                continue
            nearby = [w for w in wrists if w.side == side and _radial(point, w) <= 0.15 * w.height]
            if nearby:
                wrist = min(nearby, key=lambda w: (_radial(point, w), w.frame))
                if not _incoming(history, point, wrist, link_age):
                    next_tracks.append(_Track(wrist, (point,)))
                    if len(next_tracks) > MAX_CANDIDATES:
                        return next_tracks
    return next_tracks


def _qualifies(track):
    if len(track.points) < 3:
        return False
    first, last = track.points[0], track.points[-1]
    return _radial(last, track.wrist) - _radial(first, track.wrist) >= 0.04 * track.wrist.height


def _record_track(completed, track):
    shared = [i for i, other in enumerate(completed)
              if len(set(track.points).intersection(other.points)) >= 2]
    if not shared:
        completed.append(track)
        return
    alternatives = [track, *(completed[i] for i in shared)]
    representative = min(alternatives, key=lambda row: (row.points[0].frame, -len(row.points)))
    for i in reversed(shared):
        del completed[i]
    completed.append(representative)


def detect(frames, fps):
    """Scan independently indexed (gray, selected bbox, observed wrists) tuples."""
    fps = Fraction(fps)
    if fps <= 0:
        raise ValueError("fps must be positive")
    wrist_age = floor(WRIST_AGE_SECONDS * fps)
    track_age = floor(TRACK_AGE_SECONDS * fps)
    link_age = floor(LINK_AGE_SECONDS * fps)
    recent_wrists = deque()
    history = deque()
    active, completed = [], []
    previous = None
    scanned = duplicates = missing_wrists = 0
    overflow = None
    overflow_frame = None
    for index, (gray, box, wrists) in enumerate(frames):
        scanned += 1
        if gray.ndim != 2 or gray.dtype != np.uint8 or (previous is not None and gray.shape != previous.shape):
            raise ValueError("expected same-size uint8 grayscale frames")
        height = _height(box)
        if not _add_wrists(recent_wrists, wrists, height, index, gray.shape):
            missing_wrists += 1
        while recent_wrists and index - recent_wrists[0].frame > wrist_age:
            recent_wrists.popleft()
        if overflow is not None:
            continue
        if previous is None:
            previous = gray
            continue
        if cv2.norm(gray, previous, cv2.NORM_INF) == 0:
            duplicates += 1
            continue
        active = [track for track in active if index - track.points[0].frame <= track_age
                  and index - track.points[-1].frame <= link_age]
        regions = [(w.x, w.y, 0.50 * w.height) for w in recent_wrists]
        regions.extend((track.wrist.x, track.wrist.y, 1.25 * track.wrist.height) for track in active)
        points = _blobs(gray, previous, regions, height, index)
        previous = gray
        if len(points) > MAX_CANDIDATES:
            overflow = "too_many_blob_candidates"
            overflow_frame = index
            continue
        while history and index - history[0].frame > track_age:
            history.popleft()
        active = _advance(active, points, recent_wrists, history, link_age)
        history.extend(points)
        if len(active) > MAX_CANDIDATES:
            overflow = "too_many_live_tracks"
            overflow_frame = index
            continue
        for track in active:
            if track.points[-1].frame == index and _qualifies(track):
                _record_track(completed, track)
                if len(completed) > MAX_CANDIDATES:
                    overflow = "too_many_outbound_tracks"
                    overflow_frame = index
                    break
    result = {"status": "unknown", "reason_codes": [], "first_visible_frame": None,
              "track_frames": [], "track_xy_px": [], "processed_frames": scanned,
              "duplicate_frames": duplicates, "missing_wrist_frames": missing_wrists}
    if overflow is not None:
        result["reason_codes"] = [overflow]
        result["first_overflow_frame"] = overflow_frame
    elif len(completed) > 1:
        result["reason_codes"] = ["ambiguous_outbound_tracks"]
    elif completed:
        track = completed[0]
        result.update(status="outbound", first_visible_frame=track.points[0].frame,
                      track_frames=[p.frame for p in track.points],
                      track_xy_px=[[p.x, p.y] for p in track.points])
    elif missing_wrists == scanned:
        result["reason_codes"] = ["missing_wrist"]
    else:
        result["reason_codes"] = ["no_outbound_track"]
    return result
