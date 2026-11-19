"""Synthetic-only extraction tests: fake callbacks make no model calls."""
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
from scripts.g1_clip_encoder_inputs import _letterbox_224, extract_view
from scripts.g1_small_visual_inputs import _sample_indices


class ClipEncoderInputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.video, self.native = self.root/"synthetic.mp4", self.root/"native.jsonl"
        writer = cv2.VideoWriter(str(self.video),cv2.VideoWriter_fourcc(*"mp4v"),30.,(64,48))
        self.assertTrue(writer.isOpened())
        try:
            for i in range(40):
                image = np.zeros((48,64,3),np.uint8)
                image[:,:32] = (190,30,i)
                image[:,32:] = (i,210,20)
                writer.write(image)
        finally:
            writer.release()
        self.rows = []
        capture = cv2.VideoCapture(str(self.video),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
        try:
            while True:
                okay,image = capture.read()
                if not okay:break
                self.rows.append({"frame_index":len(self.rows),"source_video_sha256":sha256(self.video),
                    "decoded_bgr_sha256":hashlib.sha256(image.tobytes()).hexdigest(),
                    "image_size":{"width":64,"height":48},
                    "input_geometry":{"sdk_geometry":{"person_bbox_xyxy_px":[10.25,8.5,49.75,37.5]}}})
        finally:
            capture.release()
        self.assertEqual(len(self.rows),40)
        self.view = {"id":"not_an_input","first_source_frame":5,"last_source_frame_inclusive":34,
                     "fps_fraction":"30","source_video_ref":reference(self.root,self.video),
                     "label":"DO_NOT_COPY_GT","side":"DO_NOT_COPY_GT","identity":"DO_NOT_COPY_GT"}
        self.save_native()
        self.output = self.root/"output"

    def save_native(self):
        self.native.write_text("".join(json.dumps(r)+"\n" for r in self.rows),encoding="utf-8")
        self.view["native_keypoints_ref"] = reference(self.root,self.native)

    @staticmethod
    def fake_encode(image):
        return np.full(512,float(image[112,30,0]),np.float32)

    def test_exactly_16_bgr_224_calls_stay_inside_view_and_are_durable(self):
        seen = []
        before = (sha256(self.video),sha256(self.native))
        def encode(image):
            if seen:
                self.assertTrue((self.output/f"{len(seen)-1:02d}.npy").is_file())
                self.assertEqual(len((self.output/"features.jsonl").read_text().splitlines()),len(seen))
            self.assertEqual((image.shape,image.dtype),((224,224,3),np.uint8))
            self.assertFalse(image[:28].any())
            self.assertFalse(image[196:].any())
            self.assertGreater(int(image[112,30,0]),int(image[112,30,2])+100)
            seen.append(image.copy())
            return np.full(512,len(seen),np.float32)
        result = extract_view(self.root,self.view,self.output,encode,runtime_context={"encoder":"fake_only"})
        self.assertEqual(result["features"].shape,(16,512))
        self.assertEqual(result["features"].dtype,np.float32)
        self.assertEqual(result["features"][:,0].tolist(),list(range(1,17)))
        self.assertEqual(len(seen),16)
        evidence = result["evidence"]
        indices = _sample_indices(5,34)
        self.assertEqual(evidence["sample_source_indices"],indices)
        self.assertTrue(all(5<=r["source_frame_index"]<=34 for r in evidence["samples"]))
        self.assertEqual(evidence["shared_roi_xyxy_px"],[6,5,54,41])
        self.assertEqual(evidence["samples"][0]["resized_size"],[224,168])
        self.assertEqual(evidence["samples"][0]["offset_xy"],[0,28])
        for index,row in enumerate(evidence["samples"]):
            saved = np.load(self.output/row["feature_file"],allow_pickle=False)
            np.testing.assert_array_equal(saved,result["features"][index])
            self.assertEqual(row["feature_sha256"],sha256(self.output/row["feature_file"]))
            self.assertEqual(row["decoded_bgr_sha256"],self.rows[indices[index]]["decoded_bgr_sha256"])
            self.assertEqual(row["runtime_context"],{"encoder":"fake_only"})
        for marker in ("DO_NOT_COPY_GT","identity","label","side","not_an_input"):
            self.assertNotIn(marker,json.dumps(evidence))
        self.assertEqual((sha256(self.video),sha256(self.native)),before)
        np.testing.assert_array_equal(np.load(self.output/"features.npz")["features"],result["features"])

    def test_encoder_reusing_one_buffer_cannot_rewrite_prior_feature_vectors(self):
        buffer = np.empty(512,np.float32)
        calls = 0
        def encode(image):
            nonlocal calls
            calls += 1
            buffer[:] = calls
            return buffer
        result = extract_view(self.root,self.view,self.output,encode)
        buffer[:] = -999
        self.assertEqual(result["features"][:,0].tolist(),list(range(1,17)))
        self.assertEqual(np.load(self.output/"00.npy")[0],1)

    def test_downscale_goes_directly_to_224_with_area_and_centered_black_padding(self):
        image = np.full((260,520,3),(180,60,20),np.uint8)
        with patch("scripts.g1_clip_encoder_inputs.cv2.resize",wraps=cv2.resize) as resize:
            padded,geometry = _letterbox_224(image,[0,0,512,256])
        resize.assert_called_once()
        self.assertEqual(resize.call_args.args[0].shape,(256,512,3))
        self.assertEqual(resize.call_args.args[1],(224,112))
        self.assertEqual(resize.call_args.kwargs,{"interpolation":cv2.INTER_AREA})
        self.assertEqual(geometry["offset_xy"],[0,56])
        self.assertFalse(padded[:56].any())
        self.assertFalse(padded[168:].any())
        np.testing.assert_array_equal(padded[112,112],[180,60,20])

    def test_missing_box_and_native_sample_are_unknown_without_encoding(self):
        self.rows[5]["input_geometry"] = {}
        self.save_native()
        with patch("scripts.g1_clip_encoder_inputs.cv2.VideoCapture") as decode:
            result = extract_view(self.root,self.view,self.output,self.fail)
        decode.assert_not_called()
        self.assertIsNone(result["features"])
        self.assertEqual(result["evidence"]["reason_codes"],["missing_person_box"])
        self.assertEqual(result["evidence"]["encode_calls_attempted"],0)
        self.rows = self.rows[:20]
        self.save_native()
        result = extract_view(self.root,self.view,self.root/"missing_sample",self.fail)
        self.assertIsNone(result["features"])
        self.assertIn(34,result["evidence"]["missing_sample_frames"])

    def test_source_hash_changes_reject_before_any_encoding(self):
        for target in (self.video,self.native):
            original = target.read_bytes()
            target.write_bytes(b"changed")
            try:
                with self.subTest(path=target.name),self.assertRaisesRegex(ValueError,"Changed or external"):
                    extract_view(self.root,self.view,self.output,self.fail)
                self.assertFalse(self.output.exists())
            finally:
                target.write_bytes(original)

    def test_contradictory_pixel_or_frame_source_evidence_raises(self):
        self.rows[5]["decoded_bgr_sha256"] = "0"*64
        self.save_native()
        with self.assertRaisesRegex(ValueError,"Decoded-pixel SHA"):
            extract_view(self.root,self.view,self.output,self.fail)
        self.assertFalse((self.output/"input_evidence.json").exists())
        self.rows[5]["source_video_sha256"] = "0"*64
        self.save_native()
        with self.assertRaisesRegex(ValueError,"Native source SHA"):
            extract_view(self.root,self.view,self.root/"bad_source",self.fail)
        self.rows[5]["source_video_sha256"] = sha256(self.video)
        self.rows[5]["frame_index"] = 6
        self.save_native()
        with self.assertRaisesRegex(ValueError,"original-frame indices"):
            extract_view(self.root,self.view,self.root/"bad_index",self.fail)

    def test_partial_outputs_survive_later_encoder_failure(self):
        calls = 0
        def encode(image):
            nonlocal calls
            calls += 1
            if calls == 4:raise RuntimeError("synthetic interruption")
            return np.full(512,calls,np.float32)
        with self.assertRaisesRegex(RuntimeError,"synthetic interruption"):
            extract_view(self.root,self.view,self.output,encode)
        self.assertEqual(calls,4)
        self.assertEqual(len(list(self.output.glob("*.npy"))),3)
        self.assertEqual(len((self.output/"features.jsonl").read_text().splitlines()),3)
        self.assertEqual(np.load(self.output/"02.npy")[0],3)
        self.assertFalse((self.output/"input_evidence.json").exists())
        with self.assertRaisesRegex(ValueError,"fresh"):
            extract_view(self.root,self.view,self.output,encode)

    def test_nonfinite_feature_stays_raw_and_view_becomes_unknown(self):
        raw = np.ones(512,np.float32)
        raw[17] = np.nan
        result = extract_view(self.root,self.view,self.output,lambda _:raw)
        self.assertIsNone(result["features"])
        self.assertEqual(result["evidence"]["reason_codes"],["invalid_encoder_feature"])
        self.assertEqual(result["evidence"]["encode_calls_completed"],1)
        self.assertTrue(np.isnan(np.load(self.output/"00.npy")[17]))
        self.assertFalse(result["evidence"]["samples"][0]["feature_valid"])

    def test_range_variant_recomputes_its_own_samples_and_roi_without_cross_view_cache(self):
        self.rows[34]["input_geometry"]["sdk_geometry"]["person_bbox_xyxy_px"] = [-3,-2,70,53]
        self.save_native()
        one = extract_view(self.root,self.view,self.output,self.fake_encode)
        alternate = deepcopy(self.view)
        alternate.update(first_source_frame=10,last_source_frame_inclusive=25)
        two = extract_view(self.root,alternate,self.root/"alternate",self.fake_encode)
        self.assertEqual(one["evidence"]["shared_roi_xyxy_px"],[0,0,64,48])
        self.assertEqual(two["evidence"]["shared_roi_xyxy_px"],[6,5,54,41])
        self.assertEqual(two["evidence"]["sample_source_indices"],list(range(10,26)))
        self.assertEqual(two["evidence"]["encode_calls_completed"],16)
        with self.assertRaisesRegex(ValueError,"inclusive"):
            extract_view(self.root,{**self.view,"first_source_frame":35},self.root/"bad",self.fail)

    def test_after_extraction_hash_check_still_detects_encoder_side_effects(self):
        def encode(image):
            self.native.write_bytes(b"changed while encoding")
            return np.ones(512,np.float32)
        with self.assertRaisesRegex(ValueError,"changed during feature extraction"):
            extract_view(self.root,self.view,self.output,encode)
        self.assertFalse((self.output/"input_evidence.json").exists())
        self.assertTrue((self.output/"00.npy").exists())


if __name__ == "__main__":
    unittest.main()
