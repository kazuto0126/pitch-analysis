"""Versioned result claims; no model, gate, feature, or distance decisions."""
from copy import deepcopy
import json


INPUT_CONDITIONED_SCOPE = "input_conditioned_single_pitch_v1"
LEGACY_SCOPE = "g1_development_diagnostic"
INPUT_CONDITIONED_BLOCKERS = (
    "comparison_validity_not_validated", "cold_query_latency_not_validated",
)


def result_contract(scope=INPUT_CONDITIONED_SCOPE):
    """Return a fresh claims object, keeping saved legacy results distinct."""
    if scope not in (INPUT_CONDITIONED_SCOPE, LEGACY_SCOPE):
        raise ValueError("Unsupported query result scope")
    return {
        "schema_version": "query-result-contract-v1", "scope": scope,
        "complete_single_pitch_required": True,
        "completeness_policy": ("input_precondition_unverified" if scope == INPUT_CONDITIONED_SCOPE
                                else "legacy_automatic_completeness_unresolved"),
        "motion_completeness_confirmed": None,
        "truncated_input_may_produce_distances": True,
        "pointwise_reliability": "unknown",
        "comparison_claim": "same_side_2d_engineering_distance",
        "formal_acceptance": False, "product_ranking_available": False,
    }


def read_result_contract(record):
    """Validate declared claims; absence means legacy, never today's scope."""
    scope = record.get("scope", LEGACY_SCOPE)
    expected = result_contract(scope)
    declared = record.get("result_contract")
    if declared is None:
        if "result_contract" in record or scope != LEGACY_SCOPE:
            raise ValueError("A declared result scope requires its exact contract")
    elif json.dumps(declared, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True):
        raise ValueError("Query result contract differs from its versioned claims")
    for key in ("product_ranking_available", "formal_acceptance"):
        if key in record and record[key] is not False:
            raise ValueError("Unaccepted product claims cannot be displayed")
    if (record.get("ranking") is not None
            or any(person.get("rank") is not None for person in record.get("pitchers", []))):
        raise ValueError("Unaccepted product ranks cannot be displayed")
    if scope == INPUT_CONDITIONED_SCOPE:
        if (record.get("query_motion_completeness_confirmed") is not None
                or record.get("pointwise_reliability", "unknown") != "unknown"):
            raise ValueError("Input conditions cannot establish completeness or joint accuracy")
    return deepcopy(expected)


def matching_result_contract(*records):
    contracts = [read_result_contract(record) for record in records]
    if not contracts or any(contract != contracts[0] for contract in contracts[1:]):
        raise ValueError("Result stages must retain the same versioned scope")
    return contracts[0]
