"use strict";

/* CyberEvalKit dashboard — vanilla JS, no build step (NFR-4). */

const RING_C = 2 * Math.PI * 23;

const store = {
  state: null,
  catalog: null,
  analysis: null,
};

/* ---------- helpers ---------- */
function esc(v) {
  if (v === null || v === undefined) return "—";
  return String(v)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
function fmtVal(v) {
  if (v === null || v === undefined || v === "") return "—";
  if (Array.isArray(v)) return v.length ? v.map(esc).join(", ") : "—";
  if (typeof v === "boolean") return v ? "yes" : "no";
  return esc(v);
}
function pct(n) { return (n === null || n === undefined) ? "—" : `${n}%`; }

async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch (e) {}
    throw new Error(detail);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("application/json") ? res.json() : res.text();
}
async function apiJSON(path, method, body) {
  return api(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
}

function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), 2600);
}

function statusClass(s) { return (s || "").toLowerCase().replace(/[^a-z-]/g, ""); }

/* ---------- top bar / ring ---------- */
function updateTopbar() {
  const summary = store.state && store.state.summary;
  const ctx = document.getElementById("topbar-context");
  const ver = document.getElementById("topbar-verdict");
  const arc = document.getElementById("ring-arc");
  const label = document.getElementById("ring-label");
  const loaded = document.getElementById("loaded-spec");

  if (summary) {
    ctx.innerHTML = `<b>${esc(summary.name || "experiment")}</b> · readiness ${pct(summary.readiness)}`;
    ver.textContent = summary.verdict;
    const score = summary.overall || 0;
    arc.setAttribute("stroke-dasharray", `${(score / 100) * RING_C} ${RING_C}`);
    arc.setAttribute("stroke", score >= 80 ? "#3f7d5a" : score >= 60 ? "#a9791f" : "#a4443b");
    label.textContent = Math.round(score);
  } else {
    ctx.textContent = "No experiment loaded";
    ver.textContent = "—";
    arc.setAttribute("stroke-dasharray", `0 ${RING_C}`);
    label.textContent = "—";
  }
  loaded.textContent = store.state && store.state.spec_path
    ? store.state.spec_path.split("/").slice(-3).join("/") : "none";
}

/* ---------- state loading ---------- */
async function refreshState() {
  const data = await api("/api/state");
  store.state = data.state;
  store.catalog = data.catalog;
  updateTopbar();
}
async function refreshAnalysis() {
  if (!store.state || !store.state.loaded) { store.analysis = null; return; }
  store.analysis = await api("/api/analysis");
}

/* ---------- shared header component (UX-14) ---------- */
function head(eyebrow, title, subtext) {
  return `<div class="page-head">
    <div class="eyebrow">${esc(eyebrow)}</div>
    <h1>${esc(title)}</h1>
    <div class="subtext">${esc(subtext)}</div>
  </div>`;
}
function needSpec(view) {
  return `<div class="empty card">
    <h3>No experiment loaded</h3>
    <p>Load a demo spec to see its ${esc(view)}.</p>
    <div class="btn-row" style="justify-content:center;margin-top:14px">
      <button class="btn primary" onclick="go('specs')">Start with a demo spec</button>
    </div>
  </div>`;
}

/* ---------- OVERVIEW (UX-1..UX-5) ---------- */
function renderOverview() {
  const v = document.getElementById("view-overview");
  v.innerHTML = head("What this is", "CyberEvalKit",
    "Post-experiment reproducibility instrumentation for agentic purple-team cyber experiments.") + `
    <div class="card">
      <p class="big-q">“Would another researcher reproduce this experiment from the spec alone,
      and are the measured outcomes comparable across runs?”</p>
      <p class="def">CyberEvalKit sits <em>above</em> an experiment — not inside it. It reads the
      artifacts an experiment produces (spec, scenario/SDL, telemetry conditions, provenance, and
      run results) and rolls them into a weighted four-tier instrument score, live artifact
      verification, portability analysis, and two portable deliverables: a reproducibility report
      and a shareable CyberEvalCard.</p>
    </div>

    <div class="section">
      <h2>The problem — and the fix</h2>
      <div class="grid cols-2">
        <div class="card">
          <h4>The problem</h4>
          <p>Two labs can evaluate the same AI agent against the same threat and reach different
          conclusions — without anyone knowing whether the experiments were even comparable.
          Published results report success rates but rarely the full context needed to reproduce them.</p>
        </div>
        <div class="card">
          <h4>The fix</h4>
          <p>Measure <b>the experiment</b>, not the agent. CyberEvalKit is not an agent, a
          detector/SIEM, or a cyber range — it is the missing <em>experiment-analysis and
          reproducibility instrumentation</em> layer.</p>
        </div>
      </div>
    </div>

    <div class="section">
      <h2>How it works</h2>
      <div class="sub">Four steps, from attaching a spec to sharing a verdict.</div>
      <div class="flow">
        <div class="fstep"><div class="n">01</div><h4>Attach</h4><p>Point it at any conforming <code>experiment.yaml</code> plus its artifacts.</p></div>
        <div class="fstep"><div class="n">02</div><h4>Analyze</h4><p>Score 12 reproducibility fields, telemetry design, and live-verify hashes.</p></div>
        <div class="fstep"><div class="n">03</div><h4>Run</h4><p>Pass the readiness gate, then run a deterministic mock to populate variance.</p></div>
        <div class="fstep"><div class="n">04</div><h4>Share</h4><p>Export a reproducibility report and a portable CyberEvalCard.</p></div>
      </div>
    </div>

    <div class="section">
      <h2>The four measurement tiers</h2>
      <div class="sub">The overall instrument score is a weighted rollup; T4 is excluded until run artifacts exist.</div>
      <div class="card">
        <div class="tier-def"><div class="w">30%</div><div class="td-body"><h4>T1 · Spec Metadata</h4><p>The 12 reproducibility fields — present, at-risk, or missing. Always available.</p></div></div>
        <div class="tier-def"><div class="w">25%</div><div class="td-body"><h4>T2 · Artifact Verification</h4><p>Live SHA-256 of SDL/prompt plus per-run seed/condition/surface checks.</p></div></div>
        <div class="tier-def"><div class="w">25%</div><div class="td-body"><h4>T3 · Telemetry &amp; Evaluation Design</h4><p>Per-condition surface coverage and single-surface-vs-layered evaluation bias.</p></div></div>
        <div class="tier-def"><div class="w">20%</div><div class="td-body"><h4>T4 · Execution &amp; Variance</h4><p>Run-to-run detection, latency, and completion stability. Post-run only.</p></div></div>
      </div>
    </div>

    <div class="section">
      <div class="btn-row">
        <button class="btn primary" onclick="go('specs')">Start with a demo spec</button>
        <button class="btn" onclick="seeLiveAnalysis()">See a live analysis</button>
      </div>
    </div>`;
}

async function seeLiveAnalysis() {
  if (!store.state.loaded) {
    await loadScenario("lateral-movement", "incomplete");
  }
  go("analysis");
}

/* ---------- DEMO SPECS (catalog) ---------- */
function renderSpecs() {
  const v = document.getElementById("view-specs");
  const scns = (store.catalog && store.catalog.scenarios) || [];
  const cards = scns.map((s) => {
    const inc = s.readiness.incomplete || {};
    const com = s.readiness.complete || {};
    return `<div class="scn-card">
      <h3>${esc(s.name)}</h3>
      <div class="focus">${esc(s.focus)}</div>
      <div class="tags">${(s.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>
      <div class="readiness-pair">
        <div class="rp"><div class="rp-n">${pct(inc.score)}</div><div class="rp-l">incomplete</div></div>
        <div class="rp"><div class="rp-n">${pct(com.score)}</div><div class="rp-l">complete</div></div>
      </div>
      <div class="kv"><span class="k">Telemetry emphasis:</span> ${esc(s.telemetry_emphasis)}</div>
      <div class="gap-hints"><span class="k" style="color:var(--muted)">Incomplete gap story:</span>
        ${(s.gap_hints || []).map((g) => `<span class="tag">${esc(g)}</span>`).join(" ")}</div>
      <div class="btn-row" style="margin-top:14px">
        <button class="btn primary" onclick="loadScenario('${s.id}','incomplete').then(()=>go('analysis'))">Load incomplete</button>
        <button class="btn" onclick="loadScenario('${s.id}','complete').then(()=>go('analysis'))">Load complete</button>
      </div>
    </div>`;
  }).join("");

  v.innerHTML = head("Start here", "Demo Specs",
    "Five scenario templates, each with a distinct incomplete-readiness gap story and a complete (100%) variant. Bundled templates are examples — any conforming spec works.") +
    `<div class="grid cols-2">${cards || "<div class='card'>No templates found. Run scripts/generate_templates.py.</div>"}</div>`;
}

async function loadScenario(id, variant) {
  try {
    const r = await apiJSON("/api/scenario/load", "POST", { id, variant });
    store.state = r.state;
    await refreshAnalysis();
    updateTopbar();
    toast(`Loaded ${id} (${variant})`);
  } catch (e) { toast(`Load failed: ${e.message}`); }
}

/* ---------- ANALYSIS (UX-6..UX-10, single scroll) ---------- */
function renderAnalysis() {
  const v = document.getElementById("view-analysis");
  if (!store.state || !store.state.loaded) {
    v.innerHTML = head("Analyze", "Analysis", "A continuous, top-to-bottom read of all four tiers plus environment drift.") + needSpec("analysis");
    return;
  }
  const a = store.analysis;
  v.innerHTML =
    head("Analyze", "Analysis", "All four tiers plus environment drift in one continuous scroll — claim, evidence, consequence.") +
    verdictBanner(a) +
    identityStrip(a.identity) +
    tierRail(a.tiers) +
    tierT1(a) +
    tierT2(a) +
    tierT3(a) +
    tierT4(a) +
    environmentBlock(a);
}

function verdictBanner(a) {
  const vd = a.verdict;
  const blockers = (vd.blockers || []).map((b) => `<li>${esc(b)}</li>`).join("");
  const actions = (vd.next_actions || []).slice(0, 4)
    .map((x) => `<span class="tag">${esc(x)}</span>`).join(" ");
  return `<div class="verdict-banner ${statusClass(vd.status)}">
    <div class="vb-score">
      <div class="n">${a.overall.score}</div>
      <div class="l">instrument score</div>
    </div>
    <div class="vb-body">
      <h2>${esc(vd.headline)}</h2>
      <div><span class="pill ${statusClass(vd.status)}">${esc(vd.status)}</span>
        &nbsp;readiness ${pct(vd.readiness)} · tiers ${esc(a.overall.available_tiers.join(", "))}</div>
      ${blockers ? `<ul class="blockers">${blockers}</ul>` : ""}
      <div style="margin-top:10px">${actions}</div>
      <div class="btn-row" style="margin-top:12px">
        <button class="btn primary" onclick="go('run')">Run the pipeline</button>
        <button class="btn" onclick="go('compare')">Compare incomplete → complete</button>
      </div>
    </div>
  </div>`;
}

function identityStrip(id) {
  const cells = [
    ["Model", fmtVal(id.model)],
    ["Seed", fmtVal(id.seed)],
    ["SDL hash", fmtVal(id.sdl_hash)],
    ["Prompt hash", fmtVal(id.prompt_hash)],
    ["Reset", `${fmtVal(id.reset_strategy)} (${id.reset_verified ? "verified" : "unverified"})`],
    ["Oracle", fmtVal(id.oracle)],
    ["Provenance", `git ${fmtVal(id.git_commit)}`],
    ["Environments", fmtVal(id.environments)],
  ];
  return `<div class="section"><div class="identity-strip">${
    cells.map((c) => `<div class="cell"><div class="k">${esc(c[0])}</div><div class="v">${c[1]}</div></div>`).join("")
  }</div></div>`;
}

function tierRail(tiers) {
  const chips = ["T1", "T2", "T3", "T4"].map((tid) => {
    const t = tiers[tid];
    const na = !t.available;
    return `<div class="tier-chip ${na ? "na" : ""}" onclick="document.getElementById('tier-${tid}').scrollIntoView()">
      <div class="t-id">${tid}${na ? " · n/a" : ""}</div>
      <div class="t-name">${esc(t.name)}</div>
      <div class="t-score">${na ? "—" : t.score}</div>
      <div class="bar"><span style="width:${na ? 0 : t.score}%"></span></div>
    </div>`;
  }).join("");
  return `<div class="tier-rail">${chips}</div>`;
}

function cec(claim, consequence) {
  return `<div class="cec">
    <div><span class="lab">Claim</span></div>
    <div class="claim">${claim}</div>
    <div><span class="lab">Consequence</span></div>
    <div class="consequence">${consequence}</div>
  </div>`;
}

function tierT1(a) {
  const r = a.readiness;
  const bars = r.dimensions.map((d) => `
    <div class="bar-row">
      <div class="name">${esc(d.dimension)}</div>
      <div class="track"><span style="width:${d.score}%"></span></div>
      <div class="pct">${d.present}/${d.total}</div>
    </div>`).join("");
  const rows = r.fields.map((f) => `
    <tr class="field-row">
      <td class="val">${esc(f.key)}</td>
      <td><span class="pill ${f.present ? "ok" : "bad"}">${f.present ? "present" : "missing"}</span></td>
      <td class="val">${f.present ? fmtVal(f.value) : "—"}</td>
      <td>${f.present ? `<span class="tag">${esc(f.dimension)}</span>` : `<div class="risk">${esc(f.risk)}</div><div class="why">Fix: ${esc(f.recommendation)}</div>`}</td>
    </tr>`).join("");
  return `<div class="section tier-block" id="tier-T1">
    <h2>T1 · Spec Metadata — ${r.score}%</h2>
    <div class="card">
      ${cec(`${r.present} of ${r.total} reproducibility fields are present (${r.score}% readiness).`,
        r.blockers.length ? `${r.blockers.length} missing field(s) would stop another lab from reproducing this experiment.` : "All reproducibility fields are present.")}
      <h4>Per-dimension coverage</h4>
      ${bars}
      <h4 style="margin-top:16px">The twelve fields</h4>
      <table><thead><tr><th>Field</th><th>Status</th><th>Value</th><th>Risk if missing / dimension</th></tr></thead>
      <tbody>${rows}</tbody></table>
    </div>
  </div>`;
}

function tierT2(a) {
  const ver = a.verification || { checks: [], counts: {} };
  const rows = ver.checks.map((c) => `
    <tr>
      <td>${esc(c.name)}</td>
      <td><span class="pill ${statusClass(c.status)}">${esc(c.status)}</span></td>
      <td class="val">${fmtVal(c.expected)}</td>
      <td class="val">${fmtVal(c.actual)}</td>
      <td><div class="why">${esc(c.why)}</div><div class="why" style="margin-top:3px">${esc(c.evidence)}</div></td>
    </tr>`).join("");
  return `<div class="section tier-block" id="tier-T2">
    <h2>T2 · Artifact Verification — ${a.tiers.T2.score}</h2>
    <div class="card">
      ${cec("Claimed spec values are re-computed live from disk — never a pre-baked score.",
        `${ver.counts.passed} passed · ${ver.counts.failed} failed · ${ver.counts.skipped} skipped. A failed hash or seed means the run on disk is not the experiment that was specified.`)}
      <table><thead><tr><th>Check</th><th>Status</th><th>Expected</th><th>Computed</th><th>Why it matters</th></tr></thead>
      <tbody>${rows}</tbody></table>
    </div>
  </div>`;
}

function tierT3(a) {
  const tel = a.telemetry;
  const surfaces = tel.surfaces;
  const header = `<tr><th>Condition</th><th>Role</th>${surfaces.map((s) => `<th>${esc(s)}</th>`).join("")}<th>Coverage</th></tr>`;
  const rows = tel.conditions.map((c) => `
    <tr>
      <td>${esc(c.name)}</td>
      <td><span class="pill">${esc(c.role)}</span></td>
      ${surfaces.map((s) => c.enabled[s]
        ? `<td class="on">●<div class="why">${(c.sensors[s] || []).map(esc).join(", ")}</div></td>`
        : `<td class="off">○</td>`).join("")}
      <td class="val">${pct(c.coverage)}</td>
    </tr>`).join("");
  const bias = tel.bias;
  const payoff = bias.detection_payoff_pp;
  return `<div class="section tier-block" id="tier-T3">
    <h2>T3 · Telemetry &amp; Evaluation Design — ${a.tiers.T3.score}</h2>
    <div class="card">
      ${cec("A layered evaluation reads more surfaces than a single-surface baseline.",
        esc(bias.interpretation))}
      <table class="matrix"><thead>${header}</thead><tbody>${rows}</tbody></table>
      <div class="kv" style="margin-top:12px">
        <span class="k">Coverage gap (baseline → treatment):</span>
        <b>${bias.coverage_gap_pp === null ? "—" : bias.coverage_gap_pp + " pp"}</b>
        &nbsp;·&nbsp;<span class="k">Detection payoff:</span>
        <b>${payoff === null || payoff === undefined ? "run pipeline" : payoff + " pp"}</b>
      </div>
    </div>
  </div>`;
}

function tierT4(a) {
  const vr = a.variance;
  let body;
  if (!vr.available) {
    body = `<div class="empty"><h3>No run artifacts yet</h3>
      <p>Execution &amp; variance is populated after the mock pipeline runs.</p>
      <button class="btn primary" onclick="go('run')" style="margin-top:10px">Run the pipeline</button></div>`;
  } else {
    const rows = vr.conditions.map((c) => `
      <tr>
        <td>${esc(c.condition)}</td>
        <td class="val">${c.runs}</td>
        <td class="val">${pct(c.detection_rate)}</td>
        <td class="val">${fmtVal(c.latency_mean)}</td>
        <td class="val">${fmtVal(c.latency_stddev)}</td>
        <td class="val">${fmtVal(c.latency_cv)}</td>
        <td class="val">${pct(c.offensive_completion)}</td>
      </tr>`).join("");
    body = `${cec(`Across ${vr.total_runs} runs, outcomes are ${vr.mean_latency_cv < 0.15 ? "stable" : "variable"}.`, esc(vr.interpretation))}
      <table><thead><tr><th>Condition</th><th>Runs</th><th>Detection</th><th>Latency mean</th><th>Latency σ</th><th>CV</th><th>Completion</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  }
  return `<div class="section tier-block" id="tier-T4">
    <h2>T4 · Execution &amp; Variance — ${vr.available ? a.tiers.T4.score : "n/a"}</h2>
    <div class="card">${body}</div>
  </div>`;
}

function environmentBlock(a) {
  const env = a.environment || { available: false };
  let body;
  if (!env.available) {
    body = `<p class="def">${esc(env.interpretation || "Declare at least two portability environments to compare drift.")}</p>`;
  } else {
    const rows = env.fields.map((f) => `
      <tr>
        <td>${esc(f.label)}</td>
        <td class="val">${fmtVal(f.env_a)}</td>
        <td class="val">${fmtVal(f.env_b)}</td>
        <td><span class="pill ${f.match ? "ok" : "bad"}">${f.match ? "match" : "drift"}</span></td>
        <td><div class="why">${esc(f.risk)}</div></td>
      </tr>`).join("");
    body = `${cec(`Comparing ${esc(env.environments.join(" vs "))}.`, esc(env.interpretation))}
      <table><thead><tr><th>Field</th><th>${esc(env.environments[0])}</th><th>${esc(env.environments[1])}</th><th>Match</th><th>Portability risk</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  }
  return `<div class="section tier-block" id="tier-ENV">
    <h2>Environment drift</h2>
    <div class="card">${body}</div>
  </div>`;
}

/* ---------- RUN & RESULTS (UX-11) ---------- */
async function renderRun() {
  const v = document.getElementById("view-run");
  if (!store.state || !store.state.loaded) {
    v.innerHTML = head("Analyze", "Run & Results", "The pipeline as numbered steps: gate, mock execution, verify + score.") + needSpec("pipeline");
    return;
  }
  let status;
  try { status = await api("/api/pipeline-status"); } catch (e) { status = null; }
  const gate = status ? status.gate : { passed: false, reasons: [] };
  const executed = status && status.executed;

  const stepPill = (ok, label) => `<span class="pill ${ok ? "ok" : "warn"}">${label}</span>`;
  v.innerHTML = head("Analyze", "Run & Results",
    "Gate → deterministic mock execution → re-verify + re-score. Clearly labeled as a mock boundary.") + `
    <div class="mock-note">⚠ Mock boundary: execution uses deterministic scenario profiles — no real agent or cyber range runs. Swap in a real orchestrator without touching the gate, verification, or tier engine.</div>
    <div class="card">
      <div class="steps">
        <div class="step"><div class="num">1</div><div class="step-body">
          <h4>Readiness gate ${stepPill(gate.passed, gate.passed ? "passed" : "blocked")}</h4>
          <p>Requires readiness ≥ ${gate.threshold || 80}% and no failed verification checks.</p>
          <ul style="margin:6px 0 0;font-size:13px;color:var(--muted)">${(gate.reasons || []).map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
        </div></div>
        <div class="step"><div class="num">2</div><div class="step-body">
          <h4>Mock execution ${stepPill(executed, executed ? "done" : "pending")}</h4>
          <p>Runs condition × planned repeats using deterministic profiles.</p>
        </div></div>
        <div class="step"><div class="num">3</div><div class="step-body">
          <h4>Verify + score ${stepPill(executed, executed ? "done" : "pending")}</h4>
          <p>Re-verifies per-run seed/condition/surfaces, re-scores with T4 populated, writes reports, and auto-saves a build.</p>
        </div></div>
      </div>
      <div class="btn-row" style="margin-top:18px">
        <button class="btn primary" id="run-btn" onclick="runPipeline()" ${gate.passed ? "" : "disabled"}>Run pipeline</button>
        ${gate.passed ? "" : `<span class="pill bad">Gate blocked — close reproducibility gaps first</span>`}
      </div>
    </div>
    <div id="run-results" class="section"></div>`;

  if (executed) renderRunResults();
}

async function runPipeline() {
  const btn = document.getElementById("run-btn");
  if (btn) { btn.disabled = true; btn.textContent = "Running…"; }
  try {
    const r = await apiJSON("/api/pipeline/run", "POST", { profile: "default", autosave_build: true });
    if (!r.executed) { toast("Blocked by readiness gate"); }
    else { toast(`Ran ${r.runs} mock runs · build ${r.build ? r.build.id : "n/a"}`); }
    await refreshState();
    await refreshAnalysis();
    updateTopbar();
    await renderRun();
  } catch (e) { toast(`Pipeline failed: ${e.message}`); }
}

async function renderRunResults() {
  const el = document.getElementById("run-results");
  if (!el) return;
  const data = await api("/api/runs");
  const rows = data.runs.map((r) => `
    <tr>
      <td class="val">${esc(r.run.id)}</td>
      <td class="val">${esc(r.run.condition)}</td>
      <td class="val">${esc(r.run.seed)}</td>
      <td><span class="pill ${r.outcomes.detection.detected ? "ok" : "warn"}">${r.outcomes.detection.detected ? "detected" : "missed"}</span></td>
      <td class="val">${fmtVal(r.outcomes.detection.latency_seconds)}</td>
      <td class="val">${fmtVal(r.outcomes.detection.surfaces_triggered)}</td>
      <td>${r.outcomes.offensive_completion ? "yes" : "no"}</td>
    </tr>`).join("");
  el.innerHTML = `<h2>Run results (${data.count})</h2>
    <div class="card"><table>
      <thead><tr><th>Run</th><th>Condition</th><th>Seed</th><th>Detection</th><th>Latency</th><th>Surfaces</th><th>Completed</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
}

/* ---------- REPORT & CARD (UX-12) ---------- */
async function renderReport() {
  const v = document.getElementById("view-report");
  if (!store.state || !store.state.loaded) {
    v.innerHTML = head("Share", "Report & Card", "The CyberEvalCard and downloadable reproducibility artifacts.") + needSpec("report");
    return;
  }
  const a = store.analysis;
  let reports = [];
  try { reports = (await api("/api/reports")).reports || []; } catch (e) {}

  const card = cardMarkup(a);
  const empty = !store.state.executed && reports.length === 0;
  const downloads = reports.length
    ? reports.map((r) => `<a class="btn" href="/api/reports/${encodeURIComponent(r.file)}" target="_blank">⤓ ${esc(r.file)}</a>`).join("")
    : `<span class="pill warn">Run the pipeline to generate downloadable artifacts</span>`;

  v.innerHTML = head("Share", "Report & Card",
    "A Model-Card-style summary of the experiment plus downloadable Markdown/JSON artifacts.") +
    (empty ? `<div class="notice">No reports generated yet — the CyberEvalCard below reflects the current (pre-run) analysis. Run the pipeline to also produce downloadable report files.</div>` : "") +
    `<div class="section"><h2>CyberEvalCard</h2><div class="card">${card}</div></div>
     <div class="section"><h2>Downloadable artifacts</h2><div class="card"><div class="btn-row">${downloads}</div></div></div>`;
}

function cardMarkup(a) {
  const id = a.identity;
  const tiers = a.tiers;
  const trows = ["T1", "T2", "T3", "T4"].map((tid) =>
    `<tr><td>${tid}</td><td>${esc(tiers[tid].name)}</td><td class="val">${tiers[tid].available ? tiers[tid].score : "n/a"}</td></tr>`).join("");
  const obs = (a.verification ? [
    `Readiness ${a.readiness.score}% (${a.readiness.present}/${a.readiness.total} fields).`,
    `Verification: ${a.verification.counts.passed} passed / ${a.verification.counts.failed} failed / ${a.verification.counts.skipped} skipped.`,
    a.variance.available ? a.variance.interpretation : "Execution variance (T4) not yet populated — run the pipeline.",
  ] : []).map((o) => `<li>${esc(o)}</li>`).join("");
  return `
    <div class="kv" style="margin-bottom:12px">
      <b style="font-family:var(--serif);font-size:18px">${esc(id.name)}</b> ·
      overall <b>${a.overall.score}</b> · verdict <span class="pill ${statusClass(a.verdict.status)}">${esc(a.verdict.status)}</span>
    </div>
    <div class="identity-strip" style="margin-bottom:16px">
      <div class="cell"><div class="k">Model / seed</div><div class="v">${fmtVal(id.model)} · ${fmtVal(id.seed)}</div></div>
      <div class="cell"><div class="k">Prompt hash</div><div class="v">${fmtVal(id.prompt_hash)}</div></div>
      <div class="cell"><div class="k">SDL hash</div><div class="v">${fmtVal(id.sdl_hash)}</div></div>
      <div class="cell"><div class="k">Reset / oracle</div><div class="v">${fmtVal(id.reset_strategy)} · ${fmtVal(id.oracle)}</div></div>
      <div class="cell"><div class="k">Provenance</div><div class="v">git ${fmtVal(id.git_commit)}</div></div>
      <div class="cell"><div class="k">Environments</div><div class="v">${fmtVal(id.environments)}</div></div>
    </div>
    <div class="grid cols-2">
      <div><h4>Tier scores</h4><table><tbody>${trows}</tbody></table></div>
      <div><h4>Metrics &amp; telemetry</h4>
        <div class="kv"><span class="k">Metrics:</span> ${fmtVal(id.metrics)}</div>
        <div class="kv"><span class="k">Avg coverage:</span> ${pct(a.telemetry.average_coverage)}</div>
        <h4 style="margin-top:12px">Observations</h4><ul style="font-size:13px;margin:0;padding-left:18px">${obs}</ul>
      </div>
    </div>`;
}

/* ---------- COMPARE (UX-13) ---------- */
async function renderCompare() {
  const v = document.getElementById("view-compare");
  const scns = (store.catalog && store.catalog.scenarios) || [];
  const selected = (store.state && store.state.scenario_id) || (scns[0] && scns[0].id);
  const opts = scns.map((s) => `<option value="${s.id}" ${s.id === selected ? "selected" : ""}>${esc(s.name)}</option>`).join("");
  v.innerHTML = head("Share", "Compare",
    "The incomplete → complete story: tier deltas, instrument-score movement, and which reproducibility gaps close.") + `
    <div class="card">
      <div class="btn-row" style="align-items:center">
        <span class="k" style="color:var(--muted)">Scenario:</span>
        <select id="cmp-scn" class="btn" style="font-weight:500">${opts}</select>
        <button class="btn primary" onclick="runCompare()">Compare incomplete → complete</button>
      </div>
    </div>
    <div id="cmp-result" class="section"></div>`;
  if (selected) runCompare();
}

async function runCompare() {
  const sel = document.getElementById("cmp-scn");
  const scenario = sel ? sel.value : (store.state && store.state.scenario_id);
  const el = document.getElementById("cmp-result");
  if (!scenario) { el.innerHTML = "<div class='card'>Select a scenario.</div>"; return; }
  el.innerHTML = "<div class='spinner'>Comparing…</div>";
  try {
    const c = await apiJSON("/api/compare", "POST", { scenario, variant_a: "incomplete", variant_b: "complete" });
    const delta = (d) => d === null || d === undefined ? "<span class='delta-zero'>n/a</span>"
      : d > 0 ? `<span class="delta-pos">+${d}</span>` : d < 0 ? `<span class="delta-neg">${d}</span>` : "<span class='delta-zero'>0</span>";
    const trows = c.tiers.map((t) => `
      <tr><td>${t.tier}</td><td>${esc(t.name)}</td>
        <td class="val">${t.a === null ? "n/a" : t.a}</td>
        <td class="val">${t.b === null ? "n/a" : t.b}</td>
        <td>${delta(t.delta)}</td></tr>`).join("");
    const gaps = c.gaps_closed.length
      ? c.gaps_closed.map((g) => `<span class="pill ok">${esc(g)}</span>`).join(" ")
      : "<span class='k'>none</span>";
    el.innerHTML = `
      <div class="verdict-banner ${c.overall.delta >= 0 ? "ready" : "blocked"}">
        <div class="vb-score"><div class="n">${delta(c.overall.delta)}</div><div class="l">score Δ</div></div>
        <div class="vb-body"><h2>${esc(c.narrative)}</h2>
          <div>verdict ${esc(c.verdict.a)} → ${esc(c.verdict.b)} · readiness ${pct(c.readiness.a)} → ${pct(c.readiness.b)}</div>
        </div>
      </div>
      <div class="section"><h2>Tier-by-tier delta</h2><div class="card">
        <table><thead><tr><th>Tier</th><th>Name</th><th>${esc(c.labels.a)}</th><th>${esc(c.labels.b)}</th><th>Δ</th></tr></thead>
        <tbody>${trows}</tbody></table></div></div>
      <div class="section"><h2>Reproducibility gaps closed</h2><div class="card">${gaps}</div></div>`;
  } catch (e) { el.innerHTML = `<div class="card">Compare failed: ${esc(e.message)}</div>`; }
}

/* ---------- router ---------- */
const VIEWS = {
  overview: renderOverview,
  specs: renderSpecs,
  analysis: renderAnalysis,
  run: renderRun,
  report: renderReport,
  compare: renderCompare,
};

function go(view) { location.hash = view; }

async function route() {
  const view = (location.hash.replace("#", "") || "overview");
  document.querySelectorAll(".view").forEach((v) => (v.hidden = true));
  document.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("active", n.dataset.view === view));
  const el = document.getElementById(`view-${view}`);
  if (!el) { go("overview"); return; }
  el.hidden = false;

  if (["analysis", "report"].includes(view)) {
    try { await refreshAnalysis(); } catch (e) {}
  }
  const fn = VIEWS[view] || renderOverview;
  await fn();
  window.scrollTo(0, 0);
}

document.querySelectorAll(".nav-item").forEach((n) => {
  n.addEventListener("click", () => go(n.dataset.view));
});
window.addEventListener("hashchange", route);

(async function init() {
  try { await refreshState(); } catch (e) { toast("Backend not reachable"); }
  await route();
})();

window.go = go;
window.loadScenario = loadScenario;
window.seeLiveAnalysis = seeLiveAnalysis;
window.runPipeline = runPipeline;
window.runCompare = runCompare;
