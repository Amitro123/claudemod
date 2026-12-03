#!/usr/bin/env python3
"""Each pull request adds its own files; the release collates them (CLAUDE.md, "Before a pull request is merged").

    python3 tools/fragments.py check --base <sha> --head <sha> [--repo .]     # CI, every PR (title in PR_TITLE)
    python3 tools/fragments.py collate [--root .]                             # the release, before the bump

A PR's pre-merge eval row goes to `plugins/inspector/evals/premerge/rows/<YYYY-MM-DD>-<branch>.md` (the one table row),
and its changelog entries to `plugins/<plugin>/changelog.d/<branch>.md` (the `- Fixed: ...` lines). When every PR
appended to the end of the same table and under the same `## Unreleased` heading, any two open PRs conflicted there:
GitHub's mergeability check ignores the table's `merge=union` driver and the CHANGELOGs have none, so each merge sent
every other open PR through a base merge and a new CI run (10 in the 2026-12-01/02 session; second retro, R1).

`check` refuses a PR, other than a release (title `release: ...`), that adds a row to the table or a line under
`## Unreleased` in a CHANGELOG itself. `collate` moves the rows to the end of the table in file-name order and the
entries to the top of `## Unreleased`, then deletes the fragments. Exit 0 ok, 1 refused, 2 invalid input. Stdlib only.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

TABLE = "plugins/inspector/evals/premerge/README.md"
ROWS = "plugins/inspector/evals/premerge/rows"
UNRELEASED = "## Unreleased\n\n"
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


class FragmentError(ValueError):
    pass


def _fragments(folder: Path) -> list[Path]:
    """The fragment files of a folder, in name order. Its README.md stays: git keeps no empty folder, and the docs name
    the folder (a release whose collate emptied rows/ failed test_doc_paths_exist on a clean checkout)."""
    return sorted(f for f in folder.glob("*.md") if f.name != "README.md") if folder.is_dir() else []


def _lines(p: Path) -> list[str]:
    return [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def collate(root: Path) -> dict[str, int]:
    """Move every fragment into its shared file and delete it. Returns how many rows and entries moved."""
    root = Path(root)
    moved = {"rows": 0, "entries": 0}
    rows = _fragments(root / ROWS)
    if rows:
        table = root / TABLE
        text = table.read_text(encoding="utf-8")
        new = [ln for f in rows for ln in _lines(f)]
        table.write_text(text.rstrip("\n") + "\n" + "\n".join(new) + "\n", encoding="utf-8")
        moved["rows"] = len(new)
        for f in rows:
            f.unlink()
    for folder in sorted((root / "plugins").glob("*/changelog.d")):
        files = _fragments(folder)
        if not files:
            continue
        log = folder.parent / "CHANGELOG.md"
        if not log.is_file():
            raise FragmentError(f"{folder.relative_to(root).as_posix()}: {folder.parent.name} has no CHANGELOG.md; "
                                "put its entry in the PR description instead")
        text = log.read_text(encoding="utf-8")
        if UNRELEASED not in text:
            raise FragmentError(f"{log.relative_to(root).as_posix()}: no `## Unreleased` heading to collate into")
        entries = [ln for f in files for ln in _lines(f)]
        text = text.replace(UNRELEASED, UNRELEASED + "\n".join(entries) + "\n\n", 1)
        log.write_text(re.sub(r"\n{3,}", "\n\n", text), encoding="utf-8")
        moved["entries"] += len(entries)
        for f in files:
            f.unlink()
    return moved


def _git(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise FragmentError(f"git {' '.join(args)}: {p.stderr.strip()[:200]}")
    return p.stdout


def _added_lines(repo: Path, base: str, head: str, path: str) -> list[tuple[int, str]]:
    """(line number in head's file, text) of each line the PR adds to `path`."""
    out, n = [], 0
    for ln in _git(repo, "diff", "--no-color", "-U0", f"{base}...{head}", "--", path).splitlines():
        m = HUNK_RE.match(ln)
        if m:
            n = int(m.group(1))
        elif ln.startswith("+") and not ln.startswith("+++"):
            out.append((n, ln[1:]))
            n += 1
    return out


def _unreleased_span(text: str) -> tuple[int, int] | None:
    """1-based first and last line numbers of the `## Unreleased` section's body in `text`."""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip() == "## Unreleased":
            end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
            return i + 2, end
    return None


def check(repo: Path, base: str, head: str, title: str = "") -> list[str]:
    """What this PR adds to the shared files itself, which a fragment should hold instead. [] for a release."""
    if title.strip().lower().startswith("release:"):
        return []
    repo = Path(repo)
    problems = []
    for n, text in _added_lines(repo, base, head, TABLE):
        if text.startswith("|") and not text.startswith("|---"):
            problems.append(f"{TABLE}:{n}: a row added to the table; put it in {ROWS}/<YYYY-MM-DD>-<branch>.md")
    changed = _git(repo, "diff", "--name-only", f"{base}...{head}", "--", "plugins/*/CHANGELOG.md").split()
    for path in changed:
        try:
            span = _unreleased_span(_git(repo, "show", f"{head}:{path}"))
        except FragmentError:
            continue                        # the file is gone at head
        if not span:
            continue
        for n, text in _added_lines(repo, base, head, path):
            if span[0] <= n <= span[1] and text.strip():
                problems.append(f"{path}:{n}: a line added under ## Unreleased; put it in "
                                f"{path.rsplit('/', 1)[0]}/changelog.d/<branch>.md")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--repo", default=".")
    c.add_argument("--base", required=True)
    c.add_argument("--head", default="HEAD")
    k = sub.add_parser("collate")
    k.add_argument("--root", default=".")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "collate":
            moved = collate(Path(a.root))
            print(f"fragments: collated {moved['rows']} eval row(s) and {moved['entries']} changelog entr"
                  f"{'y' if moved['entries'] == 1 else 'ies'}.")
            return 0
        problems = check(Path(a.repo), a.base, a.head, os.environ.get("PR_TITLE", ""))
    except FragmentError as e:
        print(f"fragments: {e}", file=sys.stderr)
        return 2
    if not problems:
        print("fragments: the PR adds its own files; nothing appended to a shared one.")
        return 0
    print("Add a fragment instead of a line in a shared file, so open PRs don't conflict (CLAUDE.md):")
    for p in problems:
        print(f"- {p}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
