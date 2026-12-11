#!/usr/bin/env python3
"""Each pull request adds its own files; the release collates them (CLAUDE.md, "Before a pull request is merged").

    python3 tools/fragments.py check --base <sha> --head <sha> [--repo .]     # CI, every PR (title in PR_TITLE)
    python3 tools/fragments.py collate [--root .]                             # the release, before the bump

A PR's pre-merge eval row goes to `plugins/inspector/evals/premerge/rows/<YYYY-MM-DD>-<branch>.md` (the one table row),
its changelog entries to `plugins/<plugin>/changelog.d/<branch>.md` (the `- Fixed: ...` lines), and a new open item
to `docs/open-items.d/<branch>.md` (a `## <section>` heading of `docs/open-items.md`, then its rows; the number is
given at the release). When every PR
appended to the end of the same table and under the same `## Unreleased` heading, any two open PRs conflicted there:
GitHub's mergeability check ignores the table's `merge=union` driver and the CHANGELOGs have none, so each merge sent
every other open PR through a base merge and a new CI run (10 in the 2026-12-01/02 session; second retro, R1).

`check` refuses a PR, other than a release (title `release: ...`), that adds a row to the table, a line under
`## Unreleased` in a CHANGELOG, or a new item (a number the base doesn't have, or none) to `docs/open-items.md` itself;
editing or deleting an existing item is fine. `collate` moves the rows to the end of the table in file-name order, the
entries to the top of `## Unreleased` and the open items to the end of their section's table, numbered after the
highest number in the file, then deletes the fragments. Three open PRs that each appended an item with a number picked
on their own branch (22, 23, 24) is why open items joined (retro of 2026-12-11, R2). Exit 0 ok, 1 refused, 2 invalid input. Stdlib only.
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
OPEN_ITEMS = "docs/open-items.md"
OPEN_ITEMS_D = "docs/open-items.d"
ITEM_NO_RE = re.compile(r"^\|\s*(\d+)\s*\|")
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
    # Everything that can refuse is checked first, so a refusal leaves the tree as it was.
    items = _plan_open_items(root)
    for folder in sorted((root / "plugins").glob("*/changelog.d")):
        if not _fragments(folder):
            continue
        log = folder.parent / "CHANGELOG.md"
        if not log.is_file():
            raise FragmentError(f"{folder.relative_to(root).as_posix()}: {folder.parent.name} has no CHANGELOG.md; "
                                "put its entry in the PR description instead")
        if UNRELEASED not in log.read_text(encoding="utf-8"):
            raise FragmentError(f"{log.relative_to(root).as_posix()}: no `## Unreleased` heading to collate into")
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
        text = log.read_text(encoding="utf-8")
        entries = [ln for f in files for ln in _lines(f)]
        text = text.replace(UNRELEASED, UNRELEASED + "\n".join(entries) + "\n\n", 1)
        log.write_text(re.sub(r"\n{3,}", "\n\n", text), encoding="utf-8")
        moved["entries"] += len(entries)
        for f in files:
            f.unlink()
    moved["items"] = _write_open_items(root, items)
    return moved


NEXT_RE = re.compile(r"<!-- highest item number given: (\d+) -->")


def _parse_open_items(text: str, sections: set[str], name: str) -> list[tuple[str, str]]:
    """(section, row) of each item a fragment adds. Only `## <section>` headings of docs/open-items.md and rows whose
    number cell is empty or a number (`| | item | ... |`; the release numbers it): a copied table header or separator,
    a row whose first cell is its title, or any other line is refused, since collate numbers the rows and deletes the fragment, and a line it skipped would be lost."""
    section, out = None, []
    for ln in (x for x in text.splitlines() if x.strip()):
        if ln.startswith("## "):
            section = ln[3:].strip()
            if section not in sections:
                raise FragmentError(f"{name}: no section `## {section}` in {OPEN_ITEMS}")
        elif ln.startswith("|"):
            if section is None:
                raise FragmentError(f"{name}: a row before any `## <section>` heading")
            cells = ln.split("|")
            # Its number cell is empty, or a number collate replaces; anything else there (`#`, `---`, the item's
            # title) would be overwritten by the number.
            if len(cells) < 4 or not re.fullmatch(r"\s*\d*\s*", cells[1]):
                raise FragmentError(f"{name}: `{ln[:60]}` is not an item row: an item starts with an empty number cell "
                                    "(`| | <item> | ... |`), and the table's header and separator stay out")
            out.append((section, ln))
        else:
            raise FragmentError(f"{name}: `{ln[:60]}` is neither a `## <section>` heading nor an item row; put notes "
                                "in the item's own cells")
    return out


def _sections(lines: list[str]) -> set[str]:
    return {x[3:].strip() for x in lines if x.startswith("## ")}


def _plan_open_items(root: Path) -> tuple[list[str], int, list[Path]] | None:
    """docs/open-items.md with the fragments' items numbered and placed, the count and the fragments, or None when
    there are none. Writes nothing: an item it can't place stops the collate before any file changes."""
    files = _fragments(root / OPEN_ITEMS_D)
    if not files:
        return None
    path = root / OPEN_ITEMS
    lines = path.read_text(encoding="utf-8").split("\n")
    sections = _sections(lines)
    found = [(s, r) for f in files for s, r in _parse_open_items(f.read_text(encoding="utf-8"), sections, f.relative_to(root).as_posix())]
    ends: dict[str, int] = {}
    for section in {s for s, _ in found}:
        start = next(i for i, x in enumerate(lines) if x.strip() == f"## {section}")
        stop = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
        rows = [j for j in range(start + 1, stop) if lines[j].startswith("|")]
        if not rows:
            raise FragmentError(f"{OPEN_ITEMS}: section `## {section}` has no table to add to")
        ends[section] = rows[-1]
    # After the highest number ever given, not only the highest left: a closed item's number is never reused, since
    # reviews and PRs that cite it would then point at another item. The file keeps the highest in a comment.
    given = [int(m.group(1)) for x in lines if (m := NEXT_RE.search(x))]
    n = max([int(m.group(1)) for x in lines if (m := ITEM_NO_RE.match(x))] + given + [0])
    numbered: dict[str, list[str]] = {}
    for section, row in found:
        n += 1
        cells = row.split("|")
        cells[1] = f" {n} "
        numbered.setdefault(section, []).append("|".join(cells))
    for section in sorted(numbered, key=lambda x: -ends[x]):   # from the bottom up, so earlier positions hold
        lines[ends[section] + 1:ends[section] + 1] = numbered[section]
    mark = f"<!-- highest item number given: {n} -->"
    at = next((i for i, x in enumerate(lines) if NEXT_RE.search(x)), None)
    if at is None:
        lines.insert(len(lines) - 1 if lines and lines[-1] == "" else len(lines), mark)
    else:
        lines[at] = NEXT_RE.sub(mark, lines[at])
    return lines, len(found), files


def _write_open_items(root: Path, plan: tuple[list[str], int, list[Path]] | None) -> int:
    if plan is None:
        return 0
    lines, added, files = plan
    (root / OPEN_ITEMS).write_text("\n".join(lines), encoding="utf-8")
    for f in files:
        f.unlink()
    return added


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
    def numbers(ref: str) -> list[int]:
        try:
            return [int(m.group(1)) for x in _git(repo, "show", f"{ref}:{OPEN_ITEMS}").splitlines() if (m := ITEM_NO_RE.match(x))]
        except FragmentError:
            return []                       # no open-items file there
    before, after = numbers(base), numbers(head)
    for n, text in _added_lines(repo, base, head, OPEN_ITEMS):
        # Only the table's header (`| # |`) and separator are not items; `| #25 |` is one.
        if not text.startswith("|") or text.startswith("|---") or re.match(r"^\|\s*#\s*\|", text):
            continue
        m = ITEM_NO_RE.match(text)
        # A number the base lacks, or one the head has more often than the base: a new item. (A deleted item and a
        # new one under its number look like an edit to a line diff; that one case passes.)
        if not m or int(m.group(1)) not in before or after.count(int(m.group(1))) > before.count(int(m.group(1))):
            problems.append(f"{OPEN_ITEMS}:{n}: a new open item added to the file; put it in {OPEN_ITEMS_D}/<branch>.md "
                            "under its `## <section>` heading, unnumbered")
    # A fragment the release couldn't place fails here, not at the release (#264 review, F3).
    # -z: a name git would quote (non-ASCII) or that has a space comes whole (inspector lead of 2026-12-11).
    frags = [p for p in _git(repo, "diff", "--name-only", "-z", "--diff-filter=AM", f"{base}...{head}", "--", f"{OPEN_ITEMS_D}/*.md").split("\0")
             if p and not p.endswith("/README.md")]
    if frags:
        try:
            sections = _sections(_git(repo, "show", f"{head}:{OPEN_ITEMS}").splitlines())
        except FragmentError:
            sections = set()
        for p in frags:
            try:
                _parse_open_items(_git(repo, "show", f"{head}:{p}"), sections, p)
            except FragmentError as e:
                problems.append(str(e))
    changed = [p for p in _git(repo, "diff", "--name-only", "-z", f"{base}...{head}", "--", "plugins/*/CHANGELOG.md").split("\0") if p]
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
            print(f"fragments: collated {moved['rows']} eval row(s), {moved['entries']} changelog entr"
                  f"{'y' if moved['entries'] == 1 else 'ies'} and {moved['items']} open item(s).")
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
