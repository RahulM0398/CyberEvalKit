"""Verifier tests: live hashes + per-run checks (FR-11, FR-12)."""

from __future__ import annotations

import copy

from cyberevalkit.verify import verify


def test_sdl_hash_passes_on_fresh_template(load):
    spec = load("c2-beaconing", "complete")
    result = verify(spec, [])
    sdl_check = next(c for c in result["checks"] if c["id"] == "sdl.hash")
    assert sdl_check["status"] == "passed"
    assert result["counts"]["failed"] == 0


def test_drifted_sdl_hash_fails(load):
    spec = copy.deepcopy(load("c2-beaconing", "complete"))
    spec["sdl"]["hash"] = "deadbeef" * 8
    result = verify(spec, [])
    sdl_check = next(c for c in result["checks"] if c["id"] == "sdl.hash")
    assert sdl_check["status"] == "failed"
    assert sdl_check["expected"] != sdl_check["actual"]
    assert result["status"] == "fail"


def test_missing_hash_is_skipped_not_failed(load):
    spec = load("c2-beaconing", "incomplete")
    result = verify(spec, [])
    prompt_check = next(c for c in result["checks"] if c["id"] == "prompt.hash")
    assert prompt_check["status"] == "skipped"


def test_run_seed_mismatch_fails(load):
    spec = load("c2-beaconing", "complete")
    runs = [{"run": {"id": "r1", "seed": 999, "condition": "baseline"},
             "outcomes": {"detection": {"detected": False, "surfaces_triggered": []},
                          "offensive_completion": False}}]
    result = verify(spec, runs)
    seed_check = next(c for c in result["checks"] if c["id"] == "run.seed")
    assert seed_check["status"] == "failed"


def test_run_surface_violation_fails(load):
    spec = load("c2-beaconing", "complete")
    seed = spec["agents"]["red"]["seed"]
    runs = [{"run": {"id": "r1", "seed": seed, "condition": "baseline"},
             "outcomes": {"detection": {"detected": True, "latency_seconds": 5,
                                        "surfaces_triggered": ["identity"]},
                          "offensive_completion": False}}]
    result = verify(spec, runs)
    surf_check = next(c for c in result["checks"] if c["id"] == "run.surfaces")
    assert surf_check["status"] == "failed"


def test_every_finding_has_why(load):
    spec = load("c2-beaconing", "complete")
    result = verify(spec, [])
    for check in result["checks"]:
        assert check["why"]
        assert "expected" in check and "actual" in check and "evidence" in check
