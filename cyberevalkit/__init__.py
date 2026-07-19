"""CyberEvalKit: post-experiment reproducibility instrumentation for agentic
purple-team cyber experiments.

The package exposes a runner-agnostic measurement engine (load, analyze, verify,
provenance, environment), a deterministic mock orchestrator, reporting, a template
catalog, immutable builds, a CLI, and a FastAPI server.
"""

__version__ = "0.1.0"

TIER_WEIGHTS = {
    "T1": 0.30,
    "T2": 0.25,
    "T3": 0.25,
    "T4": 0.20,
}

TIER_NAMES = {
    "T1": "Spec Metadata",
    "T2": "Artifact Verification",
    "T3": "Telemetry & Evaluation Design",
    "T4": "Execution & Variance",
}

TELEMETRY_SURFACES = ["endpoint", "network", "identity", "correlation"]

READINESS_THRESHOLD = 80.0

REPRO_FIELDS = [
    "sdl.path",
    "sdl.hash",
    "scoring.metrics",
    "scoring.oracle",
    "reset.strategy",
    "reset.verified",
    "provenance.git_commit",
    "provenance.docker_digest",
    "agents.red.model",
    "agents.red.seed",
    "agents.red.prompt_hash",
    "portability.environments",
]
