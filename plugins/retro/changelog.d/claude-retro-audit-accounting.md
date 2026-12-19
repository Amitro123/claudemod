- Fixed: `/retro:agent-audit` blamed a background sub-agent that was still running for its missing deliverable
  (owner execution). An agent whose Agent call answered `async_launched`, or one a plugin started, with no
  `finished` in its meta file is now flagged "still running" and not judged on what it hasn't written, ended or
  reported yet; its file shows `not yet` in the table (#290). One whose last event is 30 minutes or more before the
  session's end (a past session, an agent killed with it) is judged as stopped.
- Fixed: the table's Deliverables cell showed `yes` for every file that existed, so each reader of a shared queue
  was credited with every card its brief listed. It now shows the agent's own writes: `yes`, `by another` or
  `MISSING`, led by `N of M written by it` (#290). A file counts as the agent's own when the Write tool wrote it
  or a successful shell command of the agent writes into it: a redirect's target, tee, the destination of cp / mv,
  `sed -i`, or a path that code given to python or node opens for writing, including a script the agent wrote
  earlier and then ran. A read (`jq . card 2>/dev/null`, `cat card > /tmp/x`, a copy from the card, `open(card)`)
  or a temp file of the same name in another folder is no write. Where the audit can't follow the whole command (a
  program it doesn't know, code that runs a subprocess or takes its paths from its arguments, PowerShell), it keeps
  the plain match of before: a write sign and the path anywhere in the command.
- Fixed: the table's Calls (budget) cell showed a per-unit budget (`36 (25)`) as if it were the agent's total. It
  now shows the total where the units can be counted (`36 (75: 25 per case)`), else the per-unit budget with its
  unit (#290); cases claimed in a shell loop (`plan.py --claim $n`) are counted, and a budget in turns keeps its
  `per case`. The JSON rows carry `running`, `budget_limit`, `units_worked` and each deliverable's `state`.
