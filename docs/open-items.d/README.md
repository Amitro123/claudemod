# Open items, one file per PR

A PR that leaves something open adds it here as `<branch>.md`, not as a row in `../open-items.md`: a `## <section>`
heading exactly as in that file (for example `## Planned, not built`), then the item's table row with the number cell
left empty. Two PRs that add different files never conflict, and none of them picks a number another branch also
picked. A release runs `python3 tools/fragments.py collate`, which numbers the items after the highest in the file,
appends each to its section's table and deletes the fragments; this README stays. Editing or deleting an existing item
is done in `../open-items.md` itself (CLAUDE.md, "A file per PR, not a line in a shared one").
