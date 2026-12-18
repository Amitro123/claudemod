- Fixed: a build run could loosen the rules it is judged by. `.factory/config.json` and `.factory/checks.json` sit
  one folder above the run's worktree, where its builder can write, and were read fresh at each step, so a builder
  that wrote `escalate_paths: []`, `protected_paths: []`, a lower reviewer budget or an empty checks list there
  disabled them for its own run (open item 22). A run now keeps both files as they were when it started; a change
  made while it runs can add patterns or checks (the person tightening them), never take any away. A checks file
  that appears after a start with none runs beside the detected checks, not in place of them.
