- Fixed: `merge_verdicts.py` copied every key of a verdict's `corrected` onto the merged lead after its verdict and
  provenance were set, so a malformed verdict could change the lead's verdict, `id`, `where` or `verified_by`, or clear
  the independent-check warning. `corrected` may now set only `category`, `reach`, `reach_when`, `test_kind` (strings)
  and `query_run` (an object); any other key, a wrong type, and a `verdict` outside REAL, REAL-LOW, NOT REAL and
  UNVERIFIABLE are exit 2, naming each.
- Fixed: a run's plan (`plan/expect.json`) that was there but unreadable, not JSON, or not in plan.py's shape read as no
  plan, so `merge_verdicts.py` skipped the check that every planned verdict file is merged. It is now exit 2 with
  nothing written; with `--partial` the merge goes on and says completeness is unknown.
- Fixed: the release gate (`evals/gate/check_run.py`) compared merged leads with leads by count per `where`, and took
  one verdict per `where`. Two leads at one `where` could swap verdicts, a lead could repeat in place of another, and a
  NOT REAL of one could excuse dropping the other. `merged.matches_leads` now binds each merged row and each verdict to
  its lead by `id` (else by `where`; a merged row must keep its lead's `where`, and its `id` when every lead has one), and checks its verdict against that lead's own, the verdict values, and that no
  lead repeats; `verdicts.no_orphans` refuses an unknown `id` and two different verdicts for one lead. Rows of a run
  without ids whose `where` fits several leads are never guessed: they are checked by count, as before.
