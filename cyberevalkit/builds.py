"""Builds: immutable on-disk snapshots + tier-by-tier compare (PRD 5.7).

A build is a frozen snapshot of one pipeline result (spec, analysis,
verification, reports). Compare produces a tier-by-tier delta plus the
incomplete -> complete "gaps closed" story. No database.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any


def _build_id(analysis: dict[str, Any]) -> str:
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%S")
    seed = json.dumps(analysis.get("identity", {}), sort_keys=True, default=str)
    short = hashlib.sha256((stamp + seed).encode("utf-8")).hexdigest()[:8]
    return f"build-{stamp}-{short}"


def save_build(
    builds_dir: str | Path,
    *,
    spec: dict[str, Any],
    analysis: dict[str, Any],
    reports: list[dict[str, Any]] | None = None,
    scenario: str | None = None,
) -> dict[str, Any]:
    """Persist an immutable snapshot and return its metadata."""
    builds_dir = Path(builds_dir)
    build_id = _build_id(analysis)
    build_dir = builds_dir / build_id
    (build_dir / "reports").mkdir(parents=True, exist_ok=True)

    identity = analysis.get("identity", {})
    metadata = {
        "id": build_id,
        "created": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "scenario": scenario,
        "experiment": identity.get("name"),
        "overall": analysis["overall"]["score"],
        "verdict": analysis["verdict"]["status"],
        "readiness": analysis["readiness"]["score"],
        "tiers": {tid: t["score"] for tid, t in analysis["tiers"].items()},
        "t4_available": analysis["tiers"]["T4"]["available"],
    }

    snapshot = {
        "metadata": metadata,
        "spec": {k: v for k, v in spec.items() if k != "_meta"},
        "analysis": analysis,
        "reports": reports or [],
    }

    (build_dir / "build.json").write_text(
        json.dumps(snapshot, indent=2, sort_keys=True, default=str), encoding="utf-8"
    )
    (build_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True, default=str), encoding="utf-8"
    )

    for report in reports or []:
        src = Path(report.get("path", ""))
        if src.exists():
            shutil.copy2(src, build_dir / "reports" / src.name)

    return metadata


def list_builds(builds_dir: str | Path) -> list[dict[str, Any]]:
    builds_dir = Path(builds_dir)
    if not builds_dir.exists():
        return []
    builds: list[dict[str, Any]] = []
    for meta_file in builds_dir.glob("*/metadata.json"):
        try:
            builds.append(json.loads(meta_file.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    builds.sort(key=lambda b: b.get("created", ""), reverse=True)
    return builds


def load_build(builds_dir: str | Path, build_id: str) -> dict[str, Any] | None:
    build_file = Path(builds_dir) / build_id / "build.json"
    if not build_file.exists():
        return None
    return json.loads(build_file.read_text(encoding="utf-8"))


def _missing_fields(analysis: dict[str, Any]) -> set[str]:
    return {b["key"] for b in analysis["readiness"]["blockers"]}


def compare_analyses(
    analysis_a: dict[str, Any],
    analysis_b: dict[str, Any],
    *,
    label_a: str = "A",
    label_b: str = "B",
) -> dict[str, Any]:
    """Tier-by-tier delta + gaps-closed story between two analyses."""
    tier_rows: list[dict[str, Any]] = []
    for tid in ("T1", "T2", "T3", "T4"):
        ta = analysis_a["tiers"][tid]
        tb = analysis_b["tiers"][tid]
        delta = None
        if ta["available"] and tb["available"]:
            delta = round(tb["score"] - ta["score"], 1)
        tier_rows.append(
            {
                "tier": tid,
                "name": ta["name"],
                "a": ta["score"] if ta["available"] else None,
                "b": tb["score"] if tb["available"] else None,
                "delta": delta,
                "a_available": ta["available"],
                "b_available": tb["available"],
            }
        )

    missing_a = _missing_fields(analysis_a)
    missing_b = _missing_fields(analysis_b)
    gaps_closed = sorted(missing_a - missing_b)
    gaps_opened = sorted(missing_b - missing_a)

    overall_a = analysis_a["overall"]["score"]
    overall_b = analysis_b["overall"]["score"]
    readiness_a = analysis_a["readiness"]["score"]
    readiness_b = analysis_b["readiness"]["score"]

    if gaps_closed and not gaps_opened:
        narrative = (
            f"Moving from {label_a} to {label_b} closes {len(gaps_closed)} reproducibility gap(s) "
            f"and lifts readiness {readiness_a}% -> {readiness_b}% and the instrument score "
            f"{overall_a} -> {overall_b}."
        )
    elif gaps_closed and gaps_opened:
        narrative = (
            f"{label_b} closes {len(gaps_closed)} gap(s) but opens {len(gaps_opened)} new one(s); "
            f"readiness {readiness_a}% -> {readiness_b}%."
        )
    elif gaps_opened:
        narrative = (
            f"{label_b} regresses: {len(gaps_opened)} gap(s) opened; readiness "
            f"{readiness_a}% -> {readiness_b}%."
        )
    else:
        narrative = (
            f"No reproducibility-field changes between {label_a} and {label_b}; instrument score "
            f"{overall_a} -> {overall_b}."
        )

    return {
        "labels": {"a": label_a, "b": label_b},
        "overall": {"a": overall_a, "b": overall_b, "delta": round(overall_b - overall_a, 1)},
        "readiness": {"a": readiness_a, "b": readiness_b, "delta": round(readiness_b - readiness_a, 1)},
        "verdict": {"a": analysis_a["verdict"]["status"], "b": analysis_b["verdict"]["status"]},
        "tiers": tier_rows,
        "gaps_closed": gaps_closed,
        "gaps_opened": gaps_opened,
        "narrative": narrative,
    }
