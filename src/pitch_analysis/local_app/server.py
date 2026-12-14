"""Loopback-only MP4 analysis and evidence application."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import re
import threading
import time
from urllib.parse import parse_qs, quote, unquote, urlsplit
import uuid
import webbrowser

from ..analysis.native_reference_release import FixedReferenceReuse
from ..analysis.pinned_reference_reuse import PinnedReferenceReuse
from ..native_pose_io import BoundReader, read_json, reference, write_json
from ..query.comparison import run_query_with_distances
from ..query.preparation import _snapshot
from ..query.result_contract import matching_result_contract, read_result_contract, result_contract
from .comparison_evidence import closest_alignment, reference_timeline, template_alignment
from .angle_evidence import build_angle_evidence
from .skeleton_overlay import build_skeleton_overlay
from .template_angle_ranges import build_template_angle_ranges
from .template_differences import build_template_differences


_ID = re.compile(r"[a-f0-9]{32}\Z")
_ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
           "/app.js": ("app.js", "text/javascript; charset=utf-8"),
           "/aligned-comparison.js": ("aligned-comparison.js", "text/javascript; charset=utf-8"),
           "/template-differences.js": ("template-differences.js", "text/javascript; charset=utf-8"),
           "/similarity-bars.js": ("similarity-bars.js", "text/javascript; charset=utf-8"),
           "/moment-suggestions.js": ("moment-suggestions.js", "text/javascript; charset=utf-8"),
           "/ghost-overlay.js": ("ghost-overlay.js", "text/javascript; charset=utf-8"),
           "/heat-strip.js": ("heat-strip.js", "text/javascript; charset=utf-8"),
           "/sync-playback.js": ("sync-playback.js", "text/javascript; charset=utf-8"),
           "/native-motion-viewer.js": ("../review_assets/native_motion_viewer.js", "text/javascript; charset=utf-8"),
           "/style.css": ("style.css", "text/css; charset=utf-8")}


def _inside(root, path):
    path = (root / path).resolve(strict=True)
    if not path.is_relative_to(root / "analysis_results"):
        raise ValueError("Application evidence must stay inside project analysis_results")
    return path


def _bound_json(root, ref):
    return BoundReader(root, [ref]).json(ref)


def _angle_frames(path, *, source_sha, pitch_id, frame_count, fps_fraction):
    """Read saved original-frame XY; never resample or run a pose backend."""
    fps = Fraction(fps_fraction)
    if fps <= 0 or type(frame_count) is not int or frame_count <= 0:
        raise ValueError("Angles require a positive bound source timeline")
    frames, image_size, backend = [], None, None
    with path.open(encoding="utf-8-sig") as stream:
        for index, line in enumerate(stream):
            frame = json.loads(line)
            if not isinstance(frame, dict):
                raise ValueError("Angle coordinates require native frame objects")
            stamp = frame.get("timestamp_ms")
            size = frame.get("image_size")
            if (index >= frame_count or type(frame.get("frame_index")) is not int
                    or frame["frame_index"] != index or frame.get("source_video_sha256") != source_sha
                    or frame.get("pitch_id") != pitch_id or frame.get("topology") != "coco_17"
                    or frame.get("coordinate_space") != "original_image_pixels_xy"
                    or type(stamp) not in (int, float) or not math.isfinite(stamp)
                    or abs(Fraction(str(stamp)) - Fraction(index * 1000, 1) / fps) >= 1
                    or not isinstance(size, dict) or set(size) != {"width", "height"}
                    or any(type(size[k]) is not int or size[k] <= 0 for k in size)
                    or image_size is not None and size != image_size
                    or not isinstance(frame.get("backend"), str) or not frame["backend"]
                    or backend is not None and frame["backend"] != backend):
                raise ValueError("Angle coordinates do not match the bound original source")
            image_size, backend = size, frame["backend"]
            frames.append(frame)
    if len(frames) != frame_count:
        raise ValueError("Angle coordinates must retain every original frame")
    return frames


def _refused_query_side(query):
    if (query.get("schema_version") == "automatic-query-job-v1"
            and query.get("status") == "insufficient_evidence"
            and query.get("throwing_side") in ("LEFT", "RIGHT")):
        return query["throwing_side"]
    return None


def _source_timeline(technical, source_ref):
    video = technical["video"]
    timebase = technical["timebase"]
    verified = technical["timeline"]
    if not all(isinstance(value, dict) for value in (video, timebase, verified)):
        return None
    count = video["frame_count"]
    fps = Fraction(timebase["fps_fraction"])
    # Browser seek time is relative to the media timeline. The original frame
    # label is still based on frame_index / fps_fraction.
    start = float(Fraction(str(verified["first_native_pts_ms"])) / 1000
                  - Fraction(video["native_format"]["start_time"]))
    if (technical.get("schema_version") != "automatic-query-technical-v1"
            or technical.get("status") != "ready_for_detection"
            or technical["source"]["sha256"] != source_ref["sha256"]
            or timebase.get("frame_index_base") != 0
            or type(count) is not int or count < 1 or fps <= 0
            or any(verified.get(key) != count for key in
                   ("checked_frame_count", "native_pts_count", "decoded_frame_count"))
            or not 0 <= verified["max_abs_deviation_ms"] < 1
            or not math.isfinite(start) or start < 0):
        return None
    return {"fps_fraction": f"{fps.numerator}/{fps.denominator}", "frame_count": count,
            "source_start_seconds": start, "overlay_start_seconds": None}


class JobManager:
    def __init__(self, root, release_path, runner=None, *, qualification_path=None, qualification_sha256=None,
                 detector_threads=1):
        if type(detector_threads) is not int or detector_threads not in (1, 4):
            raise ValueError("detector_threads must be 1 or 4")
        if detector_threads != 1 and runner is not None:
            raise ValueError("Four-thread detection requires the default local analysis runner")
        if (qualification_path is None) != (qualification_sha256 is None):
            raise ValueError("--reference-qualification and --reference-qualification-sha256 are required together")
        if qualification_path is not None and runner is not None:
            raise ValueError("Pinned reference reuse requires the default local analysis runner")
        self.root = Path(root).resolve(strict=True)
        self.release_path = _inside(self.root, Path(release_path))
        self.release_ref = reference(self.root, self.release_path)
        release = read_json(self.release_path)
        if (release.get("schema_version") != "native-reference-release-v1"
                or release.get("status") != "qualified_reference_catalog"
                or release.get("formal_release") is not True
                or release.get("product_release_approved") is not False
                or not isinstance(release.get("release_version"), str)
                or not isinstance(release.get("roster"), list)
                or not release.get("closure_refs")):
            raise ValueError("A fixed, qualified local reference catalog is required")
        reader = BoundReader(self.root, [self.release_ref, *release["closure_refs"]])
        for ref in [self.release_ref, *release["closure_refs"]]:
            reader.path(ref)
        self.reference_catalog = release
        self.reference_timelines = {}
        self.angle_evidence_cache = {}
        self.template_cache = {}
        if runner is None:
            if qualification_path is None:
                reference_reuse = FixedReferenceReuse(self.root, self.release_ref, release)
            else:
                reference_reuse = PinnedReferenceReuse(
                    self.root, self.release_ref, release, qualification_path, qualification_sha256,
                )
            options = {"detector_threads": detector_threads} if detector_threads != 1 else {}
            runner = partial(run_query_with_distances, reference_reuse=reference_reuse, **options)
        self.runner = runner
        self.detector_threads = detector_threads
        self.version, self.roster = release["release_version"], release["roster"]
        self.base = self.root / "analysis_results/local_app/jobs"
        if self.base.resolve() != self.base:
            raise ValueError("Local application output cannot use linked directories")
        self.base.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pitch-local")
        self.jobs, self.active = {}, None
        # Restore display records only. Never resubmit interrupted inference.
        for folder in self.base.iterdir():
            if _ID.fullmatch(folder.name) and folder.is_dir() and not folder.is_symlink():
                path = folder / "ui_job.json"
                if not path.is_file() or folder.resolve() != folder:
                    continue
                item = read_json(path)
                if item.get("job_id") != folder.name or item.get("reference_ref") != self.release_ref:
                    continue
                if item.get("status") in {"queued", "running"}:
                    item.update(status="failed", stage="interrupted", error={"message": "應用程式上次在工作完成前結束。"},
                                reason_codes=["application_interrupted"])
                    _snapshot(path, item)
                self.jobs[folder.name] = item

    def config(self):
        return {"reference_version": self.version, "reference_sha256": self.release_ref["sha256"],
                "detector_threads": self.detector_threads,
                "result_contract": result_contract(),
                "roster": deepcopy(self.roster),
                "limitations": ["請提供準備到收尾完整的單球；系統未確認完整性，截短影片仍可能產生距離。",
                                "比較有效性與整批處理速度尚未通過驗收，產品排名保持關閉。",
                                "工程距離不是相似度百分比，關節逐點可靠性仍未知。"],
                "demo_jobs": self._demo_jobs()}

    def _demo_jobs(self):
        """Readable names for the saved jobs used on stage; a missing or malformed file lists none."""
        try:
            value = read_json(self.root / "config/local_app/demo_jobs.json")
        except (OSError, ValueError, TypeError):
            return []
        if not isinstance(value, dict) or value.get("schema_version") != "local-app-demo-jobs-v1":
            return []
        jobs = value.get("jobs") if isinstance(value.get("jobs"), list) else []
        return [{"job_id": job["job_id"], "label": job["label"].strip()} for job in jobs
                if isinstance(job, dict) and isinstance(job.get("job_id"), str) and _ID.fullmatch(job["job_id"])
                and isinstance(job.get("label"), str) and job["label"].strip()]

    def _ball_distance_ranges(self, item, reader):
        """Per same-side pitcher, min..max of each aligned reference ball's distance; display only."""
        try:
            comparison_ref = next(ref for ref in item["result_refs"] if ref["path"].endswith("/comparison.json"))
            comparison = reader.json(comparison_ref)
            if (comparison.get("schema_version") != "native-similarity-comparison-v1"
                    or comparison.get("reference_release_ref") != self.release_ref
                    or comparison.get("bank_version") != self.version):
                return {}
            side = comparison.get("query_throwing_side")
            found = {}
            for clip in comparison.get("reference_comparisons") or []:
                alignment = clip.get("alignment") or {}
                distance = alignment.get("distance")
                if (clip.get("status") == "compared" and clip.get("throwing_side") == side
                        and alignment.get("status") == "aligned" and isinstance(distance, (int, float))
                        and not isinstance(distance, bool) and math.isfinite(distance)):
                    found.setdefault(clip["pitcher_id"], []).append(float(distance))
            return {pitcher: {"low_distance": min(values), "high_distance": max(values), "ball_count": len(values)}
                    for pitcher, values in found.items()}
        except (StopIteration, KeyError, TypeError, ValueError, OSError, AttributeError):
            return {}

    def _save(self, item):
        _snapshot(self.base / item["job_id"] / "ui_job.json", item)

    def _save_and_release(self, item):
        """Keep a display-state write failure from retaining the worker slot."""
        try:
            self._save(item)
        except OSError as exc:
            previous_error = item.get("error")
            item.update(status="failed", stage="state_save_failed",
                        reason_codes=list(dict.fromkeys([*item.get("reason_codes", []), "local_state_save_failed"])),
                        error={"message": "無法儲存工作狀態；目前可用的輸出已保留。",
                               "storage_error": str(exc), "previous_error": previous_error})
        finally:
            if self.active == item["job_id"]:
                self.active = None

    def _new(self, filename, *, saved=False):
        jobid = uuid.uuid4().hex
        (self.base / jobid).mkdir(exist_ok=False)
        item = {"schema_version": "local-analysis-job-v1", "job_id": jobid, "filename": filename,
                "status": "queued", "stage": "upload", "reason_codes": [], "error": None,
                "created_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": 0,
                "reference_ref": deepcopy(self.release_ref), "from_saved_result": saved,
                "detector_threads": None if saved else self.detector_threads,
                "result": None, "media_refs": {}, "result_refs": []}
        self.jobs[jobid] = item
        self._save(item)
        return item

    def submit(self, filename, stream, length):
        if (not isinstance(filename, str) or not filename or any(c in filename for c in '/\\')
                or any(ord(c) < 32 for c in filename) or filename in {".", ".."}):
            raise ValueError("請提供有效的影片檔名。")
        if Path(filename).suffix.lower() != ".mp4":
            raise TypeError("請選擇單球 MP4 影片。")
        if type(length) is not int or length <= 0:
            raise ValueError("影片檔案不可為空。")
        with self.lock:
            if self.active is not None:
                raise BlockingIOError("目前已有工作正在處理，請等待完成。")
            item = self._new(filename)
            self.active = item["job_id"]
        try:
            upload = self.base / item["job_id"] / "upload.mp4"
            remaining = length
            with upload.open("xb") as target:
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError("影片傳輸未完成，請重新選檔。")
                    target.write(chunk)
                    remaining -= len(chunk)
            with self.lock:
                item["media_refs"]["source"] = reference(self.root, upload)
                item["stage"] = "queued"
                self._save(item)
            self.executor.submit(self._run, item["job_id"], upload)
            return self.get(item["job_id"])
        except Exception as exc:
            with self.lock:
                item.update(status="failed", stage="upload_failed", reason_codes=["upload_failed"],
                            error={"message": str(exc)})
                self._save_and_release(item)
            raise

    def _evidence(self, item, query_ref):
        item["result_refs"].append(query_ref)
        query = _bound_json(self.root, query_ref)
        prep_ref, pose_ref = query.get("preparation_ref"), query.get("pose_ref")
        if prep_ref:
            item["result_refs"].append(prep_ref)
            prep = _bound_json(self.root, prep_ref)
            if prep.get("source_ref"):
                item["media_refs"]["source"] = prep["source_ref"]
        if pose_ref:
            item["result_refs"].append(pose_ref)
            pose = _bound_json(self.root, pose_ref)
            if pose.get("overlay_ref"):
                item["media_refs"]["overlay"] = pose["overlay_ref"]
        return query

    def _review_timeline(self, item, reader):
        media_refs = item["media_refs"]
        source_ref = media_refs.get("source")
        if not source_ref:
            return None
        prep_ref = next((ref for ref in item["result_refs"]
                         if ref["path"].endswith("/preparation/job.json")), None)
        if prep_ref is None:
            return None
        try:
            prep = reader.json(prep_ref)
            if prep.get("source_ref") != source_ref:
                return None
            timeline = _source_timeline(_bound_json(self.root, prep["technical_ref"]), source_ref)
        except (KeyError, TypeError, ValueError, OSError, ArithmeticError):
            return None

        overlay_ref = media_refs.get("overlay")
        if timeline is None or overlay_ref is None:
            return timeline
        pose_ref = next((ref for ref in item["result_refs"]
                         if ref["path"].endswith("/pose/job.json")), None)
        if pose_ref is None:
            return timeline
        try:
            pose = reader.json(pose_ref)
            manifest = _bound_json(self.root, pose["native_manifest_ref"])
            video = manifest["video"]
            timebase = manifest["timebase"]
            query_id = prep.get("query_id")
            # The successful automatic pose writer only binds overlay_ref once
            # all rendered frames and their zero-based timestamps are verified.
            if (pose.get("schema_version") == "automatic-query-pose-job-v1"
                    and pose.get("status") == "native_pose_prepared"
                    and pose.get("overlay_ref") == overlay_ref and pose.get("preparation_ref") == prep_ref
                    and manifest.get("schema_version") == "automatic-query-native-v1"
                    and isinstance(query_id, str) and query_id
                    and manifest.get("query_id") == pose.get("query_id") == query_id
                    and isinstance(video, dict) and isinstance(timebase, dict)
                    and all(video.get(key) == value for key, value in source_ref.items())
                    and video.get("frame_count") == timeline["frame_count"]
                    and Fraction(timebase["fps_fraction"]) == Fraction(timeline["fps_fraction"])
                    and timebase.get("frame_index_base") == 0):
                timeline["overlay_start_seconds"] = 0
        except (KeyError, TypeError, ValueError, OSError, ArithmeticError):
            pass
        return timeline

    def _query_points(self, item, reader, query_timeline):
        """(query keypoints ref, manifest, query video ref) after the saved pose checks, or None."""
        pose_ref = next(ref for ref in item["result_refs"] if ref["path"].endswith("/pose/job.json"))
        pose = reader.json(pose_ref)
        manifest = _bound_json(self.root, pose["native_manifest_ref"])
        query_ref = pose["native_keypoints_ref"]
        query_video = item["media_refs"]["source"]
        if (pose.get("schema_version") != "automatic-query-pose-job-v1"
                or pose.get("status") != "native_pose_prepared"
                or manifest.get("schema_version") != "automatic-query-native-v1"
                or manifest.get("native_keypoints_ref") != query_ref
                or not isinstance(manifest.get("pitch_id"), str) or not manifest["pitch_id"]
                or manifest.get("query_id") != pose.get("query_id")
                or manifest["video"].get("frame_count") != query_timeline["frame_count"]
                or any(manifest["video"].get(k) != v for k, v in query_video.items())
                or manifest["timebase"].get("frame_index_base") != 0
                or Fraction(manifest["timebase"]["fps_fraction"]) != Fraction(query_timeline["fps_fraction"])):
            return None
        return query_ref, manifest, query_video

    def _paired_angles(self, item, reader, record, pairs, query_timeline):
        """Attach display-only angles from SHA-bound saved raw coordinates."""
        try:
            checked = self._query_points(item, reader, query_timeline)
            reference_ref = record["source_binding"]["source_refs"]["native_keypoints_ref"]
            if checked is None or reference_ref not in self.reference_catalog["closure_refs"]:
                return None
            query_ref, manifest, query_video = checked
            bound = BoundReader(self.root, [query_ref, reference_ref])
            query_path, reference_path = bound.path(query_ref), bound.path(reference_ref)
            key = (query_ref["path"], query_ref["sha256"], reference_ref["path"], reference_ref["sha256"],
                   query_video["sha256"], manifest["pitch_id"], record["source_video_sha256"], record["pitch_id"],
                   record["throwing_side"], query_timeline["frame_count"], query_timeline["fps_fraction"],
                   record["frame_count"], record["fps_fraction"], tuple(map(tuple, pairs)))
            if key not in self.angle_evidence_cache:
                query_frames = _angle_frames(query_path, source_sha=query_video["sha256"],
                                             pitch_id=manifest["pitch_id"], frame_count=query_timeline["frame_count"],
                                             fps_fraction=query_timeline["fps_fraction"])
                reference_frames = _angle_frames(reference_path, source_sha=record["source_video_sha256"],
                                                 pitch_id=record["pitch_id"], frame_count=record["frame_count"],
                                                 fps_fraction=record["fps_fraction"])
                evidence = build_angle_evidence(query_frames, reference_frames, pairs, record["throwing_side"])
                evidence["source_refs"] = {"query_keypoints": query_ref, "reference_keypoints": reference_ref}
                evidence["skeleton_overlay"] = build_skeleton_overlay(query_frames, reference_frames, pairs)
                # Recheck before publishing, including cached raw source identity.
                bound.path(query_ref)
                bound.path(reference_ref)
                self.angle_evidence_cache[key] = evidence
            return deepcopy(self.angle_evidence_cache[key])
        except (StopIteration, KeyError, TypeError, ValueError, OSError, ArithmeticError):
            return None

    def _saved_comparison(self, item, reader, query_timeline):
        """The bound saved comparison for display evidence, or None."""
        if not query_timeline or item["result"]["pipeline_status"] != "initial_distances_prepared":
            return None
        comparison_ref = next(ref for ref in item["result_refs"] if ref["path"].endswith("/comparison.json"))
        comparison = reader.json(comparison_ref)
        if (comparison.get("schema_version") != "native-similarity-comparison-v1"
                or comparison.get("reference_release_ref") != self.release_ref
                or comparison.get("bank_version") != self.version):
            return None
        return comparison

    def _attach_clips(self, item, payload, video_ref, record, query_timeline, media_query=""):
        """Add both video clocks to payload; return the bound reference MP4 path or None."""
        path = BoundReader(self.root, [video_ref]).path(video_ref)
        if path.suffix.lower() != ".mp4":
            return None
        sha = video_ref["sha256"]
        if sha not in self.reference_timelines:
            self.reference_timelines[sha] = reference_timeline(path, record["frame_count"], record["fps_fraction"])
        reference_clock = self.reference_timelines[sha]
        if not reference_clock:
            return None
        for key, timeline in (("query", query_timeline), ("reference", reference_clock)):
            kind = "source" if key == "query" else "reference"
            payload[key] = {"url": f"/media/{item['job_id']}/{kind}.mp4" + (media_query if key == "reference" else ""),
                            "fps_fraction": timeline["fps_fraction"], "frame_count": timeline["frame_count"],
                            "start_seconds": timeline["source_start_seconds"]}
        return path

    def _template_comparison(self, item, reader, query_timeline, pitcher_id, *, include_differences=True):
        """((payload, reference path) or None, template_differences) for a user-chosen pitcher."""
        def unavailable(reason):
            return {"schema_version": "template-differences-v1", "status": "unavailable",
                    "pitcher_id": pitcher_id, "reason": reason}
        try:
            comparison = self._saved_comparison(item, reader, query_timeline)
            if comparison is None:
                return None, unavailable("evidence_mismatch")
            found, reason = template_alignment(comparison, self.reference_catalog,
                                               item["media_refs"]["source"]["sha256"], query_timeline, pitcher_id)
            if found is None:
                return None, unavailable(reason)
            payload = found["payload"]
            path = self._attach_clips(item, payload, found["video_ref"], found["record"], query_timeline,
                                      "?template=" + quote(pitcher_id, safe=""))
            if path is None:
                return None, unavailable("evidence_mismatch")
            if not include_differences:
                return (payload, path), None
            payload["angle_evidence"] = self._paired_angles(item, reader, found["record"], payload["frame_pairs"],
                                                            query_timeline)
            _split_overlay(payload)
            differences, ranges = self._template_differences(item, reader, found, query_timeline) or (None, None)
            if ranges is not None:
                payload["template_angle_ranges"] = ranges
            return (payload, path), differences or unavailable("evidence_mismatch")
        except (StopIteration, KeyError, TypeError, ValueError, OSError, ArithmeticError):
            return None, unavailable("evidence_mismatch")

    def _template_differences(self, item, reader, found, query_timeline):
        """(differences, angle ranges) from SHA-bound saved coordinates of every template ball, or None."""
        try:
            checked = self._query_points(item, reader, query_timeline)
            if checked is None:
                return None
            query_ref, manifest, query_video = checked
            refs = [ball["record"]["source_binding"]["source_refs"]["native_keypoints_ref"] for ball in found["balls"]]
            if any(ref not in self.reference_catalog["closure_refs"] for ref in refs):
                return None
            bound = BoundReader(self.root, [query_ref, *refs])
            paths = [bound.path(ref) for ref in (query_ref, *refs)]
            payload = found["payload"]
            key = (query_ref["path"], query_ref["sha256"], query_video["sha256"], manifest["pitch_id"],
                   query_timeline["frame_count"], query_timeline["fps_fraction"], payload["pitcher_id"],
                   payload["pitch_id"],
                   tuple((ball["pitch_id"], ref["path"], ref["sha256"], tuple(map(tuple, ball["pairs"])))
                         for ball, ref in zip(found["balls"], refs)))
            if key not in self.template_cache:
                query_frames = _angle_frames(paths[0], source_sha=query_video["sha256"],
                                             pitch_id=manifest["pitch_id"], frame_count=query_timeline["frame_count"],
                                             fps_fraction=query_timeline["fps_fraction"])
                balls = []
                for ball, path in zip(found["balls"], paths[1:]):
                    record = ball["record"]
                    balls.append({"pitch_id": ball["pitch_id"], "pairs": ball["pairs"],
                                  "frames": _angle_frames(path, source_sha=record["source_video_sha256"],
                                                          pitch_id=record["pitch_id"], frame_count=record["frame_count"],
                                                          fps_fraction=record["fps_fraction"])})
                side = found["record"]["throwing_side"]
                result = build_template_differences(query_frames, balls, side,
                                                    pitcher_id=payload["pitcher_id"],
                                                    pitcher_name=payload["pitcher_name"],
                                                    display_pitch_id=payload["pitch_id"])
                ranges = build_template_angle_ranges(query_frames, balls, side,
                                                     [q for q, _ in payload["frame_pairs"]])
                self.template_cache[key] = (result, ranges)
            # Recheck before publishing, including cached raw source identity.
            for ref in (query_ref, *refs):
                bound.path(ref)
            return deepcopy(self.template_cache[key])
        except (KeyError, TypeError, ValueError, OSError, ArithmeticError):
            return None

    def _aligned_comparison(self, item, reader, query_timeline, *, include_angles=True):
        """Add optional review evidence without changing the saved comparison."""
        try:
            comparison = self._saved_comparison(item, reader, query_timeline)
            if comparison is None:
                return None
            source_ref = item["media_refs"]["source"]
            picked = closest_alignment(comparison, self.reference_catalog, source_ref["sha256"], query_timeline)
            if not picked:
                return None
            payload, video_ref, record = picked
            path = self._attach_clips(item, payload, video_ref, record, query_timeline)
            if path is None:
                return None
            if include_angles:
                payload["angle_evidence"] = self._paired_angles(item, reader, record, payload["frame_pairs"], query_timeline)
                _split_overlay(payload)
            return payload, path
        except (StopIteration, KeyError, TypeError, ValueError, OSError, ArithmeticError):
            return None

    def _result(self, item, distance, query_ref=None):
        comparison = None
        contract = read_result_contract(distance)
        if distance.get("comparison_ref"):
            item["result_refs"].append(distance["comparison_ref"])
            comparison = _bound_json(self.root, distance["comparison_ref"])
            if (comparison.get("bank_version") != self.version
                    or comparison.get("reference_release_ref") != self.release_ref
                    or comparison.get("product_ranking_available") is not False
                    or comparison.get("formal_acceptance") is not False
                    or comparison.get("ranking") is not None):
                raise ValueError("Saved comparison does not match the fixed development scope")
            contract = matching_result_contract(distance, comparison)
        query = self._evidence(item, query_ref) if query_ref else {}
        for ref in item["media_refs"].values():
            BoundReader(self.root, [ref]).path(ref)
        rows = {row["pitcher_id"]: row for row in (comparison or {}).get("pitchers", [])}
        side = (comparison or {}).get("query_throwing_side", distance.get("throwing_side"))
        # compare_native_query uses query_side in its public result.
        side = (comparison or {}).get("query_side", side)
        if side is None and comparison is None and distance["status"] == "insufficient_evidence":
            side = _refused_query_side(query)
        people = []
        for person in self.roster:
            row = rows.get(person["id"], {})
            people.append({"pitcher_id": person["id"], "display_name": person["display_name"],
                           "throwing_side": person["throws"], "status": row.get("status", "not_evaluated"),
                           **{key: row.get(key) for key in ("distance", "valid_reference_count", "reference_count",
                                                          "per_group_median_distances")}})
        evidence = {key + "_url": f"/media/{item['job_id']}/{key}.mp4" if key in item["media_refs"] else None
                    for key in ("source", "overlay")}
        return {"pipeline_status": distance["status"], "throwing_side": side,
                "scope": contract["scope"], "result_contract": contract,
                "reference_version": self.version, "product_ranking_available": False,
                "release_blockers": (comparison or distance).get("release_blockers", ["motion_completeness_unresolved"]),
                "numerical_coverage_status": (comparison or {}).get("numerical_coverage_status"),
                "pitchers": people, "evidence": evidence}

    def _run(self, jobid, upload):
        started = time.monotonic()
        item = self.jobs[jobid]
        try:
            with self.lock:
                item.update(status="running", stage="preparation",
                            started_at_utc=datetime.now(timezone.utc).isoformat())
                self._save(item)
            BoundReader(self.root, [self.release_ref]).path(self.release_ref)
            outer = self.runner(self.root, upload, self.release_path, self.base / jobid / "pipeline")
            with self.lock:
                prepared = deepcopy(item)
            distance = (_bound_json(self.root, outer["distance_ref"])
                        if outer.get("distance_ref") else outer)
            matching_result_contract(outer, distance)
            workflow_path = self.base / jobid / "pipeline/job.json"
            if workflow_path.is_file():
                prepared["result_refs"].append(reference(self.root, workflow_path))
            if outer.get("distance_ref"):
                prepared["result_refs"].append(outer["distance_ref"])
            result = self._result(prepared, distance, outer.get("query_ref"))
            with self.lock:
                item.update(status="failed" if outer["status"] == "failed" else "completed", stage="finished",
                            result=result, reason_codes=outer.get("reason_codes", []), error=outer.get("error"),
                            media_refs=prepared["media_refs"], result_refs=prepared["result_refs"])
        except Exception as exc:
            with self.lock:
                item.update(status="failed", stage="failed", reason_codes=["local_analysis_failed"],
                            error={"message": str(exc)})
        finally:
            with self.lock:
                item["elapsed_seconds"] = round(time.monotonic() - started, 3)
                self._save_and_release(item)

    def add_saved_result(self, directory):
        """Display already saved, bound diagnostics without resubmitting inference."""
        directory = _inside(self.root, Path(directory))
        job_ref = reference(self.root, directory / "job.json")
        distance = _bound_json(self.root, job_ref)
        if distance.get("schema_version") != "automatic-query-distance-job-v1":
            raise ValueError("Expected an existing saved query-distance job")
        query_refs = []
        for ref in distance.get("source_refs", []):
            if ref["path"].endswith("/job.json"):
                candidate = _bound_json(self.root, ref)
                if candidate.get("schema_version") == "automatic-query-job-v1":
                    query_refs.append(ref)
        if len(query_refs) != 1:
            raise ValueError("Saved result must bind exactly one automatic query")
        with self.lock:
            item = self._new(directory.name, saved=True)
            item["result_refs"].append(job_ref)
            try:
                item["result"] = self._result(item, distance, query_refs[0])
                item.update(status="completed", stage="saved_result", reason_codes=distance.get("reason_codes", []),
                            source_distance_job_ref=job_ref)
                self._save(item)
            except Exception:
                item.update(status="failed", stage="saved_result_invalid")
                self._save(item)
                raise
        return self.get(item["job_id"])

    def get(self, jobid, *, include_timeline=True, template=None):
        with self.lock:
            if not _ID.fullmatch(jobid) or jobid not in self.jobs:
                raise KeyError(jobid)
            item = deepcopy(self.jobs[jobid])
            if item.get("result") is not None:
                try:
                    read_result_contract(item["result"])
                    refs = [self.release_ref, *item.get("result_refs", [])]
                    reader = BoundReader(self.root, refs)
                    contracts = [item["result"]]
                    for ref in refs:
                        path = reader.path(ref)
                        if path.name in ("job.json", "comparison.json"):
                            source = read_json(path)
                            if (path.name == "comparison.json" or source.get("schema_version") in
                                    ("automatic-query-distance-job-v1", "automatic-query-distance-workflow-v1")):
                                contracts.append(source)
                        # Older pre-distance refusals stored a null display side.
                        # Recover it only from this job's bound automatic query.
                        if (item["result"].get("pipeline_status") == "insufficient_evidence"
                                and item["result"].get("throwing_side") is None
                                and path == self.base / jobid / "pipeline/query/job.json"):
                            item["result"]["throwing_side"] = _refused_query_side(read_json(path))
                    matching_result_contract(*contracts)
                except (ValueError, TypeError, OSError):
                    item.update(status="failed", stage="evidence_changed", result=None,
                                reason_codes=["saved_evidence_changed"],
                                error={"message": "保存的結果或參考版本已改變，無法繼續顯示。"})
                else:
                    if item["result"].get("pipeline_status") == "initial_distances_prepared":
                        ranges = self._ball_distance_ranges(item, reader)
                        for row in item["result"].get("pitchers") or []:
                            if isinstance(row, dict) and row.get("pitcher_id") in ranges:
                                row["ball_distance_range"] = ranges[row["pitcher_id"]]
                    if include_timeline:
                        timeline = self._review_timeline(item, reader)
                        item["result"]["timeline"] = timeline
                        if template is None:
                            pair = self._aligned_comparison(item, reader, timeline)
                        else:
                            pair, differences = self._template_comparison(item, reader, timeline, template)
                            item["result"]["template_differences"] = differences
                        if pair:
                            item["result"]["aligned_comparison"] = pair[0]
            if item.get("from_saved_result") and item["filename"] == "distances":
                distance_ref = item.get("source_distance_job_ref", {})
                folder = Path(distance_ref.get("path", "")).parent
                if folder.name == "distances":
                    case_folder = folder.parent
                    if case_folder.name == "pipeline":
                        case_folder = case_folder.parent
                    if case_folder.name:
                        item["display_name"] = case_folder.name
            if item["status"] == "running":
                item["elapsed_seconds"] = max(0, round((datetime.now(timezone.utc) -
                    datetime.fromisoformat(item["started_at_utc"])).total_seconds(), 1))
                folder = self.base / jobid / "pipeline"
                for relative in ("query/preparation/job.json", "query/pose/job.json", "query/job.json", "distances/job.json"):
                    path = folder / relative
                    if path.is_file():
                        stage = read_json(path)
                        item["stage"] = stage.get("stage", "reference_comparison")
                        if item["stage"] == "awaiting_similarity_implementation":
                            item["stage"] = "reference_comparison"
                # Stage files are atomically replaced by the existing pipeline.
            item.pop("media_refs", None)
            item.pop("result_refs", None)
            return item

    def list(self):
        with self.lock:
            return [self.get(key, include_timeline=False) for key in reversed(self.jobs)]

    def media(self, jobid, kind, *, template=None):
        with self.lock:
            public_item = self.get(jobid, include_timeline=False)
            if public_item["stage"] == "evidence_changed":
                raise ValueError("Saved evidence has changed")
            if kind == "reference":
                item = self.jobs[jobid]
                if not public_item.get("result"):
                    raise KeyError(kind)
                reader = BoundReader(self.root, item["result_refs"])
                timeline = self._review_timeline(item, reader)
                if template is None:
                    pair = self._aligned_comparison(item, reader, timeline, include_angles=False)
                else:
                    pair, _ = self._template_comparison(item, reader, timeline, template, include_differences=False)
                if not pair:
                    raise KeyError(kind)
                return pair[1]
            ref = deepcopy(self.jobs[jobid]["media_refs"].get(kind))
        if not ref:
            raise KeyError(kind)
        path = _inside(self.root, BoundReader(self.root, [ref]).path(ref))
        if path.suffix.lower() != ".mp4":
            raise ValueError("Only bound MP4 media may be displayed")
        return path

    def close(self):
        self.executor.shutdown(wait=True)


# A refused upload's unread body is discarded up to this size so the client
# can read the refusal; an unread socket buffer makes Windows reset the
# connection (WinError 10053) while the client is still sending.
_REFUSAL_DRAIN_LIMIT = 256 * 1024 * 1024


class _CountingReader:
    def __init__(self, raw):
        self.raw, self.count = raw, 0

    def read(self, size=-1):
        data = self.raw.read(size)
        self.count += len(data)
        return data


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def server_close(self):
        super().server_close()
        self.manager.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _headers(self, status, kind, length, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def _json(self, value, status=200, extra=None):
        data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(data), extra)
        self.wfile.write(data)

    def _refuse_upload(self, status, message, length, body):
        """Reply to a refused upload after discarding its unread body."""
        remaining = None if length is None else length - (body.count if body else 0)
        if remaining is not None and remaining <= _REFUSAL_DRAIN_LIMIT:
            try:
                self.connection.settimeout(30)
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
            except OSError:
                remaining = None
        if remaining is None or remaining > 0:
            self.close_connection = True
            self._json({"error": message}, status, {"Connection": "close"})
        else:
            self._json({"error": message}, status)

    def _local(self):
        expected = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        if self.headers.get("Host") != expected or (origin is not None and origin != "http://" + expected):
            self._json({"error": "只接受本機頁面的請求。"}, 403)
            return False
        return True

    def do_GET(self):
        if not self._local():
            return
        parts = urlsplit(self.path)
        path = parts.path
        # One optional template pitcher id; an empty value means no template.
        template = (parse_qs(parts.query).get("template") or [None])[0] or None
        try:
            if path in _ASSETS:
                filename, kind = _ASSETS[path]
                data = (Path(__file__).parent / filename).read_bytes()
                self._headers(200, kind, len(data))
                self.wfile.write(data)
            elif path == "/api/config":
                self._json(self.server.manager.config())
            elif path == "/api/jobs":
                self._json({"jobs": self.server.manager.list()})
            elif re.fullmatch(r"/api/jobs/[a-f0-9]{32}", path):
                self._json(self.server.manager.get(path.rsplit("/", 1)[1], template=template))
            elif match := re.fullmatch(r"/media/([a-f0-9]{32})/(source|overlay|reference)\.mp4", path):
                self._video(self.server.manager.media(*match.groups(), template=template))
            else:
                self._json({"error": "找不到此項目。"}, 404)
        except (KeyError, FileNotFoundError):
            self._json({"error": "找不到此項目。"}, 404)
        except ConnectionError:
            # Seeking or switching videos can cancel an in-flight range request.
            return
        except (ValueError, OSError):
            self._json({"error": "檔案證據已改變或無法讀取。"}, 409)

    def _video(self, path):
        size, start, end = path.stat().st_size, 0, path.stat().st_size - 1
        header = self.headers.get("Range")
        if header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
            if not match or not any(match.groups()) or size == 0:
                self._headers(416, "video/mp4", 0, {"Content-Range": f"bytes */{size}"})
                return
            left, right = match.groups()
            if left:
                start, end = int(left), min(int(right), end) if right else end
            else:
                start = max(0, size - int(right))
            if start > end or start >= size:
                self._headers(416, "video/mp4", 0, {"Content-Range": f"bytes */{size}"})
                return
        extra = {"Accept-Ranges": "bytes"}
        if header:
            extra["Content-Range"] = f"bytes {start}-{end}/{size}"
        self._headers(206 if header else 200, "video/mp4", max(0, end-start+1), extra)
        with path.open("rb") as stream:
            stream.seek(start)
            remaining = end-start+1
            while remaining > 0:
                data = stream.read(min(65536, remaining))
                if not data:
                    break
                self.wfile.write(data)
                remaining -= len(data)

    def do_POST(self):
        if not self._local():
            return
        if urlsplit(self.path).path != "/api/jobs":
            self._json({"error": "找不到此項目。"}, 404)
            return
        declared = self.headers.get("Content-Length", "")
        length = int(declared) if re.fullmatch(r"\d+", declared) else None
        body = None
        try:
            if self.headers.get("Content-Type", "").split(";", 1)[0] != "application/octet-stream":
                raise TypeError("請從頁面選擇 MP4 影片。")
            if length is None:
                raise ValueError("影片傳輸長度無效。")
            self.connection.settimeout(30)
            name = unquote(self.headers.get("X-Filename", ""), errors="strict")
            body = _CountingReader(self.rfile)
            item = self.server.manager.submit(name, body, length)
            self._json(item, 202)
        except BlockingIOError as exc:
            self._refuse_upload(409, str(exc), length, body)
        except TypeError as exc:
            self._refuse_upload(415, str(exc), length, body)
        except (ValueError, UnicodeError) as exc:
            self._refuse_upload(400, str(exc), length, body)
        except OSError:
            self._refuse_upload(400, "影片傳輸或儲存失敗。", length, body)


def _split_overlay(payload):
    """Move the display-only ghost skeleton next to the angle evidence it was built with."""
    evidence = payload.get("angle_evidence")
    overlay = evidence.pop("skeleton_overlay", None) if isinstance(evidence, dict) else None
    if overlay is not None:
        payload["skeleton_overlay"] = overlay


def create_server(root, release_path, *, host="127.0.0.1", port=0, runner=None,
                  qualification_path=None, qualification_sha256=None, detector_threads=1):
    if host != "127.0.0.1":
        raise ValueError("Local application must bind only to 127.0.0.1")
    manager = JobManager(root, release_path, runner, qualification_path=qualification_path,
                         qualification_sha256=qualification_sha256, detector_threads=detector_threads)
    try:
        server = LocalServer((host, port), Handler)
    except Exception:
        manager.close()
        raise
    server.manager = manager
    return server


def serve_local_app(root, release_path, *, port=0, open_browser=False, saved_results=(),
                    qualification_path=None, qualification_sha256=None, detector_threads=1):
    server = create_server(root, release_path, port=port, qualification_path=qualification_path,
                           qualification_sha256=qualification_sha256, detector_threads=detector_threads)
    try:
        for path in saved_results:
            server.manager.add_saved_result(path)
        url = f"http://127.0.0.1:{server.server_port}/"
        print(json.dumps({"status": "local_app_ready", "url": url,
                          "reference_version": server.manager.version,
                          "detector_threads": server.manager.detector_threads}), flush=True)
        if open_browser:
            webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
