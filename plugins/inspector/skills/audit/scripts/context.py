"""Resolve the facts an audit needs before any check starts, from git alone, in one pass.

    python context.py --repo . [--since 2026-11-16] [--hours 24] [--base main] [--no-network] [--auth] [--out FILE]

Prints JSON: the time window (UTC), the repository, its remotes (credentials stripped from URLs; GitHub, Azure
DevOps or other, with owner and repo), the default branch, the commits on it since --since (filtered by
committer date, which is what `git log --since` uses), the remote's branches (live from `git ls-remote` unless
--no-network), each local branch (upstream, ahead/behind, on the remote or not, commits in the window), each
worktree (branch, uncommitted and untracked counts; null when git status failed), each local branch's commits that no remote ref holds, ignored folders that hold files, the CLIs on PATH (git, gh,
az, gitleaks, rg), Azure DevOps organizations named in pipeline files. With --auth also whether `gh` and `az`
are signed in (their exit codes only; nothing they print is kept).

It prints no file contents and no secret: it is safe to paste into a sub-agent's brief as its Context.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit


# Output a script parses is never coloured, whatever the user's `color.*` says: `-c` outranks every config file
# and GIT_CONFIG_*. The command-specific keys are listed because each overrides `color.ui`.
PLAIN_GIT = ["-c", "color.ui=false", "-c", "color.diff=false", "-c", "color.grep=false", "-c", "color.branch=false",
             "-c", "color.status=false", "-c", "color.showBranch=false", "-c", "color.interactive=false"]


def git(repo: Path, *args: str, timeout: int = 60) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", *PLAIN_GIT, "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return p.returncode, p.stdout
    except (subprocess.TimeoutExpired, OSError) as e:
        return 1, f"{type(e).__name__}"


# A query or fragment key that names a credential, anywhere in the key (`access_token`, `X-Amz-Signature`, `api_key`).
# Broad on purpose: a harmless key that matches (`author`) loses its value from a report, a leaked token does not come back.
SENSITIVE_KEY = re.compile(r"(?i)token|secret|passw|pwd|passphrase|auth|sig|credential|key|jwt|session|bearer")


def redact_pairs(text: str) -> str:
    """`a=1&token=X;sig=Y` -> the values of credential-named keys become REDACTED; the other pairs stay as written."""
    parts = re.split(r"([&;])", text)
    for i in range(0, len(parts), 2):
        k, eq, v = parts[i].partition("=")
        if eq and v and SENSITIVE_KEY.search(unquote(k)):
            parts[i] = f"{k}=REDACTED"
    return "".join(parts)


def strip_credentials(url: str) -> str:
    """The URL without user:password@, and without the value of any credential-named query or fragment key
    (a token in `?token=`, a signed URL's `sig=`). scp-like remotes (`git@host:o/r.git`) carry neither."""
    if "://" in url:
        parts = urlsplit(url)
        query, fragment = redact_pairs(parts.query), redact_pairs(parts.fragment)
        if not (parts.username or parts.password) and (query, fragment) == (parts.query, parts.fragment):
            return url
        host = parts.hostname or ""
        if ":" in host:                      # an IPv6 literal loses its brackets in .hostname
            host = f"[{host}]"
        if parts.port:
            host += f":{parts.port}"
        return urlunsplit((parts.scheme, host, parts.path, query, fragment))
    return re.sub(r"^[^@/]+:[^@/]+@", "", url)


def _on(host: str, domain: str) -> bool:
    """`host` is `domain` or a subdomain of it: a DNS-label boundary, so `evilgithub.com` is not GitHub."""
    return host == domain or host.endswith("." + domain)


def split_remote(url: str) -> tuple[str, str] | None:
    """(host, repository path) of a remote, without credentials, port, query, fragment or a terminal `.git`.
    URL remotes are parsed with urlsplit; scp-like ones (`git@host:o/r.git`) separately."""
    if "://" in url:
        parts = urlsplit(url)
        host, path = (parts.hostname or "").lower(), parts.path
    else:
        m = re.match(r"^(?:[^@/]+@)?([^/:]+)[/:](.+)$", url)
        if not m:
            return None
        host, path = m.group(1).lower(), re.split(r"[?#]", m.group(2), maxsplit=1)[0]
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return (host, path) if host and path else None


def classify_remote(url: str) -> dict:
    u = strip_credentials(url)
    out = {"url": u, "kind": "other", "host": None, "owner": None, "project": None, "repo": None}
    split = split_remote(url)            # the identity comes from the URL's parts; only the redacted URL is shown
    if not split:
        return out
    host, path = split
    out["host"] = host
    segs = [s for s in path.split("/") if s]
    if _on(host, "github.com") and len(segs) >= 2:
        out.update(kind="github", owner=segs[-2], repo=segs[-1])
    elif host == "dev.azure.com" and "_git" in segs:
        i = segs.index("_git")
        out.update(kind="azure-devops", owner=segs[0], project=segs[i - 1] if i >= 2 else None, repo=segs[i + 1] if i + 1 < len(segs) else None)
    elif host == "ssh.dev.azure.com" and len(segs) >= 4:
        out.update(kind="azure-devops", owner=segs[1], project=segs[2], repo=segs[3])
    elif _on(host, "visualstudio.com") and "_git" in segs:
        i = segs.index("_git")
        out.update(kind="azure-devops", owner=host.split(".")[0], project=segs[i - 1] if i >= 1 else None, repo=segs[i + 1] if i + 1 < len(segs) else None)
    elif _on(host, "gitlab.com") and len(segs) >= 2:
        out.update(kind="gitlab", owner="/".join(segs[:-1]), repo=segs[-1])
    return out


def default_branch(repo: Path, remote: str) -> str | None:
    rc, out = git(repo, "symbolic-ref", "--quiet", f"refs/remotes/{remote}/HEAD")
    if rc == 0 and out.strip():
        return out.strip().rsplit("/", 1)[-1]
    for b in ("main", "master", "trunk", "develop"):
        if git(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{b}")[0] == 0:
            return b
    return None


def remote_heads(repo: Path, remote: str, network: bool, errs: list | None = None) -> tuple[list[str], str]:
    if network:
        rc, out = git(repo, "ls-remote", "--heads", remote, timeout=30)
        if rc == 0:
            return sorted(ln.split("refs/heads/", 1)[1] for ln in out.splitlines() if "refs/heads/" in ln), "git ls-remote (live)"
    rc, out = git(repo, "for-each-ref", "--format=%(refname)", f"refs/remotes/{remote}/")
    failed(rc, out, "git for-each-ref refs/remotes (remote heads)", errs)
    heads = sorted(r.split(f"refs/remotes/{remote}/", 1)[1] for r in out.split() if not r.endswith("/HEAD"))
    return heads, "local remote-tracking refs (as of the last fetch)" + ("; ls-remote failed" if network else "")


def commits(repo: Path, ref: str, since: str | None, first_parent: bool = False, errs: list | None = None) -> list[dict] | None:
    args = ["log", ref, "--format=%H%x09%cI%x09%aI%x09%an%x09%P%x09%s"]
    if first_parent:
        args.insert(2, "--first-parent")
    if since:
        args.append(f"--since={since}")
    rc, out = git(repo, *args)
    if failed(rc, out, f"git log {ref}", errs):
        return None
    rows = []
    for ln in out.splitlines():
        f = ln.split("\t", 5)
        if len(f) == 6:
            rows.append({"sha": f[0][:12], "committed": f[1], "authored": f[2], "author": f[3], "merge": len(f[4].split()) > 1, "subject": f[5]})
    return rows


def unpublished(repo: Path, ref: str, remote: str | None, since: str | None = None) -> int | None:
    """Commits of `ref` that no ref of `remote` holds (its remote-tracking refs, as of the last fetch): what was
    never pushed there, whatever the branch is called. History shared with a published branch counts 0."""
    if not remote:
        return None
    args = ["rev-list", "--count", ref, f"--not", f"--remotes={remote}"]
    if since:
        args.insert(2, f"--since={since}")
    rc, out = git(repo, *args)
    return int(out.strip()) if rc == 0 and out.strip().isdigit() else None


def failed(rc: int, out: str, what: str, errs: list | None) -> bool:
    """True when a probe's git command failed, and says so in `errs` (the report's `incomplete`). A probe that
    failed returns None, never an empty list: an auditor reads [] as "there are none"."""
    if rc == 0:
        return False
    if errs is not None:
        why = out.strip() if re.fullmatch(r"[A-Z]\w*(?:Error|Expired)", out.strip()) else f"exit {rc}"
        errs.append(f"{what}: {why}")
    return True


def status_counts(path: Path) -> dict:
    """`git status` as counts, or as unknown. A status git could not give (an unreadable folder, a damaged index, a
    timeout) is `status_ok: false` with null counts and the reason: zero would read as a clean worktree."""
    rc, st = git(path, "status", "--porcelain")
    if rc != 0:
        named = st.strip() if re.fullmatch(r"[A-Z]\w*(?:Error|Expired)", st.strip()) else f"git status exited {rc}"
        return {"uncommitted": None, "untracked": None, "status_ok": False, "status_error": named}
    lines = st.splitlines()
    return {"uncommitted": sum(1 for x in lines if not x.startswith("??")),
            "untracked": sum(1 for x in lines if x.startswith("??")), "status_ok": True}


def worktrees(repo: Path, errs: list | None = None) -> list[dict] | None:
    rc, out = git(repo, "worktree", "list", "--porcelain")
    if failed(rc, out, "git worktree list", errs):
        return None
    items, cur = [], {}
    for ln in out.splitlines() + [""]:
        if not ln.strip():
            if cur:
                items.append(cur)
            cur = {}
            continue
        k, _, v = ln.partition(" ")
        if k == "worktree":
            cur["path"] = v
        elif k == "HEAD":
            cur["head"] = v[:12]
        elif k == "branch":
            cur["branch"] = v.replace("refs/heads/", "")
        elif k in ("detached", "bare", "locked", "prunable"):
            cur[k] = True
    for w in items:
        w.update(status_counts(Path(w["path"])))
    return items


def ignored_folders(repo: Path, limit: int = 30, errs: list | None = None) -> list[dict] | None:
    rc, out = git(repo, "status", "--porcelain", "--ignored=matching", "--untracked-files=normal")
    if failed(rc, out, "git status --ignored", errs):
        return None
    found = []
    for ln in out.splitlines():
        if ln.startswith("!! "):
            p = ln[3:].strip().strip('"')
            if p.endswith("/") and not re.search(r"(^|/)(node_modules|__pycache__|\.venv|venv|\.pytest_cache|dist|build)/$", p):
                n = sum(1 for _ in (repo / p).rglob("*") if _.is_file()) if (repo / p).is_dir() else 0
                found.append({"path": p, "files": n})
    return found[:limit]


ADO_URL_RE = re.compile(r"https://dev\.azure\.com/([A-Za-z0-9_.-]+)(?:/([A-Za-z0-9_.%-]+))?|https://([A-Za-z0-9-]+)\.visualstudio\.com")


def ado_orgs(repo: Path, errs: list | None = None) -> list[dict] | None:
    rc, out = git(repo, "ls-files", "*.yml", "*.yaml", "*.json", "*.md", "*.ps1", "*.py")
    if failed(rc, out, "git ls-files (azure devops search)", errs):
        return None
    seen: dict[str, dict] = {}
    unreadable = []
    for f in out.splitlines()[:4000]:
        if re.search(r"(^|/)(tests?|fixtures?|testdata|spec)/|(^|/)test_[^/]*$|_test\.[a-z]+$", f):
            continue
        p = repo / f
        try:
            if p.stat().st_size > 1_000_000:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            unreadable.append(f)
            continue
        for m in ADO_URL_RE.finditer(text):
            org = m.group(1) or m.group(3)
            if org.lower() in ("_apis", "{organization}", "organization"):
                continue
            e = seen.setdefault(org, {"org": org, "projects": set(), "files": []})
            if m.group(2) and not m.group(2).startswith("_"):
                e["projects"].add(m.group(2))
            if len(e["files"]) < 3 and f not in e["files"]:
                e["files"].append(f)
    if unreadable and errs is not None:
        errs.append(f"azure devops search: {len(unreadable)} file(s) could not be read, first {unreadable[0]}")
    return [{**v, "projects": sorted(v["projects"])} for v in seen.values()]


def signed_in(cmd: list[str]) -> bool | None:
    if not shutil.which(cmd[0]):
        return None
    try:
        return subprocess.run(cmd, capture_output=True, timeout=30).returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def collect(repo: Path, since: str | None, hours: int, base: str | None, network: bool, auth: bool) -> dict:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    errs: list[str] = []          # probes that failed: their fields are null, and this names them
    rc, root = git(repo, "rev-parse", "--show-toplevel")
    if rc != 0:
        raise SystemExit(f"{repo}: not a git repository")
    repo = Path(root.strip())
    rc, out = git(repo, "remote", "-v")
    failed(rc, out, "git remote -v", errs)
    remotes = {}
    for ln in out.splitlines():
        parts = ln.split()
        if len(parts) >= 2 and parts[0] not in remotes:
            remotes[parts[0]] = {"name": parts[0], **classify_remote(parts[1])}
    primary = "origin" if "origin" in remotes else (next(iter(remotes)) if remotes else None)
    base = base or (default_branch(repo, primary) if primary else None)
    heads, heads_source = remote_heads(repo, primary, network, errs) if primary else ([], "no remote")
    base_ref = f"{primary}/{base}" if primary and base else (base or "HEAD")
    rc, out = git(repo, "for-each-ref", "--format=%(refname:short)%09%(upstream:short)%09%(upstream:track)%09%(committerdate:iso-strict)", "refs/heads/")
    branches = None if failed(rc, out, "git for-each-ref refs/heads (local branches)", errs) else []
    for ln in out.splitlines() if branches is not None else []:
        name, up, track, date = (ln.split("\t") + ["", "", "", ""])[:4]
        ahead = re.search(r"ahead (\d+)", track)
        behind = re.search(r"behind (\d+)", track)
        upstream_alive = bool(up) and "gone" not in track and up.startswith(f"{primary}/")
        b = {"name": name, "upstream": up or None, "ahead": int(ahead.group(1)) if ahead else 0,
             "behind": int(behind.group(1)) if behind else 0, "upstream_gone": "gone" in track,
             "name_on_remote": name in heads, "upstream_on_remote": upstream_alive,
             "on_remote": name in heads or upstream_alive, "last_commit": date,
             "unpublished": unpublished(repo, name, primary), "review": "unknown"}
        if since:
            cw = commits(repo, name, since, errs=errs)
            b["commits_in_window"] = None if cw is None else len(cw)
            b["unpublished_in_window"] = unpublished(repo, name, primary, since)
        branches.append(b)
    window = {"now": now.isoformat(), "deploy_window_start": (now - timedelta(hours=hours)).isoformat(), "hours": hours, "since": since}
    rc, head = git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    repo_status = status_counts(repo)
    if not repo_status["status_ok"]:
        errs.append(f"git status (repository): {repo_status['status_error']}")
    return {
        "window": window,
        "repo": {"root": str(repo), "branch": head.strip(), **repo_status},
        "remotes": list(remotes.values()), "primary_remote": primary, "default_branch": base,
        "base_commits": commits(repo, base_ref, since, first_parent=True, errs=errs) if since else None,
        "base_ref": base_ref,
        "remote_heads": {"count": len(heads), "source": heads_source, "names": heads},
        "branches": branches, "worktrees": worktrees(repo, errs), "ignored_folders": ignored_folders(repo, errs=errs),
        "tools": {t: bool(shutil.which(t)) for t in ("git", "gh", "az", "gitleaks", "rg")},
        "signed_in": {"gh": signed_in(["gh", "auth", "status"]), "az": signed_in(["az", "account", "show", "-o", "none"])} if auth else None,
        "azure_devops": ado_orgs(repo, errs),
        "incomplete": errs,
        "notes": [
            "`git log --since` filters by committer date; `%ad`/`%aI` print the author date. A rebased or "
            "cherry-picked commit can be authored before the window and committed in it, or the reverse.",
            "Times are UTC. Convert a local time before comparing it with the window.",
            "unpublished counts a branch's commits that no ref of the remote holds, from the remote-tracking refs as "
            "of the last fetch (git fetch first for the live answer). A name missing from the remote says nothing about "
            "review: a merged PR's branch is often deleted. review is unknown until the PR system is asked.",
            "Worktrees share refs with the main checkout; run git -C <worktree> for its status, not for its log.",
            "`incomplete` lists the probes whose git command failed; their fields are null, which means unknown, not none. "
            "Run the command yourself before saying there are no branches, worktrees, commits or ignored folders.",
            "uncommitted and untracked are null, with status_ok false and a status_error, when `git status` failed for "
            "that folder: that is unknown, not clean. Run git -C <path> status yourself before saying it is clean.",
        ],
    }


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--since")
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--base")
    ap.add_argument("--no-network", action="store_true")
    ap.add_argument("--auth", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    d = collect(Path(a.repo), a.since, a.hours, a.base, not a.no_network, a.auth)
    text = json.dumps(d, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"Saved: {a.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
