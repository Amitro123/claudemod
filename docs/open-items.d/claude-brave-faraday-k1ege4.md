## Limits by design (no change planned)

| | The factory's findings parser (`plugins/factory/hooks/flow.ts`, `parseVerdict`) pairs a summary's finding with the detailed one only when their lines meet, so a summary that cites a nearby line (`a.ts:12` for a finding at `a.ts:13`) counts it twice. So does a comma after a line, read as a column (`a.ts:10,20` against `a.ts:20`; inspector 2026-12-13, L2) | Pairing by file alone dropped a distinct finding (open item 27). A double count shows one finding twice; counting more is the safe side. |

## Planned, not built

| | `fileOfWhere`'s strip of a trailing line (`(?::L?\d+(?:[:,\-–]\s*L?\d+)*)$`) is tried from every `:` of a place, so a reviewer's place of `a.ts` and 100,000 `:1` takes 3.6 s in bun (quadratic; found in the review of #283, on main before it) | `plugins/factory/hooks/flow.ts` (`fileOfWhere`) | A reviewer's answer is model output a PR diff can steer, and the factory parses it synchronously; a real place is short, so it costs only with a degenerate one. | Strip the line suffix from the end by hand (scan back over digits and separators), or cap a place's length before parsing; a timing row of a long `:1` run. |
