#!/usr/bin/env python3
"""Run a command in a clean checkout of a commit, as CI sees it (CLAUDE.md, "The reviewed commit and the evidence").

    python3 tools/clean_checkout.py [--ref HEAD] -- <command ...>

A gate run in the working tree also sees what git doesn't carry: an empty folder, an untracked or ignored file, an
uncommitted edit. Release #246 passed its gate locally because `collate` had left `rows/` empty on disk; CI's clean
checkout had no `rows/` and failed. This makes a temporary worktree of the commit, runs the command there, removes
the worktree whatever happened, and exits with the command's code. It warns when the working tree differs from the
commit, since those changes are not what it tested. Stdlib only.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")


def run(repo: Path, ref: str, command: list[str]) -> int:
    top = git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        print(f"clean_checkout: not a git repository: {repo}", file=sys.stderr)
        return 2
    repo = Path(top.stdout.strip())
    sha = git(repo, "rev-parse", "--verify", ref + "^{commit}")
    if sha.returncode != 0:
        print(f"clean_checkout: no commit {ref!r}", file=sys.stderr)
        return 2
    sha = sha.stdout.strip()
    if ref == "HEAD" and git(repo, "status", "--porcelain").stdout.strip():
        print("clean_checkout: the working tree has uncommitted or untracked changes; testing the commit without them",
              file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="clean-checkout-") as tmp:
        wt = Path(tmp) / "wt"
        made = git(repo, "worktree", "add", "--detach", "-q", str(wt), sha)
        if made.returncode != 0:
            print(f"clean_checkout: {made.stderr.strip()[:300]}", file=sys.stderr)
            return 2
        try:
            print(f"clean_checkout: {sha[:12]} in {wt}", file=sys.stderr)
            return subprocess.run(command, cwd=wt).returncode
        finally:
            git(repo, "worktree", "remove", "--force", str(wt))
            git(repo, "worktree", "prune")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("command", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    command = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not command:
        ap.error("give the command after --")
    return run(Path(a.repo), a.ref, command)


if __name__ == "__main__":
    sys.exit(main())
