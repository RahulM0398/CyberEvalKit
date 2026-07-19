"""FastAPI single-session backend for the dashboard (FR-22 / PRD 9).

State is a single in-memory session backed by files on disk: loaded specs live in
a scratch dir, runs/reports under ``demo_output/``, and immutable builds under
``builds/``. The session resets on restart; builds persist. The mock runner is
never referenced here directly beyond the orchestrator, keeping measurement
runner-agnostic (NFR-6).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from . import builds as builds_mod
from . import catalog as catalog_mod
from .load import glob_runs, load_spec, repo_root, safe_resolve
from .orchestrator import evaluate, readiness_gate, run_pipeline

REPO = repo_root()
WEB_DIR = REPO / "web"


def _resolve_data_root() -> Path:
    """Pick a writable base for scratch/runs/reports/builds.

    Locally this is the repo root (unchanged behaviour). On a read-only deploy
    (Vercel and similar serverless platforms) the project directory cannot be
    written to, so fall back to a writable temp directory. Explicit override wins.
    """
    override = os.environ.get("CYBEREVALKIT_DATA_DIR")
    if override:
        return Path(override).resolve()
    if os.environ.get("VERCEL") or os.environ.get("CYBEREVALKIT_READONLY"):
        return Path(tempfile.gettempdir()) / "cyberevalkit"
    return REPO


DATA_ROOT = _resolve_data_root()
# Make the writable root an allowed confinement root for the loader so uploaded
# specs (written under DATA_ROOT) still resolve safely on read-only deploys.
os.environ.setdefault("CYBEREVALKIT_DATA_DIR", str(DATA_ROOT))
SCRATCH_DIR = DATA_ROOT / "scratch"
OUTPUT_DIR = DATA_ROOT / "demo_output"
BUILDS_DIR = DATA_ROOT / "builds"


class AppState:
    """Single-session workspace state."""

    def __init__(self) -> None:
        self.spec: dict[str, Any] | None = None
        self.spec_path: str | None = None
        self.spec_source: str | None = None
        self.scenario_id: str | None = None
        self.variant: str | None = None
        self.runs: list[dict[str, Any]] = []
        self.last_pipeline: dict[str, Any] | None = None
        SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        BUILDS_DIR.mkdir(parents=True, exist_ok=True)

    def _reset_run_state(self) -> None:
        self.runs = []
        self.last_pipeline = None

    def load_from_path(self, path: str, *, source: str = "path",
                       scenario_id: str | None = None, variant: str | None = None) -> None:
        resolved = safe_resolve(path)
        if not resolved.exists():
            raise FileNotFoundError(f"Spec not found: {path}")
        self.spec = load_spec(resolved)
        self.spec_path = str(resolved)
        self.spec_source = source
        self.scenario_id = scenario_id
        self.variant = variant
        self._reset_run_state()

    def load_scenario(self, scenario_id: str, variant: str) -> None:
        path = catalog_mod.resolve_variant(scenario_id, variant)
        self.load_from_path(str(path), source="scenario", scenario_id=scenario_id, variant=variant)

    def save_uploaded(self, filename: str, content: bytes) -> None:
        safe_name = Path(filename).name or "experiment.yaml"
        dest = SCRATCH_DIR / safe_name
        dest.write_bytes(content)
        self.load_from_path(str(dest), source="upload")

    def require_spec(self) -> dict[str, Any]:
        if self.spec is None:
            raise HTTPException(status_code=409, detail="No spec loaded. Load a scenario or spec first.")
        return self.spec

    def base_dir(self) -> str | None:
        return self.spec.get("_meta", {}).get("spec_dir") if self.spec else None

    def analysis(self) -> dict[str, Any]:
        spec = self.require_spec()
        return evaluate(spec, self.runs, self.base_dir())

    def snapshot(self) -> dict[str, Any]:
        loaded = self.spec is not None
        summary = None
        if loaded:
            analysis = self.analysis()
            summary = {
                "name": analysis["identity"]["name"],
                "readiness": analysis["readiness"]["score"],
                "overall": analysis["overall"]["score"],
                "verdict": analysis["verdict"]["status"],
                "t4_available": analysis["tiers"]["T4"]["available"],
            }
        return {
            "version": __version__,
            "loaded": loaded,
            "spec_path": self.spec_path,
            "spec_source": self.spec_source,
            "scenario_id": self.scenario_id,
            "variant": self.variant,
            "runs": len(self.runs),
            "executed": self.last_pipeline is not None,
            "summary": summary,
            "builds": len(builds_mod.list_builds(BUILDS_DIR)),
        }


state = AppState()

app = FastAPI(title="CyberEvalKit", version=__version__)

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


class ScenarioLoad(BaseModel):
    id: str
    variant: str = "incomplete"


class SpecLoad(BaseModel):
    path: str


class PipelineRun(BaseModel):
    profile: str = "default"
    autosave_build: bool = True


class BuildSave(BaseModel):
    scenario: str | None = None


class CompareRequest(BaseModel):
    scenario: str | None = None
    variant_a: str = "incomplete"
    variant_b: str = "complete"
    build_a: str | None = None
    build_b: str | None = None


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    index_file = WEB_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Dashboard not built.")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


@app.get("/api/state")
def get_state() -> dict[str, Any]:
    return {"state": state.snapshot(), "catalog": catalog_mod.catalog()}


@app.get("/api/catalog/scenarios")
def get_catalog() -> dict[str, Any]:
    return catalog_mod.catalog()


@app.post("/api/scenario/load")
def post_scenario_load(body: ScenarioLoad) -> dict[str, Any]:
    try:
        state.load_scenario(body.id, body.variant)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"state": state.snapshot()}


@app.post("/api/spec/load")
def post_spec_load(body: SpecLoad) -> dict[str, Any]:
    try:
        state.load_from_path(body.path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"state": state.snapshot()}


@app.post("/api/spec/upload")
async def post_spec_upload(file: UploadFile = File(...)) -> dict[str, Any]:
    content = await file.read()
    try:
        state.save_uploaded(file.filename or "experiment.yaml", content)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Could not load spec: {exc}") from exc
    return {"state": state.snapshot()}


@app.get("/api/analysis")
def get_analysis() -> dict[str, Any]:
    return state.analysis()


@app.get("/api/verification")
def get_verification() -> dict[str, Any]:
    return state.analysis()["verification"]


@app.post("/api/verify")
def post_verify() -> dict[str, Any]:
    return state.analysis()["verification"]


@app.get("/api/environment")
def get_environment() -> dict[str, Any]:
    return state.analysis()["environment"]


@app.get("/api/pipeline-status")
def get_pipeline_status() -> dict[str, Any]:
    analysis = state.analysis()
    gate = readiness_gate(analysis)
    return {
        "gate": gate,
        "executed": state.last_pipeline is not None,
        "profile": (state.last_pipeline or {}).get("profile"),
        "mock_boundary": (state.last_pipeline or {}).get("mock_boundary"),
        "identity": analysis["identity"],
        "runs_available": len(state.runs),
        "t4_available": analysis["tiers"]["T4"]["available"],
        "reports": (state.last_pipeline or {}).get("reports", []),
        "build": (state.last_pipeline or {}).get("build"),
    }


@app.post("/api/pipeline/run")
def post_pipeline_run(body: PipelineRun) -> dict[str, Any]:
    spec = state.require_spec()
    result = run_pipeline(
        spec,
        OUTPUT_DIR,
        profile=body.profile,
        autosave_build=body.autosave_build,
        builds_dir=BUILDS_DIR if body.autosave_build else None,
        scenario=state.scenario_id,
        base_dir=state.base_dir(),
    )
    if result["executed"]:
        state.runs = result["runs"]
        state.last_pipeline = result
    else:
        state.last_pipeline = result
    return {
        "gate": result["gate"],
        "executed": result["executed"],
        "mock_boundary": result["mock_boundary"],
        "runs": len(result["runs"]),
        "reports": result["reports"],
        "build": result["build"],
        "analysis": result["analysis"],
    }


@app.get("/api/runs")
def get_runs() -> dict[str, Any]:
    return {"count": len(state.runs), "runs": state.runs}


@app.get("/api/experiment")
def get_experiment() -> dict[str, Any]:
    analysis = state.analysis()
    return {
        "identity": analysis["identity"],
        "readiness": analysis["readiness"],
        "verdict": analysis["verdict"],
        "provenance": analysis["provenance"],
    }


@app.get("/api/builds")
def get_builds() -> dict[str, Any]:
    return {"builds": builds_mod.list_builds(BUILDS_DIR)}


@app.get("/api/builds/{build_id}")
def get_build(build_id: str) -> dict[str, Any]:
    build = builds_mod.load_build(BUILDS_DIR, build_id)
    if build is None:
        raise HTTPException(status_code=404, detail=f"Build not found: {build_id}")
    return build


@app.post("/api/builds/save")
def post_build_save(body: BuildSave) -> dict[str, Any]:
    spec = state.require_spec()
    analysis = state.analysis()
    reports = (state.last_pipeline or {}).get("reports", [])
    metadata = builds_mod.save_build(
        BUILDS_DIR,
        spec=spec,
        analysis=analysis,
        reports=reports,
        scenario=body.scenario or state.scenario_id,
    )
    return {"build": metadata}


@app.post("/api/compare")
def post_compare(body: CompareRequest) -> dict[str, Any]:
    if body.build_a and body.build_b:
        build_a = builds_mod.load_build(BUILDS_DIR, body.build_a)
        build_b = builds_mod.load_build(BUILDS_DIR, body.build_b)
        if build_a is None or build_b is None:
            raise HTTPException(status_code=404, detail="One or both builds not found.")
        return builds_mod.compare_analyses(
            build_a["analysis"], build_b["analysis"],
            label_a=body.build_a, label_b=body.build_b,
        )

    scenario_id = body.scenario or state.scenario_id
    if not scenario_id:
        raise HTTPException(
            status_code=400,
            detail="Provide a scenario id (or two build ids) to compare.",
        )
    try:
        path_a = catalog_mod.resolve_variant(scenario_id, body.variant_a)
        path_b = catalog_mod.resolve_variant(scenario_id, body.variant_b)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    analysis_a = evaluate(load_spec(path_a), [])
    analysis_b = evaluate(load_spec(path_b), [])
    return builds_mod.compare_analyses(
        analysis_a, analysis_b, label_a=body.variant_a, label_b=body.variant_b
    )


@app.get("/api/reports")
def get_reports() -> dict[str, Any]:
    reports = (state.last_pipeline or {}).get("reports")
    if not reports:
        if OUTPUT_DIR.exists():
            reports = [
                {"file": p.name, "path": str(p), "kind": "report", "title": p.name}
                for p in sorted(OUTPUT_DIR.glob("*.md")) + sorted(OUTPUT_DIR.glob("*.json"))
            ]
        else:
            reports = []
    return {"reports": reports}


@app.get("/api/reports/{filename}")
def get_report_file(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    path = OUTPUT_DIR / safe_name
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail=f"Report not found: {filename}")
    return FileResponse(str(path), filename=safe_name)
