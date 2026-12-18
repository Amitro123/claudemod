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
| 23 | The factory's `.factory/*.jsonl` writers can lose lines (review-pr of #260, F3) | test (factory) | `keepProcess` (kaizen.jsonl), and the findings and not-checked writers beside it in `register.tsx`, read the whole file, add a line and write it back with awaits between and no lock: two runs at once (`Runs at once`, plugin.json) finishing together drop one line. Any read error, not only a missing file, reads as empty, so the write would replace the file with one line (whether the engine's `fs.read` can fail for an existing file is unverified). | An append primitive in the engine, or a per-file queue in `register.tsx`, for all three writers; and write only when the read succeeded or the file is missing. A test engine whose `fs.read` rejects for an existing file settles the second half. |
| 24 | A spec check cut by the check cap isn't re-admitted when duplicates are dropped (review-pr of #262, F4) | test (factory) | `add` in `checks.ts` stops at `MAX_CHECKS` (30) as it goes, and `dropCoveredPytest` runs after it, so a spec command cut by the cap stays cut even when a drop frees a slot. The cap cut spec commands before #262 too; it matters only with close to 30 checks. | Apply the cap after the drop, with a row at 30 checks plus a covered duplicate. |
| 25 | brain-hud's redactor misses credential shapes: `glpat-`, `npm_`, `AIza`, a bare JWT, `AccountKey=` (inspector 2026-12-12, L16, REAL, reproduced) | `plugins/brain-hud/skills/mistake-brain/scripts/host_layout.py:127` (`safe_for_markdown`/`redact_secrets`) and its TS twin `plugins/brain-hud/hooks/journal.ts:168` | A journal or mistake entry can carry such a token into a file the person keeps; retro and inspector's maskers were not probed for the same shapes. | Add the shapes to both maskers with a table of placeholder values; probe retro's and inspector's maskers with the same table. |
| 26 | agent-audit's MUTATING_RE leaves out commands that change the checkout: `git pull`, `switch`, `stash`, `apply`, `checkout <branch>`, `git rm` with a flag (`git rm -r`, `--cached`), `cherry-pick`, `sed -i`, a redirect onto a checkout file (inspector 2026-12-12, L2/L12, REAL-LOW) | `plugins/retro/skills/agent-audit/scripts/agents.py` (`MUTATING_RE`) | The read-only check fails closed toward this regex, so whatever it doesn't list is never tagged. #277 widened only `mv`/`rm`. | Decide what "changes the checkout" means (any file change, or history only), then widen the list with rows in `test_mutating_matrix.py`. |
| 28 | Minor findings from a reviewer that passed, in a round another reviewer sent back, are lost before the next round (inspector 2026-12-12, L8, REAL-LOW, read) | `plugins/factory/hooks/flow.ts:1234` (`carriedOf`, `openFindings` take only reviews in state `changes`) and the reset at `register.tsx:~1171` | #274 promised to keep what a run saw and didn't settle; only the last round's minors reach `docs/factory/open-findings.md`. | Carry minors from every review; a flow test with a PASS reviewer's minor in round 1 of 2. |
| 29 | `tools/clean_checkout.py` exits with the suite's own code on a dirty tree; the only sign is one stderr line (inspector 2026-12-12, L10, REAL-LOW) | `tools/clean_checkout.py:36` | A caller that skips the commit gets main's (or the last commit's) pass as evidence, as on #262. | Exit non-zero on a dirty tree unless `--allow-dirty`, or print the tested SHA last; a test in `tools/`. |
| 30 | Five REAL-LOW leads outside today's changes: brain-hud's index keeps a duplicated line (L13), clawd-hud's gauges have no test (L14), the factory's `neverCommit` misses `.ENV` (L15), brain-hud's `keepOutOfGit` and the mistake drafter turn a read error into an overwrite (L17, L18) | `docs/inspector/2026-12-12-open-bugs.md`, rows L13-L15, L17, L18 | Each needs a rare input (a hand-edited file, an unreadable-but-writable file, an upper-case name); none was seen in a real run. | Take each when its component is next changed; the open-bugs file has the place, the change and the test for each. |
| 31 | A feature-run reviewer is told to build a scratch git repo "commits included", while the same prompt forbids `cd` and `git -C` (inspector lead 4 of 2026-12-11, REAL-LOW) | test (factory prompt) | `SCRATCH_LINE` for a feature run (`flow.ts`) contradicts `SHELL_LINE`; the reviewer's cwd is the worktree and the feature-run guard doesn't refuse `git add` or `git commit`, so a reviewer either can't follow it (the original #261 symptom) or commits into the branch under review. Which one a model does was not observed. The trace is in `docs/inspector/2026-12-11-open-bugs.md`, on branch `docs/learning-log` (PR #267, commit c6b94ca) until that PR merges. | Tell it `git clone <worktree> /tmp/x` as the review run's line does, or drop "commits included"; a `forbiddenCommand` row for a reviewer's `git commit` in a feature run, and the text pin at `factory.test.tsx` updated. |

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

<!-- highest item number given: 31 -->
