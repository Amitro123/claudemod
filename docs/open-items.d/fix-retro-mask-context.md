## Limits by design (no change planned)

| | JSON text encoded twice (`\\\"password\\\": \\\"x\\\"`, a JSON string holding JSON, dumped again) is not masked by inspector's `mask_secrets` or retro's `mask()`; once encoded it is (2026-12-18, found porting the rules to retro) | Each extra level of escaping is another shape. The masked paths (a digest's decoded data, the trace CLI) see one level; masking every level trades for false positives on backslash-heavy text. |

## Planned, not built

| | A connection URL cut between its `:` and `@` keeps the start of its password: `URL_USERINFO_RE` needs the `@`, and retro's `Call.brief()` cuts a command at 160 characters (`… psql postgres://admin:PwZx9Z…`); inspector's copy has the same rule (factory review of the retro port, F1) | `plugins/inspector/skills/inspect/scripts/decide.py` (`URL_USERINFO_RE`, copied to retro and auditor) | Up to the cut, a password's front reaches a digest; before the port retro let the whole password through | Also match a userinfo that runs to the end of the text or to a cut mark (`…`) with no `@`, in inspector's rule and its copies (one PR), with a cut row in each table |
