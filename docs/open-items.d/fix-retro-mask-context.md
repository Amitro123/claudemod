## Limits by design (no change planned)

| | JSON text encoded twice (`\\\"password\\\": \\\"x\\\"`, a JSON string holding JSON, dumped again) is not masked by inspector's `mask_secrets` or retro's `mask()`; once encoded it is (2026-12-18, found porting the rules to retro) | Each extra level of escaping is another shape. The masked paths (a digest's decoded data, the trace CLI) see one level; masking every level trades for false positives on backslash-heavy text. |
