#!/usr/bin/env python3
"""Check a scorecard row against thresholds.json and exit non-zero if any threshold is breached.

    scorecard_gate.py --row ROW_JSON [--thresholds thresholds.json] [--allow-missing]
    scorecard_gate.py --history HISTORY_JSONL [--thresholds thresholds.json] [--allow-missing]

`--row` reads a single JSON scorecard row (the output of `scorecard.py score --format json`).
`--history` reads a JSONL history file and checks the last row.

Reads thresholds from thresholds.json (default: next to this script). A threshold set to null is
skipped, unless thresholds.json lists it under "required": then it FAILs (a release gate that does not
bound that metric is not one); --allow-unset downgrades that to a WARNING. A configured (non-null) threshold whose metric is missing from the row is a FAIL by
default; pass --allow-missing to downgrade those to a WARNING (the gate still reports them and
never prints 'All thresholds passed' when warnings are present).
Exit 0 when all thresholds pass, 1 when at least one is breached or missing, 2 on invalid input.
With --allow-missing, missing-data items become warnings and do not cause exit 1 on their own.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

DEFAULT_THRESHOLDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thresholds.json")


def load_json(path: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"scorecard_gate: cannot read {path}: {exc}", file=sys.stderr)
        sys.exit(2)


def check(row: dict, thresholds: dict, *, allow_missing: bool = False, allow_unset: bool = False) -> list[dict]:
    t = thresholds.get("thresholds", thresholds)
    required = set(thresholds.get("required") or [])
    results = []

    def number(v) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

    def gate(name: str, actual, threshold, direction: str, bounds: tuple[float, float] | None = None):
        if threshold is not None and not number(threshold):
            # NaN, infinity (1e999 in JSON) or a non-number never compares true, so it passed every check
            # (2026-11-14 review, O114-02). It is refused, never passed.
            results.append({"name": name, "status": "FAIL", "actual": actual, "threshold": threshold,
                            "detail": f"invalid threshold {threshold!r}: not a finite number"})
            return
        if threshold is None:
            if name in required:
                # A required gate with no number is not a pass: the release would be unbounded on this metric.
                results.append({"name": name, "status": "WARNING" if allow_unset else "FAIL", "actual": actual,
                                "threshold": threshold,
                                "detail": "required threshold not set" + (" (--allow-unset)" if allow_unset else
                                                                          "; set it in thresholds.json")})
            else:
                results.append({"name": name, "status": "skipped", "actual": actual, "threshold": threshold})
            return
        if actual is None:
            if allow_missing:
                results.append({"name": name, "status": "WARNING", "actual": actual, "threshold": threshold,
                                "detail": "metric missing from row (--allow-missing)"})
            else:
                results.append({"name": name, "status": "FAIL", "actual": actual, "threshold": threshold,
                                "detail": "metric missing from row"})
            return
        if not number(actual) or (bounds and not bounds[0] <= actual <= bounds[1]):
            results.append({"name": name, "status": "FAIL", "actual": actual, "threshold": threshold,
                            "detail": f"invalid value {actual!r}: not a finite number"
                                      + (f" in [{bounds[0]}, {bounds[1]}]" if bounds else "")})
            return
        if direction == "min" and actual < threshold:
            results.append({"name": name, "status": "FAIL", "actual": actual, "threshold": threshold,
                            "detail": f"{actual} < {threshold}"})
        elif direction == "max" and actual > threshold:
            results.append({"name": name, "status": "FAIL", "actual": actual, "threshold": threshold,
                            "detail": f"{actual} > {threshold}"})
        else:
            results.append({"name": name, "status": "pass", "actual": actual, "threshold": threshold})

    gate("precision_min", row.get("precision"), t.get("precision_min"), "min", (0.0, 1.0))

    gold = row.get("gold") or {}
    gate("recall_min", gold.get("recall"), t.get("recall_min"), "min", (0.0, 1.0))

    gate("not_real_max", row.get("not_real"), t.get("not_real_max"), "max")

    cost = row.get("cost") or {}
    gate("cost_per_verified_lead_max", cost.get("cost_per_verified_lead"),
         t.get("cost_per_verified_lead_max"), "max")

    gate("duplicate_clusters_max", row.get("duplicate_clusters"),
         t.get("duplicate_clusters_max"), "max")

    return results


def report(results: list[dict], status_label: str) -> str:
    lines = [f"Scorecard gate ({status_label}):", ""]
    for r in results:
        mark = {"pass": "PASS", "FAIL": "FAIL", "skipped": "SKIP", "WARNING": "WARN"}[r["status"]]
        detail = f"  ({r.get('detail', '')})" if r.get("detail") else ""
        lines.append(f"  [{mark}] {r['name']}: actual={r['actual']} threshold={r['threshold']}{detail}")
    failed = [r for r in results if r["status"] == "FAIL"]
    warned = [r for r in results if r["status"] == "WARNING"]
    lines.append("")
    if failed:
        lines.append(f"{len(failed)} threshold(s) breached.")
    elif warned:
        lines.append(f"{len(warned)} threshold(s) could not be checked (missing data or a required threshold unset).")
    else:
        lines.append("All thresholds passed.")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--row", help="path to a single JSON scorecard row")
    group.add_argument("--history", help="path to a JSONL history file (checks the last row)")
    ap.add_argument("--thresholds", default=DEFAULT_THRESHOLDS, help="path to thresholds.json")
    ap.add_argument("--allow-missing", action="store_true",
                    help="downgrade missing-data failures to warnings instead of failing the gate")
    ap.add_argument("--allow-unset", action="store_true",
                    help="downgrade a required threshold that is still null to a warning (explain it in the PR)")
    a = ap.parse_args(argv)

    thr = load_json(a.thresholds)
    if not isinstance(thr, dict):
        print("scorecard_gate: thresholds file must be a JSON object", file=sys.stderr)
        return 2

    if a.row:
        row = load_json(a.row)
        if not isinstance(row, dict):
            print("scorecard_gate: --row must be a JSON object", file=sys.stderr)
            return 2
    else:
        try:
            text = Path(a.history).read_text(encoding="utf-8")
            lines = [json.loads(l) for l in text.splitlines() if l.strip()]
        except (OSError, ValueError) as exc:
            print(f"scorecard_gate: cannot parse history: {exc}", file=sys.stderr)
            return 2
        if not lines:
            print("scorecard_gate: history file is empty", file=sys.stderr)
            return 2
        row = lines[-1]

    status_label = thr.get("status", "unknown")
    results = check(row, thr, allow_missing=a.allow_missing, allow_unset=a.allow_unset)
    print(report(results, status_label))

    return 1 if any(r["status"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
