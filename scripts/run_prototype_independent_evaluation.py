"""Freeze and run the 12+8 engineering-distance evaluation, without changing queries."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time

from pitch_analysis.analysis.native_similarity import sufficient_groups
from pitch_analysis.native_pose_io import BoundReader, read_json, reference, write_json


SCHEMA = "prototype-independent-evaluation-manifest-v1"
FREEZE = "prototype-independent-evaluation-freeze-v1"
RELEASE_VERSION = "native-six-pitchers-v1-20261106"
RELEASE_SHA = "b54d78f843f5db26cbea4a037fd5fdf1da08601303962ac9a072d4ba6905134d"
SIDES = ("LEFT", "RIGHT")
ERROR_CASES = {
    "E01": ("corrupt_file", {"probe_failed", "decode_failed"}),
    "E02": ("unsupported_format", {"unsupported_file_extension", "unsupported_container", "unsupported_codec", "unsupported_pixel_format"}),
    "E03": ("duration_over_limit", {"duration_exceeded"}),
    "E04": ("non_cfr_timeline", {"non_cfr_timeline", "nonmonotonic_pts", "pts_tolerance_exceeded", "fps_timeline_mismatch"}),
    "E05": ("no_subject", {"no_sustained_full_body_candidate"}),
    "E06": ("ambiguous_subject", {"ambiguous_foreground_subjects"}),
    "E07": ("major_body_crop", {"no_sustained_full_body_candidate", "insufficient_body_scale", "insufficient_global_group_coverage"}),
    "E08": ("no_pitch_motion", {"no_sustained_activity", "ambiguous_throwing_side"}),
}
QUERY_IDS = {f"Q{i:02d}" for i in range(1, 13)}
EXCLUSION_FIELDS = ("source_video_sha256", "source_ids", "session_ids", "original_video_ids")


def _local(root, path):
    path = (root / path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Evaluation paths must remain inside the project")
    return path


def _bound(root, ref):
    return BoundReader(root, [ref]).path(ref)


def _read_stage(root, ref, expected):
    path = _bound(root, ref)
    if path != expected.resolve():
        raise ValueError("Case evidence must belong to its own cold-run output")
    return read_json(path)


def _known(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip().lower() not in {"unknown", "pending", "null"}


def _reviewed(review):
    if not isinstance(review, dict) or review.get("status") != "accepted" or not _known(review.get("reviewer")):
        return False
    try:
        stamp = datetime.fromisoformat(review["reviewed_at_utc"])
        return stamp.utcoffset() == timezone.utc.utcoffset(stamp) and _known(review.get("note"))
    except (ValueError, TypeError, KeyError):
        return False


def _read_manifest(root, path):
    manifest = read_json(_local(root, path))
    if manifest.get("schema_version") != SCHEMA or not _known(manifest.get("evaluation_id")):
        raise ValueError("An explicit independent prototype manifest is required")
    release_ref = manifest["reference_release_ref"]
    release_path = _bound(root, release_ref)
    release = read_json(release_path)
    if (release_path.name != "native_reference_release.json" or release_ref["sha256"] != RELEASE_SHA or release.get("release_version") != RELEASE_VERSION
            or release.get("schema_version") != "native-reference-release-v1"
            or release.get("status") != "qualified_reference_catalog"):
        raise ValueError("The fixed six-pitcher reference catalog is required")
    roster = {r["id"]: r["throws"] for r in release["roster"]}
    if Counter(roster.values()) != {"LEFT": 3, "RIGHT": 3}:
        raise ValueError("Reference roster must contain three pitchers per hand")
    exclusion = read_json(_bound(root, manifest["development_exclusion_ref"]))
    if exclusion.get("schema_version") != "prototype-development-exclusions-v1":
        raise ValueError("A versioned development exclusion list is required")
    blocked = {}
    for key in EXCLUSION_FIELDS:
        if not isinstance(exclusion.get(key), list) or not all(_known(x) for x in exclusion[key]):
            raise ValueError(f"Invalid exclusion list: {key}")
        blocked[key] = set(exclusion[key])
    for r in release["records"]:
        provenance = r.get("source_provenance") or {}
        for key, value in (("source_video_sha256", r.get("source_video_sha256")),
                           ("source_ids", provenance.get("original_pitch_id")),
                           ("session_ids", r.get("source_session_id") or provenance.get("session_id") or provenance.get("game_id")),
                           ("original_video_ids", r.get("source_video_id") or provenance.get("source_video_id"))):
            if _known(value):
                blocked[key].add(value)
    cases = manifest.get("cases")
    if (not isinstance(cases, list) or len(cases) != 20 or not all(isinstance(c, dict) for c in cases)
            or {c.get("case_id") for c in cases} != QUERY_IDS | set(ERROR_CASES)):
        raise ValueError("The manifest must keep exactly Q01–Q12 and E01–E08")
    return manifest, release_path, roster, blocked


def validate_manifest(root, path):
    """Check provenance, frozen case composition and bytes without calling the pipeline."""
    root = Path(root).resolve(strict=True)
    manifest, _, _, blocked = _read_manifest(root, path)
    problems, seen = {}, set()
    source_ids = set()
    counts = Counter()
    people = set()
    for case in manifest["cases"]:
        cid, kind = case["case_id"], case.get("kind")
        issues = []
        expected_kind = "error" if cid in ERROR_CASES else None
        if (expected_kind == "error" and kind != "error") or (expected_kind is None and kind not in {"self_recorded", "broadcast"}):
            issues.append("wrong_case_kind")
        ref = case.get("input_ref")
        if ref is None:
            issues.append("missing_input")
        else:
            try:
                video = _bound(root, ref)
                if kind != "error" and video.suffix.lower() != ".mp4":
                    issues.append("query_must_be_mp4")
                if ref["sha256"] in seen or ref["sha256"] in blocked["source_video_sha256"]:
                    issues.append("duplicate_or_development_input_sha")
                seen.add(ref["sha256"])
            except (OSError, TypeError, ValueError):
                issues.append("input_path_or_sha_mismatch")
        if cid in ERROR_CASES:
            condition, allowed = ERROR_CASES[cid]
            reasons = case.get("expected_reason_codes")
            if (case.get("error_condition") != condition or not isinstance(reasons, list) or not reasons
                    or not all(isinstance(r, str) and r in allowed for r in reasons)):
                issues.append("invalid_expected_error_evidence")
            if not _reviewed(case.get("error_review")):
                issues.append("missing_error_case_review")
        elif ref is not None:
            side = case.get("throwing_side")
            if side not in SIDES or not _known(case.get("person_id")):
                issues.append("unknown_person_or_throwing_side")
            for field, group in (("source_id", "source_ids"), ("session_id", "session_ids"), ("original_video_id", "original_video_ids")):
                value = case.get(field)
                if not _known(value):
                    issues.append(f"unestablished_{field}")
                elif value in blocked[group] or (field == "source_id" and value in source_ids):
                    issues.append(f"overlapping_{field}")
            if _known(case.get("source_id")):
                source_ids.add(case["source_id"])
            if not _reviewed(case.get("original_review")) or not _reviewed(case.get("independence_review")):
                issues.append("missing_original_or_independence_review")
        if issues:
            problems[cid] = issues
        else:
            counts[kind] += 1
            counts[f"{kind}_{case.get('throwing_side')}"] += 1
            if kind == "self_recorded":
                people.add(case["person_id"])
    composition = (counts["self_recorded"] == counts["broadcast"] == 6 and counts["error"] == 8
                   and all(counts[f"self_recorded_{side}"] == 3 and counts[f"broadcast_{side}"] >= 2 for side in SIDES)
                   and len(people) >= 2)
    return {"status": "ready" if not problems and composition else "not_ready",
            "ready_cases": 20 - len(problems), "expected_cases": 20,
            "ready_by_kind": {k: counts[k] for k in ("self_recorded", "broadcast", "error")},
            "composition_ready": composition, "issues_by_case": problems, "pipeline_calls": 0}


def _code_refs(root):
    paths = [Path(__file__), root / "config/seeded_skeleton_runtime.json"]
    paths += [root / "src/pitch_analysis/query" / f"{name}.py" for name in
              ("input", "preparation", "subject", "pose", "overlay", "motion", "boundaries", "workflow", "comparison")]
    paths += sorted((root / "src/pitch_analysis/analysis").glob("native_similarity*.py"))
    paths += [root / "src/pitch_analysis" / name for name in (
        "native_pose.py", "native_pose_io.py", "native_person_boxes.py", "native_person_box_transport.py",
        "native_pose_transport.py", "native_seeded_track.py", "analysis/native_reference_release.py")]
    runtime_refs = read_json(root / "config/seeded_skeleton_runtime.json")["source_refs"]
    for ref in runtime_refs:
        _bound(root, ref)
    return [reference(root, p) for p in paths] + runtime_refs


def freeze_manifest(root, path, output):
    root = Path(root).resolve(strict=True)
    check = validate_manifest(root, path)
    if check["status"] != "ready":
        raise ValueError(f"Only a complete independent 12+8 set can freeze: {check['ready_cases']}/20 ready")
    result = {"schema_version": FREEZE, "manifest_ref": reference(root, _local(root, path)),
              "implementation_refs": _code_refs(root), "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "engineering_distance_only", "formal_acceptance": False}
    output = _local(root, output)
    if not output.is_relative_to(root / "analysis_results"):
        raise ValueError("Freeze output must be in analysis_results")
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, result)
    return result


def _score(case, roster, release_ref, job, query, comparison, technical):
    if job.get("product_ranking_available") is not False or (comparison is not None and (
            comparison.get("ranking") is not None or comparison.get("product_ranking_available") is not False
            or comparison.get("formal_acceptance") is not False or comparison.get("query_motion_completeness_confirmed") is not None
            or "motion_completeness_unresolved" not in comparison.get("release_blockers", [])
            or any(r.get("rank") is not None for r in comparison["pitchers"]))):
        return "scope_violation"
    if comparison is not None and (comparison.get("reference_release_ref") != release_ref
            or comparison.get("formal_reference_release") is not True or comparison.get("bank_version") != RELEASE_VERSION
            or comparison.get("query_source_video_sha256") != case["input_ref"]["sha256"]):
        return "evidence_mismatch"
    side = None if comparison is None else comparison.get("query_throwing_side")
    rows = [] if comparison is None else comparison["pitchers"]
    complete = (job.get("status") == "initial_distances_prepared" and comparison is not None
                and comparison.get("numerical_coverage_status") == "compared"
                and comparison.get("counts", {}).get("same_side_pitchers") == 3
                and comparison.get("counts", {}).get("compared_pitchers") == 3
                and side in SIDES and len(rows) == 6 and {r["pitcher_id"]: r["throwing_side"] for r in rows} == roster
                and sufficient_groups(comparison.get("global_groups", []))
                and all((r["status"] == "compared" and r["valid_reference_count"] >= 3
                         and type(r["distance"]) in (int, float) and math.isfinite(r["distance"]) and r["distance"] >= 0)
                        if r["throwing_side"] == side else (r["status"] == "not_applicable" and r["distance"] is None)
                        for r in rows))
    if case["kind"] != "error":
        return "complete_engineering_comparison" if complete and side == case["throwing_side"] == query.get("throwing_side") else "comparison_incomplete"
    if complete:
        return "unexpected_comparison"
    reasons = set(job.get("reason_codes", []))
    if not reasons & set(case["expected_reason_codes"]) or job.get("status") not in {"unsupported_input", "insufficient_evidence", "failed"}:
        return "unexpected_outcome"
    if "probe_failed" in reasons and not any(r.get("code") == "probe_failed" and r.get("details", {}).get("returncode") not in (None, 0)
                                             for r in technical.get("reasons", [])):
        return "unexpected_outcome"
    if case["case_id"] in {"E01", "E02", "E03", "E04"} and any(query.get(key) != 0 for key in ("detector_calls_attempted", "pose_calls_attempted")):
        return "unexpected_outcome"
    return "expected_refusal"


def run_evaluation(root, freeze_path, output, *, runner=None):
    """Run each frozen input once. Offline labels never enter the MP4 workflow."""
    root = Path(root).resolve(strict=True)
    freeze_path, output = _local(root, freeze_path), _local(root, output)
    freeze = read_json(freeze_path)
    if (freeze.get("schema_version") != FREEZE or freeze.get("scope") != "engineering_distance_only"
            or freeze.get("formal_acceptance") is not False or freeze.get("implementation_refs") != _code_refs(root)):
        raise ValueError("A matching frozen implementation is required")
    manifest_path = _bound(root, freeze["manifest_ref"])
    if validate_manifest(root, manifest_path)["status"] != "ready":
        raise ValueError("Frozen inputs changed or are no longer ready")
    manifest, release, roster, _ = _read_manifest(root, manifest_path)
    if not output.is_relative_to(root / "analysis_results") or output == root / "analysis_results":
        raise ValueError("Use a dedicated analysis_results output directory")
    identity = {"freeze_ref": reference(root, freeze_path), "injected_runner": runner is not None}
    if runner is None:
        from pitch_analysis.query.comparison import run_query_with_distances
        runner = run_query_with_distances
    output.mkdir(parents=True, exist_ok=True)
    run_file = output / "execution.json"
    if run_file.exists():
        if read_json(run_file) != identity:
            raise ValueError("Refusing to mix evaluations in an existing output")
    else:
        if any(output.iterdir()):
            raise ValueError("A fresh evaluation output is required")
        write_json(run_file, identity)
    results = []
    for case in manifest["cases"]:
        folder = output / case["case_id"]
        receipt = folder / "result.json"
        if receipt.exists():
            saved = read_json(receipt)
            if saved["input_ref"] != case["input_ref"] or saved["case_id"] != case["case_id"]:
                raise ValueError("Saved case does not match the frozen input")
            for ref in saved.get("evidence_refs", {}).values():
                _bound(root, ref)
            if saved["outcome"] == "scope_violation":
                raise ValueError("The saved evaluation contains an out-of-scope product claim")
            results.append(saved)
            continue
        folder.mkdir(exist_ok=True)
        started = folder / "started.json"
        result = {"case_id": case["case_id"], "kind": case["kind"], "input_ref": case["input_ref"],
                  "expected_throwing_side": case.get("throwing_side"), "cold_run": False,
                  "outer_elapsed_seconds": None, "process_exit_code": None, "evidence_refs": {},
                  "outcome": "interrupted_unfinished", "reason_codes": [], "error": None}
        if not started.exists():
            video = _bound(root, case["input_ref"])
            write_json(started, {"input_ref": case["input_ref"], "started_at_utc": datetime.now(timezone.utc).isoformat()})
            start = time.perf_counter()
            try:
                pipeline = folder / "pipeline"
                job = runner(root, video, release, pipeline)
                result["outer_elapsed_seconds"] = round(time.perf_counter() - start, 6)
                job_ref = reference(root, pipeline / "job.json")
                if read_json(_bound(root, job_ref)) != job:
                    raise ValueError("Returned job differs from saved pipeline evidence")
                refs = {"workflow": job_ref, "query": job["query_ref"]}
                query = _read_stage(root, refs["query"], pipeline / "query/job.json")
                if not identity["injected_runner"] and query.get("execution_mode") != "adopted_runtime":
                    raise ValueError("A real independent run requires the adopted runtime")
                refs["preparation"] = query["preparation_ref"]
                prep = _read_stage(root, refs["preparation"], pipeline / "query/preparation/job.json")
                refs["technical"] = prep["technical_ref"]
                technical = _read_stage(root, refs["technical"], pipeline / "query/preparation/technical.json")
                if technical["source"]["sha256"] != case["input_ref"]["sha256"]:
                    raise ValueError("Technical evidence belongs to a different input")
                comparison = None
                if job.get("distance_ref") is not None:
                    refs["distance"] = job["distance_ref"]
                    distance = _read_stage(root, refs["distance"], pipeline / "distances/job.json")
                    if distance.get("comparison_ref") is not None:
                        refs["comparison"] = distance["comparison_ref"]
                        comparison = _read_stage(root, refs["comparison"], pipeline / "distances/comparison.json")
                outcome = _score(case, roster, manifest["reference_release_ref"], job, query, comparison, technical)
                _bound(root, case["input_ref"])
                result.update(outcome=outcome, pipeline_status=job["status"], reason_codes=job["reason_codes"],
                              observed_throwing_side=query.get("throwing_side"), evidence_refs=refs,
                              cold_run=not identity["injected_runner"] and query.get("execution_mode") == "adopted_runtime",
                              video_frame_count=technical.get("timeline", {}).get("decoded_frame_count"),
                              fps_fraction=technical.get("timebase", {}).get("fps_fraction"),
                              numerical_coverage_status=None if comparison is None else comparison["numerical_coverage_status"],
                              error=job.get("error"), model_calls={key: query.get(key) for key in
                              ("detector_calls_attempted", "detector_calls_completed", "pose_calls_attempted", "pose_calls_completed")})
            except Exception as exc:
                result.update(outcome="runtime_or_evidence_failure", error={"type": type(exc).__name__, "message": str(exc)})
                if result["outer_elapsed_seconds"] is None:
                    result["outer_elapsed_seconds"] = round(time.perf_counter() - start, 6)
        write_json(receipt, result)
        results.append(result)
        if result["outcome"] == "scope_violation":
            raise ValueError("Pipeline emitted a product claim outside the approved prototype scope")
    by_kind = {}
    for kind in ("self_recorded", "broadcast", "error"):
        subset = [r for r in results if r["kind"] == kind]
        by_kind[kind] = {"total": len(subset), "outcomes": dict(Counter(r["outcome"] for r in subset))}
    compared_cold = [r["outer_elapsed_seconds"] for r in results if r["cold_run"] and r["outcome"] == "complete_engineering_comparison"]
    summary = {"schema_version": "prototype-independent-evaluation-summary-v1", **identity,
               "scope": "engineering_distance_only", "cases": results, "outcomes": dict(Counter(r["outcome"] for r in results)),
               "by_kind": by_kind, "slowest_complete_cold_seconds": max(compared_cold, default=None),
               "timing_scope": "per input pipeline wall time; excludes Python process launch", "blind_review_status": "pending",
               "overlay_subject_review_status": "pending",
               "product_ranking_available": False, "formal_acceptance": False, "mvp_status": "NOT_EVALUATED"}
    target = output / "evaluation_summary.json"
    if target.exists():
        if read_json(target) != summary:
            raise ValueError("Saved evaluation summary differs from its case receipts")
    else:
        write_json(target, summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "freeze", "run"))
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    if args.action != "check" and args.output is None:
        parser.error("freeze and run require --output")
    action = {"check": validate_manifest, "freeze": freeze_manifest, "run": run_evaluation}[args.action]
    try:
        result = action(args.root, args.input) if args.action == "check" else action(args.root, args.input, args.output)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Independent evaluation refused: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if result.get("status") == "not_ready" else 0


if __name__ == "__main__":
    raise SystemExit(main())
