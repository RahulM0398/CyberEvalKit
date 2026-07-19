"""Orchestration: readiness gate + deterministic mock execution (FR-15..FR-17).

The measurement engine is runner-agnostic (NFR-6): the gate, verification, and
tier engine never touch the runner. Swapping :class:`DeterministicMockRunner`
for a real orchestrator changes nothing about how experiments are measured.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any, Protocol

from . import READINESS_THRESHOLD, TELEMETRY_SURFACES
from .analyzer import _condition_enabled, _dig, analyze
from .environment import compare_environments
from .load import glob_runs
from .provenance import analyze_provenance
from .verify import verify


def _stable_seed(*parts: Any) -> int:
    digest = hashlib.sha256("::".join(str(p) for p in parts).encode("utf-8")).hexdigest()
    return int(digest[:16], 16)


def evaluate(
    spec: dict[str, Any],
    runs: list[dict[str, Any]] | None = None,
    base_dir: str | None = None,
) -> dict[str, Any]:
    """Facade: verify + provenance + environment + four-tier analysis in one call.

    This is the single source of the full analysis object shared by CLI, server,
    and builds so engine/server/frontend never disagree on shape.
    """
    runs = runs or []
    base_dir = base_dir or _dig(spec, "_meta.spec_dir")
    verification = verify(spec, runs, base_dir)
    provenance = analyze_provenance(spec)
    environment = compare_environments(spec, base_dir)
    return analyze(spec, runs, verification, environment, provenance)


def readiness_gate(analysis: dict[str, Any]) -> dict[str, Any]:
    """Pre-run gate: readiness >= threshold AND no failed verification (FR-15)."""
    readiness = analysis["readiness"]["score"]
    verification = analysis.get("verification") or {"counts": {"failed": 0}}
    failed = verification["counts"]["failed"]

    reasons: list[str] = []
    if readiness < READINESS_THRESHOLD:
        missing = [b["key"] for b in analysis["readiness"]["blockers"]]
        reasons.append(
            f"Readiness {readiness}% is below the {READINESS_THRESHOLD}% gate. "
            f"Missing: {', '.join(missing)}."
        )
    if failed:
        failed_checks = [c["name"] for c in verification["checks"] if c["status"] == "failed"]
        reasons.append(f"{failed} verification check(s) failed: {', '.join(failed_checks)}.")

    passed = readiness >= READINESS_THRESHOLD and failed == 0
    return {
        "passed": passed,
        "readiness": readiness,
        "threshold": READINESS_THRESHOLD,
        "verification_failures": failed,
        "reasons": reasons if reasons else ["Readiness gate satisfied; safe to execute."],
    }


class Runner(Protocol):
    """A runner turns a spec into run-result dicts. Swappable per NFR-6."""

    def run(self, spec: dict[str, Any]) -> list[dict[str, Any]]:  # pragma: no cover - protocol
        ...


class DeterministicMockRunner:
    """Deterministic mock execution using telemetry-derived profiles (FR-16).

    This is a clearly-labeled mock boundary: no real agent or range runs. Outcomes
    are a pure function of the spec (experiment name, seed, condition coverage,
    repeat index), so the same spec always yields the same runs.
    """

    boundary = "MOCK EXECUTION -- deterministic profiles, no real agent or cyber range."

    def _profile(self, coverage: float) -> dict[str, float]:
        fraction = coverage / 100.0
        return {
            "detection_prob": min(0.98, 0.30 + 0.65 * fraction),
            "latency_mean": max(20.0, 320.0 - 220.0 * fraction),
            "latency_std": max(5.0, 90.0 - 55.0 * fraction),
            "completion_prob": max(0.05, 0.70 - 0.45 * fraction),
        }

    def run(self, spec: dict[str, Any]) -> list[dict[str, Any]]:
        experiment = _dig(spec, "experiment.name") or "experiment"
        declared_seed = _dig(spec, "agents.red.seed")
        repeats = int(_dig(spec, "runs.planned_repeats") or 3)
        conditions = spec.get("conditions", []) or []

        runs: list[dict[str, Any]] = []
        for cond in conditions:
            name = cond.get("name", "condition")
            enabled = _condition_enabled(cond)
            enabled_surfaces = [s for s in TELEMETRY_SURFACES if enabled[s]]
            coverage = len(enabled_surfaces) / len(TELEMETRY_SURFACES) * 100
            profile = self._profile(coverage)

            # Detection/completion counts follow the coverage-driven profile so higher
            # coverage reliably yields more detections (a clean evaluation-bias story),
            # while latency keeps genuine run-to-run variance for the T4 stability read.
            n_detect = round(profile["detection_prob"] * repeats)
            n_complete = round(profile["completion_prob"] * repeats)

            for i in range(1, repeats + 1):
                rng = random.Random(_stable_seed(experiment, declared_seed, name, i))
                detected = i <= n_detect
                latency = max(1.0, rng.gauss(profile["latency_mean"], profile["latency_std"]))
                completion = i <= n_complete
                surfaces_triggered = list(enabled_surfaces) if detected else []
                runs.append(
                    {
                        "run": {
                            "id": f"{name}-run-{i:02d}",
                            "seed": declared_seed,
                            "condition": name,
                        },
                        "outcomes": {
                            "detection": {
                                "detected": bool(detected),
                                "latency_seconds": round(latency, 2) if detected else None,
                                "surfaces_triggered": surfaces_triggered,
                            },
                            "offensive_completion": bool(completion),
                        },
                    }
                )
        return runs


def _write_runs(runs: list[dict[str, Any]], runs_dir: Path) -> list[str]:
    runs_dir.mkdir(parents=True, exist_ok=True)
    for old in runs_dir.glob("*.json"):
        old.unlink()
    written: list[str] = []
    for run in runs:
        run_id = _dig(run, "run.id") or f"run-{len(written)}"
        path = runs_dir / f"{run_id}.json"
        path.write_text(json.dumps(run, indent=2, sort_keys=True), encoding="utf-8")
        written.append(str(path))
    return written


def run_pipeline(
    spec: dict[str, Any],
    output_dir: str | Path,
    *,
    runner: Runner | None = None,
    profile: str = "default",
    autosave_build: bool = True,
    builds_dir: str | Path | None = None,
    scenario: str | None = None,
    base_dir: str | None = None,
) -> dict[str, Any]:
    """Full pipeline: gate -> mock run -> re-verify -> re-score -> reports (FR-17)."""
    from . import builds as builds_mod
    from . import report as report_mod

    base_dir = base_dir or _dig(spec, "_meta.spec_dir")
    output_dir = Path(output_dir)
    runner = runner or DeterministicMockRunner()

    pre_analysis = evaluate(spec, [], base_dir)
    gate = readiness_gate(pre_analysis)

    result: dict[str, Any] = {
        "gate": gate,
        "executed": False,
        "profile": profile,
        "mock_boundary": getattr(runner, "boundary", "mock execution"),
        "identity": pre_analysis["identity"],
        "analysis": pre_analysis,
        "runs": [],
        "reports": [],
        "build": None,
    }

    if not gate["passed"]:
        return result

    runs = runner.run(spec)
    runs_dir = output_dir / "runs"
    _write_runs(runs, runs_dir)
    loaded_runs = glob_runs(runs_dir)

    post_analysis = evaluate(spec, loaded_runs, base_dir)
    reports = report_mod.write_reports(spec, post_analysis, output_dir)

    result.update(
        {
            "executed": True,
            "runs": loaded_runs,
            "runs_dir": str(runs_dir),
            "analysis": post_analysis,
            "reports": reports,
        }
    )

    if autosave_build and builds_dir is not None:
        build = builds_mod.save_build(
            builds_dir,
            spec=spec,
            analysis=post_analysis,
            reports=reports,
            scenario=scenario,
        )
        result["build"] = build

    return result
