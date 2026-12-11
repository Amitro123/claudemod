---
name: release
description: "Releases the plugins of this repository whose code changed since their last release: picks each one's version step from its Unreleased changelog entries, bumps the manifests, dates the entries, runs the release gate (validate and every suite), and opens the release as its own draft PR with the pre-merge check posted and its eval row. Hands back the PR link, the version table, and what users must do to get it."
when_to_use: "The user asks for a release or a version bump after fixes merged: 'release', 'תעשה release', 'צריך לעדכן את הגרסאות', 'bump the versions so the fixes reach users', 'תמשיך ל-PR של עדכון הגרסאות'. Not for fixing a bug (fix-issue) or reviewing a PR (review-pr)."
---

# Release the plugins

Claude Code caches an installed plugin per version: users stay on their copy until the `version` in its
`plugin.json` changes. A release is that change, for every plugin whose code changed, as its own PR (CLAUDE.md).

## Before you start

- `<last>`: the last release commit: `git log --oneline origin/main --grep '^release:' -1`.
- `<changed>`: the plugins with commits since it: `git diff --stat <last> origin/main -- plugins/<p>` for each folder
  under `plugins/`. A plugin with no change keeps its version, whatever its Unreleased section says.
- `<branch>`: the session's designated branch, brought up to `origin/main` (`git merge --ff-only`) once its last PR
  merged; nothing open may still be unmerged into it.
- The open PRs: `gh api "repos/<owner>/<name>/pulls?state=open"`. A release waits for the fixes it is meant to ship.

## Procedure

1. **Collate**: `python3 tools/fragments.py collate`. It moves each PR's `changelog.d/*.md` entries to the top of
   its plugin's `## Unreleased`, its `premerge/rows/*.md` row to the end of the eval table and its
   `docs/open-items.d/*.md` items, numbered, to their sections of `docs/open-items.md`, and deletes the
   fragments (CLAUDE.md, "A file per PR"). Classify after it: before it, Unreleased lacks the merged PRs' entries.
2. **Classify** each changed plugin's `## Unreleased` entries by their first word: `Removed (breaking)` or a breaking
   change to a command is a minor step under 1.0 (0.9.0 -> 0.10.0); `Added` or `Changed` a minor step; `Fixed` only
   a patch step. A plugin with no CHANGELOG (brain-hud) takes a patch step for fixes listed in its merged PRs.
3. **Bump** `"version"` in each `plugins/<p>/.claude-plugin/plugin.json`, by text replacement of the old string.
4. **Date** each CHANGELOG: keep `## Unreleased` as an empty heading; under it `## <version> (<YYYY-MM-DD>)`, one
   summary line, a blank line, then the entries. A first release gains its date on its existing heading.
5. **README**: the inspector section's "The <version> release is the version in this checkout" follows inspector.
6. **Commit** `release: <plugin> <version>, ...` with the steps; the gate's counts follow in its PR.
7. **Gate**, on the commit as CI checks it out: `python3 tools/clean_checkout.py -- <command>` for each of
   `claude plugin validate plugins/<p>` (each bumped plugin), `claude plugin validate .`, every suite of `fix-issue`'s
   `<suite>` list for the bumped plugins, each judged by its own exit code, and `python -m pytest tools`. Done: all
   pass, or the failing test is fixed in this PR when it names the old version (Gotchas). A gate in the working tree
   missed #246's failure: `collate` had left `rows/` empty on disk, and a checkout has no empty folder.
8. **Pre-merge**: `python3 plugins/inspector/skills/inspect/scripts/premerge.py --repo . --base origin/main --title
   "<title>"`; its row straight into `plugins/inspector/evals/premerge/README.md` (a `release:` title is exempt from
   `fragments.py check`); commit; push.
9. **PR, as a draft**: the version table (from, to, why this step), what was left unchanged and why, the gate's
   counts, and for users: `/plugin` -> Installed -> Update now, or `claude plugin update <plugin>@claudemod`
   (auto-update is off for a third-party marketplace). `PR_BODY="$(cat body.md)" python3 tools/no_session_links.py
   --base origin/main --head HEAD` before creating it. Then the pre-merge output as a comment.
10. **Ready** once CI is green (`gh api -X POST repos/<owner>/<name>/pulls/<n>/ccr/ready_for_review` in a cloud
    session). The user merges.

## Rules

- A release changes versions, dates and the README line, and collates the fragments: no code, no new entries. A fix found while releasing
  is its own PR first.
- Never bump a plugin with no commit since `<last>`, and never skip one that has one.
- No `Claude-Session:` line or session link in the commit or the PR (CLAUDE.md; `hygiene.yml` checks it).
- Never merge for the user.

## Gotchas

- A suite fails right after the bump → a test names the old version (`retro 0.3.0 (content `) → make it read
  `plugin.json`, in this PR, and say so.
- A plugin's Unreleased lists entries but `git diff <last>` shows no change → the entries were dated already or
  belong to another plugin → leave its version.
- `## Unreleased` holds new entries again on the next release, and a heading follows an entry with no blank line →
  the insertion kept no separator → put a blank line before every `## <version>` heading.
- A first release (auditor 0.1.0) has a heading with no date → add the date to it; it needs no bump of its own.
- A loop that merges `main` into several branches reports conflicts in all of them → the first conflict left the
  index unresolved and every later checkout failed → `git checkout $b || break`, and stop at the first conflict.
- A PR merges after the release collated → its fragment is still in `changelog.d/` or `rows/` → leave it for the next
  release; merging `origin/main` into the release PR doesn't conflict, since the PR adds files.
- `collate` stops with "has no CHANGELOG.md" → a PR left an entry for brain-hud → move it into the release PR's
  description and delete the fragment.

## Output

```
Release PR: <link>  (CI: <state>)
| Plugin | From | To | Why |
Unchanged: <plugins and why>
Gate: validate <plugins + marketplace>; suites <counts>
Users: /plugin -> Update now; <any new plugin to install>
```

## Budget

About 14 tool calls: release #240 took 9 from the merge notice to the open PR (classify, bump, gate, commit,
pre-merge, row, push, PR, comment), times 1.5. Over 25 means a fix is being made inside the release: stop, and
open it as its own PR.
