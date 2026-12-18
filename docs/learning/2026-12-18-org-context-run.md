# 2026-12-18: inspector, factory, retro and auditor run on another repository (org-context)

The first time the plugins were run end to end on a repository other than this one:
[`Amitro123/org-context`](https://github.com/Amitro123/org-context), a Python scanner and MCP server.
- **Size:** 182 commits and 63 PRs, at `18c1cd8`.
- **What ran:** each plugin as its docs describe it, from this checkout (`6eaf42f`). The installed copies were not used.
- **Question:** what does each plugin find on code it was not built around, and what does the run say about the plugins themselves?

## What each plugin found on org-context

| Plugin | What ran | Result | Cost / time |
|---|---|---|---|
| inspector | the whole history: collector, RUN PLAN, 1 brief writer, 4 queue case readers, 3 sweepers (code, docs, outside-in), merge, crosscheck, 2 verifiers | 12 cases in depth of 15 fixes; 18 leads, then **16 REAL-LOW and 2 NOT REAL** after verification, 0 REAL, 0 security; culprit agrees with blame on 10 of 12 cases | about 40 min wall clock; 10 sub-agents, 204 calls, 0 failed |
| factory | `review` of org-context PR #63 against its base, from a headless `claude -p --plugin-dir plugins/factory` inside a clone (see "Gaps", 2) | deep route (code on opus); **0 blocker, 0 major, 7 minor**; the skeptic upheld all 7 and called one overstated; 2 then reproduced by hand | 2:29, $1.35 API-equivalent |
| auditor | `scan.py --ref HEAD` and `--range` over the whole history | 2 placeholder keys in tests, no real secret | seconds |
| retro | `agent-audit --latest` and `distill`'s `trace.py` on this session itself | the budgets below, and three accounting bugs in agent-audit (#290) | seconds |

What went to org-context: issues #65-#76, one per change. Each says which plugin found it and at what level.

**Class that dominated (inspector):** silent omission. A parser drops an input form without an `omitted_declarations` count.
- org-context set itself a no-silent-drop rule in its PR #52, and 6 of the 16 leads are siblings it still misses.
- The seam with the most fixes is `cli.py`: one early commit is the culprit of 4 later fixes, and the history has 8 fix-of-fix chains.

**Agreement between plugins:** the inspector's docs lead on PR #63 and the factory's F4/F5 found the same docs drift around `find_capabilities` independently. That is the strongest corroboration in the run. It is still one sample.

## How each plugin did (the eval)

| | Worked as designed | Gap seen | Where it went |
|---|---|---|---|
| inspector, pipeline | Every phase ran in order with no stop. The claim queue held: a reader that sent 3 claims in a loop, against its brief, was refused by the script (exit 4), so code enforced what the brief asked. Crosscheck flagged 2 culprit disagreements (#25, #1), and in both the reader was right: blame saw a reformat. | none | - |
| inspector, verify | Both false positives were caught. Without the verifiers, a `UnicodeDecodeError` lead would have shipped as *reproduced, broken-flow*; the scan fails earlier on the same input, so the proposed fix changes nothing. | A reproduced lead is reproduced on the function, not through the entry point | #292, 2 |
| inspector, labels | - | 3 of 18 leads had `reach: default-on` with a `reach_when` condition. `merge_cards` warns but doesn't correct, and the verifiers corrected 2 of them | #292, 1 |
| factory, review | Routing read the diff right: auth or permissions touched and test expectations changed, so it chose the deep review. The skeptic's verdicts held when checked: F1 and F2 reproduced on a real scan. F5 is the same bug PR #63 set out to fix, which the PR's author and its own review missed. | The reviewers ran no code: no checks (headless, the question went unanswered), and Bash refused for pytest and ruff | #291, 2; open item 1 |
| factory, reach | - | The tools act only on the session's repository, so reviewing another repository took a headless CLI. Its first try with a blanket bypass was refused | #291, 1 |
| retro, agent-audit | Per-unit budgets were judged right in the flags (25 per case × 3 = 75). Owners were sensible: the brief writer took 6 calls, so `model` suggested a smaller one. | Running agents blamed for missing files; every queue reader credited with all 12 cards; the table showing 25, not 75 | #290 |
| retro, distill | The digest is exact: 51 calls and 1 failure, the auto-mode refusal and the call that worked after it. No retry loops. | none | - |
| premerge | - | Not run: no `OPENROUTER_API_KEY` in the environment | no-change |

### Budgets measured (agent-audit, one run: a starting point, not a measurement)

| Agent type | Runs | Calls | Brief's budget | Suggested |
|---|---|---|---|---|
| inspector:case-reader | 4 | 34-39 for 3 cases each | 25 per case | 49 for a reader of 3 cases |
| inspector:sweeper | 3 | 8-20 | 25 | 25 |
| inspector:verifier | 2 | 2-3 at audit time, 13-22 at the end | 25 | re-measure (the audit ran while they worked: #290, 1) |
| brief writer (general-purpose) | 1 | 6 | 15 | 8, or a smaller model |

## What to improve, in order

1. **#290 (retro):** agent-audit's three accounting bugs. Each makes an audit of a background or queue run read worse than it was. Small, and test-first.
2. **#292, 2 (inspector):** prove a reproduced lead through the entry point. That is where the run's false positives came from, and only the verifiers stopped them.
3. **#291, 2 (factory):** a review's reviewers should run what they review. Every major in the 2026-12-11 retro came from running code, and here the reviewers ran none.
4. **#291, 1 (factory):** a `repo` argument, or a documented headless recipe, so the factory can review a repository other than the session's.
5. **#292, 1 and 3 (inspector):** normalise `reach` in the merge. Classify docs drift as missing, intentional or unexplained (from google/elephant-goldfish-model's drift report).

## Numbers for the learning curve

| Run | Leads (not real) | Reproduced leads that held | Factory findings (refuted) | False "missing" in agent-audit |
|---|---|---|---|---|
| 2026-12-18 org-context | 18 (2) | 4 of 5 (the 5th: NOT REAL) | 7 (0) | 2 of 2 verifiers (both still running) |
| next run on another repository | | expected: 5 of 5 once #292 lands | | expected 0 after #290 |

Artifacts of the run (not committed): the inspector's evidence, cards and verdicts; the factory's run record; the agent-audit report. A repeat run regenerates them from org-context at `18c1cd8` with the commands above.
