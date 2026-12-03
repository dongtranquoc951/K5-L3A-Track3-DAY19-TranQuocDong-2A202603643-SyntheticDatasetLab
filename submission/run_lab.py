"""All commands run from repository root with: python -X utf8 submission/run_lab.py ..."""
from __future__ import annotations

import argparse
import json
import sys
import unittest
from pathlib import Path

from lab19.environment import DIFFICULTIES, make_task, solve_reference, verify_schedule
from lab19.pipeline import ROOT, audit_run, canonical, filter_run, generate
from lab19.redteam import run_redteam


def main() -> int:
    parser = argparse.ArgumentParser(description="Day 19: verified scheduling dataset")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-check", help="Run offline verifier/pipeline tests and red team")
    sub.add_parser("redteam", help="Save hand-built adversarial-case results")
    demo = sub.add_parser("demo", help="Show a reference-solver example, not model-generated data")
    demo.add_argument("--seed", type=int, default=19)
    demo.add_argument("--difficulty", choices=DIFFICULTIES, default="medium")
    gen = sub.add_parser("generate", help="Call the real local model; save every response")
    gen.add_argument("--run", default="main")
    gen.add_argument("--tasks", type=int, default=20)
    gen.add_argument("--attempts", type=int, default=4)
    gen.add_argument("--seed-start", type=int, default=100)
    gen.add_argument("--difficulty", choices=DIFFICULTIES, default="medium")
    gen.add_argument("--temperature", type=float, default=.8)
    gen.add_argument("--max-tokens", type=int, default=384)
    gen.add_argument("--timeout", type=float, default=120)
    gen.add_argument("--endpoint", default="http://127.0.0.1:8089")
    gen.add_argument("--model", default="day19-qwen-0.5b")
    for name in ("filter", "audit"):
        command = sub.add_parser(name)
        command.add_argument("--run", default="main")
    args = parser.parse_args()
    if args.command == "self-check":
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        redteam = run_redteam(ROOT / "reports" / "redteam.json")
        print(f"Red team: {redteam['matched']}/{redteam['total']} matched; "
              f"false accepts={redteam['false_accepts']}; false rejects={redteam['false_rejects']}")
        return 0 if result.wasSuccessful() and redteam["matched"] == redteam["total"] else 1
    if args.command == "redteam":
        report = run_redteam(ROOT / "reports" / "redteam.json")
        print(canonical({k: v for k, v in report.items() if k not in ("task", "cases")}))
        return 0 if report["matched"] == report["total"] else 1
    if args.command == "demo":
        task = make_task(args.seed, args.difficulty)
        schedule = solve_reference(task)
        print(json.dumps({"source": "reference_solver_not_model_data", "task": task,
                          "schedule": schedule,
                          "verdict": verify_schedule(task, canonical({"schedule": schedule})).to_dict()},
                         indent=2, ensure_ascii=False))
        return 0
    run_dir = (ROOT / "data" / args.run).resolve()
    if not run_dir.is_relative_to((ROOT / "data").resolve()) or run_dir == (ROOT / "data").resolve():
        parser.error("run must name a directory inside submission/data")
    if args.command == "generate":
        stats = generate(run_dir, tasks=args.tasks, attempts=args.attempts,
                         seed_start=args.seed_start, difficulty=args.difficulty,
                         temperature=args.temperature, endpoint=args.endpoint, model=args.model,
                         max_tokens=args.max_tokens, timeout=args.timeout)
    elif args.command == "filter":
        stats = filter_run(run_dir)
    else:
        stats = audit_run(run_dir)
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
