# Case file template

Keep the sections and their order. Write "none" in a section with nothing in it; don't drop it.
Every claim carries its level: **[reproduced]**, **[read]**, **[blame]** or **[inferred]**
(ground rule 1 of SKILL.md).

```markdown
# Case file: <project>, <scope>

<date> · <U> units read · <F> fixes (corrected count) · <W> cases worked in depth · <I> from titles only

## Verdict

3-5 sentences: what kind of project this is, the classes of bug that dominate among the worked
cases, the seam that breaks most, and what is still open.

## The brief

What the project promises, as a list, each with its component and source. The seams.

## The pattern board

| Class | Worked | From titles | Components | Example |
|---|---|---|---|---|

| Seam | Cases | Through what |
|---|---|---|

Then one short paragraph per real pattern (2+ cases): the cases, the shared cause, what each fix
assumed. Chains as `#A → #B → #C` with what each link assumed.

## Hotspots

The code files fixes return to, and why (one line each).

## Cases

The case cards, largest pattern first; within a pattern, oldest first. The cards worked from
titles only go last, one line each.

## Out of scope reads

When the run was scoped with `--path`: every file the investigator read outside it (an infrastructure template, a dashboard
export, another module), with the reason, and which lead or claim used it. A lead whose `where` is there carries `out_of_scope: true`. Write
"none" when everything read was inside the paths, or when the run had no `--path`.

## Open leads

| # | Level | Where | What breaks | Impact (its own level) | Breaks (promise or sibling of) | Class | Seam | The change it needs | Test that proves it |
|---|---|---|---|---|---|---|---|---|---|

Level: reproduced | read | suspect; add `[needs-host-check]` when the impact depends on host
behaviour nobody observed (its impact level is then `unverified`). Label rules (security gate with `security_actor`, needs-host-check, `change_status`, `reach`/`reach_when`, traced claims, `not_verified`): references/labels.md. `security` needs `security_input`, `security_boundary`, `security_sink`, `security_actor`.
Each lead also carries `change_status`, `reach`, optional `reach_when` and `not_verified`. Ranked as SKILL.md step 5 says: a broken promise a user hits,
then a seam with a fix-of-fix history, then the rest; reproduced first within each. A row with no
promise and no sibling in Breaks belongs under Recommendations, not here.

After the table, put the same open leads in a fenced ```json block (the objects the investigator's hand-back carries), not only a table.

### Checks against the source of truth (optional)

Only when the repository has a data pipeline (a job that ingests from an external system into a table that dashboards read). One reconciliation check per pipeline, written for a human or a later session with access: references/reconcile.md.

### Checked and clear

One line each: what was checked, and how it is handled.

## Recommendations

- A regression test per seam that broke twice.
- A rule for CLAUDE.md / .claude/rules/ per class that recurred 3+ times: the rule, the cases
  behind it.
- Process: where fixes keep missing copies or tests, what check would catch it.

## Not investigated

What you skipped and why: the units past the budget (by label, so a later run can scope to them), the collector's Warnings (shallow,
truncated), no host access, binary files.

Investigated through <sha>
```

Several investigators each write a case file in this shape. `scripts/merge_case_files.py <case-file-1.md> <case-file-2.md> --out <run>/case-file.md` (`--leads-out` also writes the merged leads) merges them: the header's cases-worked count is recomputed from the distinct cards, the open leads are merged with merge_cards.py's rules (an `id` on each, the table written again), and each free-text section keeps its writer's text under `Investigator <k>`. Files of different runs (units, fixes or ref) are refused.
