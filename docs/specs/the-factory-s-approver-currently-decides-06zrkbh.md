# A deterministic path floor under the factory's approver

## Problem

Today only the approver agent's own judgment escalates a run whose branch changes CI, dependencies or
secret-handling files, and that judgment varies from round to round: PR #255's widening of the trigger paths
in `.github/workflows/inspector.yml` was flagged only because that round's approver happened to notice it.
`onApprover` (`plugins/factory/hooks/register.tsx`) already overrides an APPROVE in code for two causes (no
check ran, or the builder reported failing tests). Nothing does the same for the paths a change touches. The
person running the factory is who this protects: a change to these paths should always reach them, whatever
the approver concludes.

## Scope

A fixed, deterministic path check in `onApprover`. When the approver answers `DECISION: APPROVE` and the run's
branch (base..HEAD) touches a file that matches an escalation pattern, the run goes to needs-human (the same
escalation path an ESCALATE takes). The reason names each matched file and the pattern it matched. The approver
still runs and its own reason is kept in the message. This is a floor under its judgment, not a replacement.

- Default patterns: CI/workflow config, dependency manifests, lockfiles, and secret/auth-looking names (lists
  below).
- `.factory/config.json` can replace the defaults (`escalate_paths`) or add to them (`escalate_paths_extra`).
- This repository's own setting adds `plugins/factory/*`. See Open questions: the builder cannot write
  that file, so the change documents the line to add and the person adds it.
- Docs (root README's `.factory/config.json` list) and a changelog fragment.

### Out of scope

- `protected_paths`: its behaviour, its matcher (`globMatch`, `protectedHits`) and its tests stay as they are.
- Any edit to the approver's prompt (`approvePrompt`) or to `plugins/factory/skills/approver/SKILL.md`.
- Carrying an earlier round's reviewer findings forward to a later approver (the PR #257 issue).
- An approver ESCALATE: it already escalates, and its reason is left unchanged.
- The review route (`plugins/factory/hooks/route.ts` `RULES`). It keeps deciding the review depth, and
  this change neither reuses nor changes its regexes.
- The "latest base" gate after approval (`git merge origin/<base>`), and `/factory review` runs (they never
  reach `onApprover`).

## Design

### 1. Config (`plugins/factory/hooks/config.ts`)

- Add `escalatePaths: string[]` to `FactoryConfig` (doc comment: the files whose change always needs a person,
  whatever the approver decides).
- Add `export const DEFAULT_ESCALATE_PATHS: readonly string[]` and set `DEFAULT_CONFIG.escalatePaths` to a copy
  of it. The defaults, grouped by the reason each group exists:
  - CI: `.github/workflows/*`, `.github/actions/*`, `.gitlab-ci.yml`, `.gitlab-ci.yaml`, `.circleci/*`,
    `.buildkite/*`, `Jenkinsfile`, `azure-pipelines.yml`, `bitbucket-pipelines.yml`
  - Manifests: `package.json`, `pyproject.toml`, `requirements*.txt`, `Pipfile`, `setup.py`, `setup.cfg`,
    `Cargo.toml`, `go.mod`, `Gemfile`, `composer.json`, `pom.xml`, `build.gradle`, `build.gradle.kts`
  - Lockfiles: `package-lock.json`, `npm-shrinkwrap.json`, `yarn.lock`, `pnpm-lock.yaml`, `bun.lock`,
    `bun.lockb`, `poetry.lock`, `uv.lock`, `Pipfile.lock`, `Cargo.lock`, `go.sum`, `Gemfile.lock`,
    `composer.lock`
  - Secrets and auth: `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `id_rsa*`, `id_ecdsa*`,
    `id_ed25519*`, `.npmrc`, `.pypirc`, `.netrc`, `*secret*`, `*credential*`, `auth`, `auth.*`, `oauth*`
- `parseConfig` reads two new optional fields, each with a camelCase alias as the existing fields have:
  - `escalate_paths` / `escalatePaths`: a list of non-empty strings. It replaces the defaults. `[]` is
    accepted and turns the floor off (the person's own main-checkout config, which a branch can't change).
    Each entry is trimmed and a leading `./` removed.
  - `escalate_paths_extra` / `escalatePathsExtra`: a list of non-empty strings, appended to the list
    `escalate_paths` gave (or to the defaults when it is absent). A duplicate is not repeated.
  - Any other shape (a string, a list containing a non-string or an empty string) adds a warning
    (`escalate_paths is not a list of globs`, `escalate_paths_extra is not a list of globs`) and leaves that
    field's effect out. The defaults still apply. A wrong config never removes the floor.
- New pure function `escalationHits(nameStatusZ: string, patterns: readonly string[]): { path: string; pattern: string }[]`:
  - Input: `git diff --name-status -z` output. Every status counts: A, M, D, T, and for R/C both the old and
    the new path. Unlike `protectedHits`, a new file counts too, because adding a workflow or a lockfile is
    the risk.
  - Matching (new helper, not `globMatch`, which stays as it is): case-insensitive. `*` and `?` are wildcards
    and `**` is the same as `*`.
    - A pattern that contains `/` is matched against the whole path, anchored, with `*` crossing folders
      (as `globMatch` does). `.github/workflows/*` covers every file under that folder.
    - A pattern with no `/` is matched against each path segment (every folder name and the file name),
      and there `*` does not cross `/`. So `package.json` matches `package.json` and `demo/package.json`,
      `auth` matches `src/auth/session.ts`, and `*secret*` matches `config/secrets/x.yml`.
  - Output: one entry per distinct matched path, in diff order, with the first pattern (in list order) that
    matched it. A path that appears twice (a rename's old and new name being the same file twice) is
    listed once.
  - Empty `patterns`: `[]`.

### 2. The floor in `onApprover` (`plugins/factory/hooks/register.tsx:1230-1267`)

After the `why` and `parsed.decision === null` blocks, and after `r0` is read:

1. Only when `parsed.decision === 'APPROVE'` and `r0` is not null: read
   `const patterns = (await configOf($, rootOf(r0))).escalatePaths`. If it is non-empty, run
   `git diff --name-status -z <spanOf(r0)>` in `r0.worktree` (the same span `routeOf` uses).
2. Exit code 0: `hits = escalationHits(stdout, patterns)`.
   A non-zero exit or a thrown error fails closed: the run escalates, and the reason says the branch's
   changed files could not be listed (`tailOf(stderr, 1)`), so the path rules could not be checked.
3. `pathFloor = hits.length > 0 || gitFailed`. `decision` becomes `'ESCALATE'` when
   `unverified || failingTests || pathFloor`.
4. Reason:
   - The path sentence, always present when `pathFloor` holds:
     `The change touches paths that always need a person (escalate_paths): <path> (matches <pattern>), ...`
     with up to 10 files, then `and N more`. On a git failure it is
     `The factory could not list the branch's changed files (<stderr line>), so its path rules weren't checked.`
   - If `unverified` or `failingTests` also holds, their existing reason is used as it is today and the path
     sentence is appended after it. Otherwise the reason is
     `The approver would approve (<parsed.reason>), but <path sentence> Approve the PR anyway if these changes are meant, or send it back with /factory rework.`
     (the `(<parsed.reason>)` part is left out when the approver gave none, as the existing branches do).
5. When `pathFloor` holds, `record($, rid, 'path rules', ...)` writes one line per hit (`<path>  <pattern>`),
   or the git failure, to the run record. An escalation is then visible in the record whatever the approver
   said.
6. Everything after that is the existing ESCALATE branch, unchanged: `block(... { on: 'escalate' } ...)`,
   `recordStats`, and for an issue the comment, the `factory:needs-human` label and `setQueue('needs-human', reason)`.
   Then `nextIssue`, the toast and `askPr`. The floor sits before `if (autoPr) return finish(...)`, so
   `autoPr` can't go past it. The person's "Approve PR anyway" override still works, and an escalated PR is
   still never auto-merged (existing behaviour).
7. With an approver ESCALATE, no git call is made for the floor and the reason is unchanged.

### 3. This repository's own config and docs

- README.md, the `.factory/config.json` list (lines 368-373): one bullet for `escalate_paths` and
  `escalate_paths_extra`. It covers the default groups, the matching rule (with and without `/`), that `[]`
  turns the floor off, that a wrong value keeps the defaults with a warning, and the example
  `{ "escalate_paths_extra": ["plugins/factory/*"] }`, the setting this repository uses.
- `plugins/factory/changelog.d/the-factory-s-approver-currently-decides-06zrkbh.md`: one `- Added:` line
  (the `tools/fragments.py` convention; not under `## Unreleased` in `CHANGELOG.md`).

### Failure modes

| Case | Behaviour |
| --- | --- |
| `.factory/config.json` missing | Defaults apply. |
| Config not JSON / not an object | Defaults apply (existing `parseConfig` behaviour), with a warning. |
| `escalate_paths` wrong shape | Warning, defaults kept. |
| `escalate_paths: []` | The floor is off, and the run behaves as today. |
| `git diff --name-status` fails | Escalate (fail closed), and the reason says the paths weren't checked. |
| Run gone (`r0` null) | Nothing new happens; existing behaviour. |
| Path with spaces, unicode, or a rename | Read from `-z` output raw; a rename is checked by both names. |
| Approver ESCALATE | Unchanged; no floor check. |
| Both no-check and path hit | One escalation, and the reason holds both sentences. |

## Acceptance criteria

1. `parseConfig(null).escalatePaths` equals `DEFAULT_ESCALATE_PATHS`, which contains at least
   `.github/workflows/*`, `package.json`, `pyproject.toml`, `requirements*.txt`, `Cargo.toml`, `go.mod`,
   `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `poetry.lock`, `Cargo.lock`, `go.sum`, `.env`, `*.pem`,
   `*secret*`, `*credential*`.
2. `parseConfig('{"escalate_paths_extra":["plugins/factory/*"]}').escalatePaths` is the defaults followed by
   `plugins/factory/*`. `parseConfig('{"escalate_paths":["a/*"]}').escalatePaths` is `["a/*"]`.
   `parseConfig('{"escalate_paths":[]}').escalatePaths` is `[]`. In each case `warnings` is empty.
3. `parseConfig('{"escalate_paths":"x"}')` and `parseConfig('{"escalate_paths_extra":[1]}')` each give one
   warning and `escalatePaths` equal to the defaults.
4. `escalationHits` with the defaults, a table test with each row's reason. These paths match:
   `.github/workflows/inspector.yml` (`.github/workflows/*`), `demo/package.json` (`package.json`),
   `requirements-dev.txt` (`requirements*.txt`), `Cargo.lock`, `app/.env`, `certs/server.key`,
   `src/auth/session.ts` (`auth`), `config/Secrets.yml` (case-insensitive `*secret*`).
   These don't: `src/mw.ts`, `docs/package.json.md`, `src/author.ts`, `.github/CODEOWNERS`.
5. `escalationHits` counts an added file (`A`), a deleted one (`D`), and both names of a rename (`R100`). A
   matched file is listed once with the first pattern that matched it, in diff order. Empty patterns give `[]`.
6. Engine test: `changedFiles` = `M .github/workflows/ci.yml` and the approver answers
   `DECISION: APPROVE\nREASON: fine`. The run's phase is `needs-human` with `blocked.on === 'escalate'`, and its
   note contains `.github/workflows/ci.yml` and `.github/workflows/*` and the approver's `fine`. No PR is
   opened, and the run record has a `path rules` entry.
7. Engine test: the same with `autoPr` on. The run still escalates and `finish` is not called (no PR text sent).
8. Engine test: `changedFiles` = `M src/mw.ts` and the approver APPROVEs. The run reaches `ready` as before.
   The existing approver tests (default `changedFiles` is `''`) pass unchanged.
9. Engine test: `configJson` = `{"escalate_paths_extra":["plugins/factory/*"]}`, `changedFiles` =
   `M plugins/factory/hooks/register.tsx`, approver APPROVE. The run escalates and the note names
   `plugins/factory/*`. With `{"escalate_paths":[]}` and `M .github/workflows/ci.yml` it reaches `ready`.
10. Engine test: when `git diff --name-status -z` exits non-zero at the approver step (via `outputs`), an
    APPROVE escalates, and the note says the path rules weren't checked.
11. Engine test: an issue run whose approver APPROVEs over a matched path gets the `factory:needs-human` label
    and an escalation comment naming the path (the same calls the existing ESCALATE issue test checks).
12. Engine test: the approver answers `DECISION: ESCALATE` with a matched path. The note is the approver's
    own reason, unchanged.
13. Engine test: no check ran and a path matched. The note contains both the "no check ran" sentence and the
    path sentence.
14. `claude plugin test plugins/factory` passes, and `claude plugin validate plugins/factory` passes.
    `python3 tools/fragments.py check` passes with the new changelog fragment.

## Open questions

- **This repository's `plugins/factory/*` entry.** `.factory/config.json` is read from the main checkout and
  `.factory/` is git-excluded (`keepOutOfGit`), so a run's branch can't carry it, and the builder must not
  write the person's checkout. There is no `/home/user/claudemod/.factory/config.json` today. Assumed: the
  builder documents the exact line in the README and in the PR description, and the person adds
  `{ "escalate_paths_extra": ["plugins/factory/*"] }` to the main checkout's `.factory/config.json`. Putting
  `plugins/factory/*` into the generic defaults was rejected, because those apply to every repository.
- **False positives.** Some files match without being risky: `.env.example` matches `.env.*`, and
  `plugins/retro/tests/test_mask_secrets.py` and `.../graders/secret-flagged.md` match `*secret*`. This is
  accepted, because an extra escalation costs one click. The person can narrow the list with
  `escalate_paths`.

## Code map

Files the change edits:
- `plugins/factory/hooks/config.ts`. It must change: the patterns, their parsing and the matcher belong
  with `protectedPaths`, as pure functions.
  - `:9-23` `FactoryConfig`: add `escalatePaths`.
  - `:27-43` `DEFAULT_CONFIG`: add the defaults.
  - `:48-117` `parseConfig`: the warn helper is at `:58`, and the `protected_paths` parsing at `:89-93` is
    the model to follow.
  - `:121-125` `globMatch`: anchored, `*` crosses folders. Leave it unchanged.
  - `:129-142` `protectedHits`: the `-z` name-status walker (a rename takes 2 fields after its status). It
    skips `A`; the new function must not.
- `plugins/factory/hooks/register.tsx`. It must change: the floor lives in `onApprover`.
  - `:98`: the import from `./config`. Add `escalationHits`.
  - `:193-196` `configOf($, root)`: reads `<root>/.factory/config.json` from the main checkout.
  - `:260-263` `block(...)`: sets `needs-human`, `blocked` and `note`.
  - `:979-986`: the protected-paths use in `runChecks`, a pattern for git and config together.
  - `:1075-1081` `routeOf`: the `git diff --name-status -z ...spanOf(r)` call in `r.worktree`.
  - `:1125` `spanOf`.
  - `:1223-1228` `startApprover`.
  - `:1230-1267` `onApprover`: the `unverified` and `failingTests` overrides at `:1237-1246`, the ESCALATE
    branch at `:1247-1260`, and `autoPr` / `ready` at `:1261-1266`.
  - `:1673`: the dispatch to `onApprover`.
  - `tailOf`, `record` and `recordStats` are already used in this file.
- `plugins/factory/tests/factory.test.tsx`. It must change, for the tests of criteria 1-13.
  - `:10`: the import from `../hooks/config`.
  - `:48`: the `engine(on, opts)` options, including `changedFiles = ''`, `configJson`, `outputs` and `issues`.
  - `:155-156`: every `git diff --name-status -z` call answers `changedFiles`.
  - `:157`: `outputs[cmd]` overrides a git command (criterion 10 needs the exact argv string).
  - `:200-203`: the config read.
  - `:2271`: the failing-tests approver override test.
  - `:3046-3051`: the `parseConfig`, `globMatch` and `protectedHits` unit tests. Put the new unit tests next
    to them.
  - `:3152-3163`: the protected-path engine test pattern.
  - `:3165-3171`: the approve flow (`intakeToReviews`, `answer($, 'a5', 'DECISION: APPROVE\nREASON: fine')`).
- `README.md:368-373`: the `.factory/config.json` field list. Add the new fields' bullet.
- `plugins/factory/changelog.d/the-factory-s-approver-currently-decides-06zrkbh.md` (new): the changelog
  entry, following CLAUDE.md's "a file per PR" rule (`tools/fragments.py`).

Files it depends on (no change):
- `plugins/factory/hooks/flow.ts:252` `parseDecision(answer): { decision: 'APPROVE' | 'ESCALATE' | null; reason: string }`.
- `plugins/factory/hooks/flow.ts:658` `rootOf(run: { worktree: string; slug: string }): string`.
- `plugins/factory/hooks/route.ts:85-100` `changedOf`: it keeps only a rename's new path, so it is not
  enough for the floor. Don't change it.
- `plugins/factory/types/index.d.ts`: the `Run` type (`base`, `worktree`, `slug`, `kind`, `issue`,
  `builderTests`). Nothing new is added to it.

Copies of related logic, and whether each is in scope:
- `route.ts:16-63` `RULES`: regexes over the same kinds of paths (manifests at `:25`, CI at `:35`, auth at
  `:50`). They decide review depth. **Out of scope**: unchanged. The defaults above mirror their manifest,
  lockfile and CI names, and differ on purpose for auth (`route.ts`'s broad `auth|token|session` would
  escalate too often).
- `config.ts:129-142` `protectedHits` and `globMatch`: a parallel path rule. **Out of scope**: unchanged.
- The installed factory plugin (the synced copy under `~/.claude/plugins/...factory~g2`): it is updated by a
  release. **Out of scope.**
- `plugins/factory/skills/approver/SKILL.md` and `approvePrompt`: the approver's own judgment rules.
  **Out of scope** (no prompt edits).

Commands:
- `claude plugin test plugins/factory` (the CI `mods.yml` matrix, Linux and Windows)
- `claude plugin validate plugins/factory`
- `python3 tools/fragments.py check`
