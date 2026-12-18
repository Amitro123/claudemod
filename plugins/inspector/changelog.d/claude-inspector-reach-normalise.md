- Fixed: a lead with `reach: default-on` and a `reach_when` condition, which references/labels.md calls
  `conditional`, kept `default-on` through the merge; `merge_cards.py` only warned (lint L3), so the count per reach
  was wrong (3 of 18 leads on a live run, issue #292). `leadsio.normalize_labels` now sets it to `conditional`, keeps
  what was written under `reach_as_written` and logs it under "Labels normalized" in `dedupe.md`. `lint_leads.py` L3
  still warns on the same pair before the merge and says the merge sets it.
- Changed: a `reproduced` lead names the caller path from the entry point (the CLI command, hook or tool that reaches
  the function) in `probe_input_source` (case-reader, sweeper), and the verifier runs the lead's input through that
  entry point, not only the function (verifier, references/verify.md). On the same run both false positives were
  reproduced in a function whose only caller failed earlier, so the proposed change did nothing.
