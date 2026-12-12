#!/usr/bin/env python3
"""A pull request that is ready to merge carries a review record of its head (CLAUDE.md, "Merge only after the review").

    python3 tools/review_record.py --base <sha> --head <sha> [--repo .] (--comments-json FILE | --pr N --gh-repo O/R)

The record is a PR comment that review-pr writes after a factory review (step 7), with a line of its own
`Reviewed head: <the full 40-character SHA of the head as pushed with the review's fixes>`. The check passes when:

- the PR is a draft (PR_DRAFT=true): GitHub won't merge it, and review-pr marks it ready only after the record;
- the title starts with `release:` (PR_TITLE): a release changes versions, dates and fragments only, and its gate is
  its CI run (the release skill), as `fragments.py check` exempts it too;
- a record names a commit of base..head, and every commit that is neither a recorded head nor its ancestor (by parent
  links, not dates) touches only Markdown fragments (`docs/open-items.d/*.md`, `plugins/*/changelog.d/*.md`, the
  premerge `rows/*.md`). A merge counts by what it wrote itself (`diff-tree --cc`: a resolution, an added change),
  the commits it brought in by their own files.

Only comments by the owner, a member or a collaborator count: anyone can comment on a public repository. The
comment text is data: it is only searched for that line. The owner can always write one: this is a signal that the
process ran, not an authorisation. The 2026-12-12 audit found 9 of the day's 20 merges with
no review of the commit that merged (#263 and #273 reviewed after the merge; #262 and #275 a commit after the review).

Exit 0 pass, 1 no record of the head (each reason named), 2 when git or gh fails. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
# The record's own line, as review-pr step 7 writes it: the full SHA of the head as pushed with the review's fixes.
# A full SHA can't be ground the way a 7-character prefix can (2^28 tries), and a line of its own isn't met by prose
# ("I haven't reviewed abc1234 yet") or by another tool's output.
RECORD_RE = re.compile(r"(?im)^[ \t>*_`#-]*reviewed head:[ \t*_`]*([0-9a-f]{40})(?![0-9a-f])")
# Files a commit may touch after the review without being reviewed itself: the Markdown fragments a release collates,
# directly in their folders (no script, no subfolder).
FRAGMENT_RE = re.compile(r"^(?:docs/open-items\.d|plugins/[^/]+/changelog\.d|plugins/inspector/evals/premerge/rows)/[^/]+\.md$")


def _git(repo: str, *args: str) -> str:
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])}: {p.stderr.strip()[:300]}")
    return p.stdout


def _names(out: str) -> list[str]:
    """File names from a `-z` listing: whatever they hold (spaces, non-ASCII), never quoted or split."""
    return [n for n in out.split("\0") if n]


def pr_commits(repo: str, base: str, head: str) -> list[dict]:
    """Each commit of base..head: full sha, its parents, and the files it changes. For a merge, the files where its
    result matches none of its parents (`--cc`): what the merge itself wrote, a resolution or an added change, and not
    what it brought in from either side (those commits are listed and judged on their own)."""
    out = []
    for line in _git(repo, "rev-list", "--topo-order", "--parents", f"{base}..{head}").split("\n"):
        if not line.strip():
            continue
        sha, *parents = line.split()
        if len(parents) > 1:
            files = _names(_git(repo, "diff-tree", "--cc", "--no-commit-id", "--name-only", "-z", sha))
        else:
            files = _names(_git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", "--root", sha))
        out.append({"sha": sha, "parents": parents, "merge": len(parents) > 1, "files": files})
    return out


def record_shas(comment: dict) -> list[str]:
    """The heads a trusted comment records with its `Reviewed head: <full sha>` line; [] for any other comment."""
    if comment.get("author_association") not in TRUSTED:
        return []
    return [m.lower() for m in RECORD_RE.findall((comment.get("body") or "").lower())]


def unreviewed(commits: list[dict], reviewed: set[str]) -> list[dict]:
    """The commits that are no reviewed head and no ancestor of one, by the parent links (never by date or order)."""
    by_sha = {c["sha"]: c for c in commits}
    covered, stack = set(), [s for s in reviewed if s in by_sha]
    while stack:
        s = stack.pop()
        if s in covered or s not in by_sha:
            continue
        covered.add(s)
        stack.extend(by_sha[s].get("parents", []))
    return [c for c in commits if c["sha"] not in covered]


def decide(commits: list[dict], comments: list[dict], *, draft: bool = False, title: str = "") -> tuple[bool, str]:
    """(passes, why) for a PR with these commits and comments."""
    if draft:
        return True, "a draft: GitHub won't merge it; this runs again when it is marked ready"
    if title.lower().startswith("release:"):
        return True, "a release: versions, dates and fragments, gated by its own CI run"
    if not commits:
        return True, "no commits in base..head"
    named = {s for c in comments for s in record_shas(c)} & {c["sha"] for c in commits}
    if not named:
        return False, ("no review record names a commit of this PR. Run the factory review (review-pr) and record it "
                       "on the PR with a `Reviewed head: <full sha>` line, then mark it ready")
    after = [c for c in unreviewed(commits, named) if not all(FRAGMENT_RE.match(f) for f in c["files"])]
    if after:
        names = ", ".join(f"{c['sha'][:7]} ({'merge: ' if c['merge'] else ''}{', '.join(c['files'][:3])}{'…' if len(c['files']) > 3 else ''})"
                          for c in after)
        return False, (f"the review record covers {', '.join(sorted(s[:7] for s in named))}, and these commits are not "
                       f"under it: {names}. Review them and record the new head")
    return True, f"the review record covers {', '.join(sorted(s[:7] for s in named))}; besides it only clean merges or fragments"


def gh_comments(gh_repo: str, pr: int) -> list[dict]:
    out, page = [], 1
    while True:
        p = subprocess.run(["gh", "api", f"repos/{gh_repo}/issues/{pr}/comments?per_page=100&page={page}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise RuntimeError(f"gh api: {p.stderr.strip()[:300]}")
        batch = json.loads(p.stdout or "[]")
        out += batch
        if len(batch) < 100:
            return out
        page += 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", default="HEAD")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--comments-json", help="the PR's comments, as the issues comments API returns them")
    src.add_argument("--pr", type=int, help="the PR number, read with gh (needs --gh-repo)")
    ap.add_argument("--gh-repo", help="owner/name")
    a = ap.parse_args(argv)
    try:
        commits = pr_commits(a.repo, a.base, a.head)
        if a.comments_json:
            with open(a.comments_json, encoding="utf-8") as f:
                comments = json.load(f)
        else:
            if not a.gh_repo:
                ap.error("--pr needs --gh-repo")
            comments = gh_comments(a.gh_repo, a.pr)
    except (RuntimeError, OSError, ValueError) as e:
        print(f"review_record: {e}", file=sys.stderr)
        return 2
    ok, why = decide(commits, comments, draft=os.environ.get("PR_DRAFT", "").lower() == "true",
                     title=os.environ.get("PR_TITLE", ""))
    print(f"review_record: {why}." if ok else f"review_record: not ready to merge: {why} (CLAUDE.md, Merge only after the review).")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
