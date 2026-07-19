"""Loader: path-safe YAML/JSON ingestion, SHA-256 hashing, and run globbing.

Implements FR-1..FR-4 and the security requirement (FR-3 / NFR-2): relative
artifact references are resolved *inside* the repository root, and directory
traversal outside that root is refused.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import yaml


class ArtifactSecurityError(Exception):
    """Raised when a referenced artifact path escapes the repository root."""


def repo_root() -> Path:
    """Return the CyberEvalKit repository root (parent of this package)."""
    return Path(__file__).resolve().parent.parent


def data_root() -> Path | None:
    """Return an extra writable root (e.g. ``/tmp`` on read-only deploys).

    Set via ``CYBEREVALKIT_DATA_DIR``. On a normal local install this is unset and
    confinement stays limited to :func:`repo_root`; on serverless platforms whose
    project filesystem is read-only, the server points it at a writable directory
    so runs/reports/builds and uploaded specs still resolve safely.
    """
    value = os.environ.get("CYBEREVALKIT_DATA_DIR")
    return Path(value).resolve() if value else None


def _allowed_roots() -> list[Path]:
    roots = [repo_root()]
    extra = data_root()
    if extra is not None and extra not in roots:
        roots.append(extra)
    return roots


def _candidate_roots(base_dir: Path | None) -> list[Path]:
    roots: list[Path] = []
    if base_dir is not None:
        roots.append(base_dir.resolve())
    roots.append(repo_root())
    # De-duplicate while preserving order.
    seen: set[str] = set()
    unique: list[Path] = []
    for root in roots:
        key = str(root)
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return unique


def safe_resolve(reference: str, base_dir: str | os.PathLike[str] | None = None) -> Path:
    """Resolve ``reference`` to an absolute path confined to the repo root.

    ``reference`` may be absolute (must live under the repo root) or relative
    (resolved first against ``base_dir`` -- typically the spec's directory -- then
    against the repo root, so legitimate shared references work). Any resolution
    that escapes the repository root raises :class:`ArtifactSecurityError`.
    """
    root = repo_root()
    base = Path(base_dir).resolve() if base_dir is not None else None
    ref = Path(reference)

    if ref.is_absolute():
        resolved = ref.resolve()
        _assert_within(resolved, root)
        return resolved

    for candidate_base in _candidate_roots(base):
        resolved = (candidate_base / ref).resolve()
        try:
            _assert_within(resolved, root)
        except ArtifactSecurityError:
            # A base outside the root can never yield a valid path; keep trying.
            continue
        if resolved.exists():
            return resolved

    # Fall back to a repo-root-relative resolution so callers get a confined path
    # even when the artifact is missing (verification will flag the absence).
    resolved = (root / ref).resolve()
    _assert_within(resolved, root)
    return resolved


def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _assert_within(path: Path, root: Path | None = None) -> None:
    roots = _allowed_roots()
    if root is not None and root not in roots:
        roots.append(root)
    if not any(_within(path, r) for r in roots):
        raise ArtifactSecurityError(
            f"Artifact path '{path}' escapes allowed roots "
            f"{[str(r) for r in roots]}"
        )


def load_structured(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load a YAML or JSON document from ``path`` into a dict."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        data = json.loads(text)
    else:
        data = yaml.safe_load(text)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected a mapping at top level of {p}, got {type(data).__name__}")
    return data


def load_spec(spec_path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load an experiment spec and attach its resolved location metadata."""
    p = Path(spec_path).resolve()
    _assert_within(p, repo_root())
    spec = load_structured(p)
    spec.setdefault("_meta", {})
    spec["_meta"]["spec_path"] = str(p)
    spec["_meta"]["spec_dir"] = str(p.parent)
    return spec


def sha256_file(path: str | os.PathLike[str]) -> str:
    """Return the SHA-256 hex digest of a file's bytes."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    """Return the SHA-256 hex digest of a UTF-8 string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_artifact(reference: str, base_dir: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Resolve ``reference`` safely and hash it, reporting existence + evidence."""
    result: dict[str, Any] = {
        "reference": reference,
        "resolved": None,
        "exists": False,
        "sha256": None,
        "error": None,
    }
    try:
        resolved = safe_resolve(reference, base_dir)
        result["resolved"] = str(resolved)
        if resolved.exists() and resolved.is_file():
            result["exists"] = True
            result["sha256"] = sha256_file(resolved)
        else:
            result["error"] = "file not found"
    except ArtifactSecurityError as exc:
        result["error"] = str(exc)
    return result


def glob_runs(runs_dir: str | os.PathLike[str] | None) -> list[dict[str, Any]]:
    """Glob and load run-result files (``*.yaml``/``*.yml``/``*.json``).

    Returns a list of run dicts sorted by ``run.id`` for deterministic output.
    Missing or empty directories yield an empty list (FR-4).
    """
    if not runs_dir:
        return []
    base = Path(runs_dir)
    if not base.is_absolute():
        base = safe_resolve(str(runs_dir))
    if not base.exists() or not base.is_dir():
        return []

    files: list[str] = []
    for pattern in ("*.yaml", "*.yml", "*.json"):
        files.extend(glob.glob(str(base / pattern)))

    runs: list[dict[str, Any]] = []
    for file_path in sorted(set(files)):
        try:
            data = load_structured(file_path)
        except (ValueError, yaml.YAMLError, json.JSONDecodeError):
            continue
        if "run" not in data and "outcomes" not in data:
            continue
        data.setdefault("_meta", {})
        data["_meta"]["path"] = str(Path(file_path).resolve())
        runs.append(data)

    runs.sort(key=lambda r: str(r.get("run", {}).get("id", r.get("_meta", {}).get("path", ""))))
    return runs
