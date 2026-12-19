- Fixed: `/retro:agent-audit` blamed a background sub-agent that was still running for its missing deliverable
  (owner execution). An agent whose Agent call answered `async_launched`, or one a plugin started, with no
  `finished` in its meta file is now flagged "still running" and not judged on what it hasn't written, ended or
  reported yet; its file shows `not yet` in the table (#290). One whose last event is 30 minutes or more before the
  session's end (a past session, an agent killed with it) is judged as stopped.
- Fixed: the table's Deliverables cell showed `yes` for every file that existed, so each reader of a shared queue
  was credited with every card its brief listed. It now shows the agent's own writes: `yes`, `by another` or
  `MISSING`, led by `N of M written by it` (counting files that are there) (#290). A queue card (`cards/<n>.json`)
  belongs to the reader whose `plan.py --claim` was answered with it, in its own transcript; any other file counts
  as the agent's when the Write tool wrote it or a successful shell command of the agent names it and writes. That
  match credits a read with a write sign; tracked in #295.
- Fixed: the table's Calls (budget) cell showed a per-unit budget (`36 (25)`) as if it were the agent's total. It
  now shows the total where the units can be counted (`36 (75: 25 per case)`), else the per-unit budget with its
  unit (#290); cases claimed in a shell loop (`plan.py --claim $n`) are counted, and a budget in turns keeps its
  `per case`. The JSON rows carry `running`, `budget_limit`, `units_worked` and each deliverable's `state`.
