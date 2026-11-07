"""Review exports preserve real source frames and never supply human labels."""
from __future__ import annotations

from fractions import Fraction
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare_g1_completeness_review.py"
_SPEC = importlib.util.spec_from_file_location("g1_completeness_review_helper", _SCRIPT)
helper = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(helper)


def record():
    return {"review_id": "R01", "source_id": "example", "view_id": "example__original",
            "view_kind": "original", "source_start_frame": 68, "source_end_frame": 194,
            "source_sha256": "a" * 64, "video_sha256": "b" * 64,
            "fps_fraction": "30000/1001", "video_path": "example/original.mp4",
            "frame_mapping_path": "example/original.frames.json",
            "technical": {"frame_count": 127}}


class CompletenessReviewTests(unittest.TestCase):
    def test_fractional_frame_mapping_keeps_original_time_without_shift(self):
        rows = helper.frame_map(68, 194, Fraction(30000, 1001))
        self.assertEqual(len(rows), 127)
        self.assertEqual(rows[0]["view_frame_index"], 0)
        self.assertEqual(rows[0]["source_frame_index"], 68)
        self.assertEqual(Fraction(rows[0]["view_time_seconds_fraction"]), 0)
        self.assertEqual(Fraction(rows[0]["source_time_seconds_fraction"]), Fraction(68 * 1001, 30000))
        self.assertEqual(rows[-1]["source_frame_index"], 194)
        self.assertEqual(rows[-1]["view_frame_index"], 126)

    def test_blank_answers_do_not_infer_label_from_crop_kind(self):
        first = record()
        second = {**first, "review_id": "R02", "view_id": "example__remove_prefix_35_percent",
                  "view_kind": "remove_prefix_35_percent"}
        result = helper.answer_template([first, second])
        self.assertEqual(result["status"], "pending")
        self.assertIsNone(result["reviewer"])
        self.assertIsNone(result["reviewed_at_utc"])
        self.assertEqual([a["label"] for a in result["answers"]], [None, None])
        self.assertEqual(set(result["allowed_labels"]), {"complete", "missing_preparation", "missing_follow_through", "missing_both", "uncertain"})
        self.assertEqual(result["answers"][1]["source_video_sha256"], first["source_sha256"])

    def test_bound_source_rejects_changed_bytes_and_repository_escape(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            p = root / "data.json"
            p.write_text('{"frames": 12}', encoding="utf-8")
            binding = {"path": "data.json", "sha256": helper.digest(p)}
            self.assertEqual(helper.read_bound(root, binding)[1]["frames"], 12)
            p.write_text('{"frames": 13}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA256"):
                helper.read_bound(root, binding)
            with self.assertRaisesRegex(ValueError, "stay inside"):
                helper.contained(root, "../outside.mp4")

    def test_view_verification_rejects_wrong_count_fps_or_dimensions(self):
        source = {"codec": "h264", "pix_fmt": "yuv420p", "width": 1280, "height": 720,
                  "fps_fraction": "30000/1001", "frame_count": 195}
        valid = {**source, "frame_count": 127}
        helper.validate_probe(valid, source, 127)
        for changed in ({"frame_count": 126}, {"fps_fraction": "30"}, {"width": 640}, {"codec": "mpeg4"}):
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "expected frames"):
                helper.validate_probe({**valid, **changed}, source, 127)

    def test_page_contains_only_original_media_and_empty_human_review_instructions(self):
        item = record()
        item["source_id"] = '<script>alert("x")</script>'
        output = helper.page([item])
        self.assertNotIn('<script>alert("x")</script>', output)
        self.assertIn("&lt;script&gt;", output)
        self.assertIn("原片第 68–194 格", output)
        self.assertIn("<video controls", output)
        self.assertIn("沒有演算法判斷", output)
        self.assertNotIn("overlay", output)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg binaries unavailable")
    def test_actual_trim_preserves_inclusive_source_frames_and_safe_reuse(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            original = folder / "source.mp4"
            target = folder / "trim.mp4"
            frames = b"".join(bytes((value, value, value)) * (64 * 48)
                              for value in range(20, 220, 20))
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-s", "64x48", "-r", "25", "-i", "pipe:0",
                            "-an", "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p", str(original)],
                           input=frames, check=True, capture_output=True)
            before = helper.digest(original)
            info = helper.probe(original)
            result = helper.trim_view(original, target, 3, 6, info)
            self.assertEqual(result["frame_count"], 4)
            self.assertEqual(result["fps_fraction"], "25")
            raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(target),
                                  "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"],
                                 check=True, capture_output=True).stdout
            pixels = 64 * 48 * 3
            self.assertEqual(len(raw), 4 * pixels)
            means = [sum(raw[i * pixels:(i + 1) * pixels]) / pixels for i in range(4)]
            for actual, expected in zip(means, [80, 100, 120, 140]):
                self.assertAlmostEqual(actual, expected, delta=3)
            binding_before = target.with_suffix(".binding.json").read_bytes()
            stat_before = target.stat().st_mtime_ns
            self.assertEqual(helper.trim_view(original, target, 3, 6, info), result)
            self.assertEqual(target.stat().st_mtime_ns, stat_before)
            self.assertEqual(target.with_suffix(".binding.json").read_bytes(), binding_before)
            self.assertEqual(helper.digest(original), before)
            with self.assertRaisesRegex(ValueError, "binding differs"):
                helper.trim_view(original, target, 2, 6, info)


if __name__ == "__main__":
    unittest.main()
