"""Freeze a qualified local reference catalog without changing predictions or gates.

Publication qualifies the reference collection, not pose accuracy, automatic
queries or the MVP.  Original development-bank records remain immutable; known
delivery provenance is bound separately and unknown provenance stays explicit.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import re

from .native_reference import _implementations, load_development_reference_bank
from ..contracts import load_input
from ..handoff.review import load_review
from ..native_pose_io import BoundReader, read_json, reference, write_json


CONFIG_SCHEMA = "native-reference-release-config-v1"
SCHEMA_VERSION = "native-reference-release-v1"
MANIFEST_NAME = "native_reference_release.json"
_VERSION = re.compile(r"[a-z0-9][a-z0-9_-]{0,95}\Z")
_CONFIG_KEYS = {"schema_version", "release_version", "bank_ref", "provenance_sources"}


def _same(left, right) -> bool:
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(
        right, sort_keys=True, allow_nan=False)


def _inside(root: Path, value: str | Path, *, exists: bool = True) -> Path:
    if not isinstance(value, (str, Path)) or not str(value):
        raise ValueError("Reference release path must be nonempty text or a Path")
    path = Path(value)
    path = (path if path.is_absolute() else root / path).resolve(strict=exists)
    if not path.is_relative_to(root):
        raise ValueError("Reference release paths must stay within the project root")
    return path


def _text(value, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{field} must be nonempty text without surrounding whitespace")
    return value


def _nullable_text(value, field: str):
    if value is None or (isinstance(value, str) and value.strip().lower() in {"", "unknown"}):
        return None
    return _text(value, field)


def _number(value, field: str) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError(f"{field} must be a finite nonnegative number")
    try:
        valid = math.isfinite(value) and value >= 0
    except (TypeError, OverflowError):
        valid = False
    if not valid:
        raise ValueError(f"{field} must be a finite nonnegative number")
    return value


def _configuration(value: dict) -> dict:
    if (set(value) != _CONFIG_KEYS or value.get("schema_version") != CONFIG_SCHEMA
            or not isinstance(value.get("release_version"), str)
            or _VERSION.fullmatch(value["release_version"]) is None):
        raise ValueError("A canonical native reference release config is required")
    BoundReader._check_ref(value["bank_ref"])
    sources = value["provenance_sources"]
    if not isinstance(sources, list) or not sources:
        raise ValueError("Release provenance must explicitly cover every reference")
    seen = set()
    for item in sources:
        if not isinstance(item, dict) or set(item) != {"pitcher_id", "pitch_id", "mapping_ref"}:
            raise ValueError("Each provenance source must bind a pitch key and mapping or explicit null")
        key = (_text(item["pitcher_id"], "pitcher_id"), _text(item["pitch_id"], "pitch_id"))
        if key in seen:
            raise ValueError("Duplicate release provenance pitch key")
        seen.add(key)
        if item["mapping_ref"] is not None:
            BoundReader._check_ref(item["mapping_ref"])
    return value


def _canonical_path(root: Path, version: str) -> Path:
    path = root / "analysis_results" / "native_reference_releases" / version / MANIFEST_NAME
    if _inside(root, path, exists=False) != path:
        raise ValueError("Reference publication must use its canonical local version directory")
    return path


def _collect_refs(value, refs: dict[str, str]) -> None:
    if isinstance(value, dict):
        if set(value) == {"path", "sha256"}:
            BoundReader._check_ref(value)
            previous = refs.get(value["path"])
            if previous is not None and previous != value["sha256"]:
                raise ValueError("Conflicting release source hashes for one path")
            refs[value["path"]] = value["sha256"]
        for item in value.values():
            _collect_refs(item, refs)
    elif isinstance(value, list):
        for item in value:
            _collect_refs(item, refs)


def _read_bound(root: Path, ref: dict) -> dict:
    return BoundReader(root, [ref]).json(ref)


def _legacy_provenance(root: Path, record: dict, metadata: dict, metadata_path: Path) -> dict:
    if (metadata_path.parent / "source_mapping.json").exists():
        raise ValueError("Known sibling source mapping cannot be omitted as legacy unknown")
    return {
        "provenance_status": "legacy_unknown", "mapping_ref": None,
        "original_pitch_id": None, "batch_id": None, "source_video_id": None,
        "source_start_sec": None, "source_end_sec": None,
        "session_id": _nullable_text(metadata.get("context", {}).get("session_id"), "session_id"),
        "game_id": None,
        "independent_source_or_session_established": False,
    }


def _mapped_provenance(root: Path, record: dict, metadata: dict, mapping_ref: dict) -> dict:
    mapping = _read_bound(root, mapping_ref)
    shape = mapping.get("schema_version", mapping.get("schema"))
    if shape not in {"g3-reviewed-candidate-source-mapping-v1", "candidate-trial-source-mapping-v1"}:
        raise ValueError("Unsupported reference source mapping schema")
    clips = mapping.get("clips")
    if not isinstance(clips, list):
        raise ValueError("Source mapping must contain clips")
    matches = [item for item in clips if isinstance(item, dict) and item.get("pitch_id") == record["pitch_id"]]
    if len(matches) != 1:
        raise ValueError("Source mapping must contain exactly one matching reference pitch")
    clip = matches[0]
    refs = record["source_binding"]["source_refs"]
    if shape == "g3-reviewed-candidate-source-mapping-v1":
        if not _same(clip.get("metadata_ref"), refs["metadata_ref"]) or not _same(clip.get("video_ref"), refs["video_ref"]):
            raise ValueError("Source mapping metadata/video differs from the accepted native input")
        original_ref = clip.get("original_metadata_ref")
        original_video_ref = clip.get("original_video_ref")
        input_review_ref = clip.get("input_review_ref")
        original_path = BoundReader(root, [original_ref]).path(original_ref)
        candidate = _inside(root, original_path.parent.parent)
    else:
        mapped_metadata = {"path": clip.get("metadata"), "sha256": clip.get("metadata_sha256")}
        mapped_video = {"path": clip.get("video"), "sha256": clip.get("video_sha256")}
        if not _same(mapped_metadata, refs["metadata_ref"]) or not _same(mapped_video, refs["video_ref"]):
            raise ValueError("Source mapping metadata/video differs from the accepted native input")
        original_ref = {"path": clip.get("source_json"), "sha256": clip.get("source_json_sha256")}
        original_video_ref = {"path": clip.get("source_video"), "sha256": clip.get("video_sha256")}
        input_review_ref = {"path": clip.get("input_review"), "sha256": clip.get("input_review_sha256")}
        candidate = _inside(root, clip.get("candidate_dir"))
    original = _read_bound(root, original_ref)
    original_video_path = BoundReader(root, [original_video_ref]).path(original_video_ref)
    input_review = _read_bound(root, input_review_ref)
    provenance_ref = reference(root, candidate / "provenance.json")
    local_review_ref = reference(root, candidate / "review.json")
    provenance = _read_bound(root, provenance_ref)
    for key, expected in (("provenance_ref", provenance_ref), ("local_review_ref", local_review_ref)):
        if key in clip and not _same(clip[key], expected):
            raise ValueError(f"Source mapping {key} differs from the original candidate")
    validated_review = load_review(candidate)
    if not _same(input_review, validated_review) or input_review.get("overall_status") != "review_complete":
        raise ValueError("Reference delivery requires complete, unchanged human input review")
    if type(original.get("contract_version")) is not int or original["contract_version"] != 2:
        raise ValueError("Reference delivery must use contract_version 2")
    original_pitch = _text(clip.get("original_pitch_id"), "original_pitch_id")
    batch = _text(clip.get("original_batch_id"), "original_batch_id")
    internal = _text(clip.get("internal_pitch_id"), "internal_pitch_id")
    if (original.get("pitch_id") != original_pitch or original.get("batch_id") != batch
            or original.get("sha256") != record["source_video_sha256"]
            or original_video_ref["sha256"] != record["source_video_sha256"]):
        raise ValueError("Original delivery identity or video SHA differs from the reference")
    original_video = original.get("video")
    original_frames = original_video.get("frame_count") if isinstance(original_video, dict) else None
    if (type(original_frames) is not int or original_frames != record["frame_count"]
            or type(clip.get("frame_count")) is not int or clip["frame_count"] != record["frame_count"]):
        raise ValueError("Original delivery/mapping frame count differs from the accepted reference")
    for item in (provenance, validated_review):
        if (item.get("original_pitch_id") != original_pitch or item.get("original_batch_id") != batch
                or item.get("internal_pitch_id") != internal):
            raise ValueError("Candidate/input review identities differ from the source mapping")
    original_side = {"R": "RIGHT", "L": "LEFT"}.get(original.get("throws"))
    if original_side != record["throwing_side"] or original_side != metadata["pitcher"]["throws"]:
        raise ValueError("Original delivery throwing side differs from the accepted reference")
    original_path = BoundReader(root, [original_ref]).path(original_ref)
    if (original_path != candidate / "source" / provenance["delivery_json"]["file"]
            or original_ref["sha256"] != provenance["delivery_json"]["sha256"]
            or original_video_path != candidate / "source" / provenance["video"]["file"]
            or original_video_ref["sha256"] != provenance["video"]["sha256"]):
        raise ValueError("Original source files differ from validated candidate provenance")
    source = original.get("source")
    if not isinstance(source, dict):
        raise ValueError("Original delivery source must be an object")
    video_id = _nullable_text(source.get("video_id"), "source.video_id")
    start, end = _number(source.get("start_sec"), "source.start_sec"), _number(source.get("end_sec"), "source.end_sec")
    if end <= start:
        raise ValueError("Original source range must have positive duration")
    if "source_identity" in clip:
        saved = clip["source_identity"]
        if not isinstance(saved, dict) or any(not _same(saved.get(key), source.get(key))
                for key in ("video_id", "start_sec", "end_sec")):
            raise ValueError("Source mapping identity/range differs from the original delivery")
    game = original.get("game")
    if not isinstance(game, dict):
        raise ValueError("Original delivery game context must be an object")
    return {
        "provenance_status": "verified_delivery_mapping", "mapping_ref": deepcopy(mapping_ref),
        "original_pitch_id": original_pitch, "batch_id": batch,
        "source_video_id": video_id, "source_start_sec": start, "source_end_sec": end,
        "session_id": _nullable_text(metadata.get("context", {}).get("session_id"), "session_id"),
        "game_id": _nullable_text(game.get("game_id"), "game_id"),
        "internal_pitch_id": internal,
        "original_metadata_ref": deepcopy(original_ref),
        "original_video_ref": deepcopy(original_video_ref),
        "provenance_ref": provenance_ref, "input_review_ref": deepcopy(input_review_ref),
        "local_review_ref": local_review_ref, "input_review_schema": input_review["schema"],
        "independent_source_or_session_established": False,
    }


def _derive(root: Path, config_ref: dict) -> tuple[dict, dict]:
    config = _configuration(_read_bound(root, config_ref))
    bank_path = BoundReader(root, [config["bank_ref"]]).path(config["bank_ref"])
    bank = load_development_reference_bank(root, bank_path)
    roster = bank.get("roster")
    if not isinstance(roster, list) or len(roster) != 6:
        raise ValueError("A qualified reference release requires six distinct pitchers")
    pitcher_ids = [_text(person.get("id"), "roster pitcher ID") for person in roster]
    if len(set(pitcher_ids)) != 6 or Counter(person.get("throws") for person in roster) != {"LEFT": 3, "RIGHT": 3}:
        raise ValueError("A qualified reference release requires three distinct pitchers per side")
    roster_by_id = {person["id"]: person for person in roster}
    mapping_by_key = {(item["pitcher_id"], item["pitch_id"]): item["mapping_ref"]
                      for item in config["provenance_sources"]}
    records = bank.get("records")
    if not isinstance(records, list) or len(records) != 30:
        raise ValueError("A qualified reference release requires exactly thirty accepted sources")
    keys, hashes, known_ranges, published = set(), set(), set(), []
    counts, ready = Counter(), Counter()
    for row in records:
        key = (row["pitcher_id"], row["pitch_id"])
        if key[0] not in roster_by_id or row["throwing_side"] != roster_by_id[key[0]]["throws"]:
            raise ValueError("Reference identities/sides must match the release roster")
        if key in keys or row["source_video_sha256"] in hashes:
            raise ValueError("Duplicate release source pitch key or video SHA")
        if key not in mapping_by_key:
            raise ValueError("Release provenance must explicitly cover every source")
        keys.add(key)
        hashes.add(row["source_video_sha256"])
        counts[key[0]] += 1
        if row["status"] == "ready":
            ready[key[0]] += 1
        elif row["status"] != "excluded":
            raise ValueError("Reference status must remain ready or excluded")
        metadata_ref = row["source_binding"]["source_refs"]["metadata_ref"]
        metadata_path = BoundReader(root, [metadata_ref]).path(metadata_ref)
        metadata = _read_bound(root, metadata_ref)
        if metadata.get("pitch_id") != key[1] or metadata.get("pitcher", {}).get("id") != key[0]:
            raise ValueError("Release source metadata identity differs from its accepted record")
        mapping_ref = mapping_by_key[key]
        provenance = (_legacy_provenance(root, row, metadata, metadata_path) if mapping_ref is None
                      else _mapped_provenance(root, row, metadata, mapping_ref))
        overlay_review = _read_bound(root, row["source_binding"]["source_refs"]["review_ref"])
        native_input = _read_bound(root, row["analysis_input_ref"])
        overlay_schema = _text(overlay_review.get("schema_version", overlay_review.get("schema")),
                               "overlay review schema")
        native_input_schema = _text(native_input.get("schema_version", native_input.get("schema")),
                                    "native input schema")
        if provenance["source_video_id"] is not None:
            known = (provenance["source_video_id"], provenance["source_start_sec"], provenance["source_end_sec"])
            if known in known_ranges:
                raise ValueError("Duplicate known source video/range cannot count as another reference")
            known_ranges.add(known)
        persisted = {key: deepcopy(value) for key, value in row.items() if key not in {"features", "motion"}}
        published.append({**persisted, "source_provenance": provenance,
                          "overlay_review_schema": overlay_schema, "native_input_schema": native_input_schema})
    if set(mapping_by_key) != keys or any(counts[person] != 5 or ready[person] < 3 for person in pitcher_ids):
        raise ValueError("Release requires exactly five sources and at least three ready references per pitcher")
    refs = {}
    _collect_refs({"config_ref": config_ref, "bank_ref": config["bank_ref"], "bank": bank, "records": published}, refs)
    closure = [{"path": path, "sha256": refs[path]} for path in sorted(refs)]
    reader = BoundReader(root, closure)
    for ref in closure:
        reader.path(ref)
    result = {
        "schema_version": SCHEMA_VERSION, "release_version": config["release_version"],
        "status": "qualified_reference_catalog", "formal_release": True,
        "development_only": False, "formal_material_promotion": False,
        "product_release_approved": False, "pointwise_reliability": "unknown",
        "usable_for_analysis": None, "quality_status": "not_calibrated",
        "reference_release_qualification": "qualified_catalog_only",
        "config_ref": deepcopy(config_ref), "source_bank_ref": deepcopy(config["bank_ref"]),
        "source_bank_version": bank["bank_version"],
        "roster": deepcopy(roster), "records": published,
        "source_count": len(published), "ready_count": sum(ready.values()),
        "excluded_count": len(published) - sum(ready.values()),
        "source_counts_by_pitcher": {person: counts[person] for person in pitcher_ids},
        "ready_counts_by_pitcher": {person: ready[person] for person in pitcher_ids},
        "feature_policy": deepcopy(bank["feature_policy"]),
        "motion_policy": deepcopy(bank["motion_policy"]),
        "implementation_refs": deepcopy(bank["implementation_refs"]),
        "window_semantics": bank["window_semantics"],
        "reference_side_semantics": bank["reference_side_semantics"],
        "missing_session_or_source_ids_do_not_establish_independence": True,
        "closure_refs": closure,
        "new_inference_calls": 0, "new_tracking_replays": 0, "new_ground_truth_labels": 0,
    }
    return result, bank


def write_native_reference_release(root: str | Path, config_path: str | Path) -> dict:
    """Qualify and exclusively write one canonical local reference version."""
    root = Path(root).resolve(strict=True)
    config_path = _inside(root, config_path)
    config_ref = reference(root, config_path)
    config = _configuration(_read_bound(root, config_ref))
    target = _canonical_path(root, config["release_version"])
    if target.parent.exists() or target.parent.is_symlink():
        raise FileExistsError(target.parent)
    envelope, _ = _derive(root, config_ref)
    target.parent.mkdir(parents=True, exist_ok=False)
    write_json(target, envelope)
    return deepcopy(envelope)


def load_native_reference_release(root: str | Path, path: str | Path) -> dict:
    """Revalidate a fixed catalog and return the unchanged, loaded comparison bank."""
    root = Path(root).resolve(strict=True)
    path = _inside(root, path)
    path = path / MANIFEST_NAME if path.is_dir() else path
    if path.name != MANIFEST_NAME:
        raise ValueError("Expected native_reference_release.json")
    release_ref = reference(root, path)
    saved = read_json(path)
    version = saved.get("release_version")
    if not isinstance(version, str) or _VERSION.fullmatch(version) is None or path != _canonical_path(root, version):
        raise ValueError("Reference release must reside in its canonical version directory")
    config_ref = saved.get("config_ref")
    envelope, bank = _derive(root, config_ref)
    if not _same(saved, envelope):
        raise ValueError("Reference release differs from its unchanged qualified sources")
    BoundReader(root, [release_ref]).path(release_ref)
    normalized = deepcopy(bank)
    normalized.update({
        "bank_version": version, "formal_release": True, "development_only": False,
        "status": "qualified_reference_catalog", "formal_material_promotion": False,
        "product_release_approved": False,
        "reference_release_qualification": "qualified_catalog_only",
        "release_ref": release_ref, "release_manifest": deepcopy(saved),
        "release_source_refs": deepcopy(saved["closure_refs"]),
    })
    for loaded, record in zip(normalized["records"], saved["records"], strict=True):
        loaded["source_provenance"] = deepcopy(record["source_provenance"])
        loaded["overlay_review_schema"] = record["overlay_review_schema"]
        loaded["native_input_schema"] = record["native_input_schema"]
    return normalized


class FixedReferenceReuse:
    """Reuse one fully derived release within a single local analysis worker."""

    def __init__(self, root: Path, release_ref: dict, manifest: dict):
        self._root = root
        self._release_ref = deepcopy(release_ref)
        self._version = manifest["release_version"]
        self._source_refs = deepcopy(manifest["closure_refs"])
        self._bank = None
        self._source_paths = {}

    def load(self, root: Path, path: Path) -> dict:
        manifest_path = _canonical_path(self._root, self._version)
        if root != self._root or path != manifest_path or path != root / self._release_ref["path"]:
            raise ValueError("Reference reuse requires the same fixed version and canonical path")
        BoundReader(root, [self._release_ref]).path(self._release_ref)
        if self._bank is None:
            # Relative file relationships in the loader depend on resolved paths as well as bytes.
            source_paths = {ref["path"]: (root / ref["path"]).resolve(strict=True) for ref in self._source_refs}
            bank = load_native_reference_release(root, path)
            if bank["release_ref"] != self._release_ref or bank["release_source_refs"] != self._source_refs:
                raise ValueError("Fixed reference release changed during initial derivation")
            self._source_paths = source_paths
            self._bank = bank
        return deepcopy(self._bank)

    def validate_sources(self, paths: dict[str, Path]) -> None:
        """Recheck the path and dynamic conditions after the comparison's SHA checks."""
        if (paths.get(self._release_ref["path"]) != _canonical_path(self._root, self._version)
                or any(paths.get(name) != path for name, path in self._source_paths.items())):
            raise ValueError("Fixed reference source path changed after derivation")
        if _implementations(self._root) != self._bank["implementation_refs"]:
            raise ValueError("Reference feature/motion implementation binding differs")
        for row in self._bank["records"]:
            source_refs = row["source_binding"]["source_refs"]
            metadata_path = paths[source_refs["metadata_ref"]["path"]]
            metadata = load_input(paths[source_refs["video_ref"]["path"]], metadata_path)
            saved = row["source_provenance"]
            mapping_ref = saved["mapping_ref"]
            provenance = (_legacy_provenance(self._root, row, metadata, metadata_path) if mapping_ref is None
                          else _mapped_provenance(self._root, row, metadata, mapping_ref))
            if not _same(provenance, saved):
                raise ValueError("Fixed reference delivery provenance changed after derivation")
