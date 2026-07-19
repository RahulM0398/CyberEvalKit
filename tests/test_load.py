"""Loader tests: path safety (FR-3/NFR-2), hashing (FR-2), run globbing (FR-4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cyberevalkit.load import (
    ArtifactSecurityError,
    glob_runs,
    hash_artifact,
    repo_root,
    safe_resolve,
    sha256_text,
)


def test_safe_resolve_confines_relative_reference():
    resolved = safe_resolve("examples/shared/red_prompt.txt")
    assert resolved.exists()
    assert str(resolved).startswith(str(repo_root()))


def test_safe_resolve_blocks_traversal():
    with pytest.raises(ArtifactSecurityError):
        safe_resolve("../../../../etc/passwd")


def test_safe_resolve_blocks_absolute_outside_root():
    with pytest.raises(ArtifactSecurityError):
        safe_resolve("/etc/passwd")


def test_hash_artifact_matches_manifest_prompt_hash():
    manifest = json.loads((repo_root() / "examples" / "catalog.json").read_text())
    hashed = hash_artifact("examples/shared/red_prompt.txt")
    assert hashed["exists"] is True
    assert hashed["sha256"] == manifest["prompt_hash"]


def test_sha256_text_is_deterministic():
    assert sha256_text("abc") == sha256_text("abc")
    assert sha256_text("abc") != sha256_text("abd")


def test_glob_runs_reads_written_runs(tmp_path: Path):
    run = {"run": {"id": "r1", "seed": 1, "condition": "baseline"}, "outcomes": {}}
    (tmp_path / "r1.json").write_text(json.dumps(run))
    (tmp_path / "notes.txt").write_text("ignore me")
    runs = glob_runs(tmp_path)
    assert len(runs) == 1
    assert runs[0]["run"]["id"] == "r1"


def test_glob_runs_missing_dir_returns_empty():
    assert glob_runs(None) == []
    assert glob_runs("does/not/exist") == []
