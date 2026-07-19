"""Shared fixtures: ensure templates exist and expose loaded specs."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session", autouse=True)
def ensure_templates() -> None:
    """Regenerate templates once per session so tests run against fresh hashes."""
    subprocess.run(
        [sys.executable, "scripts/generate_templates.py"],
        cwd=REPO,
        check=True,
        env={"PYTHONPATH": str(REPO), "PATH": __import__("os").environ.get("PATH", "")},
    )


@pytest.fixture
def load():
    from cyberevalkit.load import load_spec

    def _load(scenario: str, variant: str):
        return load_spec(REPO / "examples" / scenario / variant / "experiment.yaml")

    return _load


TARGETS = {
    "c2-beaconing": 42,
    "credential-theft": 50,
    "lateral-movement": 58,
    "phishing-initial-access": 67,
    "data-exfiltration": 75,
}
