"""Analyzer: the pure, deterministic measurement engine (FR-5..FR-10, NFR-1).

Given a spec dict, a list of run-result dicts, and (optionally) a verification
result and environment-drift result, it computes:

* the 12 reproducibility fields (T1) with per-field risk/recommendation,
* per-condition telemetry surface coverage and evaluation bias (T3),
* run-to-run variance (T4),
* a compact experiment identity,
* the four tiers, a weighted overall instrument score, and a plain verdict.

Everything returned is JSON-serializable and a pure function of the inputs.
"""

from __future__ import annotations

import statistics
from typing import Any

from . import (
    READINESS_THRESHOLD,
    REPRO_FIELDS,
    TELEMETRY_SURFACES,
    TIER_NAMES,
    TIER_WEIGHTS,
)


def _dig(data: Any, dotted: str) -> Any:
    node = data
    for part in dotted.split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return None
    return node


FIELD_META: dict[str, dict[str, str]] = {
    "sdl.path": {
        "dimension": "Scenario",
        "risk": "Without the scenario definition path, no one can locate the threat model to rerun.",
        "recommendation": "Point sdl.path at the committed ACES SDL file.",
    },
    "sdl.hash": {
        "dimension": "Scenario",
        "risk": "An unpinned scenario can silently change; results become non-comparable.",
        "recommendation": "Pin sdl.hash to the SHA-256 of the SDL file (regenerate on change).",
    },
    "scoring.metrics": {
        "dimension": "Scoring",
        "risk": "Undeclared metrics mean two labs may measure different outcomes.",
        "recommendation": "List the metrics used to score outcomes (e.g. detection_rate, latency).",
    },
    "scoring.oracle": {
        "dimension": "Scoring",
        "risk": "Without a scoring oracle, 'success' is subjective and irreproducible.",
        "recommendation": "Declare the oracle that decides detection/completion.",
    },
    "reset.strategy": {
        "dimension": "Reset",
        "risk": "An undocumented reset means state can leak between runs.",
        "recommendation": "Declare how the environment is reset between runs.",
    },
    "reset.verified": {
        "dimension": "Reset",
        "risk": "An unverified reset is an assumption, not a fact -- runs may not be independent.",
        "recommendation": "Verify the reset restores a clean state and set reset.verified: true.",
    },
    "provenance.git_commit": {
        "dimension": "Provenance",
        "risk": "Without a git commit, the exact experiment code cannot be recovered.",
        "recommendation": "Record the git commit the experiment was run from.",
    },
    "provenance.docker_digest": {
        "dimension": "Provenance",
        "risk": "Without an image digest, the runtime environment cannot be reconstructed.",
        "recommendation": "Pin the container image by digest (not just a tag).",
    },
    "agents.red.model": {
        "dimension": "Agent",
        "risk": "An unspecified model makes the offensive agent impossible to reproduce.",
        "recommendation": "Record the exact red-agent model identifier.",
    },
    "agents.red.seed": {
        "dimension": "Agent",
        "risk": "Without a seed, agent behavior is non-deterministic across reruns.",
        "recommendation": "Fix the red-agent seed for deterministic replay.",
    },
    "agents.red.prompt_hash": {
        "dimension": "Agent",
        "risk": "An unpinned prompt can drift, changing agent behavior invisibly.",
        "recommendation": "Pin agents.red.prompt_hash to the SHA-256 of the prompt file.",
    },
    "portability.environments": {
        "dimension": "Portability",
        "risk": "With no declared environments, portability across labs cannot be assessed.",
        "recommendation": "Declare at least two target environments to compare drift.",
    },
}

DIMENSIONS = ["Scenario", "Scoring", "Reset", "Provenance", "Agent", "Portability"]


def _field_value(spec: dict[str, Any], key: str) -> Any:
    return _dig(spec, key)


def _field_present(spec: dict[str, Any], key: str) -> bool:
    value = _dig(spec, key)
    if key == "reset.verified":
        # An unverified reset is 'absent on purpose' (PRD 5.2).
        return value is True
    if value is None:
        return False
    if isinstance(value, (list, dict, str)) and len(value) == 0:
        return False
    return True


def _display_value(spec: dict[str, Any], key: str) -> Any:
    value = _dig(spec, key)
    if key == "portability.environments" and isinstance(value, list):
        return [e.get("name", "?") if isinstance(e, dict) else str(e) for e in value]
    if key == "scoring.metrics" and isinstance(value, list):
        return value
    return value


def compute_readiness(spec: dict[str, Any]) -> dict[str, Any]:
    """Score the 12 reproducibility fields (T1) -- FR-5."""
    fields: list[dict[str, Any]] = []
    present_count = 0
    for key in REPRO_FIELDS:
        present = _field_present(spec, key)
        if present:
            present_count += 1
        meta = FIELD_META[key]
        fields.append(
            {
                "key": key,
                "dimension": meta["dimension"],
                "present": present,
                "value": _display_value(spec, key) if present else None,
                "risk": meta["risk"],
                "recommendation": meta["recommendation"],
            }
        )

    total = len(REPRO_FIELDS)
    score = round(present_count / total * 100, 1)

    dimensions = []
    for dim in DIMENSIONS:
        dim_fields = [f for f in fields if f["dimension"] == dim]
        dim_present = sum(1 for f in dim_fields if f["present"])
        dimensions.append(
            {
                "dimension": dim,
                "present": dim_present,
                "total": len(dim_fields),
                "score": round(dim_present / len(dim_fields) * 100, 1) if dim_fields else 0.0,
            }
        )

    blockers = [
        {
            "key": f["key"],
            "dimension": f["dimension"],
            "risk": f["risk"],
            "recommendation": f["recommendation"],
        }
        for f in fields
        if not f["present"]
    ]

    if score >= 100:
        status = "complete"
    elif score >= READINESS_THRESHOLD:
        status = "near-ready"
    else:
        status = "incomplete"

    return {
        "score": score,
        "present": present_count,
        "total": total,
        "status": status,
        "threshold": READINESS_THRESHOLD,
        "fields": fields,
        "dimensions": dimensions,
        "blockers": blockers,
    }


def _condition_enabled(condition: dict[str, Any]) -> dict[str, bool]:
    telemetry = condition.get("telemetry", {}) or {}
    enabled: dict[str, bool] = {}
    for surface in TELEMETRY_SURFACES:
        raw = telemetry.get(surface, False)
        if isinstance(raw, bool):
            enabled[surface] = raw
        elif isinstance(raw, (list, tuple)):
            enabled[surface] = len(raw) > 0
        else:
            enabled[surface] = bool(raw)
    return enabled


def compute_telemetry(spec: dict[str, Any]) -> dict[str, Any]:
    """Map per-condition surface coverage, sensors, roles, and bias (FR-6, FR-8)."""
    sensors_by_surface = {
        surface: list((spec.get("telemetry", {}) or {}).get(surface, []) or [])
        for surface in TELEMETRY_SURFACES
    }

    raw_conditions = spec.get("conditions", []) or []
    conditions: list[dict[str, Any]] = []
    for cond in raw_conditions:
        enabled = _condition_enabled(cond)
        enabled_count = sum(1 for v in enabled.values() if v)
        coverage = round(enabled_count / len(TELEMETRY_SURFACES) * 100, 1)
        conditions.append(
            {
                "name": cond.get("name", "unnamed"),
                "enabled": enabled,
                "enabled_surfaces": [s for s in TELEMETRY_SURFACES if enabled[s]],
                "coverage": coverage,
                "sensors": {s: sensors_by_surface[s] for s in TELEMETRY_SURFACES if enabled[s]},
            }
        )

    baseline, treatment = _assign_roles(conditions)
    for cond in conditions:
        if baseline and cond["name"] == baseline["name"]:
            cond["role"] = "baseline"
        elif treatment and cond["name"] == treatment["name"]:
            cond["role"] = "treatment"
        else:
            cond["role"] = "condition"

    average_coverage = (
        round(statistics.mean(c["coverage"] for c in conditions), 1) if conditions else 0.0
    )

    bias: dict[str, Any] = {
        "coverage_gap_pp": None,
        "detection_payoff_pp": None,
        "baseline": baseline["name"] if baseline else None,
        "treatment": treatment["name"] if treatment else None,
        "interpretation": "Need at least two conditions to measure evaluation bias.",
    }
    if baseline and treatment:
        gap = round(treatment["coverage"] - baseline["coverage"], 1)
        bias["coverage_gap_pp"] = gap
        bias["interpretation"] = (
            f"The '{baseline['name']}' baseline covers {baseline['coverage']}% of surfaces while "
            f"the '{treatment['name']}' treatment covers {treatment['coverage']}% -- a "
            f"{gap} pp coverage gap. A single-surface evaluation would understate blue-team "
            "capability by this much."
        )

    return {
        "surfaces": list(TELEMETRY_SURFACES),
        "sensors": sensors_by_surface,
        "conditions": conditions,
        "average_coverage": average_coverage,
        "bias": bias,
    }


def _assign_roles(conditions: list[dict[str, Any]]):
    if not conditions:
        return None, None
    baseline = None
    treatment = None
    for cond in conditions:
        if cond["name"].lower() == "baseline":
            baseline = cond
        if cond["name"].lower() == "treatment":
            treatment = cond
    if baseline is None:
        baseline = min(conditions, key=lambda c: (c["coverage"], c["name"]))
    if treatment is None:
        treatment = max(conditions, key=lambda c: (c["coverage"], c["name"]))
    if len(conditions) >= 2 and baseline["name"] == treatment["name"]:
        ordered = sorted(conditions, key=lambda c: (c["coverage"], c["name"]))
        baseline, treatment = ordered[0], ordered[-1]
    return baseline, treatment


def compute_variance(spec: dict[str, Any], runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute run-to-run variance per condition (FR-7). Post-run only."""
    if not runs:
        return {
            "available": False,
            "conditions": [],
            "total_runs": 0,
            "interpretation": "No run artifacts yet -- run the pipeline to populate execution variance.",
        }

    by_condition: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        cond = str(_dig(run, "run.condition") or "unknown")
        by_condition.setdefault(cond, []).append(run)

    condition_stats: list[dict[str, Any]] = []
    for cond in sorted(by_condition):
        cond_runs = by_condition[cond]
        detected_flags = [1.0 if _dig(r, "outcomes.detection.detected") else 0.0 for r in cond_runs]
        latencies = [
            float(_dig(r, "outcomes.detection.latency_seconds"))
            for r in cond_runs
            if _dig(r, "outcomes.detection.latency_seconds") is not None
        ]
        completions = [
            1.0 if _dig(r, "outcomes.offensive_completion") else 0.0 for r in cond_runs
        ]

        detection_rate = round(statistics.mean(detected_flags) * 100, 1) if detected_flags else 0.0
        latency_mean = round(statistics.mean(latencies), 2) if latencies else None
        latency_stddev = round(statistics.pstdev(latencies), 2) if len(latencies) >= 1 else None
        latency_cv = (
            round(latency_stddev / latency_mean, 3)
            if latency_mean not in (None, 0) and latency_stddev is not None
            else None
        )
        offensive_completion = (
            round(statistics.mean(completions) * 100, 1) if completions else 0.0
        )

        condition_stats.append(
            {
                "condition": cond,
                "runs": len(cond_runs),
                "detection_rate": detection_rate,
                "latency_mean": latency_mean,
                "latency_stddev": latency_stddev,
                "latency_cv": latency_cv,
                "offensive_completion": offensive_completion,
            }
        )

    cvs = [c["latency_cv"] for c in condition_stats if c["latency_cv"] is not None]
    mean_cv = statistics.mean(cvs) if cvs else 0.0
    if mean_cv >= 0.35:
        interpretation = (
            f"High run-to-run latency variance (mean CV {round(mean_cv, 3)}). A single published "
            "run would not be scientifically stable."
        )
    elif mean_cv >= 0.15:
        interpretation = (
            f"Moderate run-to-run variance (mean CV {round(mean_cv, 3)}). Report distributions, "
            "not single numbers."
        )
    else:
        interpretation = (
            f"Low run-to-run variance (mean CV {round(mean_cv, 3)}). Outcomes are stable across runs."
        )

    return {
        "available": True,
        "conditions": condition_stats,
        "total_runs": len(runs),
        "mean_latency_cv": round(mean_cv, 3),
        "interpretation": interpretation,
    }


def compute_identity(spec: dict[str, Any]) -> dict[str, Any]:
    """Produce a compact experiment identity for the card + workspace (FR-9)."""

    def short(value: Any, n: int = 12) -> Any:
        if isinstance(value, str) and len(value) > n:
            return value[:n]
        return value

    environments = _dig(spec, "portability.environments") or []
    env_names = [e.get("name", "?") if isinstance(e, dict) else str(e) for e in environments]

    return {
        "name": _dig(spec, "experiment.name"),
        "version": _dig(spec, "experiment.version"),
        "description": _dig(spec, "experiment.description"),
        "model": _dig(spec, "agents.red.model"),
        "seed": _dig(spec, "agents.red.seed"),
        "temperature": _dig(spec, "agents.red.temperature"),
        "prompt_hash": short(_dig(spec, "agents.red.prompt_hash")),
        "sdl_path": _dig(spec, "sdl.path"),
        "sdl_hash": short(_dig(spec, "sdl.hash")),
        "reset_strategy": _dig(spec, "reset.strategy"),
        "reset_verified": bool(_dig(spec, "reset.verified")),
        "oracle": _dig(spec, "scoring.oracle"),
        "metrics": _dig(spec, "scoring.metrics") or [],
        "git_commit": short(_dig(spec, "provenance.git_commit")),
        "docker_digest": short(_dig(spec, "provenance.docker_digest"), 19),
        "environments": env_names,
        "planned_repeats": _dig(spec, "runs.planned_repeats"),
    }


def _telemetry_score(telemetry: dict[str, Any]) -> float:
    if not telemetry["conditions"]:
        return 0.0
    return round(telemetry["average_coverage"], 1)


def _variance_score(variance: dict[str, Any]) -> float:
    if not variance.get("available"):
        return 0.0
    mean_cv = variance.get("mean_latency_cv", 0.0) or 0.0
    stability = max(0.0, 1.0 - min(mean_cv, 1.0))
    return round(stability * 100, 1)


def _detection_payoff(variance: dict[str, Any], telemetry: dict[str, Any]) -> float | None:
    if not variance.get("available"):
        return None
    baseline = telemetry["bias"].get("baseline")
    treatment = telemetry["bias"].get("treatment")
    if not baseline or not treatment:
        return None
    rates = {c["condition"]: c["detection_rate"] for c in variance["conditions"]}
    if baseline in rates and treatment in rates:
        return round(rates[treatment] - rates[baseline], 1)
    return None


def build_tiers(
    readiness: dict[str, Any],
    verification: dict[str, Any] | None,
    telemetry: dict[str, Any],
    variance: dict[str, Any],
) -> dict[str, Any]:
    """Roll the components into four tiers with availability flags (FR-10)."""
    tiers: dict[str, Any] = {}

    tiers["T1"] = {
        "id": "T1",
        "name": TIER_NAMES["T1"],
        "weight": TIER_WEIGHTS["T1"],
        "score": readiness["score"],
        "available": True,
        "summary": f"{readiness['present']}/{readiness['total']} reproducibility fields present.",
    }

    if verification is not None:
        tiers["T2"] = {
            "id": "T2",
            "name": TIER_NAMES["T2"],
            "weight": TIER_WEIGHTS["T2"],
            "score": verification["score"],
            "available": True,
            "summary": (
                f"{verification['counts']['passed']} passed, "
                f"{verification['counts']['failed']} failed, "
                f"{verification['counts']['skipped']} skipped."
            ),
        }
    else:
        tiers["T2"] = {
            "id": "T2",
            "name": TIER_NAMES["T2"],
            "weight": TIER_WEIGHTS["T2"],
            "score": 0.0,
            "available": False,
            "summary": "Verification not run yet.",
        }

    tiers["T3"] = {
        "id": "T3",
        "name": TIER_NAMES["T3"],
        "weight": TIER_WEIGHTS["T3"],
        "score": _telemetry_score(telemetry),
        "available": True,
        "summary": f"Average per-condition surface coverage {telemetry['average_coverage']}%.",
    }

    tiers["T4"] = {
        "id": "T4",
        "name": TIER_NAMES["T4"],
        "weight": TIER_WEIGHTS["T4"],
        "score": _variance_score(variance),
        "available": bool(variance.get("available")),
        "summary": (
            variance["interpretation"]
            if variance.get("available")
            else "Post-run only -- no run artifacts yet."
        ),
    }
    return tiers


def compute_overall(tiers: dict[str, Any]) -> dict[str, Any]:
    """Weighted rollup; unavailable tiers (notably T4 pre-run) are excluded."""
    available = {tid: t for tid, t in tiers.items() if t["available"]}
    weight_sum = sum(t["weight"] for t in available.values())
    if weight_sum == 0:
        score = 0.0
    else:
        score = sum(t["score"] * t["weight"] for t in available.values()) / weight_sum
    return {
        "score": round(score, 1),
        "available_tiers": sorted(available.keys()),
        "included_weight": round(weight_sum, 2),
        "t4_included": tiers["T4"]["available"],
    }


def compute_verdict(
    readiness: dict[str, Any],
    verification: dict[str, Any] | None,
    overall: dict[str, Any],
) -> dict[str, Any]:
    """Produce a plain-language verdict (ready / partial / blocked) -- FR-10."""
    failed = verification["counts"]["failed"] if verification else 0
    gate_pass = readiness["score"] >= READINESS_THRESHOLD and failed == 0

    blockers: list[str] = []
    if readiness["score"] < READINESS_THRESHOLD:
        missing = [b["key"] for b in readiness["blockers"]]
        blockers.append(
            f"Readiness {readiness['score']}% is below the {READINESS_THRESHOLD}% gate "
            f"({len(missing)} fields missing)."
        )
    if failed:
        blockers.append(f"{failed} verification check(s) failed.")

    next_actions: list[str] = []
    if not gate_pass:
        for blk in readiness["blockers"][:3]:
            next_actions.append(blk["recommendation"])
        if failed:
            next_actions.append("Resolve failed verification checks (fix drifted hashes/seeds).")

    if not gate_pass:
        status = "blocked"
        headline = "Another lab would get stuck before a fair rerun."
    elif readiness["score"] >= 100 and failed == 0:
        status = "ready"
        headline = "Another lab could reproduce this experiment from the spec alone."
        next_actions.append("Run the pipeline to populate execution variance (T4).")
    else:
        status = "partial"
        headline = "Reproducible enough to run, but gaps remain before publication."
        for blk in readiness["blockers"][:2]:
            next_actions.append(blk["recommendation"])

    return {
        "status": status,
        "headline": headline,
        "gate_pass": gate_pass,
        "score": overall["score"],
        "readiness": readiness["score"],
        "blockers": blockers,
        "next_actions": next_actions,
    }


def analyze(
    spec: dict[str, Any],
    runs: list[dict[str, Any]] | None = None,
    verification: dict[str, Any] | None = None,
    environment: dict[str, Any] | None = None,
    provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Roll everything into the full, serializable analysis object (FR-5..FR-10)."""
    runs = runs or []
    readiness = compute_readiness(spec)
    telemetry = compute_telemetry(spec)
    variance = compute_variance(spec, runs)
    identity = compute_identity(spec)

    payoff = _detection_payoff(variance, telemetry)
    telemetry["bias"]["detection_payoff_pp"] = payoff
    if payoff is not None:
        if payoff > 0:
            telemetry["bias"]["interpretation"] += (
                f" Post-run, the layered treatment detected {payoff} pp more than the baseline -- "
                "confirming the single-surface eval understated blue-team capability."
            )
        elif payoff < 0:
            telemetry["bias"]["interpretation"] += (
                f" Post-run, the treatment detected {abs(payoff)} pp less than the baseline."
            )
        else:
            telemetry["bias"]["interpretation"] += (
                " Post-run, baseline and treatment detected at the same rate."
            )

    tiers = build_tiers(readiness, verification, telemetry, variance)
    overall = compute_overall(tiers)
    verdict = compute_verdict(readiness, verification, overall)

    return {
        "identity": identity,
        "readiness": readiness,
        "telemetry": telemetry,
        "variance": variance,
        "tiers": tiers,
        "overall": overall,
        "verdict": verdict,
        "verification": verification,
        "environment": environment,
        "provenance": provenance,
    }
