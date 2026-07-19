# CyberEvalKit

> *Would another researcher reproduce this experiment?*

CyberEvalKit is **post-experiment reproducibility instrumentation** for agentic
purple-team cyber experiments. It sits *above* an experiment — not inside it —
reads the artifacts an experiment produces (spec, scenario/SDL, telemetry
conditions, provenance, run results), and rolls them into a weighted **four-tier
instrument score**, live artifact verification, portability drift analysis, and
two portable deliverables: a **reproducibility report** and a shareable
**CyberEvalCard**.

It is **not** an agent, a detector/SIEM, or a cyber range. It is the missing
*experiment-analysis and reproducibility* layer.

- **Version:** 0.1.0 (prototype) · **Python:** ≥ 3.11 · **Tests:** 51 passing

---

## Problem

Two labs can evaluate the same AI agent against the same threat and reach
different conclusions — without anyone knowing whether the experiments were even
comparable. Published cyber-evaluation results report **success rates**, but
rarely the full experimental context (environment, telemetry coverage, seeds,
reset strategy, scoring oracle, provenance) needed to *reproduce* those numbers.
The result is a reproducibility gap: outcomes cannot be independently rerun,
audited, or compared across labs.

## Current gaps in the ecosystem

- **Simulation** frameworks (CybORG, CyberBattleSim) are repeatable but abstract.
- **Emulation** (MITRE CALDERA) is realistic but hard to reproduce.
- The **missing layer** is *experiment analysis and reproducibility
  instrumentation* — a way to write an experiment down so someone else can
  instantiate it, rerun it, and compare results.

CyberEvalKit is that missing layer. It is an **instrument**, not a **validator**:

| Mindset | Validator | CyberEvalKit |
| --- | --- | --- |
| Question | "Is your YAML valid?" | "Would another lab reproduce this?" |
| Output | pass/fail linting | dimensional analysis with explainability |
| Effect | blocks execution | informs experiment design |

## Solution

Attach CyberEvalKit to any conforming `experiment.yaml`. It measures whether the
experiment is **reproducible, portable, and comparable** *before* it is published,
turning "trust me" into an auditable, shareable artifact.

### The four-tier measurement model

| Tier | Name | Source | Weight | Availability |
| --- | --- | --- | --- | --- |
| **T1** | Spec Metadata | 12 reproducibility fields | 30% | Always |
| **T2** | Artifact Verification | live SHA-256 + run checks | 25% | After verification |
| **T3** | Telemetry & Evaluation Design | per-condition surface coverage | 25% | Always |
| **T4** | Execution & Variance | run-to-run variance | 20% | Post-run only |

The overall instrument score is a weighted rollup; **T4 is excluded from the
denominator until run artifacts exist** (a pre-run score is still meaningful).

- **T1 — 12 reproducibility fields:** `sdl.path`, `sdl.hash`, `scoring.metrics`,
  `scoring.oracle`, `reset.strategy`, `reset.verified`, `provenance.git_commit`,
  `provenance.docker_digest`, `agents.red.model`, `agents.red.seed`,
  `agents.red.prompt_hash`, `portability.environments`. Readiness = present / 12 ×
  100; pre-run gate threshold is **80%**. `reset.verified: false` counts as
  *absent on purpose* — an unverified reset is a gap, not a satisfied field.
- **T2 — live verification:** compares values *claimed* in the spec against values
  *computed* from disk (SDL hash, prompt hash, per-run seed/condition, and that
  each run only triggered surfaces its condition enabled). Trust boundary is
  **live disk only** — git/registry lookups are deferred.
- **T3 — telemetry surfaces:** four defensive layers (`endpoint`, `network`,
  `identity`, `correlation`); per-condition coverage = enabled / 4 × 100%.
  **Evaluation bias** is the gap between a single-surface baseline and a layered
  treatment, in coverage (pp) and — once runs exist — detection payoff (pp).
- **T4 — execution & variance:** detection rate, latency (mean/stddev/CV), and
  offensive completion per condition across runs. High variance means a single
  published run is not scientifically stable.

### Deliverables

- **Reproducibility report** (Markdown + JSON).
- **CyberEvalCard** — a Model-Card-style portable summary (identity, tier scores,
  overall score, telemetry, metrics, observations).
- **Immutable builds + compare** — on-disk snapshots and a tier-by-tier delta
  showing the incomplete → complete "gaps closed" story (no database required).

---

## Architecture

```
Experiment spec (experiment.yaml -> SDL + metadata + conditions + runs)
        |
        v
CyberEvalKit engine
   load -> analyzer -> verify -> provenance -> environment
        |
   T1 (metadata) -> T2 (verification) -> T3 (telemetry) -> T4 (variance)
        |
        v
Reports + CyberEvalCard + Builds/Compare  <->  FastAPI  <->  Web dashboard
```

| Module | File | Purpose |
| --- | --- | --- |
| Loader | `cyberevalkit/load.py` | Path-safe YAML/JSON ingestion, hashing, run globbing |
| Analyzer | `cyberevalkit/analyzer.py` | 12-field completeness, telemetry, variance, bias, tiers, identity |
| Verifier | `cyberevalkit/verify.py` | Live SHA-256 + run seed/condition/surface checks |
| Provenance | `cyberevalkit/provenance.py` | Provenance-gap analysis (trust-on-spec) |
| Environment | `cyberevalkit/environment.py` | Portability drift between environments |
| Orchestrator | `cyberevalkit/orchestrator.py` | Readiness gate + deterministic mock profiles |
| Report | `cyberevalkit/report.py` | Markdown/JSON reports + CyberEvalCard |
| Catalog | `cyberevalkit/catalog.py` | Manifest-driven template discovery + previews |
| Builds | `cyberevalkit/builds.py` | Immutable snapshots + tier-by-tier compare |
| CLI | `cyberevalkit/cli.py` | analyze/verify/card/pipeline/diff/compare-environments/serve |
| Server | `cyberevalkit/server.py` | FastAPI app + single-session `AppState` |
| Web | `web/{index.html,app.js,style.css}` | Vanilla-JS dashboard (no build step) |

**Tech stack:** Python ≥ 3.11, FastAPI, Uvicorn, PyYAML, python-multipart;
vanilla HTML/CSS/JS frontend; pytest (+ httpx) for tests.

**State:** a single in-memory session backed by files on disk — loaded specs in
`scratch/`, runs/reports under `demo_output/`, immutable builds under `builds/`.
The session resets on restart; builds persist. The mock runner is swappable
without touching the gate, verification, or tier engine.

---

## Solution details & important functions

The engine is **pure and deterministic**: `spec + runs → dicts`, fully
serializable. Key entry points:

- **`load.py`** — `safe_resolve()` resolves artifact paths within the repo root
  (raises `ArtifactSecurityError` on traversal escapes); `load_spec()`,
  `sha256_file()` / `sha256_text()`, and `glob_runs()` ingest specs and run files.
- **`analyzer.py`** — `analyze()` is the top-level rollup. It composes
  `compute_readiness()` (T1), `compute_telemetry()` + `_detection_payoff()` (T3),
  `compute_variance()` (T4), `compute_identity()`, `build_tiers()`,
  `compute_overall()` (weighted rollup, T4-aware denominator), and
  `compute_verdict()` (`ready` / `partial` / `blocked`).
- **`verify.py`** — `verify()` produces findings with `expected` / `actual` /
  `evidence` and a plain-language *why*; `_verify_hash()` and `_verify_runs()`
  do the claimed-vs-computed checks.
- **`orchestrator.py`** — `readiness_gate()` blocks execution below threshold or on
  failed checks with human-readable reasons; `DeterministicMockRunner` (a `Runner`
  Protocol impl) produces coverage-driven runs; `run_pipeline()` runs gate →
  execution → re-verify + re-score → reports (+ auto-saved build); `evaluate()` is
  the runner-agnostic facade.
- **`environment.py`** — `compare_environments()` diffs the first two declared
  environments field-by-field and flags material drift as portability risk.
- **`builds.py`** — `save_build()` / `list_builds()` / `load_build()` and
  `compare_analyses()` (tier deltas + gaps-closed set).
- **`report.py`** — `build_card()`, `build_report_markdown()`, `write_reports()`.
- **`catalog.py`** — `discover_scenarios()` + `_readiness_preview()` drive the
  manifest-based template catalog.

### API surface (FastAPI, single session)

Served by `server.py`; dashboard at `/`, static assets under `/static`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/state` | Session snapshot + scenario catalog |
| GET | `/api/catalog/scenarios` | Scenario catalog |
| POST | `/api/scenario/load` | Load a template variant (incomplete/complete) |
| POST | `/api/spec/load`, `/api/spec/upload` | Load / upload an `experiment.yaml` |
| GET | `/api/analysis` | Four-tier analysis for the loaded spec |
| GET | `/api/verification` · POST `/api/verify` | Live verification findings / re-run |
| GET | `/api/environment` | Environment drift comparison |
| GET | `/api/pipeline-status` · POST `/api/pipeline/run` | Gate/status · run pipeline |
| GET | `/api/runs` · GET `/api/experiment` | Run results · identity + verdict detail |
| GET | `/api/builds`, `/api/builds/{id}` · POST `/api/builds/save` | Builds |
| POST | `/api/compare` | Compare two builds, or incomplete vs complete |
| GET | `/api/reports`, `/api/reports/{file}` | Report metadata + download |

---

## Bundled scenario templates (live data)

Five templates, each with a distinct incomplete-readiness gap story; every
complete variant scores 100% readiness. Regenerate specs and hashes with
`PYTHONPATH=. python3 scripts/generate_templates.py` after editing any SDL or the
shared prompt.

| Template | Incomplete readiness | Telemetry emphasis |
| --- | --- | --- |
| C2 Beaconing | 42% | network vs network + correlation |
| Credential Theft | 50% | endpoint vs endpoint + identity |
| Lateral Movement | 58% | single-surface vs all four |
| Phishing Initial Access | 67% | endpoint vs endpoint + network |
| Data Exfiltration | 75% | partial vs full correlation |

**Example — `analyze` on the incomplete C2 Beaconing spec:**

```text
Analysis — C2 Beaconing
  Verdict : blocked — Another lab would get stuck before a fair rerun.
  Overall : 58.6 (tiers T1, T2, T3)
  T1 Spec Metadata                      41.7  5/12 reproducibility fields present.
  T2 Artifact Verification             100.0  1 passed, 0 failed, 4 skipped.
  T3 Telemetry & Evaluation Design      37.5  Average per-condition surface coverage 37.5%.
  T4 Execution & Variance                n/a  Post-run only -- no run artifacts yet.
  Blockers:
    - scoring.oracle (Scoring): Declare the oracle that decides detection/completion.
    - reset.strategy (Reset): Declare how the environment is reset between runs.
    - ...
```

**Example — `diff` (Lateral Movement incomplete → complete):**

```text
Moving from incomplete to complete closes 5 reproducibility gap(s) and lifts
readiness 58.3% -> 100.0% and the instrument score 72.6 -> 88.3.
Gaps closed: agents.red.prompt_hash, portability.environments,
provenance.docker_digest, provenance.git_commit, reset.verified
```

---

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## CLI

Run any command with `PYTHONPATH=.` :

```bash
# Four-tier rollup for a spec (optionally with run artifacts)
PYTHONPATH=. python3 -m cyberevalkit.cli analyze examples/c2-beaconing/incomplete/experiment.yaml
PYTHONPATH=. python3 -m cyberevalkit.cli analyze examples/c2-beaconing/complete/experiment.yaml --runs demo_output/runs

# Live artifact verification (claimed vs computed)
PYTHONPATH=. python3 -m cyberevalkit.cli verify examples/c2-beaconing/complete/experiment.yaml

# Write the reproducibility report + CyberEvalCard
PYTHONPATH=. python3 -m cyberevalkit.cli card examples/credential-theft/complete/experiment.yaml --out demo_output

# Gate -> deterministic mock run -> re-verify + re-score -> reports (+ auto-saved build)
PYTHONPATH=. python3 -m cyberevalkit.cli pipeline examples/lateral-movement/complete/experiment.yaml --out demo_output --profile default

# Compare two specs (e.g. incomplete vs complete)
PYTHONPATH=. python3 -m cyberevalkit.cli diff examples/lateral-movement/incomplete/experiment.yaml examples/lateral-movement/complete/experiment.yaml

# Portability drift between the first two declared environments
PYTHONPATH=. python3 -m cyberevalkit.cli compare-environments examples/data-exfiltration/complete/experiment.yaml

# Serve the dashboard
PYTHONPATH=. python3 -m cyberevalkit.cli serve            # http://127.0.0.1:8000
```

## Dashboard

```bash
PYTHONPATH=. python3 -m cyberevalkit.cli serve
# or:
PYTHONPATH=. python3 -m uvicorn cyberevalkit.server:app --reload
```

Then open <http://127.0.0.1:8000>. The dashboard has six views grouped by intent:
**Overview** and **Demo Specs** (start here), **Analysis** and **Run & Results**
(analyze), **Report & Card** and **Compare** (share).

## Deploy to Vercel

The repo is Vercel-ready: `api/index.py` re-exports the FastAPI `app` (a default
Vercel entrypoint) and `vercel.json` rewrites all traffic to it. Import your Git
repo in Vercel (or run `vercel`) — `requirements.txt` is detected automatically.

Because Vercel Functions have an **ephemeral, read-only filesystem**, the server
detects the `VERCEL` environment and redirects all writes (scratch specs, runs,
reports, builds) to a writable temp directory instead of the project root. As a
result, on serverless the bundled demo scenarios, analysis, verification,
environment drift, and compare all work fully; pipeline runs/reports/builds and
uploaded specs are per-invocation and do not persist across cold starts. Set
`CYBEREVALKIT_DATA_DIR` to override the writable location. For persistent,
multi-session state, run it as a normal long-lived process (`serve`).

## Tests

```bash
python -m pytest
```

## Project layout

```
cyberevalkit/   engine + CLI + FastAPI server
web/            vanilla-JS dashboard (index.html, app.js, style.css)
examples/       5 scenario templates, shared prompt, portability specs, catalog manifest
scripts/        template generator (regenerates specs + hashes)
tests/          pytest suite (engine + API)
docs/           PRD + solution document
```

---

## Future scope (deferred)

- Real ACES SDL semantic parsing and execution.
- Real red/blue agent orchestration; CALDERA/ACES integration.
- Live telemetry ingestion from real sensors.
- Live git commit / container registry provenance checks (beyond disk-local).
- Persistent databases and multi-user auth/sessions.
- HTML report export.

**POC → production path:** replace the mock orchestrator with a real runner; the
readiness gate, verification, and tier engine remain unchanged.
