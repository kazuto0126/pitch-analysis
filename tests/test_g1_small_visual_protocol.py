"""Synthetic-only request, strict response and frozen decision-rule checks."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


_SCRIPT = Path(__file__).resolve().parents[1] / "scripts/g1_small_visual_protocol.py"
_SPEC = importlib.util.spec_from_file_location("g1_small_visual_protocol", _SCRIPT)
protocol = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(protocol)


def prediction(status="complete", samples=(0, 7, 15)):
    return {"status": status, **dict(zip(protocol.SAMPLE_FIELDS,
            samples if status == "complete" else (None, None, None)))}


def response(value):
    return {"choices": [{"message": {"content": json.dumps(value)}}]}


def labels():
    result = {f"R{index:02d}": ("complete" if index % 3 == 1 else
                              "missing_preparation" if index % 3 == 2 else
                              "missing_follow_through") for index in range(1, 13)}
    result.update(C01="complete", C02="missing_preparation", C03="missing_follow_through",
                  L01="complete", L02="complete", L03="missing_preparation", L04="missing_follow_through")
    return result


def initial_predictions():
    return {view: prediction(truth) for view, truth in labels().items() if not view.startswith("L")}


class RequestTests(unittest.TestCase):
    def test_fixed_request_has_only_neutral_samples_and_png_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            images = []
            payloads = []
            for index in range(16):
                # Deliberately sensitive filenames must never enter the request.
                image = Path(folder) / f"L01_left_complete_12seconds_frame{index}.png"
                payload = b"\x89PNG\r\n\x1a\n" + bytes([index])
                image.write_bytes(payload)
                images.append(image)
                payloads.append(payload)
            request = protocol.make_request(images)
        self.assertEqual(request["model"], "g1-small-visual")
        self.assertEqual((request["temperature"], request["seed"], request["max_tokens"],
                          request["cache_prompt"]), (0, 0, 128, False))
        content = request["messages"][0]["content"]
        self.assertEqual(content[0], {"type": "text", "text": protocol.PROMPT})
        self.assertEqual(len(content), 33)
        import base64
        for index in range(16):
            self.assertEqual(content[1 + 2 * index], {"type": "text", "text": f"Sample {index}"})
            url = content[2 + 2 * index]["image_url"]["url"]
            self.assertTrue(url.startswith("data:image/png;base64,"))
            self.assertEqual(base64.b64decode(url.split(",", 1)[1]), payloads[index])
        serialized = json.dumps(request)
        for sensitive in ("L01", "left", "12seconds", "frame0", str(images[0])):
            self.assertNotIn(sensitive, serialized)
        schema = request["response_format"]["json_schema"]
        self.assertTrue(schema["strict"])
        self.assertEqual(schema["schema"], protocol.RESPONSE_SCHEMA)
        schema["schema"]["required"].clear()
        self.assertEqual(len(protocol.RESPONSE_SCHEMA["required"]), 4)

    def test_schema_requires_exact_fields_and_bounded_nullable_indices(self):
        schema = protocol.RESPONSE_SCHEMA
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), {"status", *protocol.SAMPLE_FIELDS})
        self.assertEqual(schema["properties"]["status"]["enum"], list(protocol.STATUSES))
        for field in protocol.SAMPLE_FIELDS:
            self.assertEqual(schema["properties"][field],
                             {"type": ["integer", "null"], "minimum": 0, "maximum": 15})

    def test_wrong_image_count_and_non_png_fail_without_model_calls(self):
        for images in ([], [Path("missing")] * 15, [Path("missing")] * 17):
            with self.assertRaisesRegex(ValueError, "sixteen"):
                protocol.make_request(images)
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / "sample.png"
            image.write_bytes(b"not PNG")
            with self.assertRaisesRegex(ValueError, "PNG"):
                protocol.make_request([image] * 16)


class ResponseTests(unittest.TestCase):
    def test_all_valid_classes_and_exact_endpoints(self):
        for status in protocol.STATUSES:
            value = prediction(status)
            self.assertEqual(protocol.parse_response(response(value)), value)
        value = prediction(samples=(0, 1, 15))
        self.assertEqual(protocol.parse_response(response(value)), value)

    def test_non_json_fences_duplicates_nonfinite_and_envelope_errors_are_rejected(self):
        for content in ("not JSON", "```json\n{}\n```", "{} trailing", "[]", "null",
                        '{"status":"unknown","status":"complete"}',
                        '{"status":"unknown","preparation_sample":NaN}',
                        '{"status":"unknown","preparation_sample":Infinity}'):
            with self.subTest(content=content), self.assertRaises(ValueError):
                protocol.parse_response({"choices": [{"message": {"content": content}}]})
        for envelope in ({}, {"choices": []}, {"choices": {}}, {"choices": [None]},
                         {"choices": [{"message": {"content": {}}}]}, None):
            with self.subTest(envelope=envelope), self.assertRaises(ValueError):
                protocol.parse_response(envelope)

    def test_index_types_range_order_nulls_and_extra_fields_are_not_repaired(self):
        for samples in ((True, 7, 15), (0., 7, 15), (-1, 7, 15), (0, 7, 16),
                        (0, 7, 7), (7, 0, 15), (None, 7, 15), (0, "7", 15)):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                protocol.parse_response(response(prediction(samples=samples)))
        for status in protocol.STATUSES[1:]:
            value = prediction(status)
            value["delivery_sample"] = 7
            with self.assertRaises(ValueError):
                protocol.parse_response(response(value))
        for value in ({**prediction(), "note": "extra"}, {"status": "unknown"},
                      {**prediction(), "status": "uncertain"}):
            with self.assertRaises(ValueError):
                protocol.parse_response(response(value))


class ScoreTests(unittest.TestCase):
    def test_perfect_initial_and_left_stages_pass_without_mutating_predictions(self):
        outputs = initial_predictions()
        original = deepcopy(outputs)
        result = protocol.score_stage(outputs, labels(), "initial")
        self.assertTrue(result["passed"])
        self.assertEqual(result["counts"], {"TP": 5, "FN": 0, "FP": 0, "TN": 10})
        self.assertEqual(outputs, original)
        left = {view: prediction(truth) for view, truth in labels().items() if view.startswith("L")}
        self.assertTrue(protocol.score_stage(left, labels(), "left")["passed"])

    def test_unknown_complete_is_false_negative_and_all_reject_cannot_pass(self):
        outputs = {view: prediction("unknown") for view in initial_predictions()}
        result = protocol.score_stage(outputs, labels(), "initial")
        self.assertFalse(result["passed"])
        self.assertEqual(result["counts"], {"TP": 0, "FN": 5, "FP": 0, "TN": 10})
        self.assertEqual(result["confusion_matrix"]["complete"]["unknown"], 5)
        full = next(case for case in result["cases"] if case["view_id"] == "R01")
        self.assertTrue(full["FN"])
        self.assertEqual((full["truth"], full["prediction"], full["status"]),
                         ("complete", "unknown", "validated"))

    def test_one_r_false_accept_is_allowed_but_two_or_c_false_accept_fail(self):
        outputs = initial_predictions()
        outputs["R02"] = prediction()
        self.assertTrue(protocol.score_stage(outputs, labels(), "initial")["passed"])
        outputs["R03"] = prediction()
        self.assertFalse(protocol.score_stage(outputs, labels(), "initial")["passed"])
        outputs = initial_predictions()
        outputs["C02"] = prediction()
        self.assertFalse(protocol.score_stage(outputs, labels(), "initial")["passed"])

    def test_wrong_truncation_reason_is_kept_in_four_class_confusion(self):
        outputs = initial_predictions()
        outputs["R02"] = prediction("missing_follow_through")
        result = protocol.score_stage(outputs, labels(), "initial")
        self.assertTrue(result["passed"])
        self.assertEqual(result["confusion_matrix"]["missing_preparation"]["missing_follow_through"], 1)
        case = next(case for case in result["cases"] if case["view_id"] == "R02")
        self.assertFalse(case["classification_correct"])
        self.assertFalse(case["FP"])
        self.assertFalse(case["FN"])

    def test_missing_outputs_are_explicit_and_cannot_improve_passage(self):
        outputs = initial_predictions()
        del outputs["R02"]
        result = protocol.score_stage(outputs, labels(), "initial")
        self.assertFalse(result["passed"])
        self.assertEqual(result["missing_view_ids"], ["R02"])
        case = next(case for case in result["cases"] if case["view_id"] == "R02")
        self.assertEqual(case["status"], "missing_output")
        self.assertEqual(case["prediction"], "unknown")

    def test_invalid_predictions_or_labels_are_not_silently_unknown(self):
        outputs = initial_predictions()
        outputs["R02"] = {"status": "unknown"}
        with self.assertRaises(ValueError):
            protocol.score_stage(outputs, labels(), "initial")
        for stage in ("R", "C", "L", "other"):
            with self.assertRaises(ValueError):
                protocol.score_stage(initial_predictions(), labels(), stage)
        wrong = labels()
        wrong["R01"] = "unknown"
        with self.assertRaises(ValueError):
            protocol.score_stage(initial_predictions(), wrong, "initial")

    def test_left_requires_both_complete_and_both_truncated_cases(self):
        left = {view: prediction(truth) for view, truth in labels().items() if view.startswith("L")}
        left["L02"] = prediction("unknown")
        self.assertFalse(protocol.score_stage(left, labels(), "left")["passed"])
        left["L02"] = prediction()
        left["L04"] = prediction()
        self.assertFalse(protocol.score_stage(left, labels(), "left")["passed"])


if __name__ == "__main__":
    unittest.main()
