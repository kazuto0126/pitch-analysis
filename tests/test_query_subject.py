"""Automatic initialization cannot use old operator choices or reacquire people."""
from copy import deepcopy
import json
import unittest

from pitch_analysis.query.subject import select_automatic_subject


def detection_rows(*, count=20, boxes=None):
    if boxes is None:
        boxes = [[35, 10, 65, 90], [5, 20, 20, 65]]
    return [{"frame_index": i, "timestamp_ms": i * 1000 / 30,
             "decoded_bgr_sha256": "a" * 64,
             "detector_input_geometry": {"crop_xyxy_px": [0, 0, 100, 100], "source_size": [100, 100]},
             "operator_roi": [0, 0, 1, 1],
             "candidates": [{"output_index": j, "class_id": 0, "native_score": .9,
                             "bbox_original_xyxy_px": list(box)} for j, box in enumerate(boxes)]}
            for i in range(count)]


class AutomaticQuerySubjectTests(unittest.TestCase):
    def select(self, records):
        return select_automatic_subject(records, width=100, height=100, fps_fraction="30")

    def test_unique_foreground_and_unknown_accuracy(self):
        source = detection_rows()
        before = deepcopy(source)
        result = self.select(source)
        self.assertEqual(result["status"], "subject_selected")
        self.assertEqual(result["selected_output_index"], 0)
        self.assertEqual(len(result["tracks"]), 20)
        self.assertEqual(result["evidence_status"], "automatic_unreviewed")
        self.assertIsNone(result["identity_confirmed"])
        self.assertIsNone(result["usable_for_analysis"])
        self.assertNotIn("operator_confirmed", json.dumps(result))
        self.assertEqual(source, before)

    def test_operator_selection_and_eligibility_are_not_features(self):
        source = detection_rows()
        expected = self.select(source)
        for row in source:
            row["selected_output_index"] = 1
            row["status"] = "operator_selected"
            for item in row["candidates"]:
                item["eligible"] = item["output_index"] == 1
        self.assertEqual(self.select(source), expected)

    def test_similar_bodies_refused_without_score_tiebreak(self):
        source = detection_rows(boxes=[[10, 10, 35, 90], [55, 15, 80, 85]])
        source[0]["candidates"][0]["native_score"] = .99
        result = self.select(source)
        self.assertEqual(result["reason_codes"], ["ambiguous_foreground_subjects"])
        self.assertIsNone(result["selected_output_index"])

    def test_partial_foreground_does_not_win(self):
        source = detection_rows(boxes=[[20, -30, 60, 100], [65, 10, 90, 75]])
        self.assertEqual(self.select(source)["selected_output_index"], 1)

    def test_no_people_or_small_bodies(self):
        for boxes in ([], [[10, 10, 20, 25]]):
            with self.subTest(boxes=boxes):
                self.assertEqual(self.select(detection_rows(boxes=boxes))["reason_codes"],
                                 ["no_sustained_full_body_candidate"])

    def test_nonperson_and_low_score_never_initialize(self):
        for key, value in (("class_id", 2), ("native_score", .69)):
            source = detection_rows(boxes=[[35, 10, 65, 90]])
            for row in source:
                row["candidates"][0][key] = value
            self.assertEqual(self.select(source)["status"], "insufficient_evidence")

    def test_short_clip_is_not_sufficient_observation(self):
        self.assertEqual(self.select(detection_rows(count=3))["reason_codes"],
                         ["insufficient_observation_duration"])

    def test_terminal_break_cannot_pick_later_person(self):
        source = detection_rows(boxes=[[35, 10, 65, 90]])
        source[17]["candidates"] = []
        result = self.select(source)
        self.assertEqual(result["reason_codes"], ["terminal_subject_track_break"])
        self.assertIsNone(result["selected_output_index"])
        self.assertIsNone(result["tracks"][18]["selected_bbox_xyxy_px"])

    def test_output_indices_can_change_with_same_geometric_track(self):
        source = detection_rows(boxes=[[35, 10, 65, 90]])
        for i, row in enumerate(source):
            row["candidates"][0]["output_index"] = i
        self.assertEqual(self.select(source)["tracks"][-1]["selected_output_index"], 19)

    def test_cropped_operator_evidence_is_rejected(self):
        for key, value in (("operator_roi", [.2, 0, .8, 1]),
                           ("detector_input_geometry", {"crop_xyxy_px": [10, 0, 90, 100], "source_size": [100, 100]})):
            source = detection_rows()
            source[5][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.select(source)

    def test_duplicate_indices_and_bad_time_are_not_silent(self):
        source = detection_rows()
        source[0]["candidates"][1]["output_index"] = 0
        with self.assertRaises(ValueError):
            self.select(source)
        source = detection_rows()
        source[1]["timestamp_ms"] += 1.01
        with self.assertRaises(ValueError):
            self.select(source)

    def test_conflicting_geometry_cannot_hide_an_operator_crop(self):
        source = detection_rows()
        source[5]["detector_geometry"] = {"source_size": [100, 100], "crop_xyxy_px": [10, 0, 90, 100]}
        with self.assertRaises(ValueError):
            self.select(source)

    def test_dimensions_and_fps_reject_boolean_or_float(self):
        for kwargs in ({"width": True, "height": 100, "fps_fraction": "30"},
                       {"width": 100, "height": 100, "fps_fraction": 30.0},
                       {"width": 100, "height": 100, "fps_fraction": "0"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                select_automatic_subject(detection_rows(), **kwargs)


if __name__ == "__main__":
    unittest.main()
