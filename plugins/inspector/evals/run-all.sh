#!/usr/bin/env bash
# Runs every inspector eval case ONE AT A TIME (per-case --case '<id>*'), then prints a summary table.
# Paid: each case makes model calls (with-plugin arm + no-plugin arm unless ABLATION=none).
# Linux or macOS; the cases grant Bash (the skill needs git), so the sandbox needs bubblewrap and
# socat on Linux (apt install bubblewrap socat). Auth comes from your environment; this script
# never reads or prints it.
#
#   evals/run-all.sh                       all cases
#   evals/run-all.sh backtest-01           only cases whose id starts with these
#   RUNS=3 MAX_COST=3 ABLATION=none MODEL=<model> KEEP_TEMP=1 evals/run-all.sh
set -u
cd "$(dirname "$0")/.."                      # plugins/inspector
RUNS="${RUNS:-2}"
MAX_COST="${MAX_COST:-3}"                    # USD per case (both arms together)
ABLATION="${ABLATION:-with-without}"
JOBS="${JOBS:-4}"
OUT="evals/results"; mkdir -p "$OUT"
KEEP_ARGS=(); [ "${KEEP_TEMP:-}" = 1 ] && KEEP_ARGS=(--keep-temp)
MODEL_ARGS=(); [ -n "${MODEL:-}" ] && MODEL_ARGS=(--model "$MODEL")

if [ "$#" -gt 0 ]; then IDS=("$@"); else IDS=(); for d in evals/*/case.yaml; do IDS+=("$(basename "$(dirname "$d")")"); done; fi

failed=0
for id in "${IDS[@]}"; do
  echo "=== $id"
  rm -f "$OUT/out-${id}.json"               # a stale result from an earlier run must never pass for this one
  rc=0
  claude plugin eval . --case "${id}*" --runs "$RUNS" -j "$JOBS" --max-cost-usd "$MAX_COST" \
    --ablation "$ABLATION" --scaffold --no-publish --trust-plugin \
    "${MODEL_ARGS[@]}" --json "$OUT/out-${id}.json" --allow-tools Bash Write Agent "${KEEP_ARGS[@]}" \
    > "$OUT/log-${id}.txt" 2>&1 || rc=$?
  echo "exit $rc  (log: $OUT/log-${id}.txt)"
  [ "$rc" -eq 0 ] || failed=1
  # Exit 0 is not enough: the result must hold every requested arm and run, each scored and graded.
  python3 evals/check_eval_output.py --json "$OUT/out-${id}.json" --case-prefix "$id" \
    --arms "$ABLATION" --runs "$RUNS" || failed=1
done

python3 - "$OUT" "${IDS[@]}" <<'PYEOF'
import json, os, sys
out, ids = sys.argv[1], sys.argv[2:]
print("\n%-34s %-6s %6s %6s %6s %8s" % ("case", "arm", "mean", "min", "max", "cost"))
tot = 0.0
for i in ids:
    p = os.path.join(out, "out-%s.json" % i)
    if not os.path.exists(p):
        print("%-34s no-json" % i); continue
    try:
        d = json.load(open(p))
    except ValueError:
        print("%-34s unreadable-json" % i); continue
    tot += d.get("costUsd", 0) or 0
    for c in d.get("cases", []):
        for arm, runs in c.get("arms", {}).items():
            s = [r["score"] for r in runs if isinstance(r, dict) and isinstance(r.get("score"), (int, float))]
            if s:
                print("%-34s %-6s %6.2f %6.2f %6.2f %8.2f" % (c["name"][:34], arm, sum(s) / len(s), min(s), max(s),
                                                       sum(r.get("costUsd", 0) or 0 for r in runs if isinstance(r, dict))))
print("total cost: $%.2f" % tot)
PYEOF
if [ "$failed" -ne 0 ]; then
  echo "FAILED: at least one case failed or is incomplete; the table above is not release evidence." >&2
  exit 1
fi
