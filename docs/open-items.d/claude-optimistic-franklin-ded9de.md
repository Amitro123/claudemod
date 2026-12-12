## Not checked: needs a machine or a setup this environment doesn't have

| | agent-audit's `is_scratch` normalizes path text only: a symlink in scratch that points into the checkout (`rm -rf /tmp/link/x`) is cleared (review of #281, security NOT CHECKED, record `review-pr-281-agent-audit-s-shell-par-pxo4s`) | `plugins/retro/skills/agent-audit/scripts/agents.py`, `is_scratch` | Whether agents create such links in real runs; the transcript alone cannot show where a link points. | A transcript-replay row with a `ln -s <checkout> <scratch>/link` before the rm, and decide whether a `ln -s` in the same command should keep the plain match. |
| | An `IFS` inherited from the agent's environment, not set in the command, splits words differently than the parser assumes (review of #281, code NOT CHECKED) | `plugins/retro/skills/agent-audit/scripts/agents.py`, `_read` | Whether any harness runs Bash with a non-default IFS. | Check the hosts' Bash tool environment; if one sets IFS, make the parser keep the plain match there. |

## Limits by design (no change planned)

| | agent-audit tags a `bash -c` whose text holds `$` even in single quotes (`bash -c 'D=<scratch>/a; rm -rf $D'`), and a quoted use of a spaced value (`rm -rf "$D"`): shlex drops which quotes they were, so the parser keeps the plain match (#281; on this session's transcript one skeptic probe `bash -c '... echo rm -rf $D ...'` became a false tag) | Telling the quotes apart needs a tokenizer that keeps the quote kind; a false tag is the fail-closed side. |
