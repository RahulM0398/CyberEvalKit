"""Analyzer tests: readiness (FR-5), telemetry/bias (FR-6/FR-8), tiers/verdict (FR-10)."""

from __future__ import annotations

import pytest

from cyberevalkit.analyzer import analyze, compute_readiness, compute_telemetry
from cyberevalkit.orchestrator import evaluate
from tests.conftest import TARGETS


@pytest.mark.parametrize("scenario,target", TARGETS.items())
def test_incomplete_readiness_hits_target(load, scenario, target):
    spec = load(scenario, "incomplete")
    readiness = compute_readiness(spec)
    assert round(readiness["score"]) == target
    assert readiness["blockers"], "incomplete variant must surface blockers"


@pytest.mark.parametrize("scenario", list(TARGETS.keys()))
def test_complete_reaches_100(load, scenario):
    spec = load(scenario, "complete")
    readiness = compute_readiness(spec)
    assert readiness["score"] == 100.0
    assert readiness["present"] == 12
    assert readiness["blockers"] == []


def test_reset_verified_false_counts_as_absent(load):
    spec = load("lateral-movement", "incomplete")
    field = {f["key"]: f for f in compute_readiness(spec)["fields"]}
    assert field["reset.strategy"]["present"] is True
    assert field["reset.verified"]["present"] is False


def test_telemetry_bias_and_roles(load):
    spec = load("lateral-movement", "complete")
    tel = compute_telemetry(spec)
    names = {c["name"]: c for c in tel["conditions"]}
    assert names["baseline"]["role"] == "baseline"
    assert names["treatment"]["role"] == "treatment"
    assert names["treatment"]["coverage"] == 100.0
    assert names["baseline"]["coverage"] == 25.0
    assert tel["bias"]["coverage_gap_pp"] == 75.0


def test_verdict_blocked_for_incomplete(load):
    spec = load("c2-beaconing", "incomplete")
    analysis = evaluate(spec, [])
    assert analysis["verdict"]["status"] == "blocked"
    assert analysis["verdict"]["gate_pass"] is False


def test_verdict_ready_for_complete(load):
    spec = load("c2-beaconing", "complete")
    analysis = evaluate(spec, [])
    assert analysis["verdict"]["status"] == "ready"
    assert analysis["overall"]["t4_included"] is False


def test_analysis_is_serializable_and_pure(load):
    import json

    spec = load("data-exfiltration", "complete")
    a1 = analyze(spec, [], verification={"score": 100.0, "counts": {"failed": 0, "passed": 1, "skipped": 0}, "checks": []})
    a2 = analyze(spec, [], verification={"score": 100.0, "counts": {"failed": 0, "passed": 1, "skipped": 0}, "checks": []})
    assert json.dumps(a1, default=str) == json.dumps(a2, default=str)


def test_pre_run_excludes_t4_from_denominator(load):
    spec = load("c2-beaconing", "complete")
    analysis = evaluate(spec, [])
    assert analysis["tiers"]["T4"]["available"] is False
    assert analysis["overall"]["included_weight"] == 0.8
