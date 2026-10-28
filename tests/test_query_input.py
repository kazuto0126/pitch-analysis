"""Metadata-free query preflight, exact native timing, and runtime boundaries."""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from pitch_analysis.handoff.contract import HandoffError
from pitch_analysis.handoff.timing import ffprobe_executable
from pitch_analysis.query.input import inspect_query_video
from pitch_analysis.video.validation import ffmpeg_executable


class QueryInputTests(unittest.TestCase):
    """Check query report shapes and refusal/failure evidence with mock probes."""

    def setUp(self):
        """Create an immutable fake source; all decoding is mocked by default."""
        cache = Path(__file__).resolve().parents[1] / ".cache"
        cache.mkdir(exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=cache, prefix="query-input-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.video = self.root / "arbitrary-name.mp4"
        self.video.write_bytes(b"mocked query video")
        self.sha256 = hashlib.sha256(self.video.read_bytes()).hexdigest()
        self.probed = {
            "streams": [{
                "codec_name": "h264", "pix_fmt": "yuv420p", "width": 96, "height": 128,
                "sample_aspect_ratio": "1:1", "avg_frame_rate": "30000/1001",
                "r_frame_rate": "30000/1001", "nb_frames": "3",
                "time_base": "1/30000", "start_time": "2.000000",
            }],
            "frames": [{"best_effort_timestamp_time": value, "width": 96, "height": 128}
                       for value in ("2.000000", "2.033367", "2.066733")],
            "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2", "start_time": "91.25"},
        }
        self.decoded = {
            "sha256": self.sha256, "width": 96, "height": 128, "frame_count": 3,
            "fps": 29.97002997002997, "header_fps": 29.97002997002997,
            "timestamps_ms": [0, 33.366667, 66.733333], "warnings": [],
        }

    def inspect(self, probed=None, decoded=None):
        """Return a preflight report using independent mock native/decode dicts."""
        with patch("pitch_analysis.query.input._probe_video", return_value=copy.deepcopy(self.probed if probed is None else probed)), patch(
            "pitch_analysis.query.input.validate_mp4", return_value=copy.deepcopy(self.decoded if decoded is None else decoded)
        ):
            return inspect_query_video(self.video)

    def test_ready_shape_uses_fractional_rate_and_native_first_pts_only(self):
        """Nonzero native/container starts and wrong display floats cannot shift time."""
        self.decoded["fps"] = self.decoded["header_fps"] = 123.456
        before = self.video.read_bytes()
        result = self.inspect()
        self.assertEqual(result["schema_version"], "automatic-query-technical-v1")
        self.assertEqual(result["status"], "ready_for_detection")
        self.assertEqual(result["source"], {"path": str(self.video.resolve()), "sha256": self.sha256})
        self.assertEqual(result["timebase"], {"fps_fraction": "30000/1001", "frame_index_base": 0, "time_rule": "frame_index / fps_fraction"})
        self.assertEqual(result["timeline"]["first_native_pts_ms"], 2000)
        self.assertEqual(result["timeline"]["checked_frame_count"], 3)
        self.assertEqual(result["timeline"]["decoded_frame_count"], 3)
        self.assertEqual(result["timeline"]["native_pts_count"], 3)
        self.assertLess(result["timeline"]["max_abs_deviation_ms"], .001)
        self.assertFalse(result["timeline"]["container_start_time_applied"])
        self.assertEqual(result["reason_codes"], [])
        self.assertEqual(self.video.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [self.video])
        serialized = json.dumps(result, allow_nan=False)
        for field in ("human_accepted", "pitcher_id", "throws", '"view"'):
            self.assertNotIn(field, serialized)

    def test_pixel_formats_codecs_container_and_display_transforms_refused(self):
        """Observable format violations return stable unsupported reason codes."""
        mutations = (
            ({"codec_name": "mpeg4"}, "unsupported_codec"),
            ({"pix_fmt": "yuv444p"}, "unsupported_pixel_format"),
            ({"sample_aspect_ratio": "4:3"}, "unsupported_pixel_aspect_ratio"),
            ({"tags": {"rotate": "90"}}, "unsupported_rotation"),
            ({"side_data_list": [{"rotation": -90}]}, "unsupported_rotation"),
        )
        for changes, code in mutations:
            with self.subTest(code=code):
                probed = copy.deepcopy(self.probed)
                probed["streams"][0].update(changes)
                result = self.inspect(probed=probed)
                self.assertEqual(result["status"], "unsupported_input")
                self.assertEqual(result["reason_codes"], [code])
        self.probed["format"]["format_name"] = "matroska,webm"
        self.assertEqual(self.inspect()["reason_codes"], ["unsupported_container"])

    def test_no_resolution_or_recommended_fps_hard_gate(self):
        """Neither 720p nor the recommended capture rate creates a hard gate."""
        for width, height in ((96, 128), (1920, 1080)):
            with self.subTest(dimensions=(width, height)):
                probed = copy.deepcopy(self.probed)
                probed["streams"][0].update(width=width, height=height, avg_frame_rate="24/1")
                for index, frame in enumerate(probed["frames"]):
                    frame.update(width=width, height=height, best_effort_timestamp_time=str(Fraction(index, 24)))
                decoded = {**self.decoded, "width": width, "height": height}
                result = self.inspect(probed, decoded)
                self.assertEqual(result["status"], "ready_for_detection", result)

    def test_exact_one_millisecond_boundary_and_nonmonotonic_pts(self):
        """Both signed exact 1 ms errors fail; sub-millisecond errors pass."""
        self.probed["streams"][0]["avg_frame_rate"] = "100/1"
        for middle, status, code in (
            ("0.010999", "ready_for_detection", None),
            ("0.009001", "ready_for_detection", None),
            ("0.011", "unsupported_input", "pts_tolerance_exceeded"),
            ("0.009", "unsupported_input", "pts_tolerance_exceeded"),
            ("0", "unsupported_input", "nonmonotonic_pts"),
        ):
            with self.subTest(middle=middle):
                for frame, value in zip(self.probed["frames"], ("0", middle, "0.020")):
                    frame["best_effort_timestamp_time"] = value
                result = self.inspect()
                self.assertEqual(result["status"], status)
                self.assertEqual(result["reason_codes"], [] if code is None else [code])
                self.assertEqual(result["timeline"]["checked_frame_count"], 3)
                if middle in ("0.011", "0.009"):
                    self.assertEqual(result["timeline"]["max_abs_deviation_ms"], 1)
                    self.assertEqual(result["timeline"]["failing_frame_indices"], [1])

    def test_all_frames_checked_not_only_endpoints(self):
        """An interior drift fails despite perfectly aligned first/last PTS."""
        self.probed["frames"][1]["best_effort_timestamp_time"] = "2.035367"
        result = self.inspect()
        self.assertEqual(result["reason_codes"], ["pts_tolerance_exceeded"])
        self.assertEqual(result["timeline"]["failing_frame_indices"], [1])
        self.assertEqual(result["timeline"]["checked_frame_count"], 3)

    def test_missing_pts_count_and_dimension_drift_preserve_evidence(self):
        """Missing times, partial decode records, and changing dimensions refuse."""
        missing = copy.deepcopy(self.probed)
        missing["frames"].pop()
        result = self.inspect(missing)
        self.assertEqual(result["reason_codes"], ["pts_count_mismatch"])
        self.assertEqual(result["timeline"]["decoded_frame_count"], 3)
        self.assertEqual(result["timeline"]["native_pts_count"], 2)
        for value in (None, "N/A", "NaN", True):
            with self.subTest(value=value):
                missing = copy.deepcopy(self.probed)
                missing["frames"][1]["best_effort_timestamp_time"] = value
                self.assertEqual(self.inspect(missing)["reason_codes"], ["timestamps_missing"])
        self.probed["frames"][1]["height"] = 130
        self.assertEqual(self.inspect()["reason_codes"], ["dimensions_mismatch"])

    def test_exact_fraction_controls_duration_limit(self):
        """A rational frame-count duration above 30 seconds is unsupported."""
        decoded = {**self.decoded, "frame_count": 900}
        result = self.inspect(decoded=decoded)
        self.assertEqual(result["reason_codes"], ["duration_exceeded"])
        self.assertAlmostEqual(result["video"]["duration_seconds"], 30.03)

    def test_missing_or_malformed_probe_facts_are_failures(self):
        """Bad tool output must not masquerade as an unsupported input fact."""
        for changes in ({"avg_frame_rate": "NaN"}, {"width": None}, {"codec_name": None}, {"sample_aspect_ratio": "nonsense"}):
            with self.subTest(changes=changes):
                probed = copy.deepcopy(self.probed)
                probed["streams"][0].update(changes)
                result = self.inspect(probed)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["reason_codes"], ["probe_metadata_invalid"])

    def test_runtime_and_probe_failures_are_not_input_refusals(self):
        """Missing tools, timeouts, invalid probe JSON, and decode bugs fail."""
        for error in (HandoffError("ffprobe_unavailable", "missing tool"), subprocess.TimeoutExpired("ffprobe", 120), OSError("tool cannot launch")):
            with self.subTest(error=type(error).__name__), patch("pitch_analysis.query.input._probe_video", side_effect=error):
                result = inspect_query_video(self.video)
                self.assertEqual(result["status"], "failed")
                self.assertTrue(result["reason_codes"])
        for completed in (
            subprocess.CompletedProcess([], 1, "", "decoder error"),
            subprocess.CompletedProcess([], 0, "not-json", ""),
        ):
            with self.subTest(completed=completed), patch("pitch_analysis.query.input.ffprobe_executable", return_value="ffprobe"), patch("pitch_analysis.query.input.subprocess.run", return_value=completed):
                result = inspect_query_video(self.video)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["reason_codes"], ["probe_failed"])
        with patch("pitch_analysis.query.input._probe_video", return_value=self.probed), patch("pitch_analysis.query.input.validate_mp4", side_effect=RuntimeError("runtime failed")):
            self.assertEqual(inspect_query_video(self.video)["status"], "failed")

    def test_known_decode_refusal_and_source_changes_are_distinct(self):
        """A documented decode refusal is unsupported; mutation is a failure."""
        with patch("pitch_analysis.query.input._probe_video", return_value=self.probed), patch("pitch_analysis.query.input.validate_mp4", side_effect=ValueError("MP4 decode ended early or frame count disagrees with its header")):
            result = inspect_query_video(self.video)
        self.assertEqual(result["status"], "unsupported_input")
        self.assertEqual(result["reason_codes"], ["frame_count_mismatch"])
        changed = {**self.decoded, "sha256": "0" * 64}
        result = self.inspect(decoded=changed)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["reason_codes"], ["source_changed"])

    def test_extension_and_unavailable_file_need_no_probe(self):
        """Unsupported extensions and missing sources are reported before tools."""
        wrong = self.root / "wrong.avi"
        wrong.write_bytes(b"file")
        with patch("pitch_analysis.query.input._probe_video") as probe:
            result = inspect_query_video(wrong)
            self.assertEqual(result["status"], "unsupported_input")
            self.assertEqual(result["reason_codes"], ["unsupported_file_extension"])
            result = inspect_query_video(self.root / "missing.mp4")
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["reason_codes"], ["video_unavailable"])
            probe.assert_not_called()

    def test_real_small_fractional_h264_mp4_is_fully_decoded(self):
        """Exercise actual H.264 decoding and ffprobe timestamps, without pose."""
        try:
            ffprobe_executable()
        except HandoffError as exc:
            self.skipTest(str(exc))
        encoded = subprocess.run(
            [ffmpeg_executable(), "-hide_banner", "-v", "error", "-y", "-f", "lavfi",
             "-i", "color=c=blue:size=96x128:rate=30000/1001", "-frames:v", "12",
             "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-vf", "setsar=1", str(self.video)],
            capture_output=True, timeout=30,
        )
        self.assertEqual(encoded.returncode, 0, encoded.stderr.decode("utf-8", errors="replace"))
        before = self.video.read_bytes()
        result = inspect_query_video(self.video)
        self.assertEqual(result["status"], "ready_for_detection", result)
        self.assertEqual(result["timebase"]["fps_fraction"], "30000/1001")
        self.assertEqual(result["timeline"]["checked_frame_count"], 12)
        self.assertEqual(result["timeline"]["decoded_frame_count"], 12)
        self.assertEqual(result["video"]["frame_count"], 12)
        self.assertLess(result["timeline"]["max_abs_deviation_ms"], .001)
        self.assertEqual(self.video.read_bytes(), before)
        json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
