- Fixed: `/retro:agent-audit` blamed a background sub-agent that was still running for its missing deliverable
  (owner execution). An agent whose Agent call answered `async_launched`, or one a plugin started, with no
  `finished` in its meta file is now flagged "still running" and not judged on what it hasn't written, ended or
  reported yet; its file shows `not yet` in the table (#290).
- Fixed: the table's Deliverables cell showed `yes` for every file that existed, so each reader of a shared queue
  was credited with every card its brief listed. It now shows the agent's own writes: `yes`, `by another` or
  `MISSING`, led by `N of M written by it` (#290). A file counts as the agent's own when the Write tool wrote it
  or a successful shell command of the agent names it and writes (`cat > f <<EOF`, a script that joins a folder and
  the file name), the forms the inspector's readers and sweepers use.
- Fixed: the table's Calls (budget) cell showed a per-unit budget (`36 (25)`) as if it were the agent's total. It
  now shows the total where the units can be counted (`36 (75: 25 per case)`), else the per-unit budget with its
  unit (#290). The JSON rows carry `running`, `budget_limit`, `units_worked` and each deliverable's `state`.
