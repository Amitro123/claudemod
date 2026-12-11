- Added: a kaizen log of process failures, `.factory/kaizen.jsonl`. The intake, the builder and the approver may end with a `PROCESS:` / `PROCESS WHY:` pair when a run hit a failure of the factory's process itself (a tool or environment gap no change can fix, a repository detail a step read wrong), not a bug in the feature's code; the factory appends it as one JSON line (run, role, round, date), and the last 10 entries go, capped and quoted as data, into later runs' intake and spec-writer prompts (`hooks/kaizen.ts`). The marker changes no decision and never blocks a run; `docs/open-items.md` stays for code bugs.
- Fixed (review of this PR, factory security/code round 1): `oneLine` cleaned C0 controls but left C1 controls
  (e.g. NEL) and bidi override/isolate characters, which could read as a new line outside an entry's `> `
  quote; both are stripped now. `.factory/kaizen.jsonl` also grew without bound — every intake and spec-writer
  spawn reparsed the whole file even though only the last 10 entries are ever shown; a write now trims it to
  the last `KAIZEN_MAX_LINES` (200).
- Fixed (review-pr of this PR): the intake's `PROCESS:` marker is kept only when it accepts the request, so text
  from a rejected or questioned request no longer reaches the next runs' prompts; U+061C (Arabic letter mark) is
  now stripped with the other bidi controls, and the sanitiser's invisible ranges are written as escapes.
