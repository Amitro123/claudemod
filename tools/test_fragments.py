"""tools/fragments.py: each PR adds its own files instead of a line at the end of a shared one (second retro, R1).

Every PR added a row at the end of `plugins/inspector/evals/premerge/README.md` and a line under `## Unreleased` in a
CHANGELOG. `.gitattributes` gives the table git's union merge, but GitHub's mergeability check ignores merge drivers,
and the CHANGELOGs have none: in the 2026-12-01/02 session that meant 10 merges of main into open branches, each with a
full CI run. A PR now adds `plugins/inspector/evals/premerge/rows/<name>.md` and `plugins/<p>/changelog.d/<name>.md`;
the release collates them (`fragments.py collate`) and CI refuses the old way (`fragments.py check`).

Rows, each with its reason: the reported collision, reproduced with plain git (no merge driver, as GitHub merges);
two fragment PRs merging cleanly the same way; collate's order, placement and deletion; a CHANGELOG with no entries
yet; check's refusal of a direct line, its pass for a fragment and for a release, and a line removed (not added).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fragments as F  # noqa: E402

TABLE_HEAD = "# Pre-merge eval\n\n| Date | Change | Flag | Worth it |\n|---|---|---|---|\n| 2026-11-01 | old | none | — |\n"
CHANGELOG = "# Inspector changelog\n\n## Unreleased\n\n## 0.11.0 (2026-12-02)\n\nSummary.\n\n- Fixed: old.\n"


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=T",
                           "-c", "commit.gpgsign=false", *args], capture_output=True, text=True, encoding="utf-8")


def write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    write(r, F.TABLE, TABLE_HEAD)
    write(r, "plugins/inspector/CHANGELOG.md", CHANGELOG)
    git(r, "add", "-A")
    git(r, "commit", "-qm", "base")
    return r


def branch(r: Path, name: str, files: dict[str, str]) -> None:
    git(r, "checkout", "-q", "-b", name, "main")
    for rel, text in files.items():
        p = r / rel
        write(r, rel, (p.read_text(encoding="utf-8") if p.exists() else "") + text)
    git(r, "add", "-A")
    git(r, "commit", "-qm", name)
    git(r, "checkout", "-q", "main")


# ---- the collision, and its fix, as GitHub merges (no merge driver) ---------------------------------------------

def test_reported_two_prs_appending_to_the_same_files_conflict_without_a_merge_driver(repo):
    branch(repo, "a", {F.TABLE: "| 2026-12-02 | a | none | — |\n"})
    branch(repo, "b", {F.TABLE: "| 2026-12-02 | b | none | — |\n"})
    assert git(repo, "merge", "-q", "--no-edit", "a").returncode == 0
    assert git(repo, "merge", "-q", "--no-edit", "b").returncode != 0, "the old way: the second PR conflicts"


def test_two_prs_adding_fragments_merge_cleanly_without_a_merge_driver(repo):
    branch(repo, "a", {"plugins/inspector/evals/premerge/rows/2026-12-02-a.md": "| 2026-12-02 | a | none | — |\n",
                       "plugins/inspector/changelog.d/a.md": "- Fixed: a.\n"})
    branch(repo, "b", {"plugins/inspector/evals/premerge/rows/2026-12-02-b.md": "| 2026-12-02 | b | none | — |\n",
                       "plugins/inspector/changelog.d/b.md": "- Fixed: b.\n"})
    assert git(repo, "merge", "-q", "--no-edit", "a").returncode == 0
    assert git(repo, "merge", "-q", "--no-edit", "b").returncode == 0


# ---- collate: what the release runs --------------------------------------------------------------------------------

def test_collate_appends_rows_in_name_order_and_places_entries_under_unreleased(tmp_path):
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, "plugins/inspector/CHANGELOG.md", CHANGELOG)
    write(tmp_path, "plugins/inspector/evals/premerge/rows/2026-12-03-b.md", "| 2026-12-03 | b | none | — |\n")
    write(tmp_path, "plugins/inspector/evals/premerge/rows/2026-12-02-a.md", "| 2026-12-02 | a | none | — |\n")
    write(tmp_path, "plugins/inspector/changelog.d/x.md", "- Fixed: x.\n")
    write(tmp_path, "plugins/inspector/changelog.d/y.md", "- Changed: y.\n- Fixed: y2.\n")
    moved = F.collate(tmp_path)
    table = (tmp_path / F.TABLE).read_text(encoding="utf-8")
    assert table.endswith("| 2026-11-01 | old | none | — |\n| 2026-12-02 | a | none | — |\n| 2026-12-03 | b | none | — |\n")
    log = (tmp_path / "plugins/inspector/CHANGELOG.md").read_text(encoding="utf-8")
    assert log.startswith("# Inspector changelog\n\n## Unreleased\n\n- Fixed: x.\n- Changed: y.\n- Fixed: y2.\n\n## 0.11.0")
    assert not list((tmp_path / "plugins/inspector/changelog.d").glob("*.md"))
    assert not list((tmp_path / "plugins/inspector/evals/premerge/rows").glob("*.md"))
    assert moved == {"rows": 2, "entries": 3, "items": 0}


def test_collate_with_nothing_to_move_changes_nothing(tmp_path):
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, "plugins/inspector/CHANGELOG.md", CHANGELOG)
    assert F.collate(tmp_path) == {"rows": 0, "entries": 0, "items": 0}
    assert (tmp_path / "plugins/inspector/CHANGELOG.md").read_text(encoding="utf-8") == CHANGELOG


def test_collate_refuses_an_entry_for_a_plugin_with_no_changelog(tmp_path):
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, "plugins/brain-hud/changelog.d/x.md", "- Fixed: x.\n")
    with pytest.raises(F.FragmentError):
        F.collate(tmp_path)


# ---- check: what CI runs on every PR ---------------------------------------------------------------------------------

@pytest.mark.parametrize("files,title,ok,why", [
    ({F.TABLE: "| 2026-12-03 | direct | none | — |\n"}, "fix: x", False, "reported: a row added to the table itself"),
    ({"plugins/inspector/CHANGELOG.md": None}, "fix: x", False, "reported: an entry added under Unreleased itself"),
    ({"plugins/inspector/evals/premerge/rows/2026-12-03-x.md": "| 2026-12-03 | x | none | — |\n",
      "plugins/inspector/changelog.d/x.md": "- Fixed: x.\n"}, "fix: x", True, "the fragments"),
    ({F.TABLE: "| 2026-12-03 | release | none | — |\n", "plugins/inspector/CHANGELOG.md": None},
     "release: inspector 0.12.0", True, "control: a release collates into the shared files"),
])
def test_check(repo, files, title, ok, why):
    git(repo, "checkout", "-q", "-b", "pr")
    for rel, text in files.items():
        if text is None:          # an entry under Unreleased, written into the CHANGELOG itself
            p = repo / rel
            p.write_text(p.read_text(encoding="utf-8").replace("## Unreleased\n\n", "## Unreleased\n\n- Fixed: direct.\n\n"), encoding="utf-8")
        else:
            p = repo / rel
            write(repo, rel, (p.read_text(encoding="utf-8") if p.exists() else "") + text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "pr")
    problems = F.check(repo, "main", "HEAD", title)
    assert (problems == []) is ok, (why, problems)


def test_check_allows_a_line_removed_from_the_table(repo):
    """A PR fixing a typo in an old row, or a release moving it, removes or rewrites; only additions are refused."""
    git(repo, "checkout", "-q", "-b", "pr")
    p = repo / F.TABLE
    p.write_text(p.read_text(encoding="utf-8").replace("| 2026-11-01 | old | none | — |\n", ""), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "pr")
    assert F.check(repo, "main", "HEAD", "fix: typo") == []


# ---- the folders outlive a collate (release #246) ----------------------------------------------------------------------
# collate deleted every file in rows/; git keeps no empty folder, so a clean checkout of the release had no rows/ and
# test_doc_paths_exist failed on the docs that name it (CI only: the local checkout kept the empty folder). Each
# folder holds a README.md that collate leaves alone. Rows: the reported folder, a changelog.d holding one, and the
# repository's own rows/ folder.

def test_collate_keeps_the_readme_in_rows_and_out_of_the_table(tmp_path):
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, F.ROWS + "/README.md", "# Eval rows\n\nOne file per PR, | not | a | row |.\n")
    write(tmp_path, F.ROWS + "/2026-12-03-a.md", "| 2026-12-03 | a | none | — |\n")
    assert F.collate(tmp_path) == {"rows": 1, "entries": 0, "items": 0}
    assert (tmp_path / F.ROWS / "README.md").is_file()
    assert "Eval rows" not in (tmp_path / F.TABLE).read_text(encoding="utf-8")


def test_collate_keeps_a_readme_in_changelog_d(tmp_path):
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, "plugins/inspector/CHANGELOG.md", CHANGELOG)
    write(tmp_path, "plugins/inspector/changelog.d/README.md", "# Entries\n")
    write(tmp_path, "plugins/inspector/changelog.d/x.md", "- Fixed: x.\n")
    assert F.collate(tmp_path) == {"rows": 0, "entries": 1, "items": 0}
    assert (tmp_path / "plugins/inspector/changelog.d/README.md").is_file()
    assert "# Entries" not in (tmp_path / "plugins/inspector/CHANGELOG.md").read_text(encoding="utf-8")


def test_the_repository_rows_folder_is_tracked_with_its_readme():
    root = HERE.parent
    out = subprocess.run(["git", "-C", str(root), "ls-files", F.ROWS + "/README.md"], capture_output=True, text=True,
                         encoding="utf-8").stdout
    assert out.strip() == F.ROWS + "/README.md"


# ---- open items (retro of 2026-12-11, R2) ----------------------------------------------------------------------------
# Three open PRs (#258, #260, #262) each appended a row to docs/open-items.md with a number picked on their own branch
# (22, 23, 24), and an insert anchored on item 21 failed on main, which had no item 21. Now a PR adds
# docs/open-items.d/<branch>.md: a `## <section>` heading and its rows, numbered at the release. Rows: the reported
# collision; two fragment PRs merging cleanly; collate's numbering and placement per section; an unknown or missing
# section refused; check's refusal of a new row and its pass for an edited or deleted one, a fragment and a release.

OPEN = ("# Open items\n\nIntro.\n\n## Planned, not built\n\n| # | Item | Where | Why it matters | Next step |\n"
        "|---|---|---|---|---|\n| 1 | one | test | w | n |\n| 14 | fourteen | test | w | n |\n\n"
        "## Decisions for the owner\n\n| # | Item | Options |\n|---|---|---|\n| 12 | twelve | o |\n\n## Housekeeping\n\n- x\n")


@pytest.fixture()
def open_repo(repo):
    write(repo, F.OPEN_ITEMS, OPEN)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "open items")
    return repo


def test_reported_two_prs_adding_open_items_conflict_without_a_merge_driver(open_repo):
    row = lambda n, t: OPEN.replace("| 14 | fourteen | test | w | n |\n", f"| 14 | fourteen | test | w | n |\n| {n} | {t} | test | w | n |\n")
    for name, n in (("a", 22), ("b", 23)):
        git(open_repo, "checkout", "-q", "-b", name, "main")
        write(open_repo, F.OPEN_ITEMS, row(n, name))
        git(open_repo, "commit", "-qam", name)
        git(open_repo, "checkout", "-q", "main")
    assert git(open_repo, "merge", "-q", "--no-edit", "a").returncode == 0
    assert git(open_repo, "merge", "-q", "--no-edit", "b").returncode != 0, "the old way: the second PR conflicts"


def test_two_prs_adding_open_item_fragments_merge_cleanly(open_repo):
    branch(open_repo, "a", {F.OPEN_ITEMS_D + "/a.md": "## Planned, not built\n\n| | a | test | w | n |\n"})
    branch(open_repo, "b", {F.OPEN_ITEMS_D + "/b.md": "## Planned, not built\n\n| | b | test | w | n |\n"})
    assert git(open_repo, "merge", "-q", "--no-edit", "a").returncode == 0
    assert git(open_repo, "merge", "-q", "--no-edit", "b").returncode == 0


def test_collate_numbers_open_items_after_the_highest_and_places_them_in_their_section(tmp_path):
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, F.OPEN_ITEMS, OPEN)
    write(tmp_path, F.OPEN_ITEMS_D + "/README.md", "# Open items, one file per PR\n\n| not | a | row |\n")
    write(tmp_path, F.OPEN_ITEMS_D + "/b.md", "## Decisions for the owner\n\n| | b-decision | o |\n")
    write(tmp_path, F.OPEN_ITEMS_D + "/a.md", "## Planned, not built\n\n| 99 | a1 | test | w | n |\n| | a2 | check | w | n |\n")
    moved = F.collate(tmp_path)
    text = (tmp_path / F.OPEN_ITEMS).read_text(encoding="utf-8")
    assert "| 14 | fourteen | test | w | n |\n| 15 | a1 | test | w | n |\n| 16 | a2 | check | w | n |\n\n## Decisions" in text
    assert "| 12 | twelve | o |\n| 17 | b-decision | o |\n\n## Housekeeping" in text
    assert moved["items"] == 3
    assert [f.name for f in (tmp_path / F.OPEN_ITEMS_D).iterdir()] == ["README.md"]


@pytest.mark.parametrize("fragment,why", [
    ("| | no heading | test | w | n |\n", "a row before any section heading"),
    ("## Someday\n\n| | x | test | w | n |\n", "a section the file doesn't have"),
    ("## Housekeeping\n\n| | x | test | w | n |\n", "a section with no table"),
    # Review of #264, F1: collate numbers each row and deletes the fragment, so a row that isn't an item, or a line it
    # skips, would become an item or be lost.
    ("## Planned, not built\n\n| # | Item | Where | Why it matters | Next step |\n|---|---|---|---|---|\n| | x | test | w | n |\n",
     "the section's table header and separator copied in"),
    ("## Planned, not built\n\n| x | test | w | n |\n", "the title in the number cell: the number would overwrite it"),
    ("## Planned, not built\n\n| | x | test | w | n |\nA note under the row.\n", "a note line, which collate would drop"),
])
def test_collate_refuses_an_open_item_it_cannot_place(tmp_path, fragment, why):
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, F.OPEN_ITEMS, OPEN)
    write(tmp_path, F.OPEN_ITEMS_D + "/x.md", fragment)
    with pytest.raises(F.FragmentError):
        F.collate(tmp_path)
    assert (tmp_path / F.OPEN_ITEMS).read_text(encoding="utf-8") == OPEN, why


@pytest.mark.parametrize("change,title,ok,why", [
    (lambda t: t.replace("| 14 | fourteen | test | w | n |\n", "| 14 | fourteen | test | w | n |\n| 15 | new | test | w | n |\n"),
     "fix: x", False, "reported: a new item added to the file itself"),
    (lambda t: t.replace("| 12 | twelve | o |\n", "| 12 | twelve | o |\n| | unnumbered | o |\n"),
     "fix: x", False, "a new row with no number"),
    (lambda t: t.replace("| 14 | fourteen | test | w | n |", "| 14 | fourteen, now narrower | test | w | n |"),
     "fix: x", True, "an existing item edited in place keeps its number"),
    (lambda t: t.replace("| 1 | one | test | w | n |\n", ""), "fix: x", True, "an item closed by deleting its row"),
    (lambda t: t.replace("| 14 | fourteen | test | w | n |\n", "| 14 | fourteen | test | w | n |\n| 15 | new | test | w | n |\n"),
     "release: factory 0.40.0", True, "control: a release collates into the file"),
])
def test_check_open_items(open_repo, change, title, ok, why):
    git(open_repo, "checkout", "-q", "-b", "pr")
    p = open_repo / F.OPEN_ITEMS
    p.write_text(change(p.read_text(encoding="utf-8")), encoding="utf-8")
    git(open_repo, "commit", "-qam", "pr")
    problems = F.check(open_repo, "main", "HEAD", title)
    assert (problems == []) is ok, (why, problems)


def test_collate_refusing_an_open_item_writes_nothing_at_all(tmp_path):
    """Review of #264, F2: the eval rows and changelog entries were written, and their fragments deleted, before an
    open item was refused; the release was left half collated."""
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, "plugins/inspector/CHANGELOG.md", CHANGELOG)
    write(tmp_path, F.OPEN_ITEMS, OPEN)
    write(tmp_path, F.ROWS + "/2026-12-11-a.md", "| 2026-12-11 | a | none | — |\n")
    write(tmp_path, "plugins/inspector/changelog.d/a.md", "- Fixed: a.\n")
    write(tmp_path, F.OPEN_ITEMS_D + "/a.md", "## Someday\n\n| | x | test | w | n |\n")
    with pytest.raises(F.FragmentError):
        F.collate(tmp_path)
    assert (tmp_path / F.TABLE).read_text(encoding="utf-8") == TABLE_HEAD
    assert (tmp_path / "plugins/inspector/CHANGELOG.md").read_text(encoding="utf-8") == CHANGELOG
    assert (tmp_path / F.ROWS / "2026-12-11-a.md").exists() and (tmp_path / "plugins/inspector/changelog.d/a.md").exists()


def test_collate_never_reuses_a_closed_items_number(tmp_path):
    """Review of #264, F5: numbering after the highest number left gave a closed item's number to a new one, and
    reviews citing the old item then pointed at the new one."""
    write(tmp_path, F.TABLE, TABLE_HEAD)
    write(tmp_path, F.OPEN_ITEMS, OPEN)
    write(tmp_path, F.OPEN_ITEMS_D + "/a.md", "## Planned, not built\n\n| | a | test | w | n |\n")
    F.collate(tmp_path)
    p = tmp_path / F.OPEN_ITEMS
    assert "| 15 | a | test | w | n |" in p.read_text(encoding="utf-8")
    p.write_text(p.read_text(encoding="utf-8").replace("| 15 | a | test | w | n |\n", ""), encoding="utf-8")   # item 15 closed
    write(tmp_path, F.OPEN_ITEMS_D + "/b.md", "## Planned, not built\n\n| | b | test | w | n |\n")
    F.collate(tmp_path)
    assert "| 16 | b | test | w | n |" in p.read_text(encoding="utf-8")


@pytest.mark.parametrize("change,why", [
    (lambda t: t.replace("| 14 | fourteen | test | w | n |\n", "| 14 | fourteen | test | w | n |\n| #25 | new | test | w | n |\n"),
     "a new item written `| #25 |`, skipped as if it were the header"),
    (lambda t: t.replace("| 14 | fourteen | test | w | n |\n", "| 14 | fourteen | test | w | n |\n| 14 | brand new | test | w | n |\n"),
     "a new item reusing a number the base has"),
])
def test_check_refuses_a_new_item_that_looked_like_an_old_one(open_repo, change, why):
    """Review of #264, F4."""
    git(open_repo, "checkout", "-q", "-b", "pr")
    p = open_repo / F.OPEN_ITEMS
    p.write_text(change(p.read_text(encoding="utf-8")), encoding="utf-8")
    git(open_repo, "commit", "-qam", "pr")
    assert F.check(open_repo, "main", "HEAD", "fix: x"), why


@pytest.mark.parametrize("fragment,why", [
    ("## Someday\n\n| | x | test | w | n |\n", "a section the file doesn't have"),
    ("## Planned, not built\n\n| # | Item | Where | Why it matters | Next step |\n|---|---|---|---|---|\n| | x | test | w | n |\n",
     "a copied header"),
])
def test_check_refuses_a_fragment_the_release_could_not_place(open_repo, fragment, why):
    """Review of #264, F3: a bad fragment passed CI and failed only at the release."""
    branch(open_repo, "pr", {F.OPEN_ITEMS_D + "/pr.md": fragment})
    assert F.check(open_repo, "main", "pr", "fix: x"), why


@pytest.mark.parametrize("name,why", [
    ("תיקון.md", "a non-ASCII name, which git quotes in --name-only output"),
    ("b d.md", "a name with a space, which split() cut in two"),
])
def test_check_passes_a_fragment_whatever_its_name(open_repo, name, why):
    """Inspector lead of 2026-12-11: check read the PR's fragment names from git's quoted, space-split output."""
    branch(open_repo, "pr", {F.OPEN_ITEMS_D + "/" + name: "## Planned, not built\n\n| | x | test | w | n |\n"})
    assert F.check(open_repo, "main", "pr", "fix: x") == [], why


def test_check_passes_an_open_item_fragment(open_repo):
    branch(open_repo, "pr", {F.OPEN_ITEMS_D + "/pr.md": "## Planned, not built\n\n| | x | test | w | n |\n"})
    assert F.check(open_repo, "main", "pr", "fix: x") == []


def test_the_repository_open_items_folder_is_tracked_with_its_readme():
    root = HERE.parent
    out = subprocess.run(["git", "-C", str(root), "ls-files", F.OPEN_ITEMS_D + "/README.md"], capture_output=True,
                         text=True, encoding="utf-8").stdout
    assert out.strip() == F.OPEN_ITEMS_D + "/README.md"
