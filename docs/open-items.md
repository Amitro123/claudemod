# Open items

What is known to be open after factory 0.28.0, inspector 0.9.0 and retro 0.3.0 (2026-11-20). Every finding of
the reviews of #174–#177, including two outside reviews, is fixed and has a test, and so is the one bug
`/inspector:inspect` found after the release (the `-diff`/`binary` attribute miss, fixed in the PR that removed
it from this list). What follows is work that was planned but not built, things nobody has been able to check, and decisions
waiting on the owner.

Each item says where it would go (as `/retro:distill` routes a lesson): **check**, **test**, **access**,
**guidance**, **skill**, **model** or **no-change**. Close an item by deleting its row in the PR that closes it.
A new item goes in `docs/open-items.d/<branch>.md` (see its README), numbered at the release.

## Planned, not built

| # | Item | Where | Why it matters | Next step |
|---|---|---|---|---|
| 1 | Let the factory's reviewers build a scratch repository and run the PR's code on hard inputs | access (factory guard) | The outside reviews of #174 and #176 found six bugs by running experiments; the factory's reviewers only read the diff, and their guard allows only the configured checks. The code reviewer wrote under NOT CHECKED that it couldn't trace the remerge fallback, next to where the octopus bug was. | Allow writes and git commands under the session's scratch for review agents, read-only everywhere else; verify by re-running a review of #174 before its fixes and seeing whether it finds N2. |
| 2 | A fresh start for an issue whose earlier branch is still there | guidance → code (factory) | `/factory run <n>` on such an issue offers `/factory resume`; `/factory new: <feature>` starts over but without the issue's link (no comment, no `Closes #n`). The way out today is removing the old worktree by hand. | Add `/factory run <n> new` (or `fresh`), with a test beside the start-offer test. |
| 14 | A symptom-only mode (#224, 2) | skill (inspector) | `--path` now scopes the cases, but a run about a data symptom (rows missing, a dashboard empty) still starts from hotspot selection. The report asked for an option that skips it and works only the questions in a `symptom.md`; the plugin has no such file or mode (its wrapper docs, not the repository, name it). | Decide the shape with the reporter: a `--symptom FILE` that becomes the case brief and `--unit`s picked by `git log -S`/`-G` for the terms in it, with a test on a repository whose fix is found by a term. |
| 15 | A docs- or docstring-only change called a fix (#217 comment) | test (inspector) | `docs-only` is by file type. A Python change that touches only comments or docstrings, with `fix` in its title, is still a fix case. | A `comment-only` tag from the diff (every added and removed line is a comment or inside a docstring), excluded from triage like `docs-only`; needs a per-language comment reader, so start with Python. |
| 16 | Releases of the inspector keep the version number (#217 comment) | decision (owner) | A copy registered as 0.9.0 lacked 12 files of the same version; `claude plugin update` did not refresh it. The header now shows the file count and fingerprint, but a copy is still only recognised by comparing. | Bump the version on any content change (a release is its own PR), or add a pre-release suffix to `main`. |
| 17 | brain-hud has no rule for the argument-list form of `curl -u` | test (brain-hud) | `redact_secrets` (`host_layout.py`) and `journal.ts` mask `curl -u alice:pw` but leave `["curl", "-u", "alice:pw"]` whole: their `-u` must follow whitespace. Found by the sweep of the PR that closed item 13. | Port retro's `ARGV_USER_RE` to both (a parity test exists between them), with the rows of `test_mask_secrets.py`'s `ARGV_TEXT`. |
| 18 | A credential split by a shell quote splice | no-change or test (retro, inspector) | In `python3 -c '... ["curl", "-u", "alice:pa'"'"'ss"] ...'` the shell writes a `'` as `'"'"'`; the argument-list rule sees a value `"alice:pa'"` and the rest after it shows. Seen in the real-input run of the PR that closed item 13, on a planted value. | Decide whether shell-level unquoting is in scope for a text masker; if so, a row in both tables. |
| 19 | `inspector.yml` does not run when only factory's eval runner changes | check (CI wiring) | `plugins/factory/evals/run-all.sh` now calls inspector's `check_eval_output.py`, and its regression tests (`plugins/inspector/tests/test_factory_run_all.py`) are in inspector's suite, but `inspector.yml`'s `paths:` filter has no `plugins/factory/evals/**`. A PR that touches only the factory script would not run them. | Add `plugins/factory/evals/**` to the filter's `paths:` (push and pull_request). |
| 20 | `regression-evals.yml`'s inline eval loops look fail-open | test (CI wiring) | Its factory loop (`:101-117`) and inspector loop (`:48-63`) run `if ! claude … \| tee` with no `pipefail` and no completeness check, the shape #226 and the factory `run-all.sh` fix closed in the scripts. Found while porting #226 to factory; not reproduced. | Reproduce with a stub `claude`, then add `set -o pipefail` and a `check_eval_output.py` call per case, or call the run-all scripts. |
| 21 | A builder's CANNOT FIX claim can be silently lost across builder rounds (#191 slice, round-1 code review) | test (factory) | `register.tsx`'s `onAgentDone` builder branch replaces `cur.cannotFix` wholesale with only the current round's `parseCannotFix(...)` result, instead of merging with claims already recorded. In a run with 2+ failing checks where only one is claimed, a later `/factory retry` can trigger a real builder round for the other, still-ordinary check; that round's answer has no reason to restate the earlier claim, so `cannotFix` is overwritten and the earlier claim is lost. The previously-claimed check is then no longer recognised as `claimed` on the next `runChecks` cycle and, if `envFailure` doesn't independently catch it, is sent to the builder again — the exact wasted, un-winnable round this feature exists to prevent. Found and confirmed by independent trace in the round-1 code review; not fixed, and not re-raised by round-2's reviewers. | Merge new claims into `cur.cannotFix` (keyed by check command) in `onAgentDone` instead of replacing it, with a two-failing-checks-across-two-rounds integration test in `factory.test.tsx`. |
| 22 | A build run can write outside its own worktree to turn off the escalate_paths floor it is being judged by (#258 review F2/F4) | access (factory guard) | The floor re-reads `<root>/.factory/config.json` fresh each time the approver answers (`register.tsx`), one folder above the run's own worktree at `<root>/.factory/<slug>`. Build runs have no guard on where Write, Edit or Bash may write — only push/publish/deploy and `rm` outside the worktree are forbidden (`forbiddenOf`, `route.ts`). A prompt-injected builder could write `../config.json` with `escalate_paths: []` and disable the floor for its own run; `protectedPaths` has the same gap already, predating this change. Needs prompt injection to trigger, so left as a floor gap rather than blocking #258. | Guard build-run writes to paths outside the run's own worktree (the review-run guard already blocks Edit/Write there entirely), or capture the config's content/hash at run start and refuse a run whose active config changed mid-run; a test with a builder step that tries `../config.json` or `../../config.json`. |
| 23 | The factory's `.factory/*.jsonl` writers can lose lines (review-pr of #260, F3) | test (factory) | `keepProcess` (kaizen.jsonl), and the findings and not-checked writers beside it in `register.tsx`, read the whole file, add a line and write it back with awaits between and no lock: two runs at once (`Runs at once`, plugin.json) finishing together drop one line. Any read error, not only a missing file, reads as empty, so the write would replace the file with one line (whether the engine's `fs.read` can fail for an existing file is unverified). | An append primitive in the engine, or a per-file queue in `register.tsx`, for all three writers; and write only when the read succeeded or the file is missing. A test engine whose `fs.read` rejects for an existing file settles the second half. |
| 24 | A spec check cut by the check cap isn't re-admitted when duplicates are dropped (review-pr of #262, F4) | test (factory) | `add` in `checks.ts` stops at `MAX_CHECKS` (30) as it goes, and `dropCoveredPytest` runs after it, so a spec command cut by the cap stays cut even when a drop frees a slot. The cap cut spec commands before #262 too; it matters only with close to 30 checks. | Apply the cap after the drop, with a row at 30 checks plus a covered duplicate. |

## Not checked: needs a machine or a setup this environment doesn't have

| # | Item | Where | What is unknown | How to check |
|---|---|---|---|---|
| 3 | Cursor's project-folder names | test (retro) | `transcript.py candidates()` matches `~/.cursor/projects/<name>` against the project's path, normalized. Two projects whose paths differ only in case or punctuation could be read as one, so distill would list the other's transcripts. Never seen against a real Cursor install. | On a machine with Cursor: list `~/.cursor/projects`, compare with `project_slug(cwd)`, and turn what you see into a fixture test. |
| 4 | The secret scan on git older than 2.36 | check (CI) | Without `--diff-merges=remerge` the scan falls back to the first-parent diff. The matrix (`plugins/inspector/tests/test_scan_matrix.py`) runs only on the git CI has. | A CI job that runs the matrix with an older git (a container image with git 2.30 or 2.34). |
| 5 | Windows: the factory | test (factory) | inspector and retro now run on `windows-latest` in CI (`pytest-windows`, since #181). A Windows run of the factory's tests on CLI 2.1.292 failed 20 of 329; CI pins 2.1.312, so it isn't yet known whether Windows or the old CLI is the cause. | Re-run `claude plugin test plugins/factory` on Windows with CLI 2.1.312 or later; if it still fails, add a Windows job for the factory. |
| 6 | `git filter-branch` in a linked worktree with untracked files the setup made | test (factory) | Checked by hand in a plain worktree only. A miss fails closed: the branch is re-read and the run stops if a session link remains. | An integration test on a real repository with a linked worktree and a `node_modules`. |

## Measured on too few runs

| # | Item | Where | What the numbers rest on | Next step |
|---|---|---|---|---|
| 7 | Whether sonnet is enough for the factory's intake and approver | model | Every run in `plugins/factory/docs/bench/2026-11-19-budgets.md` used opus for both. | Runs on both models, then `/retro:agent-audit --all` and its "By model" table. |
| 8 | Budgets for a large feature's builder, and for the skeptic | model / no-change | The builder's budget comes from medium features; the skeptic's from one run. | Re-measure after a few large runs (same command). |

## Limits by design (no change planned)

| # | Item | Why it stays |
|---|---|---|
| 9 | Secret detection finds known shapes only | A token in no known shape isn't caught. Masking and the scan say so; widening it trades for false positives. |
| 10 | agent-audit judges a past write by today's paths | A path's meaning at the time of the run (a symlink, a moved folder) isn't recorded in the transcript. Relative paths are resolved against the folder given now (`--cwd`), not the run's, and the audit doesn't report "unknown" when the two may differ. |
| 11 | The pre-merge check is a triage, not a review | Its four questions don't cover logic; its "none" isn't assurance. The evals table (`plugins/inspector/evals/premerge/README.md`) records what it missed and the one flag that led to a fix. |

## Decisions for the owner

| # | Item | Options |
|---|---|---|
| 12 | Three commits on `main` carry a `Claude-Session:` line (`3a65d1c`, `c290bc2`, `75ed65d`), from before the factory took them out | Leave them (the link opens only for the account that owns the session), or rewrite `main`'s history and force-push, which breaks every existing clone and fork. |

## Housekeeping in the session that did this work

- The factory's fixes load in a new session only; until then the session runs 0.27.0.
- A temporary `gh` wrapper was installed in that cloud session (`/root/.local/bin/gh`) while GitHub's GraphQL API was refused there. It lives only in that container, and isn't needed once factory 0.28.0 is loaded.

<!-- highest item number given: 24 -->
