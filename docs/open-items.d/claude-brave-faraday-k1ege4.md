## Limits by design (no change planned)

| | The factory's findings parser (`plugins/factory/hooks/flow.ts`, `parseVerdict`) pairs a summary's finding with the detailed one only when their lines meet, so a summary that cites a nearby line (`a.ts:12` for a finding at `a.ts:13`) counts it twice | Pairing by file alone dropped a distinct finding (open item 27). A double count shows one finding twice; counting more is the safe side. |
