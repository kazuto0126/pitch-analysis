"""Development reference banks bound to previously accepted native inputs.

This reader never admits an unreviewed query as a reference.  Automatic activity
bounds supply only the comparison window; validated metadata supplies the side.
Neither coordinate coverage nor whole-clip review establishes joint accuracy.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from . import native_similarity
from .native_input import MANIFEST_NAME as INPUT_MANIFEST_NAME, load_native_analysis_input
from .native_similarity import build_native_features
from ..native_pose_io import BoundReader, read_json, reference, sha256, write_json
from ..query import motion as motion_module
from ..query.motion import assess_query_motion


CONFIG_SCHEMA = "native-reference-build-config-v1"
SCHEMA_VERSION = "native-development-references-v1"
MANIFEST_NAME = "native_reference_manifest.json"
_IMPLEMENTATION_PATHS = {
    "features": ("src/pitch_analysis/analysis/native_similarity.py", native_similarity),
    "motion": ("src/pitch_analysis/query/motion.py", motion_module),
}


def _inside(root: Path, value: str | Path, *, exists: bool = True) -> Path:
    path = Path(value)
    path = (path if path.is_absolute() else root / path).resolve(strict=exists)
    if not path.is_relative_to(root):
        raise ValueError("Reference bank paths must stay within the project root")
    return path


def _same(left, right) -> bool:
    # JSON equality is deliberately type-sensitive (True is not an integer).
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(
        right, sort_keys=True, allow_nan=False)


def _config(value: dict) -> dict:
    if (set(value) != {"schema_version", "bank_version", "formal_release", "roster", "sources"}
            or value.get("schema_version") != CONFIG_SCHEMA
            or value.get("formal_release") is not False
            or not isinstance(value.get("bank_version"), str) or not value["bank_version"].strip()):
        raise ValueError("A development-only native reference build config is required")
    roster = value.get("roster")
    if not isinstance(roster, list) or len(roster) != 6:
        raise ValueError("Reference roster must contain six distinct pitchers, three per side")
    seen = set()
    for person in roster:
        if (not isinstance(person, dict) or set(person) != {"id", "display_name", "throws"}
                or any(not isinstance(person.get(key), str) or not person[key].strip()
                       for key in ("id", "display_name"))
                or person.get("throws") not in ("LEFT", "RIGHT") or person["id"] in seen):
            raise ValueError("Reference roster requires distinct IDs, display names and known sides")
        seen.add(person["id"])
    if Counter(person["throws"] for person in roster) != {"LEFT": 3, "RIGHT": 3}:
        raise ValueError("Reference roster must contain three pitchers per side")
    sources = value.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("Reference sources must be a nonempty explicit list")
    if any(not isinstance(item, dict) or set(item) != {"analysis_input_ref"} for item in sources):
        raise ValueError("Every reference source must bind an accepted analysis input")
    # Validate reference syntax now, without treating a hash as human acceptance.
    for item in sources:
        BoundReader._check_ref(item["analysis_input_ref"])
    return value


def _implementations(root: Path) -> dict:
    result = {}
    for key, (relative, module) in _IMPLEMENTATION_PATHS.items():
        ref = reference(root, root / relative)
        if ref["sha256"] != sha256(Path(module.__file__)):
            raise ValueError("Bound implementation differs from the executing feature/motion code")
        result[key] = ref
    return result


def _source(root: Path, item: dict, roster: dict, keys: set, hashes: set):
    ref = item["analysis_input_ref"]
    reader = BoundReader(root, [ref])
    path = reader.path(ref)
    if path.name != INPUT_MANIFEST_NAME:
        raise ValueError("Reference source must bind native_analysis_input.json")
    accepted = load_native_analysis_input(root, path.parent)
    envelope, metadata = accepted.manifest, accepted.metadata
    pitcher = metadata["pitcher"]
    pitcher_id, pitch_id, side = pitcher["id"], metadata["pitch_id"], pitcher["throws"]
    if pitcher_id not in roster or side != roster[pitcher_id]["throws"]:
        raise ValueError("Accepted reference metadata identity/throws differs from the roster")
    key = (pitcher_id, pitch_id)
    digest = envelope["source_refs"]["video_ref"]["sha256"]
    if key in keys or digest in hashes:
        raise ValueError("Duplicate reference pitch key or source video SHA")
    keys.add(key)
    hashes.add(digest)
    frames = [frame.native.to_dict() for frame in accepted.iter_frames()]
    fps = envelope["timebase"]["fps_fraction"]
    motion = assess_query_motion(frames, fps_fraction=fps)
    features = (build_native_features(frames, fps_fraction=fps,
                window=motion["motion_window"], throwing_side=side)
                if motion["motion_window"] is not None else None)
    ready = features is not None and features["status"] == "features_prepared"
    reasons = ([] if ready else features["reason_codes"] if features is not None
               else ["no_single_automatic_activity_window", *motion["reason_codes"]])
    common = {
        "pitcher_id": pitcher_id, "pitch_id": pitch_id, "throwing_side": side,
        "throwing_side_source": "validated_pitch_input_metadata",
        "automatic_throwing_side_diagnostic": motion["throwing_side"],
        "source_video_sha256": digest,
        "source_video_id": None,
        "source_session_id": metadata.get("context", {}).get("session_id"),
        "source_group_provenance": "not_established_by_native_analysis_input",
        "frame_count": len(frames), "fps_fraction": fps,
        "analysis_input_ref": deepcopy(ref),
        "source_binding": {
            "source_refs": envelope["source_refs"],
            "usage_summary_ref": envelope["usage_summary_ref"],
            "human_overlay_review": accepted.review,
        },
        "status": "ready" if ready else "excluded", "reason_codes": reasons,
        "admission_role": "human_overlay_accepted_development_reference",
        "candidate_status_from_review": accepted.review["candidate_status_from_review"],
        "pointwise_reliability": "unknown", "usable_for_analysis": None,
    }
    reader.path(ref)
    return common, motion, features


def _envelope(config_ref: dict, config: dict, implementation_refs: dict, records: list) -> dict:
    counts = Counter(row["pitcher_id"] for row in records if row["status"] == "ready")
    return {
        "schema_version": SCHEMA_VERSION, "bank_version": config["bank_version"],
        "status": "development_only", "development_only": True,
        "formal_release": False, "formal_material_promotion": False,
        "quality_status": "not_calibrated", "usable_for_analysis": None,
        "pointwise_reliability": "unknown", "config_ref": config_ref,
        "implementation_refs": implementation_refs,
        "feature_policy": deepcopy(native_similarity.POLICY),
        "motion_policy": deepcopy(motion_module.POLICY),
        "window_semantics": "automatic pose activity; not human biomechanical events",
        "reference_side_semantics": "validated metadata; automatic side is diagnostic only",
        "roster": deepcopy(config["roster"]), "records": records,
        "source_count": len(records), "ready_count": sum(counts.values()),
        "excluded_count": len(records) - sum(counts.values()),
        "ready_counts_by_pitcher": {person["id"]: counts[person["id"]] for person in config["roster"]},
        "all_roster_pitchers_represented": all(counts[person["id"]] > 0 for person in config["roster"]),
        "reference_release_qualification": "not_evaluated",
        "missing_session_or_source_ids_do_not_establish_independence": True,
        "new_inference_calls": 0, "new_tracking_replays": 0, "new_ground_truth_labels": 0,
    }


def write_development_reference_bank(root: str | Path, config_path: str | Path,
                                     output: str | Path) -> dict:
    """Build a fresh bank from already accepted bundles, with no new inference."""
    root = Path(root).resolve(strict=True)
    config_path = _inside(root, config_path)
    config_ref = reference(root, config_path)
    config = _config(read_json(config_path))
    implementations = _implementations(root)
    output = _inside(root, output, exists=False)
    if not output.is_relative_to(root / "analysis_results") or output == root / "analysis_results":
        raise ValueError("New reference bank output must be inside analysis_results")
    if output.exists():
        raise FileExistsError(output)
    roster = {person["id"]: person for person in config["roster"]}
    keys, hashes, prepared = set(), set(), []
    # Admission, deduplication and all arithmetic finish before creating output.
    for item in config["sources"]:
        prepared.append(_source(root, item, roster, keys, hashes))
    BoundReader(root, [config_ref]).path(config_ref)
    output.mkdir(parents=True, exist_ok=False)
    records = []
    for index, (common, motion, features) in enumerate(prepared, start=1):
        folder = output / f"source{index:03d}"
        folder.mkdir()
        write_json(folder / "motion.json", motion)
        feature_ref = None
        if features is not None:
            write_json(folder / "features.json", features)
            feature_ref = reference(root, folder / "features.json")
        records.append({**common, "motion_ref": reference(root, folder / "motion.json"),
                        "features_ref": feature_ref})
    manifest = _envelope(config_ref, config, implementations, records)
    write_json(output / MANIFEST_NAME, manifest)
    return deepcopy(manifest)


def load_development_reference_bank(root: str | Path, path: str | Path) -> dict:
    """Revalidate original review gates and recompute every derived numeric value.

    Accept a bank directory or its manifest path.  Returned records additionally
    contain ``features`` and ``motion`` snapshots; these are not persisted claims.
    """
    root = Path(root).resolve(strict=True)
    path = _inside(root, path)
    path = path / MANIFEST_NAME if path.is_dir() else path
    if (path.name != MANIFEST_NAME or not path.is_relative_to(root / "analysis_results")):
        raise ValueError("Expected a development reference manifest inside analysis_results")
    manifest = read_json(path)
    config_ref = manifest.get("config_ref")
    config_reader = BoundReader(root, [config_ref])
    config = _config(config_reader.json(config_ref))
    implementations = _implementations(root)
    if not _same(manifest.get("implementation_refs"), implementations):
        raise ValueError("Reference feature/motion implementation binding differs")
    roster = {person["id"]: person for person in config["roster"]}
    saved = manifest.get("records")
    if not isinstance(saved, list) or len(saved) != len(config["sources"]):
        raise ValueError("Reference records must preserve every configured source")
    keys, hashes, expected, loaded = set(), set(), [], []
    for index, (item, record) in enumerate(zip(config["sources"], saved, strict=True), start=1):
        if not isinstance(record, dict):
            raise ValueError("Reference record must be a JSON object")
        common, motion, features = _source(root, item, roster, keys, hashes)
        folder = path.parent / f"source{index:03d}"
        motion_ref = record.get("motion_ref")
        refs = [motion_ref]
        feature_ref = record.get("features_ref")
        if features is not None:
            refs.append(feature_ref)
        elif feature_ref is not None:
            raise ValueError("An excluded no-window reference cannot acquire features")
        reader = BoundReader(root, refs)
        if reader.path(motion_ref) != folder / "motion.json" or not _same(reader.json(motion_ref), motion):
            raise ValueError("Reference motion differs from unchanged native source computation")
        if features is not None:
            if (reader.path(feature_ref) != folder / "features.json"
                    or not _same(reader.json(feature_ref), features)):
                raise ValueError("Reference features differ from unchanged native source computation")
        canonical = {**common, "motion_ref": motion_ref, "features_ref": feature_ref}
        if not _same(record, canonical):
            raise ValueError("Reference identity, side, source binding or development semantics differ")
        expected.append(canonical)
        loaded.append({**deepcopy(canonical), "features": deepcopy(features), "motion": deepcopy(motion)})
    if not _same(manifest, _envelope(config_ref, config, implementations, expected)):
        raise ValueError("Reference bank policies, counts or development semantics differ")
    config_reader.path(config_ref)
    result = deepcopy(manifest)
    result["records"] = loaded
    return result
