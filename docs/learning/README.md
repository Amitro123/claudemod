# What the project learned, and where each lesson went

Each `/retro:distill` run turns a session into lessons, and routes each one to where a next run can't skip it: a
**check** or **test** first, then **access**, **guidance**, a **skill**, a **model** choice, or **no-change** when one
run doesn't carry it (the routing is in `plugins/retro/skills/distill/SKILL.md`, step 4). This folder keeps one file
per retro: what happened, what changed, and how it improves on what was there. The index and the curve below are what
a new retro updates.

## The loop

```mermaid
flowchart LR
    S[A session: reviews, fixes, a factory run] --> D["/retro:distill: digest and agent audit"]
    D --> L[Lessons, each with evidence]
    L --> C{Destination}
    C -->|check / test| T[CI refuses the mistake]
    C -->|guidance / skill| G[A skill or CLAUDE.md line]
    C -->|access / model| A[Host or routing setting]
    C -->|no-change| N[What evidence would settle it]
    T --> P[A PR with a failing-first row]
    G --> P
    A --> P
    P --> M[Measured in the next session]
    N --> M
    M --> S
```

## Retros so far

| Date | File | Lessons | Went to a check or test | Notes |
|---|---|---|---|---|
| 2026-11-19 | (before this folder) | R1-R7, issues #163-#169 | all 7: `plugins/retro/tests/test_review_fixes.py` | retro's own audit and masking fixes |
| 2026-12-01 | (before this folder) | R1-R6 | R1 doc paths test, R2 premerge reads big diffs in parts, R3 and R6 retro fixes | the inspector and retro CHANGELOGs name each |
| 2026-12-01/02 (second retro) | (before this folder) | R1-R5 | R1 fragments for eval rows and changelogs (`tools/fragments.py`), R2 budget per case | R4, R5: fix-issue gotchas |
| 2026-12-02 | (before this folder) | R10 | a `--find` fix (one listing per session) | retro CHANGELOG |
| 2026-12-11 | [2026-12-11-review-rounds.md](2026-12-11-review-rounds.md) | R1-R6, plus #262 from the bottleneck study | R1 audit scratch (#263), R2 open-item fragments (#264), R3 helper (#265), #262 | R4 gotcha and run-logs (#266); R5, R6 no-change |
| 2026-12-18 | [2026-12-18-org-context-run.md](2026-12-18-org-context-run.md) | the plugins run on another repository (org-context): an eval of each | #290 (agent-audit, tests), #292 (inspector), #291 (factory) | org-context got issues #65-#76 |

A pattern across them: the same kind of lesson came back as a **shared file that every PR appends to** (the eval
table and changelogs on 2026-12-01/02, open items on 2026-12-11). Each time the fix was a check in CI, not a line in a
guide. The next shared append file should start as fragments.

## The learning curve

One row per retro, from its own records. Compare rows, never a change with itself: a lesson counts as learned when
the next session's number moves.

| Retro | Review findings (refuted) | Majors found by running / by reading | Seconds of checks per review | False "read-only" tags in the audit | Shared-file conflicts |
|---|---|---|---|---|---|
| 2026-12-11 | 21 (0), plus 2 batch faults after merge (#268, #269) | 4 / 0 | about 228 (4.2-7.6 min with the machine shared) | 3 of 3 | 3 PRs set to conflict in `docs/open-items.md` |
| 2026-12-12 | #263 after merge 14 (2 not upheld), #277 rounds 15 (0) and 6 (0) | every major by running a probe, none by reading alone (not counted per finding) | not measured | 0 after #263, then 6 after #277 (fail-closed) | 0 |
| next | | | expected about 172 after #262 | the 6 scratch scripts of 2026-12-11 stay tagged unless the parser learns loops | expected 0 after #264 |

The rows before 2026-12-11 weren't recorded this way. Their lessons are in the table above, and their numbers are in
each plugin's CHANGELOG and in the `references/run-log.md` of the skills they changed.
