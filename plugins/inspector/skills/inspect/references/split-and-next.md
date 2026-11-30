# Several investigators, and one step per call

## Several investigators below 7 cases

Up to 6 cases the plan starts one `investigator`. To split 2 to 6 cases anyway, plan with `--investigators K` (balanced by case count) or
`--group-by seam` (cases that share a code file or a component, other than docs, tests and the root, stay with one investigator; the
rest are split), or both (the seam groups are packed into at most K). The cut-off is stated in plan.md. Each investigator writes
`leads-<k>.json` and `case-file-<k>.md`; plan.md's `collect-1` and `collect-2` merge them (`merge_cards.py --leads ...`, then
`merge_case_files.py`), and `--phase verify` keeps the split. A run of 7 or more cases, or with `--per-case`, already uses case readers
and refuses these flags. One group is the usual single investigator.

## One step per call

`plan.py --run <run folder> --next` does the next thing and stops: while agents are left it prints which to start and runs nothing; when
only script steps are left it runs the first (merge_cards, crosscheck, merge_case_files, `--phase verify`, merge_verdicts, handoff)
and names the next. It runs only those scripts of this folder, as plan.md writes them, with every path argument inside the run folder (or
the planned case file), without a shell; a step plan.md does not show in that exact form is not run, and the command says so. With the
model-router plugin's two work calls per prompt, this lets one call finish a script step.
