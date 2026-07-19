# CyberEvalKit -- Solution Document

Version: 0.1.0 prototype
Status: Hackathon / fellowship demo instrument

## 1. Executive summary

CyberEvalKit is a research instrument that measures **reproducibility** in
agentic purple-team cyber experiments. It sits above the experiment -- not inside
it -- and answers: *would another researcher reproduce this experiment from the
spec alone, and are the outcomes comparable across runs?*

It is not another agent, detector, or cyber range. It is evaluation
infrastructure: the ability to write an experiment down so someone else can
instantiate, rerun, and compare results. The deliverable is a Python engine plus
an interactive dashboard that attaches to any experiment spec, rolls analysis
into four weighted measurement tiers, runs pre-run and post-run analysis, and
produces a reproducibility report and CyberEvalCard.

## 2. Positioning

| Mindset | Validator | CyberEvalKit |
| --- | --- | --- |
| Question | "Is your YAML valid?" | "Would another lab reproduce this?" |
| Output | pass/fail linting | dimensional analysis with explainability |
| Effect | blocks execution | informs experiment design |

Scoring, variance, and reproducibility metadata live on CyberEvalKit's
measurement plane; scenario semantics stay with the scenario language (ACES SDL).

## 3. Architecture

```
Experiment spec (experiment.yaml -> SDL + metadata + conditions + runs)
        |
        v
CyberEvalKit engine
   load -> analyzer -> verify -> provenance -> environment
        |
   Tier 1 (metadata) -> Tier 2 (verification) -> Tier 3 (telemetry) -> Tier 4 (variance)
        |
        v
Reports + CyberEvalCard + Builds/Compare + Dashboard
```

### Modules

| Module | File | Purpose |
| --- | --- | --- |
| Loader | `load.py` | Path-safe YAML/JSON ingestion, hashing, run globbing |
| Analyzer | `analyzer.py` | 12-field completeness, telemetry, variance, bias, tiers |
| Verifier | `verify.py` | Live SHA-256 + run seed/condition/surface checks |
| Provenance | `provenance.py` | Provenance-gap analysis (trust-on-spec) |
| Environment | `environment.py` | Portability drift between environments |
| Orchestrator | `orchestrator.py` | Readiness gate + deterministic mock profiles |
| Report | `report.py` | Markdown/JSON reports + CyberEvalCard |
| Catalog | `catalog.py` | Manifest-driven template discovery |
| Builds | `builds.py` | Immutable snapshots + tier-by-tier compare |
| CLI | `cli.py` | analyze/verify/card/pipeline/diff/compare-environments/serve |
| Server | `server.py` | FastAPI app + single-session AppState |

## 4. Four-tier measurement model

| Tier | Name | Weight | When available |
| --- | --- | --- | --- |
| T1 | Spec Metadata | 30% | Always |
| T2 | Artifact Verification | 25% | After verification |
| T3 | Telemetry & Evaluation Design | 25% | Always |
| T4 | Execution & Variance | 20% | Post-run only |

Overall instrument score = weighted rollup; T4 is excluded from the denominator
until runs exist.

## 5. The twelve reproducibility fields

`sdl.path`, `sdl.hash`, `scoring.metrics`, `scoring.oracle`, `reset.strategy`,
`reset.verified`, `provenance.git_commit`, `provenance.docker_digest`,
`agents.red.model`, `agents.red.seed`, `agents.red.prompt_hash`,
`portability.environments`.

Readiness = present / 12 x 100. Pre-run gate threshold: 80%.

## 6. Telemetry surfaces

`endpoint`, `network`, `identity`, `correlation`. Per-condition coverage =
enabled / 4 x 100%. Evaluation bias = the gap between the single-surface baseline
and the layered treatment, in coverage (pp) and, once runs exist, detection (pp).

## 7. Live verification

Verification compares *claimed* spec values against *computed* disk values --
never a pre-baked score: SDL hash, prompt hash, per-run seed, per-run condition,
and that each run only triggered telemetry surfaces its condition enabled.

## 8. Scenario templates

Five templates with distinct incomplete-readiness gap stories:

| Template | Incomplete readiness | Telemetry emphasis |
| --- | --- | --- |
| C2 Beaconing | 42% | network vs network + correlation |
| Credential Theft | 50% | endpoint vs endpoint + identity |
| Lateral Movement | 58% | single-surface vs all four |
| Phishing Initial Access | 67% | endpoint vs endpoint + network |
| Data Exfiltration | 75% | partial vs full correlation |

All complete variants score 100%. Regenerate with
`PYTHONPATH=. python3 scripts/generate_templates.py` after editing any SDL or the
shared prompt (hashes are recomputed).

## 9. Replication path

```bash
cyberevalkit analyze  /path/to/experiment.yaml --runs /path/to/results/
cyberevalkit pipeline /path/to/experiment.yaml --out reports/
cyberevalkit compare-environments /path/to/experiment.yaml
```

From POC to production: replace the mock orchestrator with a real runner; the
gate, verification, and tier engine are unchanged.

## 10. Out of scope (deferred)

ACES SDL semantic parsing/execution, real red/blue agent orchestration, CALDERA
integration, live telemetry ingestion, live git/registry provenance checks,
databases and multi-user sessions, and HTML report export.
