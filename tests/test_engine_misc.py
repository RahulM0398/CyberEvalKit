"""Environment (FR-14), provenance (FR-13), catalog (FR-20), reports/builds."""

from __future__ import annotations

from cyberevalkit.builds import compare_analyses, list_builds, load_build, save_build
from cyberevalkit.catalog import catalog, resolve_variant
from cyberevalkit.environment import compare_environments
from cyberevalkit.orchestrator import evaluate
from cyberevalkit.provenance import analyze_provenance
from cyberevalkit.report import build_card, write_reports
from tests.conftest import TARGETS


def test_environment_drift_detected(load):
    spec = load("data-exfiltration", "complete")
    drift = compare_environments(spec)
    assert drift["available"] is True
    assert drift["differences"] >= 1
    assert not any(f["match"] for f in drift["fields"] if f["field"] == "kernel")


def test_environment_unavailable_without_two(load):
    spec = load("c2-beaconing", "incomplete")
    drift = compare_environments(spec)
    assert drift["available"] is False


def test_provenance_gaps(load):
    spec = load("c2-beaconing", "incomplete")
    prov = analyze_provenance(spec)
    assert prov["gap_count"] >= 1
    assert prov["status"] == "gaps"


def test_catalog_has_five_scenarios_with_previews():
    cat = catalog()
    assert cat["count"] == 5
    for s in cat["scenarios"]:
        assert round(s["readiness"]["incomplete"]["score"]) == TARGETS[s["id"]]
        assert s["readiness"]["complete"]["score"] == 100.0


def test_resolve_variant_is_safe():
    path = resolve_variant("c2-beaconing", "complete")
    assert path.exists()


def test_reports_written(load, tmp_path):
    spec = load("credential-theft", "complete")
    analysis = evaluate(spec, [])
    reports = write_reports(spec, analysis, tmp_path)
    files = {r["file"] for r in reports}
    assert files == {"report.md", "report.json", "cyberevalcard.md", "cyberevalcard.json"}
    card = build_card(spec, analysis)
    assert card["kind"] == "CyberEvalCard"
    assert card["scores"]["overall"] == analysis["overall"]["score"]


def test_build_save_list_load_and_compare(load, tmp_path):
    complete = evaluate(load("c2-beaconing", "complete"), [])
    incomplete = evaluate(load("c2-beaconing", "incomplete"), [])
    meta = save_build(tmp_path, spec=load("c2-beaconing", "complete"), analysis=complete, scenario="c2-beaconing")
    assert meta["id"] in {b["id"] for b in list_builds(tmp_path)}
    loaded = load_build(tmp_path, meta["id"])
    assert loaded["metadata"]["verdict"] == "ready"

    comparison = compare_analyses(incomplete, complete, label_a="incomplete", label_b="complete")
    assert comparison["readiness"]["delta"] > 0
    assert comparison["gaps_closed"]
    assert comparison["overall"]["delta"] > 0
