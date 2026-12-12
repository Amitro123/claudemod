## Planned, not built

| | Nothing refuses a stray file at the repository root: a probe wrote `./agents.py` and `git add -A` committed it (b60d821, removed in e49631f; in main's history) (retro of 2026-12-12, R2) | `tools/` (a test run by hygiene.yml's `pytest tools`) | Only the habit "stage named files" guards it, and a large diff hides one more file. | `tools/test_root_files.py`: the root holds only a listed set of files; it fails on b60d821. |
