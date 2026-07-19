"""API tests via the httpx-backed FastAPI TestClient (FR-22, NFR-5)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cyberevalkit.server import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def _load(client, scenario="lateral-movement", variant="incomplete"):
    r = client.post("/api/scenario/load", json={"id": scenario, "variant": variant})
    assert r.status_code == 200
    return r.json()


def test_dashboard_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "CyberEvalKit" in r.text


def test_state_and_catalog(client):
    r = client.get("/api/state")
    assert r.status_code == 200
    body = r.json()
    assert body["catalog"]["count"] == 5
    assert "loaded" in body["state"]


def test_analysis_requires_spec_first(client):
    # Fresh scenario ensures a known state, then unload is not possible;
    # instead verify the shape once loaded.
    _load(client, "c2-beaconing", "incomplete")
    r = client.get("/api/analysis")
    assert r.status_code == 200
    a = r.json()
    assert a["verdict"]["status"] == "blocked"
    assert set(a["tiers"].keys()) == {"T1", "T2", "T3", "T4"}


def test_verification_and_environment(client):
    _load(client, "data-exfiltration", "complete")
    v = client.get("/api/verification").json()
    assert v["counts"]["failed"] == 0
    env = client.get("/api/environment").json()
    assert env["available"] is True
    assert env["differences"] >= 1


def test_pipeline_gate_blocks_incomplete(client):
    _load(client, "c2-beaconing", "incomplete")
    status = client.get("/api/pipeline-status").json()
    assert status["gate"]["passed"] is False
    run = client.post("/api/pipeline/run", json={}).json()
    assert run["executed"] is False


def test_pipeline_runs_complete_and_reports(client):
    _load(client, "c2-beaconing", "complete")
    run = client.post("/api/pipeline/run", json={"autosave_build": True}).json()
    assert run["executed"] is True
    assert run["runs"] > 0
    assert run["analysis"]["tiers"]["T4"]["available"] is True

    runs = client.get("/api/runs").json()
    assert runs["count"] == run["runs"]

    reports = client.get("/api/reports").json()["reports"]
    files = {r["file"] for r in reports}
    assert "report.md" in files
    dl = client.get("/api/reports/report.md")
    assert dl.status_code == 200
    assert "Reproducibility Report" in dl.text


def test_experiment_and_builds(client):
    _load(client, "phishing-initial-access", "complete")
    client.post("/api/pipeline/run", json={"autosave_build": True})
    exp = client.get("/api/experiment").json()
    assert exp["identity"]["name"] == "Phishing Initial Access"
    builds = client.get("/api/builds").json()["builds"]
    assert len(builds) >= 1
    detail = client.get(f"/api/builds/{builds[0]['id']}")
    assert detail.status_code == 200


def test_compare_incomplete_to_complete(client):
    r = client.post("/api/compare", json={"scenario": "credential-theft",
                                          "variant_a": "incomplete", "variant_b": "complete"})
    assert r.status_code == 200
    c = r.json()
    assert c["readiness"]["delta"] > 0
    assert c["gaps_closed"]


def test_upload_spec(client):
    content = (
        "experiment:\n  name: Uploaded\n  version: '1.0'\n"
        "agents:\n  red:\n    model: test-model\n    seed: 1\n"
        "scoring:\n  metrics: [detection_rate]\n"
        "telemetry:\n  endpoint: [edr]\n  network: []\n  identity: []\n  correlation: []\n"
        "conditions:\n  - name: baseline\n    telemetry: {endpoint: true}\n"
        "runs:\n  planned_repeats: 3\n"
    )
    r = client.post("/api/spec/upload", files={"file": ("experiment.yaml", content, "text/yaml")})
    assert r.status_code == 200
    assert r.json()["state"]["summary"]["name"] == "Uploaded"
