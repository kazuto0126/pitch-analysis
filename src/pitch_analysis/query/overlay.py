"""Automatic-query overlay using the unchanged native drawing and timing tools."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile

import imageio_ffmpeg

from ..native_pose_review import _decode_verified, _inspect_overlay, draw_native_frame
from ..native_pose_io import BoundReader, sha256


def write_query_overlay(root, manifest, rows, target):
    """Render only this new automatic contract, never relabel it as reviewed."""
    root, target = Path(root).resolve(strict=True), Path(target)
    if (manifest.get("schema_version") != "automatic-query-native-v1"
            or manifest.get("evidence_status") != "automatic_unreviewed"
            or manifest.get("human_overlay_review") is not None
            or manifest.get("reference_promotion") is not False):
        raise ValueError("An unreviewed automatic-query native manifest is required")
    if target.exists() or not target.resolve().is_relative_to(root / "analysis_results"):
        raise ValueError("A fresh project overlay target is required")
    ref = {key: manifest["video"][key] for key in ("path", "sha256")}
    source = BoundReader(root, [ref]).path(ref)
    width, height = (manifest["image_size"][key] for key in ("width", "height"))
    if width % 2 or height % 2:
        raise ValueError("H.264 overlay requires even source dimensions")
    if len(rows) != manifest["video"]["frame_count"]:
        raise ValueError("Overlay requires the complete native query timeline")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="query_overlay_", dir=target.parent) as temporary:
        encoded = Path(temporary) / "overlay.mp4"
        command = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-n",
                   "-f", "rawvideo", "-pix_fmt", "bgr24", "-s:v", f"{width}x{height}",
                   "-r", manifest["timebase"]["fps_fraction"], "-i", "pipe:0", "-an",
                   "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                   "-movflags", "+faststart", str(encoded)]
        with tempfile.TemporaryFile(mode="w+b") as errors:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors)
            try:
                for index, (image, _) in enumerate(_decode_verified(source, rows, width, height, source_mode="live_stateless_roi")):
                    process.stdin.write(draw_native_frame(image, rows[index], source_mode="live_stateless_roi").tobytes())
                process.stdin.close()
                if process.wait():
                    errors.seek(0)
                    raise RuntimeError("Query overlay encoding failed: " + errors.read().decode("utf-8", errors="replace"))
            except BaseException:
                if process.stdin and not process.stdin.closed:
                    process.stdin.close()
                if process.poll() is None:
                    process.terminate()
                    process.wait()
                raise
        report = _inspect_overlay(encoded, rows, width, height, manifest["video"]["fps"], source_mode="live_stateless_roi")
        if sha256(source) != ref["sha256"]:
            raise ValueError("Source changed while rendering the query overlay")
        with encoded.open("rb") as original, target.open("xb") as sink:
            shutil.copyfileobj(original, sink)
    return {"schema_version": "automatic-query-overlay-v1", "evidence_status": "automatic_unreviewed",
            "source_sha256": ref["sha256"], "overlay_sha256": sha256(target),
            "verified_source_frames": len(rows), "new_inference_calls": 0,
            "pointwise_reliability": "unknown", "usable_for_analysis": None, **report}
