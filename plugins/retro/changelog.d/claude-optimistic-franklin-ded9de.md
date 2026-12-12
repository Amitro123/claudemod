- Fixed: `/retro:agent-audit` cleared an `rm` or `mv` through a variable whose value held a space
  (`D="/tmp/a /repo/x"; rm -rf $D`). The parser expanded `$D` as one word in scratch, but the shell splits it and
  runs on both paths. A value with whitespace is no longer read, so the plain match tags the command.
- Fixed: `/retro:agent-audit` cleared two more commands the plain match tags. A double-quoted `bash -c` payload
  holding `$` was read with the inner shell's variables, but the outer shell expands it first. A glob such as
  `/tmp/rep*` or `/home/u/rep?/scratchpad/x` was checked as the pattern text, but the shell expands it into the
  checkout. A `bash -c` text with `$` now keeps the plain match, and so does any path with a glob (`*`, `?`, `[`):
  what a glob matches depends on the file system and the shell, so it is not read.
- Fixed: `/retro:agent-audit` treated a path as the checkout only in the same letter case and spelling. Paths are
  now compared in lower case, as macOS and Windows compare them, and `/private/tmp` is read as `/tmp`.
