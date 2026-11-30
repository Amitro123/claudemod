# Follow-up units: when no title says fix

The fix verdict reads titles and commit subjects. A history that is a chain of follow-up PRs ("Close the gaps left by #N",
"Guard remaining inputs", "notify instead of retry") has no fix by that reading, so the collector would end with
`likely fixes: 0` and no plan. Two things keep that from happening.

## Follow-up signals (automatic)

A unit that is not a fix, has code changes (not docs-only, not tests-only) and is not a removal is a **candidate** when its title,
commit subjects or PR text says it follows an earlier change:

- phrases: `left by`, `follow-up`, `follows up`, `remaining`, `close/fill the gaps`, `gaps left/in/from`, `siblings`, `leftovers`,
  `incomplete`, `missed`, `same bug/issue/problem/gap`, `earlier/previous/prior change/pr/fix/release`, `still miss/leak/break/fail`;
- an earlier unit `#M` (older than this one, in the history read) named in the same text, which the summary shows as `names earlier #M`.

A bare `#N` is no signal, and a title that starts as a feature ("Add the remaining validators") is a candidate only when it names
an earlier unit. What happens next depends on the run:

- **0 likely fixes by title:** the candidates are worked as fixes (`is_fix`, tag `follow-up-candidate`), the signals are the
  reason, and the summary says `0 likely fixes by title, N candidates by follow-up signals worked as fixes (#a, #b)`. The level is
  inferred: read the diff before you call anything a bug.
- **at least one likely fix:** the regex verdict stands, nothing is promoted over it, and the candidates are listed
  (`follow_up_candidates` in evidence.json, a line in the summary) so you can name the ones you want.
- **no fix and no signal:** the summary says how to name units by hand.

## Naming units (explicit)

- `--treat-as-fix '#N'` (repeatable): the unit is worked as a fix, whatever the verdict says. The work window is not narrowed, so
  the other units keep their verdicts; the unit must be inside the window. A removal is never promoted. Naming units turns the
  automatic promotion off for the run: you chose.
- `--unit '#N' --unit '#M'`: work exactly those units, each as a fix, and nothing else. `--dossier` and `--show` print one unit
  and refuse several.
