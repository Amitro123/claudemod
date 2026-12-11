- Fixed: check detection ran the same python tests twice. When the repository has no root pytest, a touched
  folder's own pytest (`pytest -q plugins/inspector`) was kept beside its top folder's (`pytest -q plugins`),
  and a spec's `pytest -q <folder>` was added inside one already run: in this repository 56 s more in every
  check round. A plain pytest of a folder now goes when an ancestor's (or the root's) runs too, unless the
  folder has a pytest config of its own; `.factory/checks.json` and the checks option are left as written.
