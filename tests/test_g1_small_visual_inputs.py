"""Only synthetic MP4 decoding; no real material or model inference."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from pitch_analysis.native_pose_io import reference, sha256
from scripts.g1_small_visual_inputs import _sample_indices, extract_samples


class SmallVisualInputTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.video = self.root / "pitcher_name_complete_RIGHT.mp4"
        self.native = self.root / "native.jsonl"
        writer = cv2.VideoWriter(str(self.video), cv2.VideoWriter_fourcc(*"mp4v"), 30., (64, 48))
        self.assertTrue(writer.isOpened())
        try:
            for index in range(32):
                frame = np.zeros((48, 64, 3), dtype=np.uint8)
                frame[:, :32] = (20, 20 + index, 220)
                frame[:, 32:] = (20, 200, 20 + index)
                writer.write(frame)
        finally:
            writer.release()
        self.rows = []
        capture = cv2.VideoCapture(str(self.video), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
        try:
            while True:
                okay, frame = capture.read()
                if not okay:
                    break
                self.rows.append({"frame_index":len(self.rows),"source_video_sha256":sha256(self.video),
                    "image_size":{"width":64,"height":48},
                    "decoded_bgr_sha256":hashlib.sha256(frame.tobytes()).hexdigest(),
                    "input_geometry":{"sdk_geometry":{"person_bbox_xyxy_px":[10.25,8.5,49.75,37.5]}},
                    "pitch_id":"GT_IDENTITY_DO_NOT_COPY","landmarks":{"secret":"GT_LABEL_DO_NOT_COPY"}})
        finally:
            capture.release()
        self.assertEqual(len(self.rows),32)
        self.native.write_text("".join(json.dumps(r)+"\n" for r in self.rows),encoding="utf-8")
        self.view = {"source_video_ref":reference(self.root,self.video),
                     "native_keypoints_ref":reference(self.root,self.native),
                     "first_source_frame":2,"last_source_frame_inclusive":30,
                     "sample_source_indices":_sample_indices(2,30),
                     "proposed_shared_roi_xyxy_px":[6,5,54,41],
                     "id":"R99","label":"GT_LABEL_DO_NOT_COPY","side":"GT_SIDE_DO_NOT_COPY",
                     "identity":"GT_IDENTITY_DO_NOT_COPY","sample_bboxes":"not consulted"}
        self.output = self.root / "samples"

    def update_native(self):
        self.native.write_text("".join(json.dumps(r)+"\n" for r in self.rows),encoding="utf-8")
        self.view["native_keypoints_ref"] = reference(self.root,self.native)

    def test_frozen_half_up_positions_include_both_original_endpoints(self):
        self.assertEqual(_sample_indices(43,334),[43,62,82,101,121,140,159,179,198,218,237,256,276,295,315,334])
        self.assertEqual(_sample_indices(84,421),[84,106,129,151,174,196,219,241,264,286,309,331,354,376,399,421])
        bad = deepcopy(self.view)
        bad["sample_source_indices"][3] += 1
        with patch("scripts.g1_small_visual_inputs.cv2.VideoCapture") as decoder:
            with self.assertRaisesRegex(ValueError,"half-up"):
                extract_samples(self.root,bad,self.output)
        decoder.assert_not_called()

    def test_exact_source_pixels_letterbox_orientation_and_neutral_evidence(self):
        before = (sha256(self.video),sha256(self.native))
        result = extract_samples(self.root,self.view,self.output)
        self.assertEqual([p.name for p in result["image_paths"]],[f"{i:02d}.png" for i in range(16)])
        evidence = result["evidence"]
        self.assertEqual(evidence,json.loads((self.output/"input_evidence.json").read_text()))
        self.assertEqual(evidence["shared_roi_xyxy_px"],[6,5,54,41])
        self.assertEqual(evidence["samples"][0]["resized_size"],[512,384])
        self.assertEqual(evidence["samples"][0]["offset_xy"],[0,64])
        image = cv2.imread(str(result["image_paths"][0]))
        self.assertEqual(image.shape,(512,512,3))
        self.assertFalse(image[:64].any())
        self.assertFalse(image[448:].any())
        self.assertGreater(int(image[256,50,2]),int(image[256,50,1])+100)
        self.assertGreater(int(image[256,460,1]),int(image[256,460,2])+100)
        for index,row in enumerate(evidence["samples"]):
            self.assertEqual(row["sample_index"],index)
            self.assertEqual(row["decoded_bgr_sha256"],self.rows[row["source_frame_index"]]["decoded_bgr_sha256"])
            self.assertEqual(row["png_sha256"],sha256(result["image_paths"][index]))
        payload = json.dumps(evidence)
        for forbidden in ("label","side","identity","pitcher_name","GT_","R99","landmarks"):
            self.assertNotIn(forbidden,payload)
        self.assertEqual((sha256(self.video),sha256(self.native)),before)

    def test_union_padding_clamps_to_source_extent(self):
        self.rows[2]["input_geometry"]["sdk_geometry"]["person_bbox_xyxy_px"] = [-8,-4,70,53]
        self.update_native()
        self.view["proposed_shared_roi_xyxy_px"] = [0,0,64,48]
        result = extract_samples(self.root,self.view,self.output)
        self.assertEqual(result["evidence"]["shared_roi_xyxy_px"],[0,0,64,48])
        self.assertEqual(result["evidence"]["samples"][0]["resized_size"],[512,384])

    def test_changed_bound_file_is_rejected_before_decoding(self):
        original_video,original_native = self.video.read_bytes(),self.native.read_bytes()
        for target in (self.video,self.native):
            target.write_bytes(b"changed")
            with self.subTest(target=target.name),patch("scripts.g1_small_visual_inputs.cv2.VideoCapture") as decoder:
                with self.assertRaisesRegex(ValueError,"Changed or external"):
                    extract_samples(self.root,self.view,self.output)
                decoder.assert_not_called()
            self.video.write_bytes(original_video)
            self.native.write_bytes(original_native)

    def test_pixel_mismatch_cannot_publish_completed_evidence(self):
        self.rows[2]["decoded_bgr_sha256"] = "0"*64
        self.update_native()
        with self.assertRaisesRegex(ValueError,"Decoded pixels differ"):
            extract_samples(self.root,self.view,self.output)
        self.assertFalse((self.output/"input_evidence.json").exists())

    def test_native_dimensions_and_missing_boxes_fail_without_a_completed_manifest(self):
        for row in self.rows:
            row["image_size"]["width"] = 65
        self.update_native()
        with self.assertRaisesRegex(ValueError,"dimensions changed"):
            extract_samples(self.root,self.view,self.output)
        self.assertFalse((self.output/"input_evidence.json").exists())
        for row in self.rows:
            row["image_size"]["width"] = 64
        self.rows[2]["input_geometry"] = {}
        self.update_native()
        with self.assertRaisesRegex(ValueError,"Missing native box"):
            extract_samples(self.root,self.view,self.root/"missing")

    def test_frozen_roi_mismatch_is_not_silently_replaced(self):
        self.view["proposed_shared_roi_xyxy_px"] = [0,0,64,48]
        with patch("scripts.g1_small_visual_inputs.cv2.VideoCapture") as decoder:
            with self.assertRaisesRegex(ValueError,"frozen preflight"):
                extract_samples(self.root,self.view,self.output)
            decoder.assert_not_called()

    def test_post_decode_source_change_is_rejected_and_partial_outputs_are_not_overwritten(self):
        capture_type = cv2.VideoCapture
        native_path = self.native
        class ChangedOnRelease:
            def __init__(self,*args):
                self.capture = capture_type(*args)
            def isOpened(self):return self.capture.isOpened()
            def get(self,key):return self.capture.get(key)
            def read(self):return self.capture.read()
            def release(self):
                self.capture.release()
                native_path.write_bytes(b"changed during decoding")
        with patch("scripts.g1_small_visual_inputs.cv2.VideoCapture",ChangedOnRelease):
            with self.assertRaisesRegex(ValueError,"changed during sample extraction"):
                extract_samples(self.root,self.view,self.output)
        self.assertFalse((self.output/"input_evidence.json").exists())
        before = (self.output/"00.png").read_bytes()
        with self.assertRaisesRegex(ValueError,"fresh"):
            extract_samples(self.root,self.view,self.output)
        self.assertEqual((self.output/"00.png").read_bytes(),before)


if __name__ == "__main__":
    unittest.main()
