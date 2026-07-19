"""Catalog: manifest-driven scenario-template discovery + readiness previews (FR-20).

The catalog is not hard-coded: it reads ``examples/catalog.json`` (produced by
``scripts/generate_templates.py``) and computes live readiness previews for each
template's incomplete and complete variants.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .analyzer import compute_readiness
from .load import load_spec, load_structured, repo_root, safe_resolve


def manifest_path() -> Path:
    return repo_root() / "examples" / "catalog.json"


def load_manifest() -> dict[str, Any]:
    path = manifest_path()
    if not path.exists():
        return {"version": "0.0.0", "scenarios": []}
    return load_structured(path)


def _readiness_preview(spec_ref: str | None) -> dict[str, Any] | None:
    if not spec_ref:
        return None
    try:
        resolved = safe_resolve(spec_ref)
        if not resolved.exists():
            return None
        spec = load_spec(resolved)
    except Exception:  # noqa: BLE001 - a broken template should not crash the catalog
        return None
    readiness = compute_readiness(spec)
    return {
        "score": readiness["score"],
        "present": readiness["present"],
        "total": readiness["total"],
        "status": readiness["status"],
        "missing": [b["key"] for b in readiness["blockers"]],
    }


def discover_scenarios() -> list[dict[str, Any]]:
    """Discover templates and attach incomplete/complete readiness previews."""
    manifest = load_manifest()
    scenarios: list[dict[str, Any]] = []
    for entry in manifest.get("scenarios", []):
        variants = entry.get("variants", {})
        incomplete = _readiness_preview(variants.get("incomplete"))
        complete = _readiness_preview(variants.get("complete"))
        scenarios.append(
            {
                "id": entry.get("id"),
                "name": entry.get("name"),
                "telemetry_emphasis": entry.get("telemetry_emphasis"),
                "focus": entry.get("focus"),
                "tags": entry.get("tags", []),
                "gap_hints": entry.get("gap_hints", []),
                "target_incomplete_readiness": entry.get("target_incomplete_readiness"),
                "variants": variants,
                "readiness": {
                    "incomplete": incomplete,
                    "complete": complete,
                },
            }
        )
    return scenarios


def catalog() -> dict[str, Any]:
    manifest = load_manifest()
    return {
        "version": manifest.get("version"),
        "count": len(manifest.get("scenarios", [])),
        "scenarios": discover_scenarios(),
    }


def scenario_by_id(scenario_id: str) -> dict[str, Any] | None:
    for entry in load_manifest().get("scenarios", []):
        if entry.get("id") == scenario_id:
            return entry
    return None


def resolve_variant(scenario_id: str, variant: str) -> Path:
    """Return the safe absolute path to a template variant's experiment.yaml."""
    entry = scenario_by_id(scenario_id)
    if entry is None:
        raise KeyError(f"Unknown scenario '{scenario_id}'")
    variants = entry.get("variants", {})
    if variant not in variants:
        raise KeyError(f"Scenario '{scenario_id}' has no '{variant}' variant")
    return safe_resolve(variants[variant])
