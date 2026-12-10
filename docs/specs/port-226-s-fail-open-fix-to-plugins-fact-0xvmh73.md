# Port #226's fail-open fix to plugins/factory/evals/run-all.sh

## Problem

`plugins/factory/evals/run-all.sh` is the person-run script that produces the factory's release evidence (the
summary table of eval scores). Its per-case loop (lines 26-34) sends `claude plugin eval` output to a log and
prints `exit $?` without keeping the status. The script then runs a trailing Python table printer and exits with
*that* printer's status, which is 0. A case whose evaluator failed (auth error, crash, cost cap) or whose JSON
result is incomplete (a missing arm or run, an unscored run, a run with an `error`) still gives exit 0, so a broken
run looks like a pass to whoever reads the exit code. Inspector's sibling script had the same bug and #226 fixed it
(`plugins/inspector/evals/run-all.sh:23-36,61-64`). The factory copy was left behind:
`docs/inspector/2026-12-10-case.md`, lead 1, lines 120-130.

**Broken invariant** (CLAUDE.md "Fixing a bug" 1): the script's exit status is meant to say whether every
requested case ran to completion. Today it only says whether the summary printer crashed.

## Scope

Make the factory's `run-all.sh` fail closed in the same way as inspector's:

- delete a stale `out-<id>.json` before each case runs;
- store the evaluator's status (`rc=0` … `|| rc=$?`) and print it;
- set `failed=1` when `rc` is nonzero, or when the shared completeness checker reports the case's JSON
  incomplete;
- after the summary table, if anything failed, print a `FAILED:` line to stderr and `exit 1`.

Add stub-`claude` regression tests to a suite that CI runs, and add a factory changelog fragment.

### Out of scope

- `plugins/inspector/evals/run-all.sh` and `plugins/inspector/evals/run-with-router.sh`: no change.
- `plugins/inspector/evals/check_eval_output.py`: no behaviour change. Factory reuses it as it is (see Design).
- The factory summary table's columns and format (`aggregates`: WITH, W/OUT, delta, pass). They stay as they are.
- CI wiring: no workflow edits. That includes `regression-evals.yml`'s own inline factory loop (see Code map,
  copies) and `inspector.yml`'s `paths:` filter.
- The other options (`ALLOW_TOOLS`, `KEEP_TEMP`, `MODEL`, `THRESHOLD`, cost, the `PATH` export) stay as they are.

## Design

### Why no new checker is needed

Factory and inspector both run the same CLI, `claude plugin eval … --json`, so the output shape is the same:
`{costUsd, cases: [{name, arms: {with: [run…], without: [run…]}, aggregates: {...}}]}`. Each run has `score`,
`graders[{name, passed}]` and an optional `error`. Inspector's table reads `arms` and factory's reads
`aggregates`, but both read the same file. `--threshold` changes pass/fail grading, not the shape. So
`check_eval_output.py` works for factory unchanged, with `--case-prefix "$id" --arms "$ABLATION" --runs "$RUNS"`.
It already maps `with-without` to `("with","without")` and `none` to `("with",)`.

**Reuse by path, no copy.** Factory's script calls the inspector checker in place, at
`plugins/inspector/evals/check_eval_output.py`. It finds the checker from the script's own directory (the script
has already done `cd plugins/factory`), so the path is `../inspector/evals/check_eval_output.py`. Hold it in a
variable such as `CHECK="../inspector/evals/check_eval_output.py"`, set once near `OUT=`.

A second copy in `plugins/factory/evals/` would be one more hand-kept copy. That is the kind of bug this lead is
about, and it would also need a new required-copy entry and test. This script runs only from a repository checkout
(it already assumes `plugins/factory` and writes `evals/results`), so a cross-plugin path is fine.

**If the checker is missing**, `python3` exits 2 ("can't open file"). The `|| failed=1` guard counts that as a
failure, so a missing checker fails closed and is never treated as a pass.

### Changes to `plugins/factory/evals/run-all.sh`

Mirror `plugins/inspector/evals/run-all.sh:23-37` and `:61-64` in shape:

1. Put `failed=0` before the `for id` loop (now line 26).
2. As the first thing in the loop body, after `echo "=== $id"`: `rm -f "$OUT/out-${id}.json"`, with inspector's
   comment about stale results.
3. `rc=0`, then the existing `claude plugin eval …` command with its argument list unchanged, ending
   `> "$OUT/log-${id}.txt" 2>&1 || rc=$?`.
4. `echo "exit $rc  (log: $OUT/log-${id}.txt)"`, then `[ "$rc" -eq 0 ] || failed=1`.
5. `python3 "$CHECK" --json "$OUT/out-${id}.json" --case-prefix "$id" --arms "$ABLATION" --runs "$RUNS" || failed=1`.
   The checker prints its `INCOMPLETE …` lines to stdout, where the person running the script sees them.
6. Leave the heredoc summary printer (lines 36-55) as it is. Its `no-json` and `bad-json` rows still show.
7. After `PYEOF`: `if [ "$failed" -ne 0 ]; then echo "FAILED: at least one case failed or is incomplete; the
   table above is not release evidence." >&2; exit 1; fi`. Use the same wording as inspector.

`set -u` stays, and no `set -e` is added: one failed case must not stop the loop or the table. Only the final exit
reflects the failure.

### Failure modes

| situation | before | after |
|---|---|---|
| evaluator exits nonzero for one case | exit 0 | `exit 1` printed for that case; script exits 1; `FAILED:` on stderr |
| evaluator exits 0, JSON missing | exit 0 (`no-json` row) | checker: `INCOMPLETE … no result file`; exit 1 |
| evaluator exits 0, JSON unreadable | exit 0 (`bad-json` row) | checker: `unreadable`; exit 1 |
| exit 0, a requested arm or run missing, no score, no graders, run `error` | exit 0 | checker lists it; exit 1 |
| stale `out-<id>.json` from an earlier run, evaluator fails before writing | stale row looks like a pass, exit 0 | file deleted first; `no result file`; exit 1 |
| `ABLATION=none` | n/a | checker expects only arm `with` |
| `ALLOW_TOOLS=none` on spec-* cases (graders throw, per RUN-1-NOTES) | exit 0 | runs carry `error`; exit 1, which is correct |
| checker file missing | n/a | python exits 2; counted as a failure; exit 1 |
| all cases exit 0 and complete | exit 0 | exit 0, same table |

### Tests

New pytest module **`plugins/inspector/tests/test_factory_run_all.py`**. It goes in inspector's suite, which
`inspector.yml` runs on Linux, macOS and Windows (CLAUDE.md "Fixing a bug" 5). It belongs there because the factory
script now depends on the checker that lives in `plugins/inspector/evals`. Factory's own suite (`claude plugin
test`, TypeScript) has no bash-script harness. Model the module on
`plugins/inspector/tests/test_review_2026_12_01.py:95-151`:

- A `FAKE_CLAUDE` stub: a python script named `claude`, put first on `PATH`. It reads `--json`, `--runs`,
  `--ablation` and `--case` from its argv, and its behaviour is set per case id through an env var (for example
  `FAKE_PLAN='{"case-a": "ok", "case-b": "fail"}'`):
  - `ok` writes complete JSON. The run shape is the same as inspector's stub, plus an `aggregates` dict so the
    factory table has data.
  - `fail` exits 1 with nothing written.
  - `partial` exits 0 with one arm only.
  - `error` exits 0 with one run carrying `"error": "auth"`.
  - `noscore` exits 0 with `score: null`.

  The stub takes the case id from `--case` with the trailing `*` removed.
- A tmp tree copied from the repository: `<tmp>/plugins/factory/evals/run-all.sh` plus two case dirs, each with a
  `case.yaml`, and `<tmp>/plugins/inspector/evals/check_eval_output.py`. Use the real files, copied with
  `shutil.copy`, so the test runs today's script.
- Run the script with `bash <tmp>/plugins/factory/evals/run-all.sh case-a case-b` and `RUNS=2`. The script prepends
  `$HOME/.local/bin` to `PATH`, so set `HOME` to the tmp dir, so that a real `claude` installed there cannot
  shadow the stub.
- Mark the tests POSIX-only, like `POSIX` in the model module: they need bash.

The table of cases, each with its reason:

| plan | expected rc | why chosen |
|---|---|---|
| both `ok` | 0 | a clean run is unchanged (AC 3) |
| `case-b: fail` | 1, `FAILED` on stderr, `exit 1` in stdout | the reported bug (AC 1) |
| `case-a: fail`, `case-b: ok` | 1 | a failure in an earlier case is not overwritten by a later success: the flag is sticky, not the last rc |
| `case-b: partial` | 1 | evaluator exits 0 but an arm is missing (AC 2) |
| `case-b: error` | 1 | run with `error` (AC 2) |
| `case-b: noscore` | 1 | unscored run (AC 2) |
| both `ok` with `ABLATION=none`, stub writes `with` only | 0 | another setting of the same input: the arm set follows `ABLATION` |
| stale complete `out-case-a.json` present, `case-a: fail` | 1, `no result file` in stdout | a stale result must not pass |
| `inspector/evals/check_eval_output.py` absent from the tmp tree, all `ok` | 1 | a missing checker fails closed |

Show the regression tests failing on the unfixed script before the fix, in the PR (CLAUDE.md "Fixing a bug" 2). On
the old script every rc=1 row exits 0.

### Changelog

Add `plugins/factory/changelog.d/<branch>.md` with one `- Fixed: …` line, named as `tools/fragments.py` expects
(CLAUDE.md, "A file per PR"). Don't edit `plugins/factory/CHANGELOG.md` directly.

## Acceptance criteria

1. With a stub `claude` on `PATH` that exits 1 for one case id, `bash plugins/factory/evals/run-all.sh <ids>`
   exits nonzero (1), prints `exit 1` for that case and `FAILED:` on stderr. On the current script the same run
   exits 0: the test fails first.
2. With every case exiting 0 but one case's JSON incomplete per `check_eval_output.py` (a missing arm, fewer runs
   than `RUNS`, no numeric score, no graders, or a run with `error`), the script exits 1, and the checker's
   `INCOMPLETE` line for that case is in stdout. The test covers at least `partial`, `error` and `noscore`.
3. A clean run (all cases exit 0, all outputs complete) exits 0 and prints the summary table with the same header
   (`case WITH W/OUT delta pass`) as before.
4. A failing case followed by a passing case still exits 1.
5. A stale `evals/results/out-<id>.json` from an earlier run is deleted before that case runs. If the evaluator
   then fails, the checker reports `no result file` and the script exits 1.
6. `ABLATION=none` with complete `with`-only results exits 0.
7. If `plugins/inspector/evals/check_eval_output.py` is missing, the script exits 1.
8. `git diff origin/main -- plugins/inspector/evals/` is empty: inspector's `run-all.sh`, `run-with-router.sh` and
   `check_eval_output.py` are unchanged.
9. The new tests are in `plugins/inspector/tests/` and pass with `python -m pytest plugins/inspector/tests -q`. The
   rest of that suite still passes.
10. `plugins/factory/changelog.d/<branch>.md` exists, and `python3 tools/fragments.py check --base origin/main
    --head HEAD` passes.

## Open questions

- **`inspector.yml` path filter.** Its `paths:` list does not include `plugins/factory/evals/**`. A later PR that
  touches only factory's `run-all.sh` would not trigger the new tests. This PR does trigger them, because it adds a
  file under `plugins/inspector/tests`. CI wiring is out of scope, so this PR assumes no workflow change. The gap
  goes in `docs/open-items.md` or the PR description as a follow-up; adding a line there is fine and in scope.
- **The inline loop in `regression-evals.yml:101-117`.** It uses `if ! claude … | tee` with no `pipefail` and no
  completeness check, so it is probably fail-open as well. It is out of scope (CI wiring). Name it in the PR as a
  further lead; don't fix it here.

## Code map

Files changed or created:
- `plugins/factory/evals/run-all.sh` (**change**): the bug.
  - `:9` `set -u` (no `-e`; keep it).
  - `:10` prepends `$HOME/.local/bin` to `PATH`, which is why the tests set `HOME`.
  - `:11` `cd "$(dirname "$0")/.."`, so cwd is `plugins/factory`.
  - `:12-16` `RUNS` (default 1), `MAX_COST`, `ABLATION` (default with-without), `THRESHOLD`, `OUT=evals/results`.
  - `:17-22` the `TOOL_ARGS`, `KEEP_ARGS` and `MODEL_ARGS` arrays.
  - `:24` `IDS`: from argv, or every `evals/*/case.yaml`.
  - `:26-34` the fail-open loop. `:33` `echo "exit $?"` is the line that drops the status.
  - `:36-55` the heredoc summary printer (`aggregates`, `no-json`, `bad-json`). It is the last command, so its
    status becomes the script's.
- `plugins/inspector/tests/test_factory_run_all.py` (**create**): the stub-`claude` regression table. It goes in a
  CI-run suite (`inspector.yml:25`).
- `plugins/factory/changelog.d/<branch>.md` (**create**): the changelog fragment that CLAUDE.md and
  `hygiene.yml` require.

Files the change depends on (read only, no change):
- `plugins/inspector/evals/run-all.sh`: the reference shape.
  - `:23` `failed=0`; `:26` `rm -f` of the stale result; `:27-31` `rc=0` … `|| rc=$?`; `:32-33` echo and flag;
    `:35-36` the checker call; `:61-64` the `FAILED` message and `exit 1`.
- `plugins/inspector/evals/check_eval_output.py`: the shared checker, reused unchanged.
  - `:21` `ABLATION_ARMS`.
  - `:28-79` `problems(data, *, prefixes=None, names=None, arms=("with",), runs=1) -> list[str]`.
  - `:82-109` `main`. CLI: `--json PATH (--case-prefix ID | --case NAME)… [--arms with-without|none|a,b]
    [--runs N]`. Exit 0 when complete, 1 when incomplete or missing or unreadable (with `INCOMPLETE <path>: …`
    lines on stdout), 2 on bad usage.
- `plugins/inspector/tests/test_review_2026_12_01.py`: the model for the test.
  - `:28` the `POSIX` skip marker; `:63-71` the `_result` builder; `:95-109` the `FAKE_CLAUDE` stub.
  - `:112-118` `_fake_path` (puts the stub on `PATH`); `:121-130` `_plugin_copy` (the tmp tree).
  - `:133-151` the inspector run-all tests: ok/fail/partial and the stale result.
- `.github/workflows/inspector.yml:5-7,25`: the path filter, and where the inspector suite runs (also on macOS,
  `:56`, and Windows, `:75`; POSIX-marked tests skip on Windows).
- `tools/fragments.py:1-15,109-130`: the fragment naming and `check`.
- `docs/inspector/2026-12-10-case.md:120-130`: lead 1, the source of this request.

Copies of this logic (a per-case `claude plugin eval` loop plus a summary):

| copy | status | scope |
|---|---|---|
| `plugins/inspector/evals/run-all.sh:23-64` | already fixed by #226 | out (no change) |
| `plugins/inspector/evals/run-with-router.sh` (`:35` checker call) | already fixed by #226 | out (no change) |
| `plugins/factory/evals/run-all.sh:26-55` | fail-open | **in** |
| `.github/workflows/regression-evals.yml:101-117` (factory) and `:48-63` (inspector), with inline summary printers at `:121-140` | inline loops in CI with `\| tee`, no pipefail and no completeness check | out (CI wiring): name it as a lead in the PR |
| `plugins/factory/evals/run-offline.sh` | grep finds no `plugin eval` and no `exit` in it; it is a different (offline) runner | out |

Commands:
```
python -m pytest plugins/inspector/tests/test_factory_run_all.py -q
python -m pytest plugins/inspector/tests -q
git diff origin/main --stat -- plugins/inspector/evals
python3 tools/fragments.py check --base origin/main --head HEAD
```
To show the tests failing first: run the new test module against the unfixed `plugins/factory/evals/run-all.sh`
(commit the test before the fix, or use `git stash push -u -m <tag>` on the script only). The rc=1 rows fail and
report exit 0.
