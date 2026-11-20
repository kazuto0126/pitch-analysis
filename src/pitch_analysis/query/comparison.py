"""Development distances from a completed automatic query, without new inference."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from ..analysis.native_reference import MANIFEST_NAME, load_development_reference_bank
from ..analysis.native_reference_release import (
    MANIFEST_NAME as RELEASE_MANIFEST_NAME, load_native_reference_release,
)
from ..analysis.native_similarity import build_native_features
from ..analysis.native_similarity_comparison import compare_native_query
from ..analysis import native_similarity, native_similarity_comparison, native_similarity_dtw
from ..native_pose_io import BoundReader, read_json, reference, sha256, write_json
from .pose import read_automatic_query_pose
from .preparation import _snapshot
from .result_contract import INPUT_CONDITIONED_BLOCKERS, INPUT_CONDITIONED_SCOPE, result_contract


def write_query_distances(root, query_dir, reference_bank, output, *, reference_reuse=None):
    """Keep diagnostic distances separate from unreleased product rankings."""
    root = Path(root).resolve(strict=True)
    query_dir, reference_bank, output = map(Path, (query_dir, reference_bank, output))
    query_dir = (root / query_dir).resolve(strict=True) if not query_dir.is_absolute() else query_dir.resolve(strict=True)
    reference_bank = (root / reference_bank).resolve(strict=True) if not reference_bank.is_absolute() else reference_bank.resolve(strict=True)
    if reference_bank.is_dir():
        names = [name for name in (MANIFEST_NAME, RELEASE_MANIFEST_NAME)
                 if (reference_bank / name).is_file()]
        if len(names) != 1:
            raise ValueError("Reference directory must contain exactly one bank or release manifest")
        reference_bank = (reference_bank / names[0]).resolve(strict=True)
    output = (root / output).resolve() if not output.is_absolute() else output.resolve()
    if output.exists() or not output.is_relative_to(root / "analysis_results"):
        raise ValueError("A fresh project analysis_results output is required")
    output.mkdir(parents=True, exist_ok=False)
    receipt = {"schema_version": "automatic-query-distance-job-v1", "status": "processing",
               "scope": INPUT_CONDITIONED_SCOPE, "result_contract": result_contract(), "formal_acceptance": False,
               "development_stage": "G2", "release_blockers": [*INPUT_CONDITIONED_BLOCKERS, "reference_bank_not_released"],
               "new_inference_calls": 0, "reference_promotion": False,
               "pointwise_reliability": "unknown", "usable_for_analysis": None,
               "reason_codes": [], "error": None,
               "runner_implementation_sha256": sha256(Path(__file__).resolve()),
               "implementation_sha256": {
                   module.__name__: sha256(Path(module.__file__).resolve())
                   for module in (native_similarity, native_similarity_comparison, native_similarity_dtw)},
               "started_at_utc": datetime.now(timezone.utc).isoformat()}
    _snapshot(output / "job.json", receipt)
    try:
        if not query_dir.is_relative_to(root / "analysis_results") or not reference_bank.is_relative_to(root):
            raise ValueError("Source query and bank must be inside the project")
        query_path = query_dir / "job.json"
        query = read_json(query_path)
        if (query.get("schema_version") != "automatic-query-job-v1"
                or query.get("status") != "motion_prepared"
                or query.get("evidence_status") != "automatic_unreviewed"
                or query.get("human_overlay_review") is not None
                or query.get("reference_promotion") is not False
                or query.get("comparison") is not None):
            raise ValueError("A completed unreviewed automatic motion query is required")
        refs = [reference(root, query_path), query["pose_ref"], query["motion_ref"], query["preparation_ref"], reference(root, reference_bank)]
        reader = BoundReader(root, refs)
        for ref in refs:
            reader.path(ref)
        if (reader.path(query["pose_ref"]) != query_dir / "pose/job.json"
                or reader.path(query["preparation_ref"]) != query_dir / "preparation/job.json"
                or reader.path(query["motion_ref"]) != query_dir / "motion.json"):
            raise ValueError("Automatic query stage references must name their exact sibling outputs")
        manifest, rows = read_automatic_query_pose(root, query_dir / "pose")
        pose_job = reader.json(query["pose_ref"])
        refs.extend([pose_job["native_manifest_ref"], pose_job["native_keypoints_ref"], *manifest["source_refs"]])
        motion = reader.json(query["motion_ref"])
        from .motion import assess_query_motion
        expected_motion = assess_query_motion(rows, fps_fraction=manifest["timebase"]["fps_fraction"])
        if (motion != expected_motion or motion["status"] != "motion_assessed"
                or motion["throwing_side"] != query["throwing_side"]
                or motion["motion_window"] != query["motion_window"]
                or manifest["query_id"] != query["query_id"]):
            raise ValueError("Automatic motion evidence differs from its unchanged native source")
        features = build_native_features(rows, fps_fraction=manifest["timebase"]["fps_fraction"],
                                         window=motion["motion_window"], throwing_side=motion["throwing_side"])
        write_json(output / "query_features.json", features)
        released = reference_bank.name == RELEASE_MANIFEST_NAME
        if reference_reuse is not None:
            if not released:
                raise ValueError("Reference reuse requires a fixed reference release")
            bank = reference_reuse.load(root, reference_bank)
            refs.append(bank["release_ref"])
        else:
            bank = (load_native_reference_release(root, reference_bank) if released
                    else load_development_reference_bank(root, reference_bank))
        if released:
            receipt["release_blockers"].remove("reference_bank_not_released")
            receipt.update(reference_release_ref=bank["release_ref"],
                           reference_release_version=bank["bank_version"])
            refs.extend(bank["release_source_refs"])
        if bank.get("config_ref"):
            refs.append(bank["config_ref"])
        refs.extend(bank.get("implementation_refs", {}).values())
        for record in bank["records"]:
            refs.extend(record[key] for key in ("analysis_input_ref", "motion_ref", "features_ref")
                        if record.get(key) is not None)
            binding = record.get("source_binding", {})
            refs.extend(binding.get("source_refs", {}).values())
            if binding.get("usage_summary_ref"):
                refs.append(binding["usage_summary_ref"])
        refs = list({(ref["path"], ref["sha256"]): ref for ref in refs}.values())
        reader = BoundReader(root, refs)

        def validate_sources():
            paths = {ref["path"]: reader.path(ref) for ref in refs}
            if reference_reuse is not None:
                reference_reuse.validate_sources(paths)

        validate_sources()
        references = bank["records"]
        comparison = compare_native_query(features, references, bank["roster"])
        # Complete single pitches are an input condition, not a model finding.
        # Catalog publication does not establish comparison validity or speed.
        numerical_status = comparison["status"]
        for person in comparison["pitchers"]:
            if "rank" in person:
                person["rank"] = None
        comparison.update(scope=INPUT_CONDITIONED_SCOPE, result_contract=result_contract(),
                          numerical_coverage_status=numerical_status,
                          development_stage="G2", release_blockers=receipt["release_blockers"],
                          status="development_diagnostic", ranking=None, formal_acceptance=False,
                          product_ranking_available=False, bank_version=bank["bank_version"],
                          formal_reference_release=released,
                          reference_release_ref=bank.get("release_ref"),
                          query_motion_completeness_confirmed=motion.get("motion_completeness_confirmed"),
                          query_edge_truncation_warning=motion["edge_truncation_warning"],
                          source_refs=refs, implementation_sha256=receipt["implementation_sha256"],
                          bank_source_inventory=[{key: record[key] for key in
                              ("pitcher_id", "pitch_id", "throwing_side", "source_video_sha256", "status", "reason_codes")}
                              for record in bank["records"]],
                          query_features_ref=reference(root, output / "query_features.json"))
        write_json(output / "comparison.json", comparison)
        validate_sources()
        has_distances = any(row.get("distance") is not None for row in comparison["pitchers"])
        receipt.update(status="initial_distances_prepared" if has_distances else "insufficient_evidence",
                       query_id=query["query_id"], throwing_side=motion["throwing_side"],
                       numerical_coverage_status=numerical_status,
                       reason_codes=comparison["reason_codes"], source_refs=refs,
                       comparison_ref=reference(root, output / "comparison.json"),
                       query_features_ref=reference(root, output / "query_features.json"),
                       product_ranking_available=False, formal_reference_release=released)
        return receipt
    except Exception as exc:
        receipt.update(status="failed", reason_codes=["query_distance_preparation_failed"],
                       error={"type": type(exc).__name__, "message": str(exc)})
        return receipt
    finally:
        receipt["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        _snapshot(output / "job.json", receipt)


def run_query_with_distances(root, video_path, reference_bank, output, *,
                             render_overlay=True, detector_factory=None, pose_factory=None, inspector=None,
                             reference_reuse=None, detector_threads=1):
    """One MP4 path through existing automatic inference and diagnostic distance.

    The reference bank is installed deployment data, not query metadata. The
    original stage jobs are finalized before they become immutable inputs.
    """
    from .workflow import run_automatic_query
    if type(detector_threads) is not int or detector_threads not in (1, 4):
        raise ValueError("detector_threads must be 1 or 4")
    root, output = Path(root).resolve(strict=True), Path(output)
    output = (root / output).resolve() if not output.is_absolute() else output.resolve()
    if output.exists() or not output.is_relative_to(root / "analysis_results"):
        raise ValueError("A fresh project analysis_results output is required")
    output.mkdir(parents=True, exist_ok=False)
    job = {"schema_version": "automatic-query-distance-workflow-v1", "status": "processing",
           "scope": INPUT_CONDITIONED_SCOPE, "result_contract": result_contract(),
           "release_blockers": list(INPUT_CONDITIONED_BLOCKERS), "reason_codes": [], "error": None,
           "product_ranking_available": False, "comparison": None,
           "started_at_utc": datetime.now(timezone.utc).isoformat()}
    _snapshot(output / "job.json", job)
    try:
        detector_options = {"detector_threads": detector_threads} if detector_threads != 1 else {}
        query = run_automatic_query(root, video_path, output / "query", render_overlay=render_overlay,
                                     detector_factory=detector_factory, pose_factory=pose_factory, inspector=inspector,
                                     **detector_options)
        job.update(query_ref=reference(root, output / "query/job.json"), query_id=query["query_id"],
                   detector_calls_attempted=query["detector_calls_attempted"], pose_calls_attempted=query["pose_calls_attempted"])
        if query["status"] != "motion_prepared":
            job.update(status=query["status"], reason_codes=query["reason_codes"], error=query.get("error"))
        else:
            options = {} if reference_reuse is None else {"reference_reuse": reference_reuse}
            distances = write_query_distances(root, output / "query", reference_bank, output / "distances", **options)
            job.update(status=distances["status"], reason_codes=distances["reason_codes"],
                       error=distances.get("error"), distance_ref=reference(root, output / "distances/job.json"),
                       release_blockers=distances.get("release_blockers", job["release_blockers"]))
        return job
    except Exception as exc:
        job.update(status="failed", reason_codes=["automatic_query_distance_workflow_failed"],
                   error={"type": type(exc).__name__, "message": str(exc)})
        return job
    finally:
        job["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        _snapshot(output / "job.json", job)
