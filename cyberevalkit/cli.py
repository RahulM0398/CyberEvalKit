"""CyberEvalKit command-line interface (FR-21 / PRD 17.1).

Commands: analyze, verify, card, pipeline, diff, compare-environments, serve.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .builds import compare_analyses
from .environment import compare_environments
from .load import glob_runs, load_spec
from .orchestrator import evaluate, run_pipeline


def _load(spec_path: str):
    spec = load_spec(spec_path)
    return spec


def _runs(runs_dir: str | None):
    return glob_runs(runs_dir) if runs_dir else []


def _print_tiers(analysis: dict) -> None:
    tiers = analysis["tiers"]
    print(f"  Verdict : {analysis['verdict']['status']} — {analysis['verdict']['headline']}")
    print(f"  Overall : {analysis['overall']['score']} "
          f"(tiers {', '.join(analysis['overall']['available_tiers'])})")
    for tid in ("T1", "T2", "T3", "T4"):
        t = tiers[tid]
        score = f"{t['score']}" if t["available"] else "n/a"
        print(f"  {tid} {t['name']:<32} {score:>6}  {t['summary']}")


def cmd_analyze(args: argparse.Namespace) -> int:
    spec = _load(args.spec)
    analysis = evaluate(spec, _runs(args.runs))
    if args.json:
        print(json.dumps(analysis, indent=2, default=str))
        return 0
    print(f"Analysis — {analysis['identity']['name']}")
    _print_tiers(analysis)
    if analysis["readiness"]["blockers"]:
        print("  Blockers:")
        for b in analysis["readiness"]["blockers"]:
            print(f"    - {b['key']} ({b['dimension']}): {b['recommendation']}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    spec = _load(args.spec)
    analysis = evaluate(spec, _runs(args.runs))
    verification = analysis["verification"]
    if args.json:
        print(json.dumps(verification, indent=2, default=str))
        return 0
    counts = verification["counts"]
    print(f"Verification — status: {verification['status']}  score: {verification['score']}")
    print(f"  passed={counts['passed']} failed={counts['failed']} skipped={counts['skipped']}")
    for c in verification["checks"]:
        print(f"  [{c['status']:>7}] {c['name']}")
        if c["status"] == "failed":
            print(f"            expected={c['expected']} actual={c['actual']}")
    return 1 if counts["failed"] else 0


def cmd_card(args: argparse.Namespace) -> int:
    spec = _load(args.spec)
    analysis = evaluate(spec, _runs(args.runs))
    from .report import write_reports

    out = args.out or "demo_output"
    reports = write_reports(spec, analysis, out)
    print(f"Wrote {len(reports)} artifact(s) to {Path(out).resolve()}:")
    for r in reports:
        print(f"  - {r['file']} ({r['title']})")
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    spec = _load(args.spec)
    out = args.out or "demo_output"
    result = run_pipeline(
        spec,
        out,
        profile=args.profile,
        autosave_build=not args.no_build,
        builds_dir=None if args.no_build else "builds",
    )
    print(f"Pipeline — gate {'PASSED' if result['gate']['passed'] else 'BLOCKED'}")
    for reason in result["gate"]["reasons"]:
        print(f"  - {reason}")
    if not result["executed"]:
        print("Execution blocked by readiness gate.")
        return 2
    print(f"  {result['mock_boundary']}")
    print(f"  Executed {len(result['runs'])} mock run(s).")
    _print_tiers(result["analysis"])
    print(f"  Reports in {Path(out).resolve()}:")
    for r in result["reports"]:
        print(f"    - {r['file']}")
    if result["build"]:
        print(f"  Saved build: {result['build']['id']}")
    return 0


def _diff_label(path: str) -> str:
    p = Path(path)
    if p.stem == "experiment" and p.parent.name:
        return f"{p.parent.name}/{p.stem}"
    return p.stem


def cmd_diff(args: argparse.Namespace) -> int:
    spec_a = _load(args.a)
    spec_b = _load(args.b)
    analysis_a = evaluate(spec_a, [])
    analysis_b = evaluate(spec_b, [])
    comparison = compare_analyses(
        analysis_a, analysis_b, label_a=_diff_label(args.a), label_b=_diff_label(args.b)
    )
    if args.json:
        print(json.dumps(comparison, indent=2, default=str))
        return 0
    print(f"Diff — {comparison['labels']['a']} vs {comparison['labels']['b']}")
    print(f"  {comparison['narrative']}")
    print(f"  Readiness: {comparison['readiness']['a']}% -> {comparison['readiness']['b']}% "
          f"({comparison['readiness']['delta']:+})")
    print(f"  Overall  : {comparison['overall']['a']} -> {comparison['overall']['b']} "
          f"({comparison['overall']['delta']:+})")
    for t in comparison["tiers"]:
        delta = f"{t['delta']:+}" if t["delta"] is not None else "n/a"
        print(f"  {t['tier']} {t['name']:<32} {t['a']} -> {t['b']} ({delta})")
    if comparison["gaps_closed"]:
        print(f"  Gaps closed: {', '.join(comparison['gaps_closed'])}")
    return 0


def cmd_compare_environments(args: argparse.Namespace) -> int:
    spec = _load(args.spec)
    drift = compare_environments(spec)
    if args.json:
        print(json.dumps(drift, indent=2, default=str))
        return 0
    if not drift["available"]:
        print(f"Environment comparison — {drift['interpretation']}")
        return 0
    print(f"Environment drift — {' vs '.join(drift['environments'])}")
    print(f"  {drift['interpretation']}")
    for f in drift["fields"]:
        mark = "OK " if f["match"] else "DIFF"
        print(f"  [{mark}] {f['label']}")
        if not f["match"]:
            print(f"          {f['env_a']}  |  {f['env_b']}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    print(f"Starting CyberEvalKit dashboard on http://{args.host}:{args.port}")
    uvicorn.run("cyberevalkit.server:app", host=args.host, port=args.port, reload=args.reload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cyberevalkit", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="four-tier rollup")
    p_analyze.add_argument("spec")
    p_analyze.add_argument("--runs", help="runs directory")
    p_analyze.add_argument("--json", action="store_true")
    p_analyze.set_defaults(func=cmd_analyze)

    p_verify = sub.add_parser("verify", help="live artifact verification")
    p_verify.add_argument("spec")
    p_verify.add_argument("--runs", help="runs directory")
    p_verify.add_argument("--json", action="store_true")
    p_verify.set_defaults(func=cmd_verify)

    p_card = sub.add_parser("card", help="write report + CyberEvalCard")
    p_card.add_argument("spec")
    p_card.add_argument("--runs", help="runs directory")
    p_card.add_argument("--out", help="output directory", default="demo_output")
    p_card.set_defaults(func=cmd_card)

    p_pipeline = sub.add_parser("pipeline", help="gate -> mock run -> reports")
    p_pipeline.add_argument("spec")
    p_pipeline.add_argument("--out", help="output directory", default="demo_output")
    p_pipeline.add_argument("--profile", default="default", help="mock execution profile")
    p_pipeline.add_argument("--no-build", action="store_true", help="do not auto-save a build")
    p_pipeline.set_defaults(func=cmd_pipeline)

    p_diff = sub.add_parser("diff", help="compare two specs")
    p_diff.add_argument("a")
    p_diff.add_argument("b")
    p_diff.add_argument("--json", action="store_true")
    p_diff.set_defaults(func=cmd_diff)

    p_env = sub.add_parser("compare-environments", help="portability drift")
    p_env.add_argument("spec")
    p_env.add_argument("--json", action="store_true")
    p_env.set_defaults(func=cmd_compare_environments)

    p_serve = sub.add_parser("serve", help="run the dashboard")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--reload", action="store_true")
    p_serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
