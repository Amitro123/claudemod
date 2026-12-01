#!/usr/bin/env python3
"""Check that a `claude plugin eval --json` result is complete before anyone reads it as evidence. Stdlib only.

    python3 evals/check_eval_output.py --json OUT.json (--case-prefix ID | --case NAME ...) \
        [--arms with,without] [--runs N]

Fails (exit 1) when the file is missing or not JSON, when no case matches, when an expected case is absent,
when a case lacks an expected arm, when an arm has fewer runs than asked, or when a run has no numeric score,
no graders, a grader without a boolean `passed`, or an `error`. Exit 2 is a wrong invocation. The runners
(run-all.sh, run-with-router.sh) call it after each evaluator run: a run that did not finish is never a row
in the summary table that looks like a result.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

ABLATION_ARMS = {"with-without": ("with", "without"), "none": ("with",)}


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def problems(data, *, prefixes: list[str] | None = None, names: list[str] | None = None,
             arms: tuple[str, ...] = ("with",), runs: int = 1) -> list[str]:
    """Everything that makes `data` an incomplete or malformed result; empty when it is complete."""
    if not isinstance(data, dict):
        return ["result is not a JSON object"]
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        return ["result has no cases"]
    out: list[str] = []
    seen: list[str] = []
    for i, c in enumerate(cases):
        if not isinstance(c, dict) or not isinstance(c.get("name"), str):
            out.append(f"cases[{i}]: not an object with a name")
            continue
        name = c["name"]
        seen.append(name)
        if prefixes and not any(name.startswith(p) for p in prefixes):
            out.append(f"{name}: not one of the requested cases ({', '.join(prefixes)}*)")
        got = c.get("arms")
        if not isinstance(got, dict):
            out.append(f"{name}: no arms")
            continue
        for arm in arms:
            rs = got.get(arm)
            if not isinstance(rs, list):
                out.append(f"{name}: arm {arm!r} missing")
                continue
            if len(rs) < runs:
                out.append(f"{name}/{arm}: {len(rs)} of {runs} runs")
            for k, r in enumerate(rs):
                w = f"{name}/{arm}[{k}]"
                if not isinstance(r, dict):
                    out.append(f"{w}: not an object")
                    continue
                if r.get("error"):
                    out.append(f"{w}: error: {str(r['error'])[:200]}")
                if not _number(r.get("score")):
                    out.append(f"{w}: no numeric score")
                g = r.get("graders")
                if not isinstance(g, list) or not g:
                    out.append(f"{w}: no graders")
                elif not all(isinstance(x, dict) and isinstance(x.get("name"), str) and isinstance(x.get("passed"), bool)
                             for x in g):
                    out.append(f"{w}: a grader without a name or a boolean passed")
    for n in names or []:
        if n not in seen:
            out.append(f"{n}: expected case missing")
    if prefixes:
        for p in prefixes:
            if not any(s.startswith(p) for s in seen):
                out.append(f"{p}*: no case ran")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", required=True)
    ap.add_argument("--case-prefix", action="append", default=[])
    ap.add_argument("--case", action="append", default=[], help="an exact case name that must be present")
    ap.add_argument("--arms", default="with,without", help="comma-separated, or an --ablation value (with-without, none)")
    ap.add_argument("--runs", type=int, default=1)
    a = ap.parse_args(argv)
    if not a.case_prefix and not a.case:
        print("check_eval_output.py: give --case-prefix or --case", file=sys.stderr)
        return 2
    if a.runs < 1:
        print("check_eval_output.py: --runs must be at least 1", file=sys.stderr)
        return 2
    arms = ABLATION_ARMS.get(a.arms) or tuple(x for x in a.arms.split(",") if x)
    if not os.path.exists(a.json):
        print(f"INCOMPLETE {a.json}: no result file (the evaluator did not finish)")
        return 1
    try:
        with open(a.json, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        print(f"INCOMPLETE {a.json}: unreadable ({e})")
        return 1
    bad = problems(data, prefixes=a.case_prefix or None, names=a.case or None, arms=arms, runs=a.runs)
    for b in bad:
        print(f"INCOMPLETE {a.json}: {b}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
