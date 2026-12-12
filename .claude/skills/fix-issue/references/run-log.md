# fix-issue: run log

One row per run that used the skill or changed it. Compare rows before claiming the skill got tighter.

| date | run | calls | failed calls | budget | what changed |
|---|---|---|---|---|---|
| 2026-12-01 | retro R1 + R4 (doc paths test, this update) | about 20 | 0 | 35 | `when_to_use` takes a review's findings or a patch; `<suite>` and pr-body add `plugins/auditor/tests`; step 4 points at the moved table; gotchas for an external patch and stacked PRs. The session before it did a review-shaped task without loading the skill (retro of 2026-12-01). |
| 2026-12-02 | fix-issue step 9 for premerge parts (retro R2) | 1 run | 0 | 35 | step 9: a diff over 40k is read in parts; only a single file over 40k is still cut, and gets its own review |
| 2026-12-02 | second retro R4, R5 (gotchas) | 1 run | 0 | 35 | gotchas: a file name Windows forbids in a table row (#235's red pytest-windows); a merge loop that runs on past a conflict |
| 2026-12-11 | #262 (duplicate pytest in check detection) + its review-pr round; retro R4 (this update) | about 35 for the fix, 20 for the review's fixes | 1 (a scripted edit anchored on a row number main lacked) | 35 | gotcha: clean_checkout checks out HEAD, so commit first. The first version had a fail-open (an acceptance check dropped while the round stays green) that only the factory review caught. |
