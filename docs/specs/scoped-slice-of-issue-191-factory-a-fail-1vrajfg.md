# Checks step: recognize failures the builder can't fix (slice of #191)

## Problem

When a check fails, `runChecks` (plugins/factory/hooks/register.tsx) sends it to the builder for a fix pass,
up to `MAX_CHECK_ROUNDS` (2), and only then stops at needs-human. Some failures are not the change's and not
the builder's to fix: a pytest collection error from a package that isn't installed, `No module named X` for an
outside package, a tool a script calls that isn't on this machine (`sh: 1: jest: not found`), `claude plugin
test` on a plugin with no hooks module. The builder can't win those rounds; it burns a pass (tokens, minutes)
and sometimes "fixes" the test instead. The person who runs the factory waits for a block that was certain from
the first red run, and the record doesn't say why.

## Scope

This change, in the checks step only:

1. Classifies each failing check's output as **environment/detection** (pytest exit 2 collection error, `No
   module named X` for a package outside the project, a missing tool the `isMissing` path doesn't already catch,
   `no hooks module to load`), with a guard so a failure the branch caused stays an ordinary failure.
2. Drops such a check from the builder's list for this run, marks it on the check, records the reason in the
   run's record and in `checksNote` (the way the `baseFailed` line is today), and counts it in the run's stats.
3. Lets the builder say, for a check it was sent, that it can't fix it (a `CANNOT FIX:` line). A check the
   builder claimed, still failing the same way, is not sent to it again: the run stops at needs-human with the
   claim recorded.
4. Leaves an ordinary failure exactly as today: sent to the builder, bounded by `MAX_CHECK_ROUNDS`.

### Out of scope

- Agent-step (spec-writer, reviewers, approver) auto-restart.
- gh retry with backoff.
- Flaky test reruns.
- Timeout classification (healthy vs hung), splitting or killing a slow check: the `timedOut` branch stays as is.
- Per-step or per-run wall-clock budgets.
- The checks run again on the latest base before the PR (`merging`, register.tsx:~1430-1450): unchanged. An
  environment-dropped check that still fails there blocks the merge as today (conservative).
- The person's Retry of a builder block (register.tsx:1736, 1742) still hands the builder every red check.
- The pane glyph in art.ts (`✗` stays for a dropped check).
- pytest's other exit codes (3 internal error, 4 usage error): not classified in this slice.

## Design

### 1. The classifier (pure, flow.ts)

```ts
// What a failing check's output says when the failure is the machine's or detection's, not the change's.
// null: an ordinary failure (or the guard holds it for the builder).
export function envFailure(
  c: { argv: string[]; exitCode: number; said: string },
  ctx: { own: string[]; changed: string[] },
): string | null
```

- `said` is the check's full `stdout + '\n' + stderr` (not the 30-line tail: a collection error's cause can be
  higher up).
- `own`: the project's own top-level names: the worktree root's entries and `src/`'s entries, with a `.py`
  extension stripped (`mypkg`, `mypkg.py` -> `mypkg`).
- `changed`: the paths the branch changed since the base (`git diff --name-only -z <base> HEAD`).

Rules, in order; the first that matches gives the reason (a short phrase, used verbatim in notes):

| # | Shape | Matches when | Reason |
|---|-------|--------------|--------|
| 1 | Outside module | `said` has `No module named '?X'?` (ModuleNotFoundError or python's `-m` form) where X's first dotted segment is not `pytest` (handled by the existing isMissing path), not in `own`, and not a segment (dir or file stem) of any `changed` path | `` `X` is not installed here `` |
| 2 | pytest collection error | `argv` contains `pytest`, `exitCode === 2`, and `said` matches `ERROR collecting` or `error(s)? during collection` or `Interrupted: \d+ errors?` | `pytest could not collect the tests` |
| 3 | Missing tool | `said` matches a shell's not-found line for a program P: `(sh|bash|zsh)(: line \d+|: \d+)?: P: (command )?not found`, `P: command not found`, or `'P' is not recognized as an internal or external command`; P is not argv[0] already marked isMissing (that path never reaches here) | `` `P` is not installed here `` |
| 4 | No hooks module | `argv` starts with `claude plugin test` and `said` matches `no hooks module` | `claude plugin test needs a hooks module this plugin doesn't have` |

**The guard (all rules):** the result is `null` (ordinary failure, today's behavior) when any of:

- any path in `changed` appears in `said` (as a substring, also with the worktree prefix stripped: compare against
  `said` with `<worktree>/` removed, the way `failureShape` strips dirs);
- `said` contains a sign of the project's own code breaking: `SyntaxError`, `IndentationError`, `cannot import
  name`, `NameError` (these are code the builder can fix, even inside a collection error);
- for rule 3, P is a path (contains `/`) or the stem of a `changed` path (a script the branch added or renamed).

So a collection error in a test file the branch added, or an import of a module the branch renamed, goes to the
builder as today. This is the intake's guard: a collection error the branch caused can't slip past the checks gate.

### 2. The builder's claim (flow.ts + register.tsx)

- `buildPrompt` (flow.ts:436-468), in the `failed.length` block only, adds one line after "The checks failed on
  your last pass. Fix them:" list:
  `If one fails for a reason outside the repository that you can't fix (a package or tool not installed here,
  the machine's setup), don't work around it or weaken the test: say so on a line of its own, CANNOT FIX:
  <the check's command, exactly> -- <why>. The factory then stops for the person instead of sending you back.
  A failure in this change's code is never one of these.`
- New pure parser in flow.ts:
  ```ts
  // The checks the builder says it can't fix, from its CANNOT FIX: lines, only for commands it was sent.
  export function parseCannotFix(answer: string, sent: Check[]): { cmd: string; why: string; shape: string }[]
  ```
  Matches `^[\s*_>-]*CANNOT FIX:\**\s*`?(.+?)`?\s+(--|—|:)\s+(.+)$` (case-insensitive, multiline). Keeps a line
  only when its command equals (trimmed) the `cmd` of a check in `sent`; `why` is made one line, control
  characters removed, cut to 200 characters; a line with no `why` is ignored. `shape` is
  `failureShape(check.tail, [worktree])` of the sent check (the caller passes the worktree; signature may take
  it as a third argument). One entry per cmd (the last line wins).
- `onAgentDone`, builder branch (register.tsx:1661-1672): in the same `patch` that sets `summary`/`builderTests`,
  set `cannotFix: parseCannotFix(answer, cur.checks.filter(c => !c.ok && !c.isMissing && !c.envWhy))` (empty
  array -> `undefined`). `cur.checks` at that moment are the checks the builder was sent (a first build has
  none, so a claim there matches nothing). A builder answer with `why` (stopped) sets nothing.
- A claim never makes a check pass and never sends the run to review: it only stops the builder rounds for
  that check and blocks for the person.

### 3. runChecks (register.tsx:939-1029)

- In the loop (962-978), keep a local `Map<cmd, { argv, exitCode, said }>` for each check that ran and failed
  (not `isMissing`, not timed out). No new field on `Check` for these.
- After the protected-paths block and the existing `timedOut` early return and the `review` early return
  (1007-1011), and before `failingOnBase`:
  1. If any failed check (not the `protected paths` pseudo-check, which is never classified) has an entry in the
     map, read `changed` with `git diff --name-only -z <after.base> HEAD` in the worktree and `own` from the root
     names already read (`files`) plus `namesIn(<worktree>/src)`. **If that git call fails, classify nothing**
     (every failure is ordinary).
  2. `env` = failed checks with `envFailure(...) !== null`; each gets `envWhy: <reason>` on its `Check`.
  3. `claimed` = the rest of the failed checks whose `cmd` is in `after.cannotFix` with a `shape` equal to
     `failureShape(c.tail, [after.worktree])` now. A claimed check whose failure changed shape is ordinary. Each
     gets `envWhy: 'the builder says it can't fix it: <why>'`.
  4. `failingOnBase` runs on the rest only (`failed` minus `env` minus `claimed`), unchanged.
- Recording (only when `env` or `claimed` is non-empty), mirroring lines 1016-1021:
  - `line = "Not sent to the builder, a failure it can't fix here: <cmd> (<reason>), ..."`
  - `await record($, rid, 'checks', line)`
  - one `patch`: `checks` with the `envWhy` marks, `checksNote: [cur.checksNote, line].filter(Boolean).join(' ')`,
    and `bump(cur, st => ({ ...st, envFailed: [...new Set([...(st.envFailed ?? []), ...cmds])] }))`.
  - If the run left the `checks` phase meanwhile, return.
- Decision, with `own` = failed minus env minus claimed minus onBase:
  - `own` non-empty: exactly today's lines 1027-1028 (`startBuild($, rid, [], own)` while `checkRound <
    MAX_CHECK_ROUNDS`, else the same block message). Dropped checks are not in `own`, so the builder isn't sent them.
  - `own` empty and `claimed` non-empty: `block($, rid, { on: 'checks' }, "The builder says it can't fix <cmd>:
    <why>. Fix it here (install what it needs) or Skip the check, then Retry.")`. Never to review.
  - `own` empty, `claimed` empty, `env` non-empty: like an old failure today: `stopOnBaseFailure ? block(...) :
    startReviews(...)`, with the block text `"<line> Install what it needs or Skip the check, then Retry."`. The
    reviewers and the approver read the line in `checksNote`; the check stays `ok: false`, so auto-merge
    (flow.ts:638) stays off.
  - Otherwise (only onBase): today's lines 1022-1025.
- A Retry on a checks block resets `checkRound` and reruns `runChecks` (register.tsx:1737-1740): an env check
  that now passes is fine; one still failing is classified again; a claim still on the run whose shape matches
  blocks again without a builder round.

### 4. Where it shows

- `Check` gets `envWhy?: string`; `checkWord` (flow.ts:476) reads `FAILED for a reason outside the change
  (<envWhy>), not sent to the builder` before the `failsOnBase` case, so reviewers and the approver see it in
  `testsLine` and the approver's checks line (flow.ts:567).
- `statsReport` (flow.ts:~1049) adds, beside the baseFailed line: `Checks that failed for a reason outside the
  change (not sent to the builder): <cmds>.`
- `checksNote` carries the line, so the reviewers' prompt (flow.ts:492 path), the approver's "Check notes"
  (flow.ts:568) and the status (flow.ts:939) show it with no further change.

### Failure modes

| Case | What happens |
|------|--------------|
| `git diff --name-only` fails | Nothing is classified; every failure is ordinary (today's behavior). |
| `src/` missing | `namesIn` returns `[]` (it already catches). |
| Output mentions a changed file | Guard: ordinary failure, to the builder. |
| The builder claims a check it wasn't sent, or names a command not exactly a sent check's | Ignored. |
| The builder claims, then the same check fails differently | Ordinary failure (shape differs), to the builder within MAX_CHECK_ROUNDS. |
| The builder claims and the check now passes | Nothing: the claim only applies to a failing check. |
| A claim's `why` holds markdown, newlines or a long text | One line, control characters removed, 200 characters: it lands in notes as data. |
| An env check plus an ordinary failure | Builder gets only the ordinary one; the env line is in the notes. |
| A review run (`kind: 'review'`) | Unchanged: returns to reviews before classification. |
| A timed-out check | Unchanged: the timeout block comes first. |

## Acceptance criteria

Each is a test in `plugins/factory/tests/factory.test.tsx`, written first and shown failing on the current code.

1. **pytest collection error.** With `files: ['package.json', 'node_modules', 'conftest.py']` and
   `outputs['python -m pytest -q'] = { exitCode: 2, stdout: '==== ERRORS ====\n___ ERROR collecting tests/test_api.py ___\nModuleNotFoundError: No module named \'requests\'\nInterrupted: 1 error during collection', stderr: '' }`,
   and a branch diff that doesn't list `tests/test_api.py`: after the build, only one builder was spawned (no fix
   pass is sent), a reviewer starts, the run's `-checks.md` record contains `Not sent to the builder, a failure
   it can't fix here: python -m pytest -q`, and the status shows that line in the check notes.
2. **The guard.** The same output, but `git diff --name-only -z abc123 HEAD` lists `tests/test_api.py`: the
   builder is sent a fix pass (second builder prompt contains `ERROR collecting`), as today.
3. **Ordinary failure unchanged.** The existing tests 'red checks go back to the builder, then to the person'
   and 'a check that fails only with the change goes back to the builder' pass unchanged: `expected 429` goes to
   the builder and blocks with `checks still fail after 2 builder passes: npm test`.
4. **The builder's claim.** With `fails: 5`, the builder's fix-pass answer contains
   `CANNOT FIX: npm test -- needs a Postgres server this machine doesn't have`: the run blocks with a band text
   matching `/builder says it can't fix npm test: needs a Postgres server/` (not `still fail after`), the note
   is in `checksNote`/status, and after `/factory retry` the checks rerun, no builder prompt is spawned or sent
   for the npm test check, and the run blocks again with the claim. A claim never moves the run to review.
5. **A claim for a check not sent is ignored.** A first build's answer with `CANNOT FIX: npm test -- ...`
   (no checks were sent) does not stop the fix pass: the builder is sent `expected 429` as today.
6. **Notes and stats.** For criterion 1, `statsReport` contains `failed for a reason outside the change (not
   sent to the builder): python -m pytest -q`, and the approver's / reviewers' checks line reads `FAILED for a
   reason outside the change`.
7. **Classifier table.** A table test of `envFailure` in 'the parsers', one row per case with the reason in a
   comment: rule 1 (`No module named 'requests'` -> env; `No module named 'mypkg'` with `mypkg` in `own` ->
   null; `No module named 'mypkg.sub'` -> null; module dir in `changed` -> null); rule 2 (exit 2 with `ERROR
   collecting` -> env; exit 1 with the same text -> null; exit 2 with `SyntaxError` -> null); rule 3 (`sh: 1:
   jest: not found` -> env; `'jest' is not recognized as an internal or external command` -> env; `./x.sh: not
   found` -> null); rule 4 (the plugin test of plugins/x + `no hooks module to load` -> env); an assertion
   failure `expected 429` -> null; a changed path in the output -> null for each rule.
8. **Claim parser table.** `parseCannotFix`: a matching line; backticked command; `—` and `:` separators;
   a command not in `sent` -> dropped; no why -> dropped; a newline/control characters/400-char why -> one line,
   200 characters; two lines for one cmd -> the last.
9. **Existing behavior.** `claude plugin test plugins/factory` passes, including every existing
   MAX_CHECK_ROUNDS, failingOnBase (`baseFails`, `baseFailures: 'stop'`), pytest exit 5 / no-pytest and timeout test,
   unchanged.
10. **Changelog fragment.** `plugins/factory/changelog.d/<branch>.md` has the entry, and
    `python3 tools/fragments.py check` passes.

## Open questions

- **A claim and "or review".** The request lets a claimed check go to review when nothing else needs the
  builder; the intake asks that a builder's claim can't slip past the checks gate. Assumed: a claim always stops
  at needs-human (the person reads the reason and Skips or fixes the machine); only an output-classified failure,
  through the guard, may go on to review, under the same `baseFailures` option as an old failure. The approver
  can still escalate on the red check.
- **With MAX_CHECK_ROUNDS = 2, a claim on the first fix pass saves no round on the first run** (the next red
  run blocks anyway); it changes the block's reason and saves the builder round on every Retry after. That is
  the honest effect; no change to MAX_CHECK_ROUNDS.
- **Env-only and `baseFailures`.** Reusing `stopOnBaseFailure` for env-only failures (instead of a new option)
  is assumed; a separate option is left for #191's follow-up.

## Code map

Files the change touches:

- `plugins/factory/hooks/flow.ts` (must change: the pure classifier, the claim parser, prompt line, check word, stats line)
  - 279 `tailOf(text, lines=30)`; 283-288 `failureShape(text, dirs)`: strips dirs, times, durations; used for the claim's shape.
  - 231-239 `parseBuilderTests`: model for `parseCannotFix` (marker regex `^[\s*_>-]*TESTS:\**\s*(.+)$`).
  - 242 `summaryOf`: summary drops the TESTS line; a CANNOT FIX line may stay in the summary (harmless).
  - 392-395 `BUILDER_END`; 436-468 `buildPrompt(run, findings, failed, {again, note})`: failed block at 459-461.
  - 475 `ranChecks`; 476 `checkWord(c)`: add the `envWhy` case.
  - 492 reviewer prompt's no-checks note; 567-568 approver's checks line and `Check notes: ${run.checksNote}`.
  - 638 auto-merge needs no red check (stays off with a dropped one); 938-939 status Checks/Checks note.
  - ~1049 `statsReport`: the `baseFailed` line to mirror.
- `plugins/factory/hooks/register.tsx` (must change: classification and decision in the checks step; storing the claim)
  - 158 `MAX_CHECK_ROUNDS = 2`; 176 `stopOnBaseFailure`; 1986 how the option is read.
  - 228 `patch`; 260 `block($, rid, blocked, note, fn?)`; 1627-1628 `bump`; 1639-1644 `record($, rid, label, body)`.
  - 659-676 `startBuild($, rid, findings, failed, said?, resume?)`.
  - 800-802 `namesIn($, dir)`: root entry names, `[]` on error.
  - 939-1029 `runChecks`: loop 962-978 (pytest exit 5 / no-pytest isMissing at 971-976), protected paths 981-986,
    notes 994-1001, timedOut 1007-1009, review return 1011, onBase 1013-1026, the builder round 1027-1028.
  - 1035-1071 `failingOnBase`: unchanged; called on the remaining failures.
  - 1661-1672 `onAgentDone` builder branch: where `cannotFix` is set.
  - 1737-1740 Retry on a checks block: `checkRound: 0`, `runChecks`.
  - ~1430-1450 checks on the latest base before the PR (a copy of the pass/fail logic): **out of scope**, unchanged.
  - 1736, 1742 Retry of a builder block sends every red check: **out of scope**.
- `plugins/factory/types/index.d.ts` (must change: new fields)
  - 31 `Check = { cmd; ok; tail; isMissing?; isTimedOut?; isSkipped?; why?; failsOnBase? }` -> add `envWhy?: string`.
  - 60-131 `Run`: add `cannotFix?: { cmd: string; why: string; shape: string }[]`.
  - 128 `stats?: { builderStarts; toolCalls; guardRefused; formatMisses; overBudget?; baseFailed? }` -> add `envFailed?: string[]`.
- `plugins/factory/tests/factory.test.tsx` (must change: the tests above)
  - 45-48 `engine(on, { fails, worktree, dirty, outputs, files, baseFails, baseOutput, ... })`: `outputs` keyed by the
    command line (`'python -m pytest -q'`, `'git diff --name-only -z abc123 HEAD'`), base commit `abc123`.
  - 257 `answer($, id, text)`; 282 `toReviews($)`.
  - 517-588 'the checks come before any reviewer': MAX_CHECK_ROUNDS and failingOnBase tests (models; must stay green).
  - 1496-1514 pytest exit 5 / no pytest: model for criterion 1's setup (`files`, `outputs`, record lookup).
  - 1516+ 'the parsers': where the `envFailure` and `parseCannotFix` tables go.
- `plugins/factory/changelog.d/<branch>.md` (create: CLAUDE.md requires a changelog fragment per PR, not a line in CHANGELOG.md).

Copies of the logic:

- "a failed check that isn't missing" filter (`!c.ok && !c.isMissing`): register.tsx 988, 1447, 1736, 1742, 2376;
  flow.ts 638. In scope: 988's use in runChecks only. Out of scope: the rest (merge recheck, retries, status).
- pytest not-run detection (register.tsx 971-976): unchanged; rule 1 excludes `pytest` so the two don't overlap.
- `art.ts:60` check glyphs: out of scope.

Commands:

- `claude plugin test plugins/factory` (the factory suite, as `mods.yml` runs it).
- `python3 tools/fragments.py check`.
