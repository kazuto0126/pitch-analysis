"""Read-only exact comparison with the Q06 single-thread CPU baseline."""

from pathlib import Path

from pitch_analysis.native_pose_io import BoundReader, sha256

from .directml_full_clip_checks import (
    _load_comparison, _load_pose, _load_preparation, _read_bound, _read_rows,
)

EXPECTED_FRAMES = 367
SOURCE_SHA = "a5898055dfe77960e716da64da6ebb479097b16b123a5fe217743c23fe4b6aec"
REFERENCE_PITCHERS = {"yoshinobu_yamamoto", "shohei_ohtani", "tyler_glasnow"}
RUN_SPECIFIC_REFS = {
    "query/job.json", "query/pose/job.json", "query/preparation/job.json",
    "query/pose/query_native_manifest.json", "query/pose/native_keypoints.jsonl",
    "query/preparation/technical.json",
}


def _omit(row, key):
    return {k: v for k, v in row.items() if k != key}


def _raw_parity(first, second, count):
    first_journal = _read_rows(first / "worker_calls.jsonl")
    second_journal = _read_rows(second / "worker_calls.jsonl")
    # The loaders already validate the sequence and every output digest against
    # the original bytes. Compare the whole receipt, including model, shapes
    # and dtypes, and the complete binary files.
    return {
        "matching_frames": sum(
            first_journal[i:i + 2] == second_journal[i:i + 2] for i in range(0, count * 2, 2)
        ),
        "expected_frames": count,
        "binary_sha256_equal": sha256(first / "worker_outputs.bin") == sha256(second / "worker_outputs.bin"),
    }


def _passes_raw(report):
    return report["matching_frames"] == report["expected_frames"] and report["binary_sha256_equal"]


def _comparison_data(root, arm):
    comparison = _load_comparison(root, arm)
    features = _read_bound(root, comparison["query_features_ref"],
                           arm["folder"] / "distances/query_features.json")
    rows = [row for row in comparison["pitchers"] if row["status"] == "compared"]
    if (comparison["query_throwing_side"] != "RIGHT"
            or comparison["numerical_coverage_status"] != "compared"
            or comparison["reference_release_ref"] is None
            or comparison["formal_acceptance"] is not False
            or comparison["product_ranking_available"] is not False
            or comparison["ranking"] is not None
            or len(rows) != 3
            or {row["pitcher_id"] for row in rows} != REFERENCE_PITCHERS):
        raise ValueError("Q06 must retain its engineering comparison for the three right-handed references")

    refs = comparison["source_refs"]
    reader = BoundReader(root, refs)
    run_path = arm["folder"].relative_to(root)
    normalized = []
    for ref in refs:
        checked = reader.path(ref)
        if checked != root / ref["path"]:
            raise ValueError("A comparison source path was redirected")
        relative = Path(ref["path"])
        if relative.is_relative_to(run_path):
            path = relative.relative_to(run_path).as_posix()
            normalized.append({"path": path, "sha256": None if path in RUN_SPECIFIC_REFS else ref["sha256"]})
        else:
            normalized.append(ref)
    comparison = _omit(comparison, "query_features_ref")
    comparison["source_refs"] = normalized
    return comparison, _omit(features, "clip_id")


def compare_q06(root, baseline, candidate):
    """Return serialized evidence checks after the one monitored candidate run."""
    root = Path(root).resolve(strict=True)
    result = {"passed": False, "expected_frames": EXPECTED_FRAMES, "issues": []}
    try:
        paths = [(root / Path(path)).resolve(strict=True) for path in (baseline, candidate)]
        if any(not path.is_relative_to(root / "analysis_results") for path in paths):
            raise ValueError("Q06 pipeline evidence must stay inside analysis_results")
        old, new = [_load_preparation(root, path, EXPECTED_FRAMES) for path in paths]
        if (any(arm["prep"]["source_ref"]["sha256"] != SOURCE_SHA
                or arm["technical"]["timebase"]["fps_fraction"] != "60/1"
                or arm["outer"]["status"] != "initial_distances_prepared" for arm in (old, new))
                or old["technical"]["timebase"] != new["technical"]["timebase"]):
            raise ValueError("Q06 requires the locked source timeline and completed engineering comparison")
        old_rows, _, old_backend, old_overlay = _load_pose(root, old, EXPECTED_FRAMES)
        new_rows, _, new_backend, new_overlay = _load_pose(root, new, EXPECTED_FRAMES)
        old_query, new_query = [arm["query_dir"] for arm in (old, new)]
        segments = [
            _raw_parity(old_query / f"preparation/detector_worker/segment_{i:03d}",
                        new_query / f"preparation/detector_worker/segment_{i:03d}", count)
            for i, count in enumerate((321, 46))
        ]
        pose_raw = _raw_parity(old_query / "pose/pose_worker", new_query / "pose/pose_worker", EXPECTED_FRAMES)
        result["detector_raw"] = segments
        result["pose_raw"] = pose_raw
        result["overlay"] = {"verified_frames_per_arm": EXPECTED_FRAMES,
                             "baseline_ref": old_overlay, "candidate_ref": new_overlay}
        motion = [_read_bound(root, arm["query"]["motion_ref"], arm["query_dir"] / "motion.json")
                  for arm in (old, new)]
        boundaries = [_read_bound(root, arm["query"]["boundary_ref"], arm["query_dir"] / "boundaries.json")
                      for arm in (old, new)]
        old_comparison, old_features = _comparison_data(root, old)
        new_comparison, new_features = _comparison_data(root, new)
        result["checks"] = {
            "detector_raw": all(_passes_raw(report) for report in segments),
            "candidate_boxes": old["boxes"] == new["boxes"],
            "selection": old["selection"] == new["selection"],
            "tracks": old["tracks"] == new["tracks"],
            "pose_raw": _passes_raw(pose_raw),
            "pose_backend": old_backend == new_backend,
            "keypoints": all(_omit(a, "pitch_id") == _omit(b, "pitch_id")
                             for a, b in zip(old_rows, new_rows, strict=True)),
            "motion": motion[0] == motion[1] and motion[0]["throwing_side"] == "RIGHT",
            "boundaries": _omit(boundaries[0], "implementation_sha256") == _omit(boundaries[1], "implementation_sha256"),
            "comparison": old_comparison == new_comparison,
            "comparison_features": old_features == new_features,
        }
        result["issues"] = [key for key, passed in result["checks"].items() if not passed]
        result["passed"] = not result["issues"]
    except (KeyError, TypeError, ValueError, OSError, ArithmeticError) as error:
        result["error"] = {"type": type(error).__name__, "message": str(error)}
    return result
