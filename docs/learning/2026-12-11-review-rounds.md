# 2026-12-11: two review rounds per PR, the factory's bottleneck, and what the retro routed

The session: a factory review (`review-pr`) of the three open PRs #258, #260 and #261, a study of where a review
spends its time, a fix for what that found (#262, reviewed the same way), then `/retro:distill` on the whole session.
The retro's own numbers come from its digest: 112 calls (exact), 1 failed (exact), 98 min, 12 sub-agent transcripts
of 12.

## What the reviews found

| PR | What it changes | Findings | Refuted | Majors, and what found them |
|---|---|---|---|---|
| #258 | a path floor under the factory's approver | 4 | 0 | 1: a `/` pattern missed a file name with a newline, which lets a workflow change past the floor. The security reviewer built a scratch repo and ran `git diff -z` on it. |
| #260 | a kaizen log of process failures | 4 (+1 unverified) | 0 | 0. The minor fixes included one that stops a rejected issue's text from reaching the next 10 runs' prompts. |
| #261 | a reviewer prompt line about scratch repos | 8 | 0 | 2: the line said git commits are refused, which is true only in a review run, and its test checked the one run kind where that was false. The skeptic called the guard functions on the example commands. |
| #262 | check detection runs each python test once | 5 (+1 design) | 0 | 1: a root `testpaths` made an acceptance check look covered while it never ran (fail-open). The skeptic ran real pytest on scratch repos. |

**21 findings, 0 refuted.** Every major came from someone *running* the change on a hard input: a scratch repo, a
guard function called directly, real pytest. None came from reading the diff. That holds in this sample of four PRs;
it is a reason to keep the hard-input step, not yet a measured rate.

The second round (after each merge) is still to come; its results go in the table above.

## Where a review spends its time

From the three review records (`.factory/review-pr-*.record`, file times, minutes from the start):

```mermaid
xychart-beta
    title "Factory review: minutes until each step finished"
    x-axis ["#258", "#260", "#261"]
    y-axis "minutes" 0 --> 11
    bar [4.2, 6.4, 7.6]
    bar [6.8, 8.6, 10.4]
```

The lower bars are the checks; the higher bars are the end of the review (reviewers, then skeptic). The checks are
60-70% of every review, and the reviewers wait for them. Timed one at a time:

| Check | Seconds |
|---|---|
| `python -m pytest -q plugins` | 97 |
| `claude plugin test plugins/factory` | 72 |
| `python -m pytest -q plugins/inspector` | 56, a duplicate: `plugins` already collects it |
| `pytest tools`, `plugin validate` | 4 |

## What changed, and how it improves on what was there

| Lesson (retro id) | Destination | Before | After | PR |
|---|---|---|---|---|
| The same 1589 inspector tests ran twice in every check round | test | Detection kept a folder's pytest beside its top folder's | Dropped only when the ancestor's run provably collects the same tests (no config of its own or between, nothing narrowing, every folder scanned); anything unsure stays. A root pytest whose config narrows what it collects no longer drops anything either, which was already wrong on `main`. | #262 |
| R1: the agent audit blamed reviewers for allowed scratch work | test | 3 of 3 "broke read-only" tags in this session were false; `git -C <checkout> commit` was missed | The command is parsed as a shell; only what acts outside scratch counts. On this transcript, 3 false tags become 0; the old rule got 10 of 24 table rows wrong. | #263 |
| R2: three PRs numbered open items on their own branches | check | Items 22/23/24 picked per branch; GitHub conflicts and number collisions | New items are fragments (`docs/open-items.d/`), numbered at the release; CI refuses a new item in the file itself | #264 |
| R3: a test helper glued its extra lines onto the verdict | test | A test in #260 passed for another reason than its own | The helper ends extra lines with a newline; a row checks the verdict parses | #265 |
| R4: `clean_checkout.py` run before the commit | guidance | `main`'s count read as a pass (366, then 376) | A fix-issue gotcha: commit first | #266 |
| Review rounds' cost and outcome | guidance | no run-log for review-pr | review-pr's run-log starts: about 27, 19 and 15 calls against 25 | #266 |
| The reviewer prompt line on scratch repos | guidance | "a repo with commits can't be built" in every run kind | Worded per run kind; `mkdir` first; names what is refused | #261 |

## Kept as no-change, and what would change that

- **R5, model:** the audit suggested sonnet is enough for #262's code reviewer (4 calls, PASS). The major came from
  the opus security reviewer, a different lens. One sample. Revisit with 10 or more sonnet code reviews, counting
  majors found per lens and model.
- **R6, check time:** after #262 a review's checks drop from about 228 s to 172 s, one after another. Running them in
  parallel, and starting the reviewers without waiting for them, are factory features, not lessons; run them in the
  factory when asked.

## What the merges taught (after the retro)

Two mistakes the reviews couldn't see, because each review looked at one PR against `main`:

| What happened | Why the review missed it | The lesson |
|---|---|---|
| #257 and #258 merged into `claude/modest-franklin-573d7h`, #256's branch, a day after #256 merged. Their code never reached `main`; #268 carried it over. #260 and #261 had the same base and were retargeted. | The review compared with `origin/main`, never with the PR's own base. | Before a review, check the PR's base (`.base.ref`) is `main`; a base that has already merged is a stacked PR left behind. |
| #260 and #261 each imported `reviewPrompt` on another line. Git merged both without a conflict, and `factory.test.tsx` stopped loading on `main` (`test (factory)` red); #269 fixed it. | Each PR was green alone; the break exists only in their sum. | After a batch of merges, run the suites on `main` before the next merge, not only on each branch. |

Both are about the batch, not the single PR. They are the "Batch and second round" section review-pr still needs.

## What to measure next time

These are the points of the learning curve (README): the next retro adds its row there, from its own records.

- Review: findings, refuted, majors, and what found each (reading or running).
- Checks: seconds until the checks finished, from the review record.
- Agent audit: false "read-only" tags (expected 0 after #263).
- Shared-file conflicts after a merge (expected 0 in `docs/open-items.md` after #264).
