# Releasing the inspector plugin

A version bump is its own small PR, made only after every item below passes. The component tests
cover scripts one at a time; the checker covers the hand-offs between agents, files and scripts, where
past failures lived.

## Before a bump

1. **Full CI suite green** on the commit to be released: `python3 -m pytest tests -q` and
   `bash evals/run-offline.sh` from `plugins/inspector`, plus `claude plugin validate plugins/inspector`.
2. **`tests/test_doc_commands.py` passes.** It runs, as written, the script commands shown in the inspect skill's
   `SKILL.md` and `references/` and in `agents/` (the audit's are run by the auditor plugin's
   `tests/test_audit_doc_commands.py`). It does not cover `CHANGELOG.md`, `docs/`
   (dated records) or this file's own `evals/` commands.
3. **Run-artifact check on a real or acceptance run.** Finish one parallel run (references/parallel.md,
   then verify.md), then:
   `python3 evals/gate/check_run.py <run folder> --release [--skip-reason <invariant id>=<why> ...]` (a run the collector planned has `plan/expect.json`; the reader ids,
   sweeper files and verifier chunks then come from it, and `plan.phases` fails when a phase left its outputs
   missing. For a run without a plan add `--expect <reader ids you started>`.)
   Exit 0 required: every invariant `pass`, or `skipped` with a `--skip-reason` (in `--release` mode an
   unexplained skip fails the check and is listed under `unexplained_skips`; the reason is in the report; copy it
   into the PR). Exit 1 is
   a finding to fix, exit 2 is a wrong invocation. The checker only reads the run folder. If a folder
   names files differently, pass `--override file.json`; do not edit the checker.
4. **Scorecard thresholds (provisional; `not_real_max` not yet set, so the gate fails until it is).** Record the run with `evals/scorecard.py`
   and compare with the previous version, then check the thresholds:
   ```bash
   python3 evals/scorecard.py score --merged merged.json --gold gold.json --format json > /tmp/row.json
   python3 evals/gate/scorecard_gate.py --row /tmp/row.json
   ```
   `scorecard_gate.py` reads `evals/gate/thresholds.json` and exits non-zero when a threshold is
   breached. The thresholds are **provisional** until baseline runs establish them—see the `status`
   field in `thresholds.json`. A configured threshold whose metric is missing from the row fails
   the gate (pass `--allow-missing` to downgrade to a warning during development).

   Current provisional thresholds:
   - **recall_min 0.75**: the meaningful gate—recall on gold-file bugs.
   - **precision_min 0.90**: real runs show 0.94–0.97, so 0.90 catches genuine regressions. The
     original proposal of 0.70 never bites and was raised.
   - **not_real_max**: TODO—set after baseline runs. It is listed under `required` in `thresholds.json`, so
     while it is `null` the gate FAILs: false positives are not bounded. To release before a baseline exists,
     pass `--allow-unset` (it becomes a WARNING) and say in the PR that false positives are not gated.

   A threshold set to `null` and not `required` (`cost_per_verified_lead_max`, `duplicate_clusters_max`) is
   skipped: tracked, not gated. Below a provisional threshold: explain it in the PR.
   Once baselines are recorded, update `thresholds.json` and set `status` to `"baselined"`.
5. **Changelog** has an entry for each change since the last release under `## Unreleased`.

## Who bumps and how

The maintainer bumps, in one commit named `release: inspector X.Y.Z`, touching only:
`plugins/inspector/.claude-plugin/plugin.json` (`version`), `plugins/inspector/CHANGELOG.md` (rename
`## Unreleased` to `## X.Y.Z (date)` and add a fresh empty `## Unreleased`), and the version mentions in
the root `README.md`. Look at the previous release commit (`git log --oneline -- plugins/inspector/.claude-plugin/plugin.json`)
and repeat its shape.

## Branch and merge rule

- A PR starts from a freshly fetched main: `git fetch origin && git switch -c <branch> origin/main`.
  Never stack it on another PR's branch: when the base merges first, a fix made on the stacked branch
  can be left out of main.
- After merging, verify the commit really is in main:
  `git fetch origin && git merge-base --is-ancestor <commit> origin/main && echo ok`
  Do this for every fix named in the changelog entry before tagging or announcing the release.
