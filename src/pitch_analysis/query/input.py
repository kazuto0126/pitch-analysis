"""Read-only technical preflight for an unreviewed, metadata-free query MP4.

This module checks the file and its timeline. It does not assess the person,
throwing side, camera view, pitch count, playback speed, or visible anatomy.
"""
from __future__ import annotations

import json
import subprocess
from fractions import Fraction
from pathlib import Path

from ..handoff.contract import HandoffError
from ..handoff.timing import _pts_fraction, ffprobe_executable
from ..video.validation import sha256_file, validate_mp4


class _InspectionIssue(Exception):
    """An inspection outcome with status, stable reason code, and evidence."""

    def __init__(self, status: str, code: str, message: str, **details):
        """Store a JSON-compatible reason without implying a human review."""
        super().__init__(message)
        self.status = status
        self.code = code
        self.details = details


def _probe_video(video: Path) -> dict:
    """Return ffprobe's selected video stream, decoded frames, and format dicts.

    The stream includes exact rate strings and display transforms; each frame
    includes native PTS seconds and dimensions. Tool failures are runtime
    failures, not evidence that a video violates the input requirements.
    """
    executable = ffprobe_executable()
    try:
        result = subprocess.run(
            [executable, "-v", "error", "-select_streams", "v:0", "-show_frames",
             "-show_streams", "-show_format", "-show_entries",
             "frame=best_effort_timestamp_time,width,height:"
             "stream=codec_name,pix_fmt,width,height,sample_aspect_ratio,avg_frame_rate,r_frame_rate,nb_frames,time_base,start_time,duration:"
             "stream_tags=rotate:stream_side_data=rotation:format=format_name,start_time,duration",
             "-of", "json", str(video)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        )
    except subprocess.TimeoutExpired as exc:
        raise _InspectionIssue("failed", "probe_timeout", "ffprobe inspection timed out", timeout_seconds=exc.timeout) from exc
    except OSError as exc:
        raise _InspectionIssue("failed", "probe_failed", "ffprobe could not be executed", error=str(exc)) from exc
    if result.returncode or result.stderr.strip():
        raise _InspectionIssue(
            "failed", "probe_failed", "ffprobe could not inspect the query video",
            returncode=result.returncode, stderr=result.stderr[-1000:],
        )
    try:
        payload = json.loads(result.stdout)
    except (ValueError, TypeError) as exc:
        raise _InspectionIssue("failed", "probe_failed", "ffprobe returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise _InspectionIssue("failed", "probe_failed", "ffprobe output must be an object")
    return payload


def _video_facts(probed: dict) -> tuple[dict, Fraction]:
    """Return (technical video dict, exact FPS) from one probed video stream.

    The dict preserves native stream/format metadata, normalized display facts,
    and the rate field used. No caller-provided metadata or human evidence is
    accepted. Missing or malformed probe facts fail instead of being guessed.
    """
    streams = probed.get("streams")
    if not isinstance(streams, list) or len(streams) != 1 or not isinstance(streams[0], dict):
        raise _InspectionIssue("failed", "probe_metadata_invalid", "Probe must identify one selected video stream")
    stream = streams[0]
    container = probed.get("format")
    if not isinstance(container, dict):
        raise _InspectionIssue("failed", "probe_metadata_invalid", "Probe did not identify the container")
    for field in ("width", "height"):
        value = stream.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise _InspectionIssue("failed", "probe_metadata_invalid", "Probe returned invalid dimensions", field=field)
    for field in ("codec_name", "pix_fmt"):
        if not isinstance(stream.get(field), str) or not stream[field]:
            raise _InspectionIssue("failed", "probe_metadata_invalid", "Probe omitted a video format fact", field=field)
    rate_field = "avg_frame_rate"
    rate = stream.get(rate_field)
    if rate in (None, "N/A", "0/0", "0/1"):
        rate_field = "r_frame_rate"
        rate = stream.get(rate_field)
    try:
        if not isinstance(rate, str):
            raise ValueError("FPS must be a native fraction string")
        fps = Fraction(rate)
        if fps <= 0:
            raise ValueError("FPS must be positive")
        sar = stream.get("sample_aspect_ratio")
        square = sar in (None, "N/A", "0:1") or Fraction(sar.replace(":", "/")) == 1
        tags = stream.get("tags", {})
        side_data = stream.get("side_data_list", [])
        if not isinstance(tags, dict) or not isinstance(side_data, list):
            raise ValueError("Invalid display transform metadata")
        rotations = [Fraction(str(tags["rotate"]))] if "rotate" in tags else []
        for item in side_data:
            if not isinstance(item, dict):
                raise ValueError("Invalid display transform metadata")
            if "rotation" in item:
                rotations.append(Fraction(str(item["rotation"])))
    except (ValueError, TypeError, AttributeError, ZeroDivisionError, OverflowError) as exc:
        raise _InspectionIssue("failed", "probe_metadata_invalid", "Probe returned invalid rate or display metadata", error=str(exc)) from exc
    return {
        "width": stream["width"], "height": stream["height"],
        "codec": stream["codec_name"], "pix_fmt": stream["pix_fmt"],
        "fps_fraction": f"{fps.numerator}/{fps.denominator}", "fps_source": rate_field,
        "square_pixels": square, "sample_aspect_ratio": sar,
        "rotation_degrees": [float(value) for value in rotations] or [0.0],
        "native_stream": stream, "native_format": container,
    }, fps


def _check_supported_format(video: dict) -> None:
    """Reject observable unsupported container, encoding, or display facts."""
    formats = video["native_format"].get("format_name")
    if not isinstance(formats, str):
        raise _InspectionIssue("failed", "probe_metadata_invalid", "Probe omitted the container format")
    conditions = (
        ("mp4" not in formats.split(","), "unsupported_container", "Query container must be MP4"),
        (video["codec"] != "h264", "unsupported_codec", "Query codec must be H.264"),
        (video["pix_fmt"] != "yuv420p", "unsupported_pixel_format", "Query pixel format must be yuv420p"),
        (not video["square_pixels"], "unsupported_pixel_aspect_ratio", "Query video must use square pixels"),
        (any(value != 0 for value in video["rotation_degrees"]), "unsupported_rotation", "Query video must have zero rotation metadata"),
    )
    for rejected, code, message in conditions:
        if rejected:
            raise _InspectionIssue("unsupported_input", code, message)


def _decode_video(video: Path) -> dict:
    """Reuse the existing full OpenCV plus strict FFmpeg decode report.

    Known validator refusals describe input evidence. Unrecognized exceptions,
    missing executables, and timeouts remain failures rather than refusals.
    This coarse check is followed by the exact native-PTS query check.
    """
    try:
        return validate_mp4(video)
    except ValueError as exc:
        message = str(exc)
        known_refusals = (
            ("exceeds", "duration_exceeded"),
            ("frame count disagrees", "frame_count_mismatch"),
            ("dimensions changed", "dimensions_mismatch"),
            ("at least two", "too_few_frames"),
            ("Variable or missing frame timestamps", "non_cfr_timeline"),
            ("header FPS differs", "fps_timeline_mismatch"),
            ("presentation timestamps are unavailable", "timestamps_missing"),
            ("Rotation metadata or non-square pixels", "unsupported_display_transform"),
            ("MP4 failed strict full-video decode:", "video_decode_failed"),
        )
        for fragment, code in known_refusals:
            if fragment in message:
                raise _InspectionIssue("unsupported_input", code, message) from exc
        raise _InspectionIssue("failed", "video_validation_failed", message) from exc


def _check_timeline(probed: dict, decoded: dict, fps: Fraction, timeline: dict) -> None:
    """Populate exact PTS evidence, rejecting drift >= 1 ms on any frame.

    ``timeline`` records actual decoded/native/checked counts, original first
    PTS, maximum absolute error, and failing indices. PTS normalization uses
    the first native frame only; neither FPS floats nor container starts are
    used in arithmetic. The dict remains populated on a refused timeline.
    """
    count = decoded["frame_count"]
    timeline["decoded_frame_count"] = count
    frames = probed.get("frames")
    if not isinstance(frames, list):
        raise _InspectionIssue("failed", "probe_metadata_invalid", "Probe omitted decoded frame records")
    timeline["native_pts_count"] = len(frames)
    if len(frames) != count:
        raise _InspectionIssue("unsupported_input", "pts_count_mismatch", "Native PTS count disagrees with full decode", decoded_frame_count=count, native_pts_count=len(frames))
    native = []
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise _InspectionIssue("failed", "probe_metadata_invalid", "Probe returned an invalid frame record", frame_index=index)
        if frame.get("width") != decoded["width"] or frame.get("height") != decoded["height"]:
            raise _InspectionIssue("unsupported_input", "dimensions_mismatch", "Native frame dimensions disagree with full decode", frame_index=index)
        try:
            native.append(_pts_fraction(frame.get("best_effort_timestamp_time"), index) * 1000)
        except HandoffError as exc:
            raise _InspectionIssue("unsupported_input", "timestamps_missing", str(exc), frame_index=index) from exc
    if not native:
        raise _InspectionIssue("unsupported_input", "too_few_frames", "Query needs decoded frames")
    deviations = [value - native[0] - Fraction(index * 1000, 1) / fps for index, value in enumerate(native)]
    nonmonotonic = [index for index in range(1, count) if native[index] <= native[index - 1]]
    failing = [index for index, value in enumerate(deviations) if abs(value) >= 1]
    timeline.update({
        "checked_frame_count": count, "first_native_pts_ms": float(native[0]),
        "max_abs_deviation_ms": float(max(abs(value) for value in deviations)),
        "nonmonotonic_frame_indices": nonmonotonic, "failing_frame_indices": failing,
    })
    if nonmonotonic:
        raise _InspectionIssue("unsupported_input", "nonmonotonic_pts", "Native presentation timestamps must strictly increase")
    if failing:
        raise _InspectionIssue("unsupported_input", "pts_tolerance_exceeded", "Every PTS-firstPTS must differ from frame_index / fractional FPS by strictly less than 1 ms")


def inspect_query_video(video_path: str | Path) -> dict:
    """Inspect a local query MP4 without writing files or running a model.

    Return a JSON-compatible ``automatic-query-technical-v1`` dict with:
    ``status`` (ready_for_detection, unsupported_input, or failed), ``source``
    (absolute path and SHA-256 when readable), ``video`` (native technical
    metadata plus full decode validation), ``timebase`` (fraction-string FPS,
    frame_index_base=0 and time_rule), ``timeline`` (actual check counts and
    strict <1 ms maximum error), ``reason_codes``, and detailed ``reasons``.

    Ready means technical suitability only. No identity, throwing side, view,
    human acceptance, single-pitch claim, or movement quality is inferred.
    Existing core validation remains unchanged; no 720p minimum/maximum is
    introduced. Unsupported facts are distinguished from runtime/probe errors.
    """
    result = {
        "schema_version": "automatic-query-technical-v1", "status": "failed",
        "source": {"path": str(video_path), "sha256": None}, "video": {},
        "timebase": {"fps_fraction": None, "frame_index_base": 0, "time_rule": "frame_index / fps_fraction"},
        "timeline": {
            "decoded_frame_count": None, "native_pts_count": None, "checked_frame_count": 0,
            "first_native_pts_ms": None, "max_abs_deviation_ms": None,
            "tolerance_ms": 1.0, "tolerance_rule": "absolute deviation strictly less than 1 ms for every frame",
            "timestamp_origin": "native first frame PTS", "container_start_time_applied": False,
        },
        "reason_codes": [], "reasons": [],
    }
    try:
        try:
            video_path = Path(video_path).resolve(strict=True)
        except (OSError, ValueError, TypeError) as exc:
            raise _InspectionIssue("failed", "video_unavailable", "Query file could not be resolved", error=str(exc)) from exc
        result["source"]["path"] = str(video_path)
        if not video_path.is_file():
            raise _InspectionIssue("unsupported_input", "not_a_file", "Query input must be a local file")
        result["source"]["sha256"] = sha256_file(video_path)
        if video_path.suffix.lower() != ".mp4":
            raise _InspectionIssue("unsupported_input", "unsupported_file_extension", "Query input must be an MP4 file")
        probed = _probe_video(video_path)
        if isinstance(probed.get("frames"), list):
            result["timeline"]["native_pts_count"] = len(probed["frames"])
        facts, fps = _video_facts(probed)
        result["video"] = facts
        result["timebase"]["fps_fraction"] = facts["fps_fraction"]
        _check_supported_format(facts)
        decoded = _decode_video(video_path)
        result["timeline"]["decoded_frame_count"] = decoded["frame_count"]
        facts["decode_validation"] = decoded
        if decoded["sha256"] != result["source"]["sha256"]:
            raise _InspectionIssue("failed", "source_changed", "Query file changed during inspection")
        if decoded["width"] != facts["width"] or decoded["height"] != facts["height"]:
            raise _InspectionIssue("unsupported_input", "dimensions_mismatch", "Probe and full decode dimensions disagree")
        duration = Fraction(decoded["frame_count"], 1) / fps
        facts.update({"frame_count": decoded["frame_count"], "duration_seconds": float(duration)})
        if duration > 30:
            raise _InspectionIssue("unsupported_input", "duration_exceeded", "Query video exceeds 30 seconds")
        _check_timeline(probed, decoded, fps, result["timeline"])
        result["status"] = "ready_for_detection"
    except _InspectionIssue as exc:
        result["status"] = exc.status
        result["reason_codes"] = [exc.code]
        result["reasons"] = [{"code": exc.code, "message": str(exc), "details": exc.details}]
    except HandoffError as exc:
        result["reason_codes"] = [exc.code]
        result["reasons"] = [{"code": exc.code, "message": str(exc), "details": exc.details or {}}]
    except Exception as exc:
        result["reason_codes"] = ["inspection_failed"]
        result["reasons"] = [{"code": "inspection_failed", "message": str(exc), "details": {"error_type": type(exc).__name__}}]
    return result
