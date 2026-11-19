"""Frozen request/response contract and post-hoc scoring for one visual trial.

Request construction sees only sixteen prepared PNGs. Human labels enter only
``score_stage``; its caller must first save every raw model response for a stage.
This module performs no inference, frame selection, networking or GT edits.
"""

from __future__ import annotations

import base64
from copy import deepcopy
import json
from pathlib import Path


PROMPT = """The 16 images numbered 0 through 15 show one clip in time order.
Judge whether the visible pitcher is shown preparing before beginning
the delivery and completing the follow-through and recovery afterwards.
Choose complete only if the same pitcher and all of these stages are
clearly visible in order. Starting mid-delivery is missing_preparation;
ending before recovery finishes is missing_follow_through. If both ends
are missing, the person or pitch count is unclear, or evidence is not
clear, choose unknown. Do not infer missing stages from the middle.
Return one JSON object with status, preparation_sample, delivery_sample,
and recovery_sample. For complete, choose three strictly increasing
integer sample numbers from 0 to 15 that show those stages.
For every other status, all three sample fields must be null.
"""

STATUSES = ("complete", "missing_preparation", "missing_follow_through", "unknown")
SAMPLE_FIELDS = ("preparation_sample", "delivery_sample", "recovery_sample")
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": list(STATUSES)},
        **{field: {"type": ["integer", "null"], "minimum": 0, "maximum": 15}
           for field in SAMPLE_FIELDS},
    },
    "required": ["status", *SAMPLE_FIELDS],
    "additionalProperties": False,
}


def make_request(images: list[Path]) -> dict:
    """Encode fixed-order PNG contents without filenames or review metadata."""
    if not isinstance(images, list) or len(images) != 16:
        raise ValueError("Exactly sixteen PNG paths are required")
    content = [{"type": "text", "text": PROMPT}]
    for index, image in enumerate(images):
        payload = Path(image).read_bytes()
        if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Every sample must be a PNG")
        content.extend([
            {"type": "text", "text": f"Sample {index}"},
            {"type": "image_url", "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(payload).decode("ascii")}},
        ])
    return {
        "model": "g1-small-visual",
        "messages": [{"role": "user", "content": content}],
        "temperature": 0,
        "seed": 0,
        "max_tokens": 128,
        "cache_prompt": False,
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "g1_completeness", "strict": True,
            "schema": deepcopy(RESPONSE_SCHEMA)}},
    }


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"Nonfinite JSON constant: {value}")


def _validate_prediction(value):
    if not isinstance(value, dict) or set(value) != {"status", *SAMPLE_FIELDS}:
        raise ValueError("Exactly the four required response fields are required")
    status = value["status"]
    if not isinstance(status, str) or status not in STATUSES:
        raise ValueError("Unknown response status")
    samples = [value[field] for field in SAMPLE_FIELDS]
    if status == "complete":
        if (any(type(sample) is not int or not 0 <= sample <= 15 for sample in samples)
                or not samples[0] < samples[1] < samples[2]):
            raise ValueError("Complete requires three increasing integer samples from 0 to 15")
    elif any(sample is not None for sample in samples):
        raise ValueError("Non-complete responses require three null samples")
    return value


def parse_response(response: dict) -> dict:
    """Strictly parse one model answer; never repair, strip fences or retry it."""
    try:
        if not isinstance(response, dict):
            raise ValueError("Expected a chat-completion response object")
        choices = response["choices"]
        if not isinstance(choices, list) or not choices:
            raise ValueError("Expected a nonempty choices list")
        content = choices[0]["message"]["content"]
        if not isinstance(content, str):
            raise ValueError("Expected a JSON string in message.content")
        parsed = json.loads(content, object_pairs_hook=_unique_object,
                            parse_constant=_reject_constant)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        raise ValueError("Malformed chat-completion JSON response") from error
    return _validate_prediction(parsed)


def score_stage(outputs: dict, labels: dict, stage: str) -> dict:
    """Score only a saved stage using frozen ``initial`` or ``left`` rules.

    ``initial`` comprises R01--R12 and C01--C03; ``left`` comprises L01--L04.
    Labels are class strings. Missing outputs are explicitly unknown/missing
    and block passage. Malformed prediction objects raise rather than become
    successful rejections. The caller runs ``left`` only after initial passes.
    """
    if stage not in ("initial", "left"):
        raise ValueError("stage must be initial or left")
    if not isinstance(outputs, dict) or not isinstance(labels, dict):
        raise ValueError("Outputs and labels must be mappings")
    expected = ([f"R{index:02d}" for index in range(1, 13)] + ["C01", "C02", "C03"]
                if stage == "initial" else ["L01", "L02", "L03", "L04"])
    if any(view not in labels or labels[view] not in STATUSES for view in expected):
        raise ValueError("Every stage view requires a valid human class label")
    if stage == "initial":
        r_labels = [labels[view] for view in expected[:12]]
        if (r_labels.count("complete") != 4 or r_labels.count("unknown") != 0
                or labels["C01"] != "complete"
                or any(labels[view] not in STATUSES[1:3] for view in ("C02", "C03"))):
            raise ValueError("Human labels differ from the frozen initial-stage composition")
    elif (any(labels[view] != "complete" for view in ("L01", "L02"))
          or any(labels[view] not in STATUSES[1:3] for view in ("L03", "L04"))):
        raise ValueError("Human labels differ from the frozen left-stage composition")

    missing = [view for view in expected if view not in outputs]
    unexpected = sorted(set(outputs).difference(expected))
    confusion = {truth: {pred: 0 for pred in STATUSES} for truth in STATUSES}
    counts = {key: 0 for key in ("TP", "FN", "FP", "TN")}
    cases = []
    for view in expected:
        prediction = _validate_prediction(outputs[view]) if view in outputs else None
        truth = labels[view]
        pred = prediction["status"] if prediction is not None else "unknown"
        complete_truth, complete_prediction = truth == "complete", pred == "complete"
        kind = ("TP" if complete_prediction else "FN") if complete_truth else (
            "FP" if complete_prediction else "TN")
        counts[kind] += 1
        confusion[truth][pred] += 1
        cases.append({"view_id": view, "truth": truth, "prediction": pred,
                      "status": "validated" if prediction is not None else "missing_output",
                      "FP": kind == "FP", "FN": kind == "FN",
                      "classification_correct": truth == pred,
                      "samples": {field: prediction[field] if prediction is not None else None
                                  for field in SAMPLE_FIELDS}})
    by_id = {case["view_id"]: case for case in cases}
    criteria = {"all_outputs_present": not missing, "no_unexpected_outputs": not unexpected}
    if stage == "initial":
        r_cases = cases[:12]
        criteria.update({
            "r_all_four_complete_accepted": sum(case["truth"] == "complete"
                                                and case["prediction"] == "complete"
                                                for case in r_cases) == 4,
            "r_eight_truncated_false_accepts_at_most_one": sum(case["FP"] for case in r_cases) <= 1,
            "c01_short_complete_accepted": by_id["C01"]["prediction"] == "complete",
            "c02_c03_long_truncated_not_accepted": all(by_id[view]["prediction"] != "complete"
                                                      for view in ("C02", "C03")),
        })
    else:
        criteria.update({
            "l01_l02_complete_accepted": all(by_id[view]["prediction"] == "complete"
                                             for view in ("L01", "L02")),
            "l03_l04_long_truncated_not_accepted": all(by_id[view]["prediction"] != "complete"
                                                      for view in ("L03", "L04")),
        })
    return {"stage": stage, "passed": all(criteria.values()), "criteria": criteria,
            "cases": cases, "counts": counts, "confusion_matrix": confusion,
            "missing_view_ids": missing, "unexpected_view_ids": unexpected}
