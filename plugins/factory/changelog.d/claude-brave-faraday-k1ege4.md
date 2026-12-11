- Fixed: check detection ran the same python tests twice. When the repository has no root pytest, a touched
  folder's own pytest (`pytest -q plugins/inspector`) was kept beside its top folder's (`pytest -q plugins`),
  and a spec's `pytest -q <folder>` was added inside one already run: in this repository 56 s more in every
  check round. A plain pytest of a folder now goes only when an ancestor's (or the root's) run provably collects
  the same tests: no pytest config of its own or between the two, nothing that narrows the ancestor's run
  (`testpaths`, `norecursedirs`, `--ignore`, `--deselect`, a conftest's `collect_ignore`), every folder on the
  way scanned. A root pytest whose config narrows what it collects no longer drops a folder's pytest either.
  `.factory/checks.json` and the checks option are left as written.
