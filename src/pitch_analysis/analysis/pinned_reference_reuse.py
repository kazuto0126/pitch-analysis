"""Load saved reference results using an explicitly pinned local qualification."""
from __future__ import annotations

from copy import deepcopy
import hashlib
from importlib import import_module, resources
from importlib.metadata import version
import os
from pathlib import Path
import platform
import sys

from .native_reference_release import FixedReferenceReuse, _canonical_path, _same
from ..native_pose_io import BoundReader, _loads, reference, sha256


_RELEASE_VERSION = "native-six-pitchers-v1-20261106"
_VALIDATORS = (
    "analysis.native_reference_release", "analysis.native_reference", "analysis.native_input",
    "native_pose_io", "native_pose", "native_pose_review", "native_seeded_track", "query.motion",
    "analysis.native_similarity", "contracts", "handoff.review",
)
_SCHEMAS = ("pitch-input-v1", "native-keypoints-v1")
_PACKAGES = ("jsonschema", "referencing", "jsonschema-specifications", "rpds-py", "attrs", "numpy")


def _canonical_file(root: Path, path: Path) -> Path:
    if not path.is_relative_to(root) or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"Expected the original project file path: {path}")
    return path


def _validation_sources(root: Path) -> dict:
    package = root / "src" / "pitch_analysis"
    sources = {}
    for name in _VALIDATORS:
        relative = Path(*name.split("."))
        expected = package / (relative / "__init__.py" if name == "contracts" else relative.with_suffix(".py"))
        loaded = Path(import_module(f"pitch_analysis.{name}").__file__).absolute()
        if loaded != expected:
            raise ValueError(f"Validator is not loaded from its qualified project path: {name}")
        sources[name] = reference(root, _canonical_file(root, expected))
    schemas = resources.files("pitch_analysis.contracts").joinpath("schemas")
    for name in _SCHEMAS:
        expected = package / "contracts" / "schemas" / f"{name}.json"
        if schemas.joinpath(f"{name}.json") != expected:
            raise ValueError(f"Schema is not loaded from its qualified project path: {name}")
        sources[name] = reference(root, _canonical_file(root, expected))
    return sources


def _runtime() -> dict:
    return {
        "python_version": platform.python_version(),
        "python_executable_sha256": sha256(sys.executable),
        "python_base_executable_sha256": sha256(sys._base_executable),
        "platform": platform.system(),
        "machine": platform.machine(),
        "package_versions": {name: version(name) for name in _PACKAGES},
    }


def _read_bound_payload(path: Path, expected_sha: str) -> dict:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha:
        raise ValueError(f"SHA-256 mismatch for pinned input: {path}")
    value = _loads(data.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a pinned JSON object: {path}")
    return value


class PinnedReferenceReuse(FixedReferenceReuse):
    """Reuse a fixed release across processes with the existing live source checks."""

    def __init__(self, root: Path, release_ref: dict, manifest: dict,
                 qualification_path: str | Path, qualification_sha256: str):
        root = Path(root).resolve(strict=True)
        release_path = _canonical_path(root, _RELEASE_VERSION)
        BoundReader._check_ref(release_ref)
        if (release_ref["path"] != release_path.relative_to(root).as_posix()
                or manifest.get("release_version") != _RELEASE_VERSION):
            raise ValueError(f"Pinned reference reuse supports only {_RELEASE_VERSION}")
        super().__init__(root, release_ref, manifest)
        path = Path(qualification_path)
        self._qualification_path = _canonical_file(root, Path(os.path.abspath(root / path)))
        self._qualification_sha256 = qualification_sha256
        BoundReader._check_ref({"path": self._qualification_path.relative_to(root).as_posix(),
                                "sha256": qualification_sha256})
        self._release_path = release_path
        if not _same(self._read_release(), manifest):
            raise ValueError("Reference manifest differs from its pinned bytes")
        self._counts = {
            "closure_count": len(self._source_refs),
            "sources": manifest["source_count"],
            "frames": sum(row["frame_count"] for row in manifest["records"]),
            "ready": manifest["ready_count"],
            "excluded": manifest["excluded_count"],
        }
        self._validate_qualification()
        for ref in self._source_refs:
            BoundReader._check_ref(ref)
            _canonical_file(root, root / ref["path"])

    def _read_release(self) -> dict:
        return _read_bound_payload(_canonical_file(self._root, self._release_path), self._release_ref["sha256"])

    def _validate_qualification(self) -> None:
        path = _canonical_file(self._root, self._qualification_path)
        receipt = _read_bound_payload(path, self._qualification_sha256)
        expected = {
            "schema_version": "g1-reference-qualification-preparation-v1",
            "status": "strict_load_verified_locally",
            "path_rule": "every declared reference resolves to the same root-relative path",
            "release_ref": self._release_ref,
            **self._counts,
        }
        if not _same({name: receipt.get(name) for name in expected}, expected):
            raise ValueError("Qualification does not match the fixed reference release")
        if not _same(receipt.get("validation_sources"), _validation_sources(self._root)):
            raise ValueError("Qualified validators or schemas changed")
        if not _same(receipt.get("runtime"), _runtime()):
            raise ValueError("Qualified Python runtime or packages changed")

    def load(self, root: Path, path: Path) -> dict:
        if root != self._root or path != self._release_path:
            raise ValueError("Pinned reference reuse requires the same fixed version and canonical path")
        self._validate_qualification()
        manifest = self._read_release()
        if self._bank is None:
            reader = BoundReader(root, self._source_refs)
            paths = {}
            for ref in self._source_refs:
                path = reader.path(ref)
                if path != root / ref["path"]:
                    raise ValueError(f"Qualified source path changed: {ref['path']}")
                paths[ref["path"]] = path

            def load_derived(ref: dict) -> dict:
                if reader.allowed.get(ref["path"]) != ref["sha256"]:
                    raise ValueError("Derived reference is outside the qualified release inventory")
                expected = _canonical_file(root, paths[ref["path"]])
                return _read_bound_payload(expected, ref["sha256"])

            bank = load_derived(manifest["source_bank_ref"])
            records = deepcopy(manifest["records"])
            for row in records:
                row["motion"] = load_derived(row["motion_ref"])
                row["features"] = None if row["features_ref"] is None else load_derived(row["features_ref"])
            bank.update({
                "records": records, "bank_version": self._version, "formal_release": True,
                "development_only": False, "status": "qualified_reference_catalog",
                "formal_material_promotion": False, "product_release_approved": False,
                "reference_release_qualification": "qualified_catalog_only",
                "release_ref": deepcopy(self._release_ref), "release_manifest": manifest,
                "release_source_refs": deepcopy(self._source_refs),
            })
            self._source_paths = paths
            self._bank = bank
        return deepcopy(self._bank)

    def validate_sources(self, paths: dict[str, Path]) -> None:
        self._validate_qualification()
        super().validate_sources(paths)
