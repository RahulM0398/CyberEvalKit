# CyberEvalKit — Product Requirements Document (PRD)

| Field | Value |
| --- | --- |
| Product | CyberEvalKit |
| Tagline | *Would another researcher reproduce this experiment?* |
| Version | 0.1.0 (prototype) |
| Status | Working prototype — engine + CLI + dashboard implemented |
| Document type | Product Requirements Document |
| Last updated | 2026-07-18 |
| Owner | CyberEvalKit team |

---

## 1. Executive summary

CyberEvalKit is **post-experiment evaluation infrastructure for agentic purple-team
cyber experiments**. It sits *above* an experiment — not inside it — and answers a
single question:

> Would another researcher reproduce this experiment from the spec alone, and are
> the measured outcomes comparable across runs?

It is **not** an agent, a detector/SIEM, or a cyber range. It reads the *artifacts*
an experiment produces (the spec, the scenario/SDL, telemetry conditions,
provenance, and run results) and rolls them into a weighted **four-tier instrument
score**, live artifact verification, portability analysis, and two portable
deliverables: a **reproducibility report** and a shareable **CyberEvalCard**.

The product ships as a Python engine, a command-line interface, and an interactive
single-session web dashboard.

---

## 2. Problem statement & background

### 2.1 The problem
Two labs can evaluate the same AI agent against the same threat and reach different
conclusions — without anyone knowing whether the experiments were even comparable.
Published cyber-evaluation results report **success rates**, but rarely the full
experimental context (environment, telemetry coverage, seeds, reset strategy,
scoring oracle, provenance) needed to *reproduce* those numbers.

The result is a reproducibility gap: outcomes cannot be independently rerun,
audited, or compared across labs.

### 2.2 The gap in the ecosystem
- **Simulation** frameworks (CybORG, CyberBattleSim) are repeatable but abstract.
- **Emulation** (MITRE CALDERA) is realistic but hard to reproduce.
- The **missing layer** is *experiment analysis and reproducibility
  instrumentation* — a way to write an experiment down so someone else can
  instantiate it, rerun it, and compare results.

CyberEvalKit is that missing layer.

### 2.3 Positioning (validator vs instrument)

| Mindset | Validator | CyberEvalKit |
| --- | --- | --- |
| Question | "Is your YAML valid?" | "Would another lab reproduce this?" |
| Output | pass/fail linting | dimensional analysis with explainability |
| Effect | blocks execution | informs experiment design |

Scoring, variance, and reproducibility metadata live on CyberEvalKit's
**measurement plane**; scenario semantics stay with the scenario language (ACES SDL).

---

## 3. Goals & non-goals

### 3.1 Goals
1. Measure whether an agentic purple-team experiment is **reproducible, portable,
   and comparable** before it is published.
2. Turn "trust me" into an **auditable, shareable artifact** (report + card).
3. Make the analysis **legible to any reader at a glance** — a clear flow of
   process and information, not a validator log.
4. Work on **any** conforming `experiment.yaml`; bundled templates are examples,
   not the product boundary.
5. Keep the scoring engine **runner-agnostic** so a real orchestrator can replace
   the mock without changing measurement.

### 3.2 Non-goals (this is NOT)
- Not another AI agent or red/blue bot.
- Not a detector, SIEM, or telemetry pipeline.
- Not a cyber range or scenario runner.
- Not a linter that blocks execution on schema errors.

---

## 4. Target users & personas

| Persona | Need | How CyberEvalKit helps |
| --- | --- | --- |
| **Security researcher** running agentic evals | Publish results others can reproduce | Instrument score + CyberEvalCard to attach to a paper/report |
| **Reviewer / auditor** | Judge whether a claimed result is trustworthy | Verdict, tier evidence, live verification, environment drift |
| **Lab lead / program manager** | Compare experiments across teams and environments | Compare mode, portability drift, immutable builds |
| **Practitioner reproducing prior work** | Know if they can even stand up the experiment | Readiness (12 fields), blockers, next actions |

---

## 5. Key concepts (domain model)

### 5.1 The four-tier measurement model

| Tier | Name | Source | Weight | Availability |
| --- | --- | --- | --- | --- |
| **T1** | Spec Metadata | 12 reproducibility fields | 30% | Always |
| **T2** | Artifact Verification | live SHA-256 + run checks | 25% | After verification |
| **T3** | Telemetry & Evaluation Design | per-condition surface coverage | 25% | Always |
| **T4** | Execution & Variance | run-to-run variance | 20% | Post-run only |

The **overall instrument score** is a weighted rollup. T4 is excluded from the
denominator until run artifacts exist (so a pre-run score is still meaningful).

### 5.2 The twelve reproducibility fields (T1)
`sdl.path`, `sdl.hash`, `scoring.metrics`, `scoring.oracle`, `reset.strategy`,
`reset.verified`, `provenance.git_commit`, `provenance.docker_digest`,
`agents.red.model`, `agents.red.seed`, `agents.red.prompt_hash`,
`portability.environments`.

- **Readiness** = present / 12 × 100.
- **Pre-run gate threshold** = 80%.
- Each field carries a **dimension** (Scenario, Scoring, Reset, Provenance, Agent,
  Portability), a plain-language **risk** if missing, its current **value**, and a
  **recommendation** to close the gap.
- `reset.verified: false` is treated as *absent on purpose* — an unverified reset
  is a reproducibility gap, not a satisfied field.

### 5.3 Telemetry surfaces (T3)
Four defensive layers: `endpoint`, `network`, `identity`, `correlation`.
- Per-condition coverage = enabled surfaces / 4 × 100%.
- **Evaluation bias** = the gap between the single-surface *baseline* and the
  layered *treatment*, expressed in coverage (pp) and — once runs exist — detection
  payoff (pp). A single-surface eval can understate blue-team capability.

### 5.4 Live verification (T2)
Verification compares values **claimed** in the spec against values **computed**
from disk — never a pre-baked score:
- SDL file hash vs pinned `sdl.hash`.
- Prompt file hash vs pinned `agents.red.prompt_hash`.
- Per-run seed vs declared `agents.red.seed`.
- Per-run condition is declared in the spec.
- Every triggered telemetry surface is enabled by that run's condition.

Trust boundary: **live disk verification only** — git/Docker registry lookups are
deferred.

### 5.5 Execution & variance (T4)
Summarizes detection rate, latency (mean/stddev/CV), and offensive completion per
condition across runs. High run-to-run variance means a single published run is not
scientifically stable. Populated only after runs exist.

### 5.6 Environment drift (portability)
Compares the first two declared portability environments field-by-field (OS,
kernel, sensor versions, rule packs, container image/digest). Divergent
environments are surfaced as explicit reproducibility risks.

### 5.7 Builds & compare
A **build** is an immutable on-disk snapshot of a pipeline result (spec, analysis,
verification, reports) at one point in time. **Compare** produces a tier-by-tier
delta (and the incomplete→complete "gaps closed" story) between two analyses or two
builds — no database required.

### 5.8 CyberEvalCard
A Model-Card-style, portable summary specialized for cyber experiments: identity
(model/seed/prompt/SDL/reset/oracle/provenance/environments), tier scores, overall
score, telemetry, metrics, and reproducibility observations.

---

## 6. Functional requirements

### 6.1 Artifact ingestion (Loader)
- **FR-1** Load YAML/JSON experiment specs and run results.
- **FR-2** Compute SHA-256 hashes of referenced artifacts.
- **FR-3** Resolve relative artifact paths **safely** within the repo root
  (prevent directory traversal escapes; allow legitimate shared references).
- **FR-4** Glob and load run-result files from a runs directory.

### 6.2 Measurement engine (Analyzer)
- **FR-5** Score the 12 reproducibility fields; return per-field present/value/
  risk/recommendation, per-dimension rollups, top blockers, and status.
- **FR-6** Map per-condition telemetry surface coverage and sensors; compute
  average coverage and baseline-vs-treatment roles.
- **FR-7** Compute run-to-run variance per condition (detection rate, latency
  mean/stddev/CV, offensive completion).
- **FR-8** Compute evaluation bias (coverage gap and, post-run, detection payoff).
- **FR-9** Produce a compact **experiment identity** for the card and workspace.
- **FR-10** Roll everything into four tiers + a weighted overall score + a plain
  **verdict** (`ready` / `partial` / `blocked`).

### 6.3 Verification
- **FR-11** Live-verify claimed vs computed artifact hashes and per-run checks;
  each finding carries expected/actual/evidence and a **why** explanation.
- **FR-12** Report pass/fail/skipped counts and an overall status.

### 6.4 Provenance & environment
- **FR-13** Analyze provenance fields for gaps (trust-on-spec).
- **FR-14** Compare declared environments and flag material differences as risks.

### 6.5 Orchestration (mock pipeline)
- **FR-15** Enforce a **pre-run readiness gate** (readiness ≥ threshold AND no
  failed verification checks) with human-readable reasons.
- **FR-16** Deterministic **mock execution** using scenario-specific profiles
  (condition × repeat runs) — clearly labeled as a mock boundary.
- **FR-17** Post-run: re-verify, re-score (T4 populated), write reports, and
  optionally auto-save an immutable build.

### 6.6 Reporting
- **FR-18** Generate Markdown and JSON reports and the CyberEvalCard.
- **FR-19** Serve report artifacts for download.

### 6.7 Catalog
- **FR-20** Discover manifest-driven scenario templates; compute readiness previews
  (incomplete vs complete), gap fields/hints, tags, and measurement focus.

### 6.8 CLI
- **FR-21** Provide `analyze`, `verify`, `card`, `pipeline`, `diff`,
  `compare-environments`, and `serve` commands.

### 6.9 API (dashboard backend)
- **FR-22** FastAPI single-session backend exposing state, catalog/loading,
  analysis, verification, environment, pipeline status/run, runs, experiment
  detail, builds, compare, and reports. (See §9.)

---

## 7. UX / information-architecture requirements

The dashboard must let **anyone understand the product and read a result at a
glance**, with a clear, continuous flow of process and information.

### 7.1 Navigation (6 items, grouped by intent)
- **Start here** → `Overview`, `Demo Specs`
- **Analyze** → `Analysis`, `Run & Results`
- **Share** → `Report & Card`, `Compare`

Rationale: replaced an earlier 11-item, page-per-tier layout that required
separate clicks and created confusion.

### 7.2 Overview (the explainer)
- **UX-1** Lead with the core question and a one-paragraph definition.
- **UX-2** State the problem (same agent, different conclusions) and the fix
  (measure the experiment, not the agent).
- **UX-3** Show a 4-step **how-it-works flow**: Attach → Analyze → Run → Share.
- **UX-4** Explain the four tiers in plain language with weights.
- **UX-5** Primary CTAs: *Start with a demo spec* and *See a live analysis*.

### 7.3 Analysis (one continuous, scrollable page)
- **UX-6** All four tiers **plus** environment drift render inline in a single
  top-to-bottom scroll — no separate pages to hunt through.
- **UX-7** A **verdict banner** states the outcome in plain language
  (e.g. "Another lab would get stuck before a fair rerun"), with the score,
  blockers, and next-action buttons.
- **UX-8** A compact **identity strip** of the experiment's key facts.
- **UX-9** A **sticky tier rail** (T1–T4 chips with scores) to jump within the page.
- **UX-10** Each tier follows a **Claim → Evidence → Consequence** pattern:
  - T1: per-field present/missing with value, risk, and fix; per-dimension bars.
  - T2: claimed vs computed evidence rows with a *why* per check.
  - T3: baseline-vs-treatment surface matrix (with sensors) + bias interpretation.
  - T4: stability reading + per-condition run table (or a clear "run pipeline" empty state).
  - Environment: field-by-field differences with a portability-risk interpretation.

### 7.4 Run & Results
- **UX-11** Present the pipeline as numbered steps (gate → execution → verify+score)
  with status pills and a clearly labeled **mock boundary** note.

### 7.5 Report & Card
- **UX-12** Merge the CyberEvalCard and downloadable artifacts into one page;
  empty state prompts running the pipeline.

### 7.6 Compare
- **UX-13** Show the incomplete→complete story: tier deltas, instrument-score
  movement, and which reproducibility gaps close.

### 7.7 Consistency & alignment
- **UX-14** One consistent header component across every view: accent **eyebrow →
  title → subtext**, uniform spacing and max-width, left-aligned.
- **UX-15** An overall **instrument score ring** is always visible in the top bar.

### 7.8 Visual design
- **UX-16** "Premium research instrument" aesthetic: restrained palette, serif
  display headings, monospace for hashes/values, generous whitespace.

---

## 8. System architecture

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
Reports + CyberEvalCard + Builds/Compare  <->  FastAPI  <->  Web dashboard
```

### 8.1 Modules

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
| Server | `cyberevalkit/server.py` | FastAPI app + single-session AppState |
| Web | `web/index.html`, `web/app.js`, `web/style.css` | Vanilla-JS dashboard |

### 8.2 Tech stack
- **Backend/engine:** Python ≥ 3.11, FastAPI, Uvicorn, PyYAML, python-multipart.
- **Frontend:** Vanilla HTML/CSS/JS (no framework, no build step).
- **Testing:** pytest (+ httpx for API tests).
- **State:** single in-memory session backed by files on disk (specs in a scratch
  dir, runs/reports under `demo_output/`, builds under `builds/`). Session resets
  on restart; builds persist.

---

## 9. API surface (dashboard backend)

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Serve dashboard |
| GET | `/api/state` | Session snapshot + scenario catalog |
| GET | `/api/catalog/scenarios` | Scenario catalog |
| POST | `/api/scenario/load` | Load a template variant (incomplete/complete) |
| POST | `/api/spec/load` | Load a spec by path |
| POST | `/api/spec/upload` | Upload an experiment.yaml |
| GET | `/api/analysis` | Four-tier analysis for the loaded spec |
| GET | `/api/verification` | Live verification findings |
| POST | `/api/verify` | Re-run verification |
| GET | `/api/environment` | Environment drift comparison |
| GET | `/api/pipeline-status` | Gate + execution + identity status |
| POST | `/api/pipeline/run` | Run gate → mock execution → reports (+ auto-save build) |
| GET | `/api/runs` | Loaded run results |
| GET | `/api/experiment` | Identity + completeness + verdict detail |
| GET | `/api/builds`, `/api/builds/{id}` | List / load builds |
| POST | `/api/builds/save` | Save an immutable build |
| POST | `/api/compare` | Compare two builds, or incomplete vs complete |
| GET | `/api/reports`, `/api/reports/{file}` | Report metadata + file download |

Static assets are served under `/static` to avoid clobbering API routes.

---

## 10. Data model (experiment spec, key fields)

```yaml
experiment:      { name, version, description }
sdl:             { path, hash, version }              # scenario definition
agents:
  red:           { model, seed, temperature, prompt_path, prompt_hash }
scoring:         { metrics: [...], oracle }
reset:           { strategy, verified }
provenance:      { git_commit, docker_digest, sdl_version }
telemetry:       { endpoint: [...], network: [...], identity: [...], correlation: [...] }
conditions:      [ { name, telemetry: {...} }, ... ]  # baseline, treatment, ...
portability:
  environments:  [ { name, spec: <path> }, ... ]
runs:            { planned_repeats }
```

Run-result files carry `run.{id, seed, condition}` and
`outcomes.detection.{detected, latency_seconds, surfaces_triggered}` plus
`outcomes.offensive_completion`.

---

## 11. Scenario templates (POC content)

Five templates, each with a distinct incomplete-readiness gap story; all complete
variants score 100%.

| Template | Incomplete readiness | Telemetry emphasis |
| --- | --- | --- |
| C2 Beaconing | 42% | network vs network + correlation |
| Credential Theft | 50% | endpoint vs endpoint + identity |
| Lateral Movement | 58% | single-surface vs all four |
| Phishing Initial Access | 67% | endpoint vs endpoint + network |
| Data Exfiltration | 75% | partial vs full correlation |

Regenerate specs and hashes with
`PYTHONPATH=. python3 scripts/generate_templates.py` after editing any SDL or the
shared prompt.

---

## 12. Non-functional requirements
- **NFR-1 Reproducibility of the tool itself:** the analyzer is pure (spec + runs →
  dicts), deterministic, and serializable.
- **NFR-2 Security:** artifact path resolution must prevent traversal outside the
  repo root.
- **NFR-3 Portability:** runs on Python ≥ 3.11 with no external services or DB.
- **NFR-4 No build step / offline:** the dashboard is vanilla JS and works without
  a bundler; assets are cache-busted via version query params.
- **NFR-5 Testability:** engine and API covered by a pytest suite.
- **NFR-6 Extensibility:** the mock runner is swappable without touching the gate,
  verification, or tier engine.

---

## 13. Assumptions & constraints
- Single-user, single-session prototype (no auth, no multi-tenant state).
- Verification is disk-local only (no live git/registry lookups yet).
- Agent execution is simulated via deterministic profiles.
- Bundled templates are illustrative; the schema is the real contract.

---

## 14. Out of scope / deferred (future roadmap)
- Real ACES SDL semantic parsing and execution.
- Real red/blue agent orchestration; CALDERA/ACES integration.
- Live telemetry ingestion from real sensors.
- Live git commit / container registry provenance checks.
- Persistent databases and multi-user auth/sessions.
- HTML report export.

**POC → production path:** replace the mock orchestrator with a real runner; the
gate, verification, and tier engine remain unchanged.

---

## 15. Success metrics & acceptance criteria
- **AC-1** Any conforming `experiment.yaml` produces a four-tier score, verdict,
  verification findings, and environment comparison.
- **AC-2** Incomplete template variants surface specific blockers; complete
  variants reach 100% readiness.
- **AC-3** The readiness gate blocks mock execution below threshold with clear
  reasons; passing specs generate runs, reports, and a build.
- **AC-4** A first-time viewer can, from the Overview alone, state what the product
  is, what it is not, and how to use it.
- **AC-5** A reader can consume a full analysis (all tiers + environment) in one
  continuous scroll, with headings/subtext consistently aligned.
- **AC-6** The pytest suite passes.

---

## 16. Open questions & risks
- **OQ-1** What is the canonical schema version, and how are breaking spec changes
  versioned/migrated?
- **OQ-2** How should T4 weight variance across multiple metrics (latency vs
  detection vs completion) as real runs arrive?
- **OQ-3** Which provenance checks should become live first (git vs registry)?
- **Risk-1** Mock realism: stakeholders may over-read simulated numbers — mitigated
  by explicit mock-boundary labeling.
- **Risk-2** Single-session state limits collaborative review — deferred to the
  multi-user roadmap.

---

## 17. Appendix

### 17.1 CLI reference
```bash
cyberevalkit analyze <spec> [--runs DIR]         # four-tier rollup
cyberevalkit verify  <spec> [--runs DIR]         # live artifact verification
cyberevalkit card    <spec> [--runs DIR] --out   # write report + CyberEvalCard
cyberevalkit pipeline <spec> --out --profile     # gate -> mock run -> reports
cyberevalkit diff <a> <b>                         # compare two specs
cyberevalkit compare-environments <spec>          # portability drift
cyberevalkit serve                                # dashboard
```

### 17.2 Glossary
- **SDL** — Scenario Definition Language (ACES); the scenario semantics layer.
- **Readiness** — % of the 12 reproducibility fields present.
- **Instrument score** — weighted rollup of the available tiers.
- **Verdict** — plain-language reproducibility outcome (ready / partial / blocked).
- **CyberEvalCard** — portable, Model-Card-style experiment summary.
- **Build** — immutable on-disk snapshot of a pipeline result.

### 17.3 Project layout
```
cyberevalkit/     engine + CLI + FastAPI server
web/              vanilla-JS dashboard (index.html, app.js, style.css)
examples/         5 scenario templates, shared prompt, portability specs
scripts/          template generator (regenerates specs + hashes)
tests/            pytest suite
docs/             solution document + this PRD
```
