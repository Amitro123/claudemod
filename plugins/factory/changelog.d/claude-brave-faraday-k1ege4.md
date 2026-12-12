- Fixed: a reviewer that listed its findings again under a heading with no colon (`## Findings`, `**Findings**`,
  `FINDINGS`) had each counted twice. Such a heading now starts a section, as `FINDINGS:` does.
- Fixed: a later section's finding on another line of a file an earlier finding named, with the same severity, was
  dropped as a repeat. Two places on one file are one finding now only when either names no line or their lines
  meet (`a.ts:12` and `a.ts:12-14`).
