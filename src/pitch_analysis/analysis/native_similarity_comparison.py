"""Pure same-hand comparison with one common feature mask and complete-roster ranking.

Distances describe normalized model XY, not accuracy, biomechanics or a
percentage similarity. No source files, predictions or human labels are read
or changed by this module.
"""
from __future__ import annotations

from copy import deepcopy
import re
from statistics import median

from .native_similarity import GROUPS, POLICY, sufficient_groups
from .native_similarity_dtw import _validate_features, align_native_features


MIN_REFERENCE_PITCHES = 3


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _validate_comparison_features(features: dict, label: str) -> None:
    _validate_features(features, label)
    if features.get("policy") != POLICY:
        raise ValueError(f"{label}: features must use the current native similarity policy")
    if features.get("throwing_side") not in ("LEFT", "RIGHT"):
        raise ValueError(f"{label}: explicit throwing_side is required")
    if not _sha(features.get("source_video_sha256")):
        raise ValueError(f"{label}: source_video_sha256 must be a lowercase SHA256")
    if features.get("status") not in ("features_prepared", "insufficient_evidence"):
        raise ValueError(f"{label}: unsupported feature preparation status")
    groups = features.get("eligible_groups")
    if (not isinstance(groups, list) or not all(isinstance(group, str) for group in groups)
            or len(groups) != len(set(groups)) or not set(groups) <= set(GROUPS)):
        raise ValueError(f"{label}: eligible_groups must be unique canonical groups")


def _feature_evidence(features: dict | None) -> dict | None:
    """Expose original denominators; never reconstruct coverage from samples."""
    if features is None:
        return None
    stats = features.get("groups", {})
    return {"status": features["status"], "fps_fraction": features.get("fps_fraction"),
            "original_frame_count": features.get("original_frame_count"),
            "window": deepcopy(features.get("window")),
            "comparison_sample_count": features.get("sample_count"),
            "unique_sampled_source_frames": features.get("unique_sampled_source_frames"),
            "coordinate_presence_is_accuracy": False,
            "groups": {group: {
                "eligible": group in features["eligible_groups"],
                **{key: stats.get(group, {}).get(key) for key in (
                    "raw_coordinate_frames", "normalized_raw_frames", "raw_frame_denominator",
                    "coordinate_coverage", "normalized_coverage")}}
                for group in GROUPS}}


def _validate_inputs(query: dict, references: list[dict], roster: list[dict]) -> dict[str, dict]:
    _validate_comparison_features(query, "query")
    if not isinstance(roster, list) or len(roster) != 6:
        raise ValueError("roster must contain exactly six pitchers")
    people = {}
    for person in roster:
        if (not isinstance(person, dict) or not _text(person.get("id"))
                or not _text(person.get("display_name")) or person.get("throws") not in ("LEFT", "RIGHT")):
            raise ValueError("each roster entry requires id, display_name and LEFT/RIGHT throws")
        if person["id"] in people:
            raise ValueError("roster pitcher IDs must be unique")
        people[person["id"]] = person
    if any(sum(person["throws"] == side for person in roster) != 3 for side in ("LEFT", "RIGHT")):
        raise ValueError("roster must have three pitchers of each throwing side")
    if not isinstance(references, list):
        raise ValueError("references must be a list")
    sources, pitches = set(), set()
    for index, reference in enumerate(references):
        label = f"references[{index}]"
        if (not isinstance(reference, dict) or not _text(reference.get("pitcher_id"))
                or reference["pitcher_id"] not in people or not _text(reference.get("pitch_id"))):
            raise ValueError(f"{label}: a known pitcher_id and nonempty pitch_id are required")
        side = reference.get("throwing_side")
        source = reference.get("source_video_sha256")
        if side != people[reference["pitcher_id"]]["throws"] or not _sha(source):
            raise ValueError(f"{label}: roster throwing side and valid source SHA256 are required")
        features = reference.get("features")
        if features is None:
            reasons = reference.get("reason_codes")
            if (reference.get("status") != "excluded" or not isinstance(reasons, list)
                    or not reasons or not all(_text(reason) for reason in reasons)):
                raise ValueError(f"{label}: absent features require an explicit excluded source and reasons")
        else:
            _validate_comparison_features(features, f"{label}.features")
            if features["throwing_side"] != side or features["source_video_sha256"] != source:
                raise ValueError(f"{label}: reference provenance must match its feature provenance")
        identity = reference["pitcher_id"], reference["pitch_id"]
        if source in sources or identity in pitches:
            raise ValueError(f"{label}: duplicate reference source SHA256 or pitcher/pitch identity")
        sources.add(source)
        pitches.add(identity)
    return people


def compare_native_query(query_features: dict, references: list[dict], roster: list[dict]) -> dict:
    """Compare against a common mask; rank only with three valid clips per peer.

    Every reference is reported, including other-hand, self-source, unprepared
    and unalignable clips. Duplicate references or inconsistent contracts raise
    ``ValueError`` rather than silently increasing a pitcher's sample count.
    Per-group medians use only aligned clips with a non-null group distance and
    expose their own denominator. Missing peers prevent any overall ranking.
    """
    _validate_inputs(query_features, references, roster)
    side = query_features["throwing_side"]
    records, ready = [], []
    for reference in references:
        reasons = []
        if reference["throwing_side"] != side:
            status, reasons = "not_applicable", ["different_throwing_side"]
        elif reference["source_video_sha256"] == query_features["source_video_sha256"]:
            status, reasons = "excluded", ["same_source_as_query"]
        elif reference.get("features") is None:
            status, reasons = "excluded", ["reference_features_unavailable", *reference["reason_codes"]]
        elif reference["features"]["status"] != "features_prepared":
            status, reasons = "unavailable", ["reference_features_not_prepared"]
        else:
            status = "pending"
            ready.append(reference)
        records.append({key: reference[key] for key in
                        ("pitcher_id", "pitch_id", "throwing_side", "source_video_sha256")})
        records[-1].update(status=status, reason_codes=reasons, alignment=None,
                           feature_evidence=_feature_evidence(reference.get("features")),
                           source_frame_count=reference.get("frame_count", (reference.get("features") or {}).get("original_frame_count")),
                           source_fps_fraction=reference.get("fps_fraction", (reference.get("features") or {}).get("fps_fraction")),
                           source_exclusion_reason_codes=list(reference.get("reason_codes", [])),
                           pointwise_reliability="unknown", usable_for_analysis=None)

    common = set(query_features["eligible_groups"])
    for reference in ready:
        common.intersection_update(reference["features"]["eligible_groups"])
    global_groups = [group for group in GROUPS if group in common]
    common_group_evidence = {}
    for group in GROUPS:
        missing = [{"pitcher_id": row["pitcher_id"], "pitch_id": row["pitch_id"]} for row in ready
                   if group not in row["features"]["eligible_groups"]]
        excluded_reasons = ([] if group in query_features["eligible_groups"]
                            else ["query_group_coverage_insufficient"])
        if missing:
            excluded_reasons.append("reference_group_coverage_insufficient")
        common_group_evidence[group] = {"included": group in global_groups,
                                       "reason_codes": excluded_reasons,
                                       "ineligible_references": missing}
    reasons = []
    if query_features["status"] != "features_prepared":
        reasons.append("query_features_not_prepared")
    if not sufficient_groups(global_groups):
        reasons.append("insufficient_global_group_coverage")
    evidence_available = not reasons
    for reference, record in zip(references, records, strict=True):
        if record["status"] != "pending":
            continue
        if not evidence_available:
            record.update(status="unavailable", reason_codes=list(reasons))
            continue
        alignment = align_native_features(query_features, reference["features"], groups=global_groups)
        record.update(status="compared" if alignment["status"] == "aligned" else "unavailable",
                      reason_codes=list(alignment["reason_codes"]), alignment=alignment)

    pitchers = []
    for person in roster:
        assigned = [record for record in records if record["pitcher_id"] == person["id"]]
        valid = [record["alignment"] for record in assigned if record["status"] == "compared"]
        applicable = person["throws"] == side
        enough = applicable and len(valid) >= MIN_REFERENCE_PITCHES
        distances, denominators = {}, {}
        for group in global_groups:
            values = [alignment["group_summaries"][group]["mean_distance"] for alignment in valid
                      if alignment["group_summaries"][group]["mean_distance"] is not None]
            distances[group] = median(values) if enough and values else None
            denominators[group] = len(values)
        status = ("not_applicable" if not applicable else
                  "compared" if enough else "insufficient_reference_pitches")
        group_evidence = {}
        for group in GROUPS:
            group_status = ("not_applicable" if not applicable else
                            "excluded_from_common_mask" if group not in global_groups else
                            "compared" if enough and denominators[group] else
                            "insufficient_reference_pitches" if denominators[group] else "no_aligned_group_samples")
            group_evidence[group] = {"status": group_status,
                "median_distance": distances.get(group), "valid_reference_count": denominators.get(group, 0),
                "total_reference_count": len(assigned), "included_in_common_mask": group in global_groups,
                "reason_codes": (["different_throwing_side"] if not applicable else
                    [] if group_status == "compared" else
                    common_group_evidence[group]["reason_codes"] or [group_status])}
        pitchers.append({"pitcher_id": person["id"], "display_name": person["display_name"],
                         "throwing_side": person["throws"], "status": status,
                         "reference_count": len(assigned), "valid_reference_count": len(valid),
                         "feature_reference_count": sum(row["feature_evidence"] is not None for row in assigned),
                         "feature_ready_reference_count": sum(row["feature_evidence"] is not None and
                             row["feature_evidence"]["status"] == "features_prepared" for row in assigned),
                         "minimum_reference_pitches": MIN_REFERENCE_PITCHES,
                         "distance": median([alignment["distance"] for alignment in valid]) if enough else None,
                         "per_group_median_distances": distances,
                         "per_group_valid_reference_counts": denominators, "rank": None,
                         "per_group_evidence": group_evidence,
                         "reason_codes": ([] if enough else ["different_throwing_side"] if not applicable
                                          else ["insufficient_reference_pitches"]),
                         "pointwise_reliability": "unknown", "usable_for_analysis": None})

    peers = [person for person in pitchers if person["throwing_side"] == side]
    complete = evidence_available and all(person["status"] == "compared" for person in peers)
    ranking = None
    if complete:
        ranking = []
        previous, rank = None, 0
        for index, person in enumerate(sorted(peers, key=lambda row: row["distance"]), start=1):
            if previous is None or person["distance"] != previous:
                rank = index
            previous = person["distance"]
            person["rank"] = rank
            ranking.append({"pitcher_id": person["pitcher_id"], "display_name": person["display_name"],
                            "distance": person["distance"], "rank": rank})
    if evidence_available and not complete:
        reasons.append("incomplete_reference_coverage")
    counts = {"total_references": len(records),
              "same_side_references": sum(record["throwing_side"] == side for record in records),
              "ready_nonself_references": len(ready),
              "aligned_references": sum(record["status"] == "compared" for record in records),
              "alignment_attempts": sum(record["alignment"] is not None for record in records),
              "self_source_exclusions": sum("same_source_as_query" in record["reason_codes"] for record in records),
              "other_side_references": sum(record["status"] == "not_applicable" for record in records),
              "unprepared_references": sum(record["feature_evidence"] is None or
                  record["feature_evidence"]["status"] != "features_prepared" for record in records),
              "missing_feature_references": sum(record["feature_evidence"] is None for record in records),
              "unalignable_references": sum(record["alignment"] is not None and record["status"] == "unavailable"
                                             for record in records),
              "same_side_pitchers": len(peers), "compared_pitchers": sum(person["status"] == "compared" for person in peers)}
    return {"schema_version": "native-similarity-comparison-v1",
            "evidence_contract_version": "native-comparison-evidence-v1",
            "status": "compared" if complete else "incomplete_reference_coverage" if evidence_available else "insufficient_evidence",
            "reason_codes": reasons, "policy": deepcopy(POLICY), "query_throwing_side": side,
            "query_source_video_sha256": query_features["source_video_sha256"],
            "query_feature_evidence": _feature_evidence(query_features),
            "common_group_evidence": common_group_evidence,
            "global_groups": global_groups, "counts": counts, "reference_comparisons": records,
            "exclusions": [{key: record[key] for key in ("pitcher_id", "pitch_id", "status", "reason_codes")}
                           for record in records if record["status"] in ("excluded", "not_applicable")
                           or "reference_features_not_prepared" in record["reason_codes"]],
            "pitchers": pitchers, "ranking": ranking,
            "pointwise_reliability": "unknown", "usable_for_analysis": None,
            "new_inference_calls": 0, "new_ground_truth_labels": 0}
