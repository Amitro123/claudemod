# Pre-merge closed questions (`premerge.py`)

Can a decision model, asked closed questions about a change's diff, flag the changes that later needed a fix,
before they merge? Measured 2026-11-14. The questions come from the inspector's own case cards: each culprit
card records the wrong assumption the culprit made (`culprit.assumed`), and those assumptions fall into a few
kinds that are not specific to any one project.

## Data

- 107 changes: this repository's PR merges from #40, plus `a00de31`, and every first-parent unit of
  UltimateDocResearcher. Two culprits whose assumption fit no question (#97, #48) were left out of both sides.
- Positives: 15 culprit units the inspector named (cards of three runs on 2026-11-14), each mapped by hand to the
  question its recorded assumption is an instance of. That gives 23 culprit-question pairs. The mapping is in
  `run.py` (`POS`). Every other change is "not a known culprit", not "clean": a yes there is a false alarm or a
  bug nobody has found yet.
- Each change: its title and diff (stat and patch, lockfiles and images left out), cut at 40,000 characters
  (30 of the 107 were cut). One request per change, all questions in it, `typesafe/jev-1.13` through
  OpenRouter's Decisions API. Total cost $0.04.

`results-2026-11-14.json` holds every answer; `python3 -I run.py` repeats the run (it needs both checkouts).

## Results

How each question ranked the known culprits: the share of the other changes that got a lower probability (1.00:
every culprit above every other change), and how many of the 107 it answered yes at a cut of 0.5.

| Question (kind of wrong assumption) | Ranking | Flagged | Kept |
|---|---|---|---|
| A change elsewhere left docs, config, CI or tests behind | 1.00 | 2 | yes |
| A failure turned into a result that looks like success | 0.98 | 11 | yes |
| A cache key leaving out an input | 0.97 | 5 | yes |
| A call to an API the diff doesn't show is real | 0.93 | 27 | no: too many flags |
| Outside text written into code, a command or a prompt unescaped | 0.92 | 12 | yes |
| A second copy of a rule that exists | 0.79 | 8 | no |
| A fixed environment (path, id, sys.path, version) | 0.78 | 18 | no |
| State acted on after an await or a separate check | 0.74 | 44 | no: half the changes |
| Identity or safety decided by a pattern without variant tests | 0.74 | 56 | no: half the changes |
| A safety check made optional | 0.69 | 11 | no |

The four kept questions together, at a cut of 0.5: 26 of 107 changes flagged, 6 of the 7 culprit-question pairs
they cover answered yes. Two flags on changes not labelled as culprits were read: #85 on the cache key is a real
culprit (card #97 names it; it was missed in the labels), and `552e5b50` on outside text puts the research topic
into the Kaggle kernel id (a verified REAL-LOW). The other flags were not read.

The two bug families the 2026-11-14 inspection of this repository found most (a Stop undone after an await, and
regex guards) are the two questions that flagged half of everything: from a diff alone the model can't tell. For
those the guard is a test that covers the whole family (the route guard's corpus, the shared redaction cases).

## Limits

- 23 positive pairs, labelled by one person from the cards; small.
- Several culprit answers sit near the cut (0.51 to 0.53), and repeated runs of this model moved answers by up to
  0.13 (`evals/decision-fix`).
- Not yet measured going forward. The real test is the next changes: run `premerge.py` on each PR before merging
  and record, per flag, whether reading it found something worth changing. Add a row as a `rows/` file (below).

## Going forward

A PR adds its row as its own file, `rows/<YYYY-MM-DD>-<branch>.md` (one table line), and each release moves those rows
to the end of the table below (`tools/fragments.py collate`): two open PRs appending here conflicted on GitHub.

| Date | Change | Flags | Worth changing? |
|---|---|---|---|
| 2026-11-14 | #132 (R114-01..03, docs_question) | none | — (logic bugs: outside what these four ask) |
| 2026-11-15 | premerge incomplete report, O114-01, O114-02 | none (4 of 4 answered) | — (the recheck's finding was in premerge's own reporting: outside what these four ask) |
| 2026-11-15 | release 0.8.0 (version bump only) | none (4 of 4 answered) | — |
| 2026-11-15 | release 0.8.1 (version bump only) | not run | — |
| 2026-11-15 | SKILL: router budget + decision-model key; claim reasons on stdout | none (4 of 4 answered) | — |
| 2026-11-15 | needs_host_check written as the text "false" is no flag | none (4 of 4 answered; typesafe/jev-1.13, $0.0001) | — |
| 2026-11-15 | decision model: scrub emails, split a refused request, key with whitespace | none (4 of 4 answered; typesafe/jev-1.13, $0.0003) | — |
| 2026-11-15 | #137 + review fixes (split budget, request-wide refusals, cost after errors) | none (4 of 4 answered) | — (the budget bug was arithmetic in a retry loop: outside what these four ask) |
| 2026-11-15 | release 0.8.2 (version bump only) | none (4 of 4 answered) | — |
| 2026-11-15 | #140 (terms a non-fix unit removed from docs that other files still use) | none (4 of 4 answered; typesafe/jev-1.13, $0.0005) | — |
| 2026-11-15 | collector: batched git reads, blame memo for the per-file section | cache-key 0.52 (4 of 4 answered; typesafe/jev-1.13, $0.0003) | No. The flag is the new `_BLAME_MEMO`. Its key is the whole question blame is asked (fix commit, file at the parent, ranges); it is not written when an ignore-revs file is in use (the reader blames without one), a cut range or a renamed file misses and asks git, and `investigate()` empties it, so no entry outlives a run or crosses repositories |
| 2026-11-16 | duplicate leads merged by a decision model, labels normalized, docs answers to the handoff (same branch as the row above) | untrusted-input 0.50 (4 of 4 answered; typesafe/jev-1.13, $0.0005; the diff was cut at 40k characters) | Yes, small. The new duplicate question puts each lead's `where`, `what` and `impact` into the model's prompt with their line breaks, so a lead could forge a `## Pair N` heading and put its words into another pair's question. Each field is now one line, with a test. The other place outside text lands, a docs answer in the handoff table, already goes through `cell()` |
| 2026-11-16 | duplicate cut 0.75; one or two left-over leads share a verifier (same branch) | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; the diff was cut at 40k characters, so only its first part was seen) | — |
| 2026-11-16 | the docs-checker answers before its leads are verified; a `where` without a line number is compared (same branch) | none on the branch (4 of 4 answered; $0.0005; cut at 40k characters), and none on this commit alone, run with `--base HEAD~1` because the cut hid it (4 of 4 answered; $0.0003) | — |
| 2026-11-16 | resume restarts the docs-checker and holds its verifier; a recovered refusal leaves the decision model's cost incomplete | none (4 of 4 answered; typesafe/jev-1.13, $0.0003) | — (both were found by a review of 4ad47bd, not by this check: a missing dependency in a status report and an accounting gap are outside what these four ask) |
| 2026-11-16 | a `where` written as another path is compared; a merge before every verifier finished is refused; the verifier is told the allowed labels (same branch, this commit alone) | none (4 of 4 answered; typesafe/jev-1.13, $0.0003) | — |
| 2026-11-18 | #145 factory v2: intake, risk routing, issue queue, concurrent runs | none (4 of 4 answered; typesafe/jev-1.13, $0.0004; the diff was cut at 40k characters, so only its first part was seen) | — |
| 2026-11-19 | factory release 0.27.0 (version, changelog heading, descriptions) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001) | — |
| 2026-11-18 | #144: `--recon`, `python` for Windows in printed commands, `SKILL.md` names premerge | untrusted-input 0.50 on the first run (4 of 4 answered; typesafe/jev-1.13, $0.0004), 0 yes after the fix | Yes, small. `INSPECTOR_PYTHON` was written raw into the commands the plan prints for an agent. Its value comes from the user's environment, not from the repository, but a value with shell syntax or broken quotes is now ignored, with tests. The second run flagged nothing |
| 2026-11-19 | #144 inspector: `--recon`, Windows interpreter in printed commands | none (4 of 4 answered; typesafe/jev-1.13, $0.0004) | — |
| 2026-11-19 | #148 `/inspector:audit`; new plugin retro (distill, agent-audit) | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; the diff was cut at 40k characters, so only its first part was seen) | — |
| 2026-11-19 | #148 again before merge: retro's tests in CI, main (#144) merged in | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | — |
| 2026-11-19 | #149 retro: `/retro:board`, a shared fact board for sub-agents | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | — |
| 2026-11-19 | #149 again: a second key for a fact already on the board is refused, `keys` | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | — |
| 2026-11-19 | #149 before merge: the factory review's fixes, agents a plugin started | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | — (the factory's code reviewer found two majors in agent-audit's board check, a substring match and blame for re-reading a record: logic, outside what these four ask) |
| 2026-11-19 | #150 factory: per-agent tool-call budgets, a FIXED ruling, validate skills-only plugins | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | — |
| 2026-11-19 | #151 retro board: confirm records, last-confirmed time, `get --max-age` (built by a factory run) | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | — (the factory's security reviewer found an uncaught OverflowError on a huge `--max-age`: input bounds, outside what these four ask) |
| 2026-11-19 | #170 factory: issue queue and PR step over gh api REST (built by a factory run from issue #152) | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | — (the factory's security reviewer found the PR title in a double-quoted shell string in a handed-out command: outside text into a command, the kind the untrusted-input question asks about, but on a line this diff only rewrote; follow-up issue) |
| 2026-11-19 | #174 fix the open bugs: inspector audit, retro board, distill/agent-audit, factory (#153–#173) | failure-as-success (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | no: the fallbacks are `grep -v … \|\| true` in the session-link filter (grep exits 1 when every line is dropped; the branch is re-checked and the run stops if a link remains), an unreadable base (the builder goes as before) and a best-effort `run.json` save (only resume is lost) |
| 2026-11-19 | #174 again, after the factory review fixes (fb99376) | failure-as-success (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | yes, but the factory review got there first: its reviewers found the base check turning a new failure into an old one (fixed: compared by output) and the session-link scan going on when git log failed (fixed: it stops); the flag itself still points at the same fallbacks |
| 2026-11-19 | #175 factory: no 10-second filter-branch pause; retro: timestamps compared as instants | failure-as-success (4 of 4 answered; typesafe/jev-1.13, $0.0002) | no: `_instant(...) or 0.0` puts a call with an unreadable timestamp in the first dispatch, as the text comparison did before; the `\|\| true` in the alias is the msg-filter's, unchanged, and the branch is re-checked after |
| 2026-11-19 | #176 (meant for #175, which merged first): distill routes each lesson (check, test, access, guidance, skill, model, no-change), `lint_skill.py --recommendations` | none (4 of 4 answered; typesafe/jev-1.13, $0.0004) | — |
| 2026-11-20 | #176 again: an outside review's fixes (empty evidence or target; noprefix and octopus merges hiding secrets; truncated key masking; scratch paths) | none (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | — (all six were found by an outside review: parsing and git-configuration cases, outside what these four ask) |
| 2026-11-20 | #176 again: scanner matrix (and showRoot, textconv), factory keeps NOT CHECKED, optional follow-up issue | untrusted-input (4 of 4 answered; typesafe/jev-1.13, $0.0005; cut at 40k characters) | yes: the reviewers' text went into a public issue body as it was, so an `@name` in it would notify a real person and a newline could forge checklist items; fixed (one line, a zero-width space after `@`). No shell: `gh` gets argv and `-f` is a raw string |
| 2026-11-20 | #177 factory: base-check worktrees of their own, swept at session start; reviewers check parsers under other settings | none (4 of 4 answered; typesafe/jev-1.13, $0.0002) | — |
| 2026-11-20 | #177 again: retro scratch by location (R1), JSON masked value by value (R2) | none (4 of 4 answered; typesafe/jev-1.13, $0.0004) | — (both found by an outside recheck: a substring match and serialized-text masking, outside what these four ask) |
| 2026-11-20 | #178 release: factory 0.28.0, inspector 0.9.0, retro 0.3.0 | none (4 of 4 answered; typesafe/jev-1.13, $0.0002) | — |
| 2026-11-20 | #179 docs: rules with how each is held, factory stabilization plan, inspect case file | none (4 of 4 answered; typesafe/jev-1.13, $0.0004) | — (docs only) |
| 2026-11-20 | #180 inspector audit: the history scan reads files marked -diff or binary | none (4 of 4 answered; typesafe/jev-1.13, $0.0002) | — (the bug was found by /inspector:inspect, not by these four) |
| 2026-11-20 | #181 inspector, retro: tests that run on Windows, and a Windows job in CI | none (4 of 4 answered; typesafe/jev-1.13, $0.0001) | — (tests and CI only) |
| 2026-11-20 | #181 again: Windows CI fixes (golden normalizer, forbidden names, UTF-8 for every subprocess text call) | none (4 of 4 answered; typesafe/jev-1.13, $0.0005) | — (the encoding gap was found by the pytest-windows job, not by these four) |
| 2026-11-20 | factory tests: the engine fake keys files by one path form on Windows too (fix/factory-windows) | not run: INCOMPLETE, 0 of 4 answered (HTTP 401, no decision-model key on this machine) | — (nothing was checked; tests and CI only) |
| 2026-11-20 | #183 retro: mask() covers ghu_/ghs_/ghr_, Authorization headers and curl -u/--user | none (4 of 4 answered; typesafe/jev-1.13, $0.0004; run on 0bebcfc, after review round 2) | — (the round-2 findings, empty side of `-u`, other Authorization schemes, argument lists, a closing quote, came from the factory reviewers, outside what these four ask) |
| 2026-11-20 | #184 brain-hud redact_secrets: config-subcommand secrets, ?key=/?sig=, quoted Authorization, curl -u forms (PR #194) | none (4 of 4 answered; typesafe/jev-1.13, $0.0004; run on 2cc81a9, after review round 2) | — (the round-1 and round-2 majors, NTLM backslash, flag forms, greedy flag value, came from the factory reviewers, outside what these four ask) |
| 2026-11-22 | #196 retro mask(): ARGV_USER_RE and EMAIL_RE backtracking (PR #197) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on cc040a2) | — (the exponential and quadratic regex shapes, and the old-vs-new email behaviour differences, were found by the timing audit and the differential test, outside what these four ask) |
| 2026-11-22 | #185 inspector decide: scrub() masks credentials in every decision-model body (PR #199) | none (4 of 4 answered; typesafe/jev-1.13, $0.0006; run on 89fec99, after review round 4; the diff was cut at 40k characters, so INCOMPLETE: the check read only the start of the diff) | — (nothing changed because of it; the review rounds found the real issues, and this PR's diff is mostly a regex file and its tests, which the four questions do not cover) |
| 2026-11-25 | #200 inspector: one BOM-tolerant reader for run-folder JSON (`leadsio.read_json`), long Windows paths in prompts | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on b6999ad) | — |
| 2026-11-25 | #186 inspector: one reader of OPENROUTER_API_KEY (`decide.api_key`); a malformed key is never sent or printed | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 4408297) | — (the leak was in the error path; none of the four questions asks about what an error message carries) |
| 2026-11-25 | premerge eval table: `merge=union` in `.gitattributes` | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 0d914dd) | — |
| 2026-11-25 | `.claude/skills/fix-issue`: the issue-to-PR procedure as a project skill | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on cffafdf) | — |
| 2026-11-25 | retro trace: "Blocked or denied" lists refusals only (`refused()`) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 8d42792) | — |
| 2026-11-25 | inspector: GitHub reads through REST where GraphQL is refused; `--unit` works the named unit | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on baf8744) | — |
| 2026-11-25 | inspector: scrub the decision-fix eval bodies; decide ARGV_USER_RE masks a cut-off list (inspector run lead) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 71a50c8) | — |
| 2026-11-25 | retro mask(): inspector's token, bearer and X-Api-Key shapes (inspector run lead) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 334ca10) | — |
| 2026-11-25 | #198 retro mask(): ARGV_USER_RE also ends a value at a line end or the end of the text | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 7537cb2) | — |
| 2026-11-25 | retro mask(): the review fixes of #203 (`\r` ends an argv value, docstring, open item #13) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 9c37330) | — |
| 2026-11-25 | tests: unique test file names, so `pytest plugins` collects (retro R2) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on d003247) | — |
| 2026-11-25 | inspector tests: retro's and inspector's masker copies keep their shared rules identical | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 3b4a04e) | — |
| 2026-11-25 | #195 brain-hud journal.ts: host_layout.py's #184 redaction rules; one shared case list | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on c941737) | — |
| 2026-11-25 | inspector plan.py: a claim waits out a lock being removed on Windows | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 7cd7fe3) | — |
| 2026-11-25 | `.claude/skills/review-pr`: the factory review loop, and `update_branch.py` | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 93aa338) | — |
| 2026-11-30 | inspector review F1-F8: fail-closed audit scripts, colour-safe git, atomic plan (read in two parts: the diff was cut at 40k) | none (4 of 4 answered, twice; typesafe/jev-1.13, $0.0008; run on 23e0d36) | — |
| 2026-12-01 | inspector: #221 re-landed on main (G4 G8 G9 G10), --check-leads, --path scoping and an out-of-scope read rule (#224) | none (4 of 4 answered, twice; typesafe/jev-1.13, $0.0009; part 1, the re-landed #221, was cut at 40k characters and read in part; run on 5bf2d94) | — |
| 2026-12-01 | inspector: the 2026-12-01 review findings 1-11 (eval runners fail closed, scan.py allowlist on a label boundary, board and evidence schemas, required thresholds, skip reasons, remote parsing) | none (4 of 4 answered, per part; typesafe/jev-1.13, $0.0009; the whole diff was cut at 40k, so it was read in two parts, code and config, then tests and docs, each whole; run on ec12f40) | — |
| 2026-12-01 | auditor: `/inspector:audit` moved into a plugin of its own; stale references to its old home | none (4 of 4 answered, per part; typesafe/jev-1.13, $0.0010; the whole diff was cut at 40k, so it was read in three parts, plugins code, root config and docs, then tests, each whole; left out: `auditor/.../decide.py`, a byte copy of inspector's that `test_copies.py` holds, and the case file; run on 5a552cc) | — (the inspector run on the factory found the stale references, lead L26; fixed in this PR) |
| 2026-12-01 | docs: every path the instructions name exists (retro R1); fix-issue after the auditor split (R4) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 434e92f) | — |
| 2026-12-01 | inspector: a parallel run's agents get the scope, the CI test commands, the labels and the ref (from the factory run's recommendations) | untrusted-input, p=0.65 (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on a2b8d3a); after the fix none (4 of 4, $0.0004; run on 5e884e5) | yes: workflow `run:` lines, text from the repository, went into a prompt asking an agent to run them; a command with shell syntax, a control character or over 200 characters is now dropped, and the prompt marks them as repository text |
| 2026-12-01 | retro: a user name in a home path is masked in every form a transcript carries it (inspector lead L27) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 685cd0c) | — |
| 2026-12-01 | brain-hud: compound key names (SECRET_KEY=, PRIVATE_KEY=, SESSION_KEY=) are redacted (inspector lead L7) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on f3dfd54) | — |
| 2026-12-01 | factory: four parsers read the shapes their input really takes (inspector leads L1 L5 L12 L17 on plugins/factory) | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on ca09ca6) | — |
| 2026-12-02 | release: inspector 0.10.0, retro 0.4.0, factory 0.28.1, brain-hud 0.6.14 | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 3d668bf) | — |
| 2026-12-02 | ci: no session link in a pull request's commits or description (retro R5) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 858ed4a) | — |
| 2026-12-02 | inspector: premerge reads a long diff in parts of whole files instead of cutting it (retro R2) | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on 21f2f5c) | — |
| 2026-12-02 | retro: the audit reads the brief an agent was pointed at; a classifier with no verdict is blocked (retro R3, R6) | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on 8a3e8aa) | — |
| 2026-12-02 | inspector: file names git quotes are read as the names they are (sweep after #230) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 457fe03) | — |
| 2026-12-02 | inspector, auditor: compound key names (SECRET_KEY=, SESSION_KEY=) are masked (L7 swept into decide.py) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 913ad21) | — |
| 2026-12-02 | inspector: every agent of a parallel run is given a tool-call budget | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on c0b36c1) | — |
| 2026-12-02 | skills: release, and two fix-issue gotchas, from the second retro (R3, R4, R5) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on ce14be9) | — |
| 2026-12-02 | retro: a budget per case is judged per case, not as the agent's total (second retro R2) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on b76b037, the same tree) | — |
| 2026-12-02 | release: inspector 0.11.0, retro 0.4.1, auditor 0.1.1 | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 43e7834) | — |
| 2026-12-03 | retro: list a session once, at its complete copy, when it spans project folders (retro R10, PR #244) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 0842652, main merged into 5f5c554; the first run, from a session whose network blocked openrouter.ai, answered 0 of 4) | — |
| 2026-12-03 | masking: an argument-list credential ends only at the quote kind that opened it (open-items 13) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 2371a50) | — (the 12 rows, failing first, and a before/after digest of planted values covered it) |
| 2026-12-03 | a file per PR, not a line in a shared one: fragments for eval rows and changelog entries (second retro R1) | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on 073e478) | — |
| 2026-12-03 | release: inspector 0.11.1, retro 0.4.2, auditor 0.1.2 | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 828b5dd) | — |
| 2026-12-03 | fragments: a README keeps each folder alive through a collate (found by release #246's CI) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 6c08f9b) | — |
| 2026-12-03 | router: a mod that suggests the right claudemod tool at the right moment, once per session, never running one | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on ebd37b0) | — |
| 2026-12-03 | agent-audit: a budget per any unit keeps its unit, not eight listed words (lead 2 of the inspector run of 2026-12-03) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 34951b2) | — |
| 2026-12-03 | masking: an escaped quote inside a quoted curl -u credential is part of it (lead 1 of the inspector run of 2026-12-03) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 86cbfc3) | — |
| 2026-12-03 | gates run on the commit as CI checks it out: tools/clean_checkout.py | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on dd8e13f) | — |
| 2026-12-03 | distill: every digest names the other copies of its session (lead 3 of the inspector run of 2026-12-03) | none (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 47ef09c) | — |
| 2026-12-03 | release: auditor 0.1.3, inspector 0.11.2, retro 0.4.3, router 0.1.0 | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on 8f79849) | — |
| 2026-12-10 | factory: a kaizen log of process failures, read back by later runs | failure-as-success p=0.56, untrusted-input p=0.53 (4 of 4 answered; typesafe/jev-1.13, $0.0007; run on 3c85f9b) | no: `keepProcess` only logs (try/catch swallows write errors, `record()` is a side note) and never touches the run's own pass/fail outcome, the same fail-silent pattern `keepNotChecked` already uses; the issue-text carry-over the untrusted-input flag points at is the exact risk two independent security reviews and the approver already traced and accepted, documented in the PR's "Not fixed" section |
| 2026-12-11 | Same PR, rerun after review-pr round 1 (618cde3) | 1 yes: failure-as-success (p=0.67) (4 of 4 answered; typesafe/jev-1.13, $0.0017) | Partly: the fallback it points at (`fs.read` error read as an empty log, then the write replaces the file) is the review's unverified item, a pattern shared with two older writers; tracked as open-items 23, not changed here. untrusted-input no longer flagged after the ACCEPT-only gate |
| 2026-12-10 | Add .cursor/rules/*.mdc coverage to the doc-paths-existence guard (lead 2 of the inspector run of 2026-12-10) | none (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 17afb43) | — |
| 2026-12-10 | Port #226's fail-open fix to plugins/factory/evals/run-all.sh (lead 1 of the inspector run of 2026-12-10) | none (4 of 4 answered; typesafe/jev-1.13, $0.0004; run on 98082dc) | — |
| 2026-12-10 | Scoped slice of issue #191: classify checks the builder can't fix | untrusted-input, p=0.5 (4 of 4 answered; typesafe/jev-1.13, $0.0009; run on d403446) | no: the run's own two security reviews already traced every place check output and the builder's answer flow (regex matching and short note text only, never a shell command, eval or unescaped write) and found no injection; the flag sat at the cut, not above it |
| 2026-12-10 | Deterministic path floor under the factory's approver (CI, manifests, lockfiles, secrets) | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0007; run on 0a8ad90) | — (nothing flagged; the diff is config/matcher/engine logic with no awaits or guards for the check to reason about) |
| 2026-12-11 | Same PR, rerun after review-pr round 1 (5c98db3) | 1 yes: untrusted-input (p=0.53) (4 of 4 answered; typesafe/jev-1.13, $0.0018) | Worth it: the same gap the review found (F2/F4, branch file names into the public issue comment), already fixed in 5c98db3 via shownPath; the flag agrees with the reviewers, nothing more to change |
| 2026-12-11 | factory: check detection runs each python test once | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 566021c) | — (nothing flagged; a pruning rule in check detection, logic the four questions do not cover) |
| 2026-12-11 | Same PR, rerun after review-pr round 1 (3737c0d) | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0003) | — (nothing flagged; the review found a fail-open the four questions missed: a dropped acceptance check while the round stays green) |
| 2026-12-11 | factory: bring #257 and #258 to main (they merged into #256's branch after #256 merged) | untrusted-input (4 of 4 answered, 1 yes; typesafe/jev-1.13, $0.0018; run on 00a90c8) | not changed here: #258's paths were escaped in its review (shownPath); #257's tool name from check output goes into a code span unescaped, minor, noted in the PR for #257's follow-up |
| 2026-12-11 | docs: a learning log per retro, with the loop and the learning curve | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0015; run on 753b7ca, read in 4 parts; first run on ddd0d5d also none) | — (nothing flagged; docs and two skill lines) |
| 2026-12-11 | factory tests: a PROCESS marker in an APPROVE still reaches the path floor | none (4 of 4 answered; run on ae5c8bf) | — |
| 2026-12-11 | factory: stop review rounds that don't converge; the PR lists open majors (#259, part 1) | none (4 of 4 answered; typesafe/jev-1.13, $0.0004; run on 3813f56) | — |
| 2026-12-11 | retro: agent-audit counts a read-only break only outside scratch | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on afff815) | — (nothing flagged; a shell-parsing rule the four questions do not cover) |
| 2026-12-11 | skills: fix the class, review the fix, keep what was noted (from the inspector run of 2026-12-11) | none (run on a04f1e3) | — |
| 2026-12-11 | factory: a findings section said twice counts once; fixed leftovers leave the file | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0004; run on d3286ea) | — (nothing flagged; parser dedupe and file pruning are logic the four questions do not cover) |
| 2026-12-11 | factory: keep what a run saw and didn't settle | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0004; run on 4b76a48) | — (nothing flagged; the memory between rounds and the leftovers file are logic the four questions do not cover) |
| 2026-12-11 | factory, tools: the inspector's leads on today's merges (lost claims, file forms, fragment names, tool names) | none (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on 17e0d5e) | — |
| 2026-12-11 | factory tests: the INTAKE helper ends its extra lines with a newline | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on dd56f5a) | — (nothing flagged; a test helper) |
| 2026-12-11 | tools: open items are fragments too, numbered at the release | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0003; run on 5b08506) | — (nothing flagged; a collate/check rule the four questions do not cover) |
| 2026-12-11 | review-pr: report before offering the fix review; own PRs only | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on e2b6622) | — (instructions only; nothing flagged) |
| 2026-12-11 | skills: fix-issue gotcha for clean_checkout before the commit; run-log rows | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 2c6492c) | — (nothing flagged; skill text only) |
| 2026-12-11 | factory: tell reviewers a scratch git repo under /tmp is allowed (retro:distill finding R1) | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on c2beda0) | — (nothing flagged; the diff is one added sentence in a prompt string, no logic) |
| 2026-12-11 | Same PR, rerun after review-pr round 1 (6dea7e3) | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0001) | — (nothing flagged; the review found 8 wording/test issues the four questions do not cover: a prompt claim false in one run kind) |
| 2026-12-12 | retro: agent-audit's scratch parser fails closed (review of #263) | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0004; run on 205401f; earlier runs on b60d821, e49631f and 3551b4d also 0 yes) | — (nothing flagged; three rounds of fail-opens were found by the factory reviews, not by these four questions) |
| 2026-12-12 | release: factory 0.29.0, retro 0.4.4 | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0009; run on f5207aa, read in 2 parts) | — (nothing flagged; versions, dates and collated fragments) |
| 2026-12-12 | ci: a PR ready to merge carries a review record of its head | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0004; run on 3b6dc88; first run on 1d3f7ae also none) | — (nothing flagged; the factory review found 4 bypasses the four questions don't cover, fixed in 3b6dc88) |
| 2026-12-12 | factory: a findings heading with no colon starts a section; a later finding on another line is kept | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 262e2b8, rerun on 05a4c5a after the review) | — (nothing flagged in either run; the factory review found a slow regex (ReDoS) on reviewer output, which the four questions do not cover) |
| 2026-12-12 | retro: agent-audit does not read a variable whose value holds whitespace | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0008; run on 3ff0f28, rerun on 29cee34 after review rounds 1-3) | — (nothing flagged in either run; the three factory review rounds found the parser's holes, which the four questions don't cover) |
| 2026-12-12 | skills: two lessons of the day's retro; two checks to build as open items | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0001; run on 37f0b20) | — (nothing flagged; two skill lines and an open-items fragment) |
| 2026-12-12 | factory, review-pr: the findings message says when it is a copy; a reviewer's report ends its turn | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0002; run on 341eae6, rerun on 4a00d9b after the review) | — (nothing flagged; a prompt line, a tool answer, two skill lines) |
| 2026-12-13 | factory: every closing marker reads in its Markdown forms | 0 yes (4 of 4 answered; typesafe/jev-1.13, $0.0005; run on 488de0c, rerun on d36c1f9 after the review) | — (nothing flagged in either run; the review found a narrowed separator (a value on the next line) the four questions do not cover) |
| 2026-12-17 | factory, inspector: fixes of the 2026-12-15 external review (F1-F4, I1-I3) and of its factory review | not run: INCOMPLETE, 0 of 4 answered (HTTP 401, the decision model's key expired) | — (nothing was checked; the factory review (security, code, skeptic) and the tests covered the change) |
| 2026-12-18 | release: factory 0.29.1, inspector 0.11.3, retro 0.4.5 | not run: INCOMPLETE, 0 of 4 answered (HTTP 401, the decision model's key expired) | — (versions, dates, the README line and the collated fragments; nothing was checked) |
