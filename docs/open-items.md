# Open items

What is known to be open after factory 0.28.0, inspector 0.9.0 and retro 0.3.0 (2026-11-20). Every finding of
the reviews of #174–#177, including two outside reviews, is fixed and has a test, and so is the one bug
`/inspector:inspect` found after the release (the `-diff`/`binary` attribute miss, fixed in the PR that removed
it from this list). What follows is work that was planned but not built, things nobody has been able to check, and decisions
waiting on the owner.

Each item says where it would go (as `/retro:distill` routes a lesson): **check**, **test**, **access**,
**guidance**, **skill**, **model** or **no-change**. Close an item by deleting its row in the PR that closes it.

## Planned, not built

| # | Item | Where | Why it matters | Next step |
|---|---|---|---|---|
| 1 | Let the factory's reviewers build a scratch repository and run the PR's code on hard inputs | access (factory guard) | The outside reviews of #174 and #176 found six bugs by running experiments; the factory's reviewers only read the diff, and their guard allows only the configured checks. The code reviewer wrote under NOT CHECKED that it couldn't trace the remerge fallback, next to where the octopus bug was. | Allow writes and git commands under the session's scratch for review agents, read-only everywhere else; verify by re-running a review of #174 before its fixes and seeing whether it finds N2. |
| 2 | A fresh start for an issue whose earlier branch is still there | guidance → code (factory) | `/factory run <n>` on such an issue offers `/factory resume`; `/factory new: <feature>` starts over but without the issue's link (no comment, no `Closes #n`). The way out today is removing the old worktree by hand. | Add `/factory run <n> new` (or `fresh`), with a test beside the start-offer test. |
| 13 | A `-u` password holding the other quote character | test (retro, inspector) | In the argument-list form, `ARGV_USER_RE` ends the value at the first `'` or `"`, so `["curl", "-u", "alice:pa'ssw0rd"]` masks `alice:pa` and shows `'ssw0rd`. Found by both factory reviewers of #203; it was already there before #203 and #198. The same rule is in retro's `transcript.py` and inspector's `decide.py`. | End the value only at the quote that opened it (a group per quote kind, as `CURL_USER_RE` does), keep the #196 linear-time rows, add the row to both tables. |
| 14 | Split an investigation across several investigators (#217 G4) | skill (inspector plan) | Up to 6 cases the plan always starts one `investigator`; `--per-case` takes effect from 3 cases and there is no grouping by seam or file overlap, so a parallel split below 7 cases means hand-writing prompts | `--group-by seam` (cases sharing a file or component stay together) or `--investigators K` in `plan.py`, with a leads file and a case file per investigator; `merge_cards.py --leads` (done) merges the leads |
| 15 | One command per phase for a small call budget (#217 G8) | skill (inspector plan) | With the model-router plugin the main conversation gets 2 work calls per prompt; only the collector is addressed, the later scripts are not | `plan.py --run <dir> --next`, fail-closed, with a documented allowlist |
| 16 | Probes only under `<run>/probes/`, and phase-labelled plan steps (#217 G9) | guidance + test (inspector) | `verifier.md` does not forbid writing `git show ... > /tmp/<name>`; `plan.md` numbers its collect and verify steps in two lists, so grepping numbered lines re-runs earlier steps | Tell agents to write only under `<run>/probes/` or a private `mktemp -d`; label steps `collect-1..n`, `verify-1..n` |
| 17 | A script that merges the investigators' case files (#217 G10) | skill (inspector) | Several investigators each write a case file; nothing concatenates the cards and recomputes the header counts | `merge_case_files.py` with a test |
| 18 | retro counts a failure only from the tool's `is_error` | test (retro) | `trace.py` printed `0 failed (exact)` for a session whose Bash calls showed 51 and 58 failing tests, a `NameError` and an `AssertionError` (all piped through `tail`, exit 0). The digest's Failures section was empty, so distill had no lesson to route. Found by running distill on the session that fixed the inspector review. | Also flag a result whose text holds `Traceback`, `FAILED `, `AssertionError` or `Error:` lines, as `output shows a failure` (approximate, not `exact`), with a fixture from real pytest output. |
| 19 | `scan.py --ref` and `--range` do not count what they leave out by design | test (inspector) | `--worktree` and `--paths` report `not_scanned.excluded` (type, size, binary). The history modes filter by type and size in git's pathspec and `ls-tree`, and skip NUL-byte files, without counting, so `excluded` is `{}` there although files were left out. A missing blob in `--ref` raises `IndexError` (loud, not silent). | Count the same three reasons in `scan_ref` and `_scan_log`; make the missing-blob case a named `unreadable` entry. |
| 20 | `table.py` falls back to token shapes only when `decide.py` cannot be loaded | check (inspector) | The table loads `skills/inspect/scripts/decide.py` by path for its contextual masking rules. If the file is missing it warns on stderr and keeps the floor (token shapes), so a partial install is more permissive. | Fail closed (exit 2) when it cannot load, or move the masker to a module both skills ship. |
| 21 | The new fail-closed tests have not run on Windows | check (CI) | `test_audit_fail_closed.py`, `test_git_color_matrix.py` and `test_plan_atomic_write.py` were written and run on Linux only. Symlink tests skip without privilege; `os.replace` over an open file and the board's locked handle behave differently there. | Read the `pytest-windows` job of the PR that adds them. |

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
