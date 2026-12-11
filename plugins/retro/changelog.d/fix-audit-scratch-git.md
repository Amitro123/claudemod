- Fixed: `/retro:agent-audit` tagged a sub-agent "broke the brief's read-only rule" for scratch work its brief
  allows: a git repo built under the scratchpad (`cd <scratch> && git commit`), a script written as quoted text, or
  `git commit` passed as a string to a function. The check now parses the command as a shell does and counts only
  what acts outside scratch. It also no longer misses `git -C <checkout> commit`, which it used to let through.
