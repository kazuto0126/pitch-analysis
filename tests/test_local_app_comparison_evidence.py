import unittest
from copy import deepcopy
from unittest.mock import patch

from pitch_analysis.local_app.comparison_evidence import closest_alignment, reference_timeline, template_alignment


class AlignedComparisonEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.query_sha = "a" * 64
        self.video = {"path": "input/reference.mp4", "sha256": "b" * 64}
        self.timeline = {"frame_count": 20, "fps_fraction": "24"}
        self.record = {
            "pitcher_id": "two", "pitch_id": "p02", "throwing_side": "LEFT", "status": "ready",
            "source_video_sha256": self.video["sha256"], "frame_count": 30, "fps_fraction": "30000/1001",
            "source_binding": {"source_refs": {"video_ref": self.video}},
        }
        self.clip = {
            **{key: self.record[key] for key in ("pitcher_id", "pitch_id", "throwing_side", "source_video_sha256")},
            "status": "compared", "source_frame_count": 30, "source_fps_fraction": "30000/1001",
            "alignment": {"status": "aligned", "distance": .1, "path_length": 3, "path": [
                {"left_source_frame_index": 0, "right_source_frame_index": 4},
                {"left_source_frame_index": 0, "right_source_frame_index": 5},
                {"left_source_frame_index": 2, "right_source_frame_index": 6},
            ]},
        }
        self.comparison = {
            "query_throwing_side": "LEFT", "numerical_coverage_status": "compared",
            "query_source_video_sha256": self.query_sha, "source_refs": [self.video],
            "query_feature_evidence": {"original_frame_count": 20, "fps_fraction": "24/1"},
            "pitchers": [
                {"pitcher_id": p, "display_name": p, "throwing_side": side,
                 "status": "compared", "distance": distance}
                for p, side, distance in (("one", "LEFT", .6), ("two", "LEFT", .2), ("three", "LEFT", .4),
                                          ("other_side", "RIGHT", 0))
            ],
            "reference_comparisons": [
                {**deepcopy(self.clip), "pitcher_id": "one", "alignment": {**self.clip["alignment"], "distance": .01}},
                {**deepcopy(self.clip), "pitch_id": "farther", "alignment": {**self.clip["alignment"], "distance": .3}},
                self.clip,
            ],
        }
        self.catalog = {"records": [self.record], "closure_refs": [self.video]}

    def selected(self):
        return closest_alignment(self.comparison, self.catalog, self.query_sha, self.timeline)

    def test_selects_by_pitcher_median_then_single_pitch_and_preserves_non_diagonal_steps(self):
        result, ref, _ = self.selected()
        self.assertEqual((result["pitcher_id"], result["pitch_id"]), ("two", "p02"))
        self.assertEqual(result["frame_pairs"], [[0, 4], [0, 5], [2, 6]])
        self.assertEqual(ref, self.video)

    def test_requires_all_same_side_distances_and_both_video_bindings(self):
        first = self.comparison["pitchers"][0]
        first["status"] = "insufficient_reference_pitches"
        self.assertIsNone(self.selected())
        first["status"] = "compared"
        self.comparison["source_refs"] = []
        self.assertIsNone(self.selected())
        self.comparison["source_refs"] = [self.video]
        self.catalog["closure_refs"] = []
        self.assertIsNone(self.selected())

    def add_ball(self, pitcher_id, pitch_id, distance):
        self.comparison["reference_comparisons"].append(
            {**deepcopy(self.clip), "pitcher_id": pitcher_id, "pitch_id": pitch_id,
             "alignment": {**deepcopy(self.clip["alignment"]), "distance": distance}})
        self.catalog["records"].append({**deepcopy(self.record), "pitcher_id": pitcher_id, "pitch_id": pitch_id})

    def template(self, pitcher_id):
        return template_alignment(self.comparison, self.catalog, self.query_sha, self.timeline, pitcher_id)

    def test_closest_alignment_payload_marks_selection(self):
        self.assertEqual(self.selected()[0]["selection"], "closest")

    def test_template_alignment_uses_named_pitcher_not_closest(self):
        self.add_ball("one", "o1", .05)
        self.add_ball("one", "o2", .02)
        result, reason = self.template("one")
        self.assertIsNone(reason)
        self.assertEqual((result["payload"]["pitcher_id"], result["payload"]["pitch_id"]), ("one", "o2"))
        self.assertEqual(result["payload"]["selection"], "template")
        self.assertEqual(result["video_ref"], self.video)
        self.assertEqual(sorted(b["pitch_id"] for b in result["balls"]), ["o1", "o2"])

    def test_template_alignment_collects_all_aligned_balls_and_picks_display_ball(self):
        self.catalog["records"].append({**deepcopy(self.record), "pitch_id": "farther"})
        result, reason = self.template("two")
        self.assertIsNone(reason)
        self.assertEqual(result["payload"]["pitch_id"], "p02")
        self.assertEqual(result["record"]["pitch_id"], "p02")
        self.assertEqual({b["pitch_id"]: b["pairs"] for b in result["balls"]},
                         {"p02": [[0, 4], [0, 5], [2, 6]], "farther": [[0, 4], [0, 5], [2, 6]]})

    def test_template_alignment_does_not_require_other_same_side_pitchers(self):
        self.catalog["records"].append({**deepcopy(self.record), "pitch_id": "farther"})
        self.comparison["pitchers"][0]["status"] = "insufficient_reference_pitches"
        self.assertIsNone(self.template("two")[1])

    def test_template_alignment_reports_reasons(self):
        self.assertEqual(self.template("other_side"), (None, "unknown_or_other_side_pitcher"))
        self.assertEqual(self.template("missing"), (None, "unknown_or_other_side_pitcher"))
        self.assertEqual(self.template("two"), (None, "insufficient_aligned_balls"))  # farther lacks a record
        self.catalog["records"].append({**deepcopy(self.record), "pitch_id": "farther"})
        self.comparison["pitchers"][1]["status"] = "insufficient_reference_pitches"
        self.assertEqual(self.template("two"), (None, "pitcher_not_compared"))
        self.comparison["pitchers"][1]["status"] = "compared"
        self.comparison["query_source_video_sha256"] = "c" * 64
        self.assertEqual(self.template("two"), (None, "evidence_mismatch"))

    def test_rejects_alignment_that_backtracks_or_escapes_original_frames(self):
        last = self.clip["alignment"]["path"][-1]
        last["right_source_frame_index"] = 30
        self.assertIsNone(self.selected())
        last["right_source_frame_index"] = 4
        self.assertIsNone(self.selected())

    def test_reference_timeline_uses_first_frame_pts_relative_to_container(self):
        frames = [{"width": 720, "height": 405, "best_effort_timestamp_time": t}
                  for t in ("0.053367", "0.086733", "0.120100")]
        with patch("pitch_analysis.local_app.comparison_evidence._probe_video",
                   return_value={"frames": frames, "format": {"start_time": "0.02"},
                                 "streams": [{"width": 720, "height": 405, "codec_name": "h264",
                                              "pix_fmt": "yuv420p", "avg_frame_rate": "30000/1001"}]}):
            self.assertAlmostEqual(reference_timeline("unused", 3, "30000/1001")["source_start_seconds"], .033367)
            self.assertIsNone(reference_timeline("unused", 4, "30000/1001"))
            self.assertIsNone(reference_timeline("unused", 3, "30"))
