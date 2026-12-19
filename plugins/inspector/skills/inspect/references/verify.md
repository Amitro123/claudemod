# Verify: the flow after the case file exists

The investigator and the case-readers find leads; they also grade their own work. This flow adds
two checkers that did not write the leads. Run it before the leads go to anyone who will act.

**Required.** Verification is a required step before leads are presented as findings. Skipping it means saying so in the first line of the report; `handoff.py` also puts an `UNVERIFIED: N of M ...` banner first when any lead has no verdict. Start `inspector:verifier` by type (references/parallel.md), from the prompts `plan.py` wrote.

1. **Chunk.** `python3 "<skill_root>/scripts/plan.py" --run <out> --check-leads` first (writes nothing: BOM, array, `where`, the merge scripts' shapes; exit 2 names the fix). `--run <out> --phase verify` runs that check, then splits `<out>/leads.json` into chunks of
   8 (9 when one or two would be left over), keeping `where` exactly as written, and writes `plan/chunk-<k>.json` and `plan/verifier-<k>.prompt.md` (and
   `plan/docs-checker.prompt.md` when a lead needs a host check). The investigator's JSON block or the cards'
   `complete.siblings` become `leads.json` first (merge_cards.py, or the investigator's own file).
2. **Verify, in parallel.** Start one `verifier` per chunk, all in one message: `Read <out>/plan/verifier-<k>.prompt.md and follow it`.
   The prompt gives the repository, the ref (`Investigated through <sha>`), the chunk and the file to write,
   `<out>/verdicts-<k>.json`. Cost: about 100k tokens per 11
   leads. It is the most useful money in the run: it catches downgraded and mislabelled leads. A reproduced lead is re-run through its entry point (the CLI command or tool that reaches the function), not only the function: a caller that fails earlier makes the fix change nothing. Its code path is read first, as a saved probe is; it runs only if that shows no credentials, network, installs or outside writes, from a copy at the ref with an empty environment, else it is read, not run (agents/verifier.md).
3. **Public-tool doubts, once.** The plan starts one `docs-checker` with one question per lead flagged `needs_host_check`
   whose doubt is how a public tool is documented to behave (the flag's text is the question). It replies with a JSON
   array: save the reply, unchanged, as `<out>/docs-answers.json`, then start the verifier of the chunk that holds those
   leads (the plan marks it): it judges them with the answers. `merge_verdicts.py --docs` (in the plan's command) also puts
   each answer on its lead and the handoff prints it beside the doubt (`docs: ...`). A doubt about your own deployment or data is not a
   docs question; leave it `UNVERIFIABLE`.
4. **Merge.**

```bash
python3 "<skill_root>/scripts/merge_verdicts.py" --leads leads.json \
  --verdicts verdicts-1.json verdicts-2.json --out merged.json [--drop-not-real]
```

   Each lead gains `verdict`, `verified_by`, `false_claims`; corrected labels replace the
   lead's, with `original_category` / `original_reach` kept; `not_verified` grows by what the
   verifier could not settle. A lead with no verdict is `unverified`. Exit 2 means a verdict names
   a `where` that is not in the leads, or a file is not a JSON array: fix it, do not merge around it.
5. **Hand off.** Run `python3 "<skill_root>/scripts/handoff.py" --cards merged.json --out open-bugs.md`
   (`--cards` takes a .json file, a folder of *.json, or `-` for stdin; `lint_leads.py` and
   `crosscheck.py` read the same way, and malformed JSON structure exits 2 before any file is written). Leads with verdict `NOT REAL`
   are listed apart under "Rejected by the verifier", never in the action table (drop them
   entirely with `--drop-not-real`, or `--drop` each one). `UNVERIFIABLE`
   leads are handed off marked as such, with `would settle: ...`; the verifier's evidence prints as `verifier: ...`. `REAL-LOW` goes with its
   corrected labels. If any lead has no verdict, the handoff's first line is `UNVERIFIED: N of M leads were not checked by an independent verifier; treat them as candidates, not findings.` (no banner when all have verdicts; NOT REAL leads count as verified).

## What it is not

The verifier reads code at the ref and runs probes on copies. It never replaces production
evidence: a lead about data, a pipeline or a deployed service still needs the check in
references/reconcile.md. Its verdict is a stronger reading, not an observation of production.
