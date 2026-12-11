- Added: a path floor under the approver. When the approver approves and the run's branch touches a file of `escalate_paths` (CI and workflow config, dependency manifests and lockfiles, secret- and auth-looking names, by default), the run escalates to you anyway. The reason names each file and the pattern it matched, and the run record gets a `path rules` entry; `autoPr` can't go past it, and a branch whose changed files git can't list escalates too. `.factory/config.json` can replace the list (`escalate_paths`, `[]` turns it off) or add to it (`escalate_paths_extra`). This repository adds `plugins/factory/*`: put `{ "escalate_paths_extra": ["plugins/factory/*"] }` in the main checkout's `.factory/config.json`. Why: the approver's own judgment flagged a CI change in one round and missed it in another (PR #255).
- Fixed (review of this PR, factory code/security round 1): the default manifest patterns missed `requirements/*`
  (pip's folder layout), `constraints.txt`, `Dockerfile`, `.github/dependabot.yml`, `.pre-commit-config.yaml` and
  `.yarnrc.yml`; added. `.factory/config.json` itself, the floor's own control, is now also a default escalation
  path, so a repository that chooses to track it can't quietly weaken `escalate_paths` on a branch that still
  gets an APPROVE.
- Fixed (review-pr of this PR): a pattern with a `/` (`.github/workflows/*`, `plugins/factory/*`) missed a file
  whose name holds a newline, a carriage return, U+2028 or U+2029, which `git diff -z` prints raw; it matches now.
  A pattern written `/package.json` or `plugins/factory/` (leading or trailing `/`) matched nothing; a leading `/`
  is now the root and a trailing `/` the whole folder. A matched file name reaches the issue comment in a code
  span, escaped onto one line, with no `@name` mention.
