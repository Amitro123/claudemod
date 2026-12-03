# Pre-merge eval rows, one file per PR

Each PR adds its pre-merge row here as `<YYYY-MM-DD>-<branch>.md`: one table line, as in `../README.md`. Two PRs
that add different files never conflict. A release runs `python3 tools/fragments.py collate`, which appends these rows
to the table in name order and deletes them; this README stays, so the folder outlives the collate (CLAUDE.md, "A file
per PR, not a line in a shared one").
