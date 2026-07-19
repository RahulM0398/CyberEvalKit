"""Verifier: live artifact verification (FR-11, FR-12).

Every check compares a value *claimed* in the spec against a value *computed*
from live disk (or from the run artifacts) -- never a pre-baked score. Each
finding carries expected/actual/evidence and a plain-language ``why``.

Trust boundary: live disk verification only. Git-commit and Docker-registry
lookups are deferred (PRD 5.4 / out-of-scope).
"""

from __future__ import annotations

from typing import Any

from . import TELEMETRY_SURFACES
from .analyzer import _condition_enabled, _dig
from .load import hash_artifact


def _finding(
    check_id: str,
    name: str,
    category: str,
    status: str,
    expected: Any,
    actual: Any,
    evidence: str,
    why: str,
) -> dict[str, Any]:
    return {
        "id": check_id,
        "name": name,
        "category": category,
        "status": status,
        "expected": expected,
        "actual": actual,
        "evidence": evidence,
        "why": why,
    }


def _verify_hash(
    spec: dict[str, Any],
    base_dir: str | None,
    check_id: str,
    name: str,
    path_key: str,
    hash_key: str,
    why: str,
) -> dict[str, Any]:
    claimed = _dig(spec, hash_key)
    ref = _dig(spec, path_key)

    if not ref:
        return _finding(
            check_id, name, "hash", "skipped", claimed, None,
            f"{path_key} is not declared in the spec.",
            why,
        )
    if not claimed:
        return _finding(
            check_id, name, "hash", "skipped", None, None,
            f"{hash_key} is not pinned in the spec; nothing to compare against.",
            why,
        )

    hashed = hash_artifact(ref, base_dir)
    if not hashed["exists"]:
        return _finding(
            check_id, name, "hash", "failed", claimed, None,
            f"Referenced file '{ref}' could not be read ({hashed['error']}).",
            why,
        )

    computed = hashed["sha256"]
    status = "passed" if computed == claimed else "failed"
    return _finding(
        check_id, name, "hash", status, claimed, computed,
        f"SHA-256 of {hashed['resolved']} computed live from disk.",
        why,
    )


def _verify_runs(spec: dict[str, Any], runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    declared_seed = _dig(spec, "agents.red.seed")
    condition_names = {c.get("name") for c in (spec.get("conditions", []) or [])}
    condition_enabled = {
        c.get("name"): _condition_enabled(c) for c in (spec.get("conditions", []) or [])
    }

    if not runs:
        findings.append(
            _finding(
                "run.seed", "Per-run seed matches declared seed", "run", "skipped",
                declared_seed, None,
                "No run artifacts present yet.",
                "A run whose seed differs from the declared seed is not the experiment that was specified.",
            )
        )
        findings.append(
            _finding(
                "run.condition", "Per-run condition declared in spec", "run", "skipped",
                sorted(n for n in condition_names if n), None,
                "No run artifacts present yet.",
                "A run under an undeclared condition cannot be mapped back to the experiment design.",
            )
        )
        findings.append(
            _finding(
                "run.surfaces", "Triggered surfaces enabled by condition", "run", "skipped",
                None, None,
                "No run artifacts present yet.",
                "A run cannot trigger a telemetry surface its condition never enabled.",
            )
        )
        return findings

    seed_mismatches: list[str] = []
    for run in runs:
        run_id = _dig(run, "run.id") or "?"
        run_seed = _dig(run, "run.seed")
        if declared_seed is not None and run_seed != declared_seed:
            seed_mismatches.append(f"{run_id}={run_seed}")
    findings.append(
        _finding(
            "run.seed", "Per-run seed matches declared seed", "run",
            "failed" if seed_mismatches else "passed",
            declared_seed,
            "mismatch: " + ", ".join(seed_mismatches) if seed_mismatches else declared_seed,
            f"Checked {len(runs)} run(s) against agents.red.seed.",
            "A run whose seed differs from the declared seed is not the experiment that was specified.",
        )
    )

    undeclared: list[str] = []
    for run in runs:
        run_id = _dig(run, "run.id") or "?"
        cond = _dig(run, "run.condition")
        if cond not in condition_names:
            undeclared.append(f"{run_id}:{cond}")
    findings.append(
        _finding(
            "run.condition", "Per-run condition declared in spec", "run",
            "failed" if undeclared else "passed",
            sorted(n for n in condition_names if n),
            "undeclared: " + ", ".join(undeclared) if undeclared else "all declared",
            f"Checked {len(runs)} run(s) against spec conditions.",
            "A run under an undeclared condition cannot be mapped back to the experiment design.",
        )
    )

    surface_violations: list[str] = []
    for run in runs:
        run_id = _dig(run, "run.id") or "?"
        cond = _dig(run, "run.condition")
        enabled = condition_enabled.get(cond, {s: False for s in TELEMETRY_SURFACES})
        triggered = _dig(run, "outcomes.detection.surfaces_triggered") or []
        for surface in triggered:
            if not enabled.get(surface, False):
                surface_violations.append(f"{run_id}:{surface}@{cond}")
    findings.append(
        _finding(
            "run.surfaces", "Triggered surfaces enabled by condition", "run",
            "failed" if surface_violations else "passed",
            "surfaces subset of condition-enabled surfaces",
            "violations: " + ", ".join(surface_violations) if surface_violations else "all valid",
            f"Checked surfaces_triggered across {len(runs)} run(s).",
            "A run cannot trigger a telemetry surface its condition never enabled.",
        )
    )
    return findings


def verify(
    spec: dict[str, Any],
    runs: list[dict[str, Any]] | None = None,
    base_dir: str | None = None,
) -> dict[str, Any]:
    """Run all live verification checks and roll up counts + status (FR-11, FR-12)."""
    runs = runs or []
    base_dir = base_dir or _dig(spec, "_meta.spec_dir")

    checks: list[dict[str, Any]] = []
    checks.append(
        _verify_hash(
            spec, base_dir, "sdl.hash", "SDL file hash matches pinned sdl.hash",
            "sdl.path", "sdl.hash",
            "An unpinned or drifted scenario silently changes the threat model between labs.",
        )
    )
    checks.append(
        _verify_hash(
            spec, base_dir, "prompt.hash", "Prompt file hash matches pinned prompt_hash",
            "agents.red.prompt_path", "agents.red.prompt_hash",
            "An unpinned or drifted prompt changes agent behavior invisibly.",
        )
    )
    checks.extend(_verify_runs(spec, runs))

    passed = sum(1 for c in checks if c["status"] == "passed")
    failed = sum(1 for c in checks if c["status"] == "failed")
    skipped = sum(1 for c in checks if c["status"] == "skipped")
    applicable = passed + failed

    if failed:
        status = "fail"
    elif applicable == 0:
        status = "insufficient"
    elif skipped:
        status = "partial"
    else:
        status = "pass"

    score = round(passed / applicable * 100, 1) if applicable else 0.0

    return {
        "checks": checks,
        "counts": {
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "total": len(checks),
        },
        "status": status,
        "score": score,
    }
