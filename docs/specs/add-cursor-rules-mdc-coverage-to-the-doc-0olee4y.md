# Spec: `.cursor/rules/*.mdc` in the doc-paths-existence guard

Source: open lead 2 (read-level) of `docs/inspector/2026-12-10-case.md` (CASE #229, lines 159-168).

## 1. Problem

`plugins/inspector/tests/test_doc_paths_exist.py` (#229) checks that every repository path named in a live
instruction file exists. Its `corpus()` selects only `.md` files: CLAUDE.md, README.md, skills, agents and plugin
READMEs. `.cursor/rules/claudemod.mdc` is also a live instruction file: README.md:563 says Cursor's agent reads it, and
it names repository paths the same way CLAUDE.md does (`plugins/inspector/skills/inspect`,
`plugins/inspector/skills/inspect/scripts/premerge.py`, `plugins/retro/skills/distill`). `corpus()` never selects it,
so if one of those paths moved, `test_live_docs_name_only_paths_that_exist` would still pass. That is the gap #229
closed for `.md` files. It matters to the maintainers, and to Cursor users who would be sent to a path that is gone.

The invariant: **every file an agent reads as instructions in this repository is in the guard's corpus.**

## 2. Scope

In scope, all in `plugins/inspector/tests/test_doc_paths_exist.py`:
- add `root.glob(".cursor/rules/**/*.mdc")` to `corpus()`'s file list;
- a new test that fails first: a temporary tree with `.cursor/rules/x.mdc` naming a missing `plugins/...` path,
  checked **through `corpus()`**;
- add `.cursor/rules/claudemod.mdc` to the expected set in `test_the_corpus_reaches_each_kind_of_doc`;
- update the module docstring (lines 3-4) so it lists Cursor rule files among the checked docs.

### Out of scope
- Any change to `stale_paths()`, `skill_folder()`, `SPAN`, `SKIP_CHARS`, `EXAMPLES` or `SKILL_RELATIVE`.
- Other rule formats or locations: `.cursor/rules/*.md`, `.cursorrules`, `AGENTS.md`, `.github/copilot-instructions.md`,
  `.claude/rules/`, and `.mdc` files outside `.cursor/rules/`.
- `.github/workflows/inspector.yml` trigger paths (see Open questions).
- Brain-hud's generated `.cursor/rules/mistake-brain.mdc`. It is written into the user's project by
  `init_project.py:343-349` and is not in this repository.
- Changelog fragments. The change touches only a test, and `tools/fragments.py check` (lines 109-130) requires none.

## 3. Design

### 3.1 `corpus()` (lines 29-32)
Add one more glob to the list: `*root.glob(".cursor/rules/**/*.mdc")`. Use `**` because Cursor allows nested rule
folders, and `**` also matches files directly in `.cursor/rules/`. Keep the `if p.is_file()` filter and the return type
`list[Path]`. Order does not matter, because each assertion uses a set or compares with `[]`.

`stale_paths()` needs no change:
- `.mdc` is markdown with YAML front matter, read as UTF-8 text line by line.
- The front matter in `claudemod.mdc` (lines 1-4) has no backticks, so `SPAN` finds no spans in it.
- `skill_folder()` on `.cursor/rules/x.mdc` walks up and finds no `SKILL.md`, so it returns `None`. Only
  `plugins/...` spans are checked, the same as for CLAUDE.md. A skill-relative `scripts/...` in an `.mdc` file stays
  unchecked, which matches how the README is treated.

### 3.2 New fail-first test
Add a function, for example `test_a_cursor_rule_is_in_the_corpus(tree)`. It uses the existing `tree` fixture (lines
91-97) and writes `.cursor/rules/x.mdc` with a line such as ``see `plugins/a/tests/test_gone.py` ``. It then asserts
that `stale_paths(tree, corpus(tree))` contains an entry for `.cursor/rules/x.mdc`. On today's code `corpus(tree)` does
not select the file, the result is `[]`, and the assertion fails. That failure is the regression evidence.

**This must not be only a `ROWS` row.** `test_a_doc_line` (lines 100-105) passes the file straight to `stale_paths`
and never calls `corpus()`, so a `ROWS` row for an `.mdc` file would pass on the old code too and prove nothing. A
`.mdc` row in `ROWS` may be added as well, to show that `stale_paths` reads `.mdc` lines, but it does not replace this
test.

Recommended boundary cases, each with its reason. They can be one parametrized test.
- `.cursor/rules/x.mdc` naming a missing path: flagged. This is the reported shape.
- `.cursor/rules/x.mdc` naming `plugins/a/tests/test_m.py`, which exists: not flagged. This is the control: the file
  is selected and its paths resolve.
- `.cursor/rules/sub/y.mdc` naming a missing path: flagged. Cursor allows nested rule folders, and this catches a
  glob narrowed to `.cursor/rules/*.mdc`.
- `.cursor/rules/x.mdc` with YAML front matter (`---`, `description: ...`, `---`) above the stale line: flagged, and
  reported at the right line number. Real `.mdc` files have this shape.

The flagged entry has the form `.cursor/rules/x.mdc:<n>: plugins/a/tests/test_gone.py`. Assert on the file prefix or on
the full string, not on list length alone.

### 3.3 `test_the_corpus_reaches_each_kind_of_doc` (lines 108-112)
Add `".cursor/rules/claudemod.mdc"` to the expected set. This guards the new glob against rotting.
`test_live_docs_name_only_paths_that_exist` then checks the real file. Its paths exist today (verified:
`plugins/inspector/skills/inspect/SKILL.md`, `.../scripts/premerge.py`, `plugins/retro/skills/distill/SKILL.md`). The
`rows/<YYYY-MM-DD>-<branch>.md` span is skipped because it contains `<>`. So the test stays green.

### Failure modes
- `.cursor/rules/` is missing (a fork without it): the glob yields nothing and the corpus is unchanged. The real-repo
  test in 3.3 would fail, which is intended: it is the guard on the guard.
- An `.mdc` file that is not valid UTF-8: `read_text` raises, and the test errors with the file named. This matches
  `.md` behaviour, and no handling is added.
- A future `.mdc` file with a placeholder path such as `plugins/<x>`: skipped by `SKIP_CHARS`, as in `.md` files.

## 4. Acceptance criteria

1. On the base commit, with `corpus()` unchanged, the new test in 3.2 **fails**: `stale_paths(tree, corpus(tree))`
   has no entry for `.cursor/rules/x.mdc`. The PR shows the command and its failing output.
2. With the change, the same test passes, and the result includes an entry starting with `.cursor/rules/x.mdc:` and
   naming `plugins/a/tests/test_gone.py`.
3. A nested `.cursor/rules/sub/y.mdc` naming a missing `plugins/...` path is flagged through `corpus()`. A `.mdc` file
   naming an existing path is not flagged.
4. `corpus(ROOT)` contains `.cursor/rules/claudemod.mdc`, asserted in `test_the_corpus_reaches_each_kind_of_doc`.
5. `test_live_docs_name_only_paths_that_exist` passes on the repository, with `claudemod.mdc` now checked.
6. Every existing test in the file passes unchanged: 19 passed on the base. Its `ROWS` entries, the `tree` fixture
   and `stale_paths()` are not edited, except for an optional added `.mdc` row.
7. `python -m pytest plugins/inspector/tests -q` passes. The workflow `inspector.yml` runs this suite, so the new test
   runs in CI.
8. The diff touches only `plugins/inspector/tests/test_doc_paths_exist.py`, plus the PR's pre-merge eval row file
   `plugins/inspector/evals/premerge/rows/<YYYY-MM-DD>-<branch>.md` per CLAUDE.md.

## 5. Open questions

- **CI trigger paths.** `.github/workflows/inspector.yml:5,7` lists `CLAUDE.md`, `README.md`, `.claude/skills/**`,
  `plugins/*/skills/**` and `plugins/*/agents/**`, but not `.cursor/rules/**`. A PR that edits only `claudemod.mdc`
  would not run this guard. #229 widened the same list for the same reason (case file lines 156-157). The intake
  scoped this change to the test file, so the workflow is left alone here. Assumed: the caller records it as a
  follow-up, for example in `docs/open-items.md`, or widens the scope deliberately. It does not block the build: the
  guard still runs on every PR that touches the inspector, auditor, retro or the listed docs.

## Code map

- `plugins/inspector/tests/test_doc_paths_exist.py` (the only code file changed; 118 lines)
  - 1-14: module docstring. It lists the doc kinds in the corpus. **Change**: name `.cursor/rules/**/*.mdc`.
  - 22-26: `ROOT` (repository root, `parents[3]`), `SPAN`, `SKIP_CHARS`, `EXAMPLES`, `SKILL_RELATIVE`. Unchanged.
  - 29-32: `corpus(root: Path) -> list[Path]`. **Change**: add the `.cursor/rules/**/*.mdc` glob.
  - 35-42: `skill_folder(f: Path) -> Path | None`. Returns `None` for `.cursor/rules/*`. Unchanged.
  - 45-64: `stale_paths(root: Path, files: list[Path]) -> list[str]`. Entries are `"<rel posix>:<line>: <path>"`.
    Unchanged.
  - 69-88: `ROWS` (doc, line, flagged, why). An optional `.mdc` row can go here, but it does not exercise `corpus()`.
  - 91-97: `tree` fixture. Creates `plugins/a/tests/test_m.py` and skill `plugins/a/skills/s` with
    `scripts/run.py` and `references/r.md`. Reuse it.
  - 100-105: `test_a_doc_line`. Calls `stale_paths(tree, [f])` directly and bypasses `corpus()`.
  - 108-112: `test_the_corpus_reaches_each_kind_of_doc`. **Change**: add `.cursor/rules/claudemod.mdc`.
  - 115-117: `test_live_docs_name_only_paths_that_exist`. Unchanged; it now covers the `.mdc` file.
  - New test, after line 112: the fail-first `corpus()`-based test from 3.2.
- `.cursor/rules/claudemod.mdc:1-16`: the real Cursor rule. Front matter on lines 1-4; paths on lines 12, 14 and 15.
  Read-only, and green today.
- `README.md:563`: documents `claudemod.mdc` as agent-read. This is why the file belongs in the corpus. Read-only.
- `docs/inspector/2026-12-10-case.md:159-168`: lead 2, the source of this request. Read-only.
- `.github/workflows/inspector.yml:5,7` (trigger paths, no `.cursor/**`; out of scope, see Open questions) and
  `:25,56,75` (`python -m pytest plugins/inspector/tests -q`).
- `tools/fragments.py:109-130`: `check()` flags only rows added to the shared table and lines added under `## Unreleased`.
  No changelog fragment is required for this test-only change.

Copies of the logic touched:
- `corpus()` exists only in `plugins/inspector/tests/test_doc_paths_exist.py`. A search for `def corpus` and the glob
  strings found no other copy. **In scope.**
- `.github/workflows/inspector.yml` trigger `paths:` is a parallel list of the same doc locations. **Out of scope**
  (Open questions).
- `plugins/brain-hud/skills/mistake-brain/scripts/init_project.py:343-349` writes a `.cursor/rules/mistake-brain.mdc`
  into user projects. It is a different file in a different repository, not a copy of this logic. **Out of scope.**

Commands:
- `python -m pytest plugins/inspector/tests/test_doc_paths_exist.py -q` (base: 19 passed)
- `python -m pytest plugins/inspector/tests -q` (the CI suite)
- Fail-first evidence: run the new test before editing `corpus()`, for example
  `python -m pytest plugins/inspector/tests/test_doc_paths_exist.py -q -k cursor`, and show it failing.
