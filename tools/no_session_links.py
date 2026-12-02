#!/usr/bin/env python3
"""A pull request's commits and description carry no link to a Claude session (CLAUDE.md, "No session links").

    python3 tools/no_session_links.py --base <sha> --head <sha> [--repo .]

Reads the commit messages of base..head and, when the PR_BODY environment variable is set, the PR description
(from the environment, never the command line: it is text anyone opening a PR writes). A finding is a line that
starts with `Claude-Session:` (any case) or a `https://claude.ai/code/session_<id>` link; the rule named in prose
(`no claude.ai/code/session_ link`) is not one. Exit 0 clean, 1 with findings (each named), 2 when git fails.
Stdlib only.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

TRAILER = re.compile(r"(?im)^[ \t]*claude-session:")
LINK = re.compile(r"https?://claude\.ai/code/session_\w")


def findings(text: str) -> list[str]:
    """Each line of `text` that carries a session link, trimmed."""
    out = []
    for line in text.splitlines():
        if TRAILER.match(line) or LINK.search(line):
            out.append(line.strip()[:160])
    return out


def commits(repo: str, base: str, head: str) -> list[tuple[str, str]]:
    """(short sha and subject, full message) for each commit in base..head, oldest first."""
    p = subprocess.run(["git", "-C", repo, "log", "--reverse", "--format=%h %s%x00%B%x01", f"{base}..{head}"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip()[:300])
    out = []
    for rec in p.stdout.split("\x01"):
        if "\x00" in rec:
            title, msg = rec.split("\x00", 1)
            out.append((title.strip(), msg))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", default="HEAD")
    a = ap.parse_args(argv)
    try:
        cs = commits(a.repo, a.base, a.head)
    except RuntimeError as e:
        print(f"no_session_links: git log failed: {e}", file=sys.stderr)
        return 2
    bad = [(title, f) for title, msg in cs for f in findings(msg)]
    body = os.environ.get("PR_BODY")
    bad += [("the PR description", f) for f in findings(body or "")]
    if not bad:
        print(f"no_session_links: {len(cs)} commit(s){' and the description' if body is not None else ''}: no session link.")
        return 0
    print("A session link in a public repository publishes the session. Take these out (CLAUDE.md, No session links):")
    for where, f in bad:
        print(f"- {where}: {f}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
