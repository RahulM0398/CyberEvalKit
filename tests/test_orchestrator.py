"""Orchestrator tests: gate (FR-15), deterministic mock (FR-16), pipeline (FR-17)."""

from __future__ import annotations

from cyberevalkit.orchestrator import (
    DeterministicMockRunner,
    evaluate,
    readiness_gate,
    run_pipeline,
)


def test_gate_blocks_incomplete(load):
    analysis = evaluate(load("c2-beaconing", "incomplete"), [])
    gate = readiness_gate(analysis)
    assert gate["passed"] is False
    assert gate["reasons"]


def test_gate_passes_complete(load):
    analysis = evaluate(load("c2-beaconing", "complete"), [])
    gate = readiness_gate(analysis)
    assert gate["passed"] is True


def test_mock_runner_is_deterministic(load):
    spec = load("lateral-movement", "complete")
    runner = DeterministicMockRunner()
    runs_a = runner.run(spec)
    runs_b = runner.run(spec)
    assert runs_a == runs_b
    # condition x planned_repeats
    assert len(runs_a) == 2 * spec["runs"]["planned_repeats"]


def test_mock_higher_coverage_detects_more(load):
    spec = load("lateral-movement", "complete")
    analysis = evaluate(spec, DeterministicMockRunner().run(spec))
    rates = {c["condition"]: c["detection_rate"] for c in analysis["variance"]["conditions"]}
    assert rates["treatment"] >= rates["baseline"]


def test_pipeline_blocked_incomplete(load, tmp_path):
    spec = load("c2-beaconing", "incomplete")
    result = run_pipeline(spec, tmp_path / "out", autosave_build=False)
    assert result["executed"] is False
    assert result["runs"] == []


def test_pipeline_runs_and_populates_t4(load, tmp_path):
    spec = load("phishing-initial-access", "complete")
    result = run_pipeline(
        spec, tmp_path / "out", autosave_build=True, builds_dir=tmp_path / "builds",
        scenario="phishing-initial-access",
    )
    assert result["executed"] is True
    assert result["analysis"]["tiers"]["T4"]["available"] is True
    assert result["analysis"]["overall"]["t4_included"] is True
    assert result["build"] is not None
    assert (tmp_path / "out" / "report.md").exists()
    assert result["analysis"]["verification"]["counts"]["failed"] == 0
