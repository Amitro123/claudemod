#!/usr/bin/env python3
"""A pull request that is ready to merge carries a review record of its head (CLAUDE.md, "Merge only after the review").

    python3 tools/review_record.py --base <sha> --head <sha> [--repo .] (--comments-json FILE | --pr N --gh-repo O/R)

The record is a PR comment that review-pr writes after a factory review (step 7): it says "review" near its top and
names the commits it covered by SHA (the reviewed commit, the fixes). The check passes when:

- the PR is a draft (PR_DRAFT=true): GitHub won't merge it, and review-pr marks it ready only after the record;
- the title starts with `release:` (PR_TITLE): a release changes versions, dates and fragments only, and its gate is
  its CI run (the release skill), as `fragments.py check` exempts it too;
- a record names a commit of base..head, and every commit after the latest one named is a merge (an update from
  main) or touches only fragments (`docs/open-items.d/`, `plugins/*/changelog.d/`, the premerge `rows/`).

Only comments by the owner, a member or a collaborator count: anyone can comment on a public repository. The
comment text is data: it is only searched for hex SHAs. The 2026-12-12 audit found 9 of the day's 20 merges with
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
REVIEW_RE = re.compile(r"(?i)\breview")
SHA_RE = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{7,40}(?![0-9a-fA-F])")
# Files a commit may touch after the review without being reviewed itself: what a release collates.
FRAGMENT_RE = re.compile(r"^(?:docs/open-items\.d/|plugins/[^/]+/changelog\.d/|plugins/inspector/evals/premerge/rows/)")


def _git(repo: str, *args: str) -> str:
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])}: {p.stderr.strip()[:300]}")
    return p.stdout


def pr_commits(repo: str, base: str, head: str) -> list[dict]:
    """Each commit of base..head, oldest first: full sha, whether it is a merge, the files it changes."""
    out = []
    for line in _git(repo, "rev-list", "--reverse", "--parents", f"{base}..{head}").split("\n"):
        if not line.strip():
            continue
        sha, *parents = line.split()
        files = [] if len(parents) > 1 else _git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha).split()
        out.append({"sha": sha, "merge": len(parents) > 1, "files": files})
    return out


def record_shas(comment: dict) -> list[str]:
    """The SHAs a trusted review comment names; [] for any other comment (an outsider's, the premerge output)."""
    if comment.get("author_association") not in TRUSTED:
        return []
    body = comment.get("body") or ""
    top = body[:400]
    if not REVIEW_RE.search(top) or "premerge:" in top:
        return []
    return SHA_RE.findall(body[:4000])


def decide(commits: list[dict], comments: list[dict], *, draft: bool = False, title: str = "") -> tuple[bool, str]:
    """(passes, why) for a PR with these commits (oldest first) and comments."""
    if draft:
        return True, "a draft: GitHub won't merge it; this runs again when it is marked ready"
    if title.lower().startswith("release:"):
        return True, "a release: versions, dates and fragments, gated by its own CI run"
    if not commits:
        return True, "no commits in base..head"
    named = {s for c in comments for s in record_shas(c)}
    last = max((i for i, c in enumerate(commits) if any(c["sha"].startswith(s) for s in named)), default=-1)
    if last < 0:
        return False, ("no review record names a commit of this PR. Run the factory review (review-pr) and record it "
                       "on the PR with the reviewed SHA, then mark it ready")
    after = [c for c in commits[last + 1:] if not c["merge"] and not all(FRAGMENT_RE.match(f) for f in c["files"])]
    if after:
        names = ", ".join(f"{c['sha'][:7]} ({', '.join(c['files'][:3])}{'…' if len(c['files']) > 3 else ''})" for c in after)
        return False, (f"the review record covers {commits[last]['sha'][:7]}, and these commits came after it unreviewed: "
                       f"{names}. Review them and record the new head")
    return True, f"the review record covers {commits[last]['sha'][:7]}; after it only merges or fragments"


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
