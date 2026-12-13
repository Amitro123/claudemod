- Fixed: a reviewer that listed its findings again under a heading with no colon (`## Findings`, `**Findings**`,
  `FINDINGS`) had each counted twice. Such a heading now starts a section, as `FINDINGS:` does.
- Fixed: a later section's finding on another line of a file an earlier finding named, with the same severity, was
  dropped as a repeat. Two places on one file are one finding now only when either names no line or their lines
  meet (`a.ts:12` and `a.ts:12-14`).
- Lines are read in every form a reviewer writes (`#L12`, `:L12`, `(12)`, `:12,5`, an en-dash range), and a heading
  with a note (`## Findings Summary`, `FINDINGS (summary):`) starts a section too. The heading test runs in linear
  time on a long line.
- Fixed: every closing marker an agent writes (`UNDERSTOOD`, `NOT CHECKED`, `TESTS`, `CANNOT FIX`, `PROCESS`,
  `FIXED EARLIER`, `SIZE`, the intake's `INTAKE` and fields) is now read in its Markdown forms too: under a heading
  (`## NOT CHECKED:`) or bold then colon (`**NOT CHECKED**:`). Before, a reviewer's unverified items in those forms
  were lost from the PR's "Not verified" list and the kaizen lines, and the run counted the marker as missing.
- A marker's value written on the next line is still read (as before), a carriage return no longer keeps a TESTS
  line in the builder's summary, and the run's "missing a marker" stat counts VERDICT missing exactly when no
  verdict line is read (prose naming `VERDICT:` counted as one).
