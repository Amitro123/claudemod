- Fixed: `/retro:agent-audit` cleared an `rm` or `mv` through a variable whose value held a space
  (`D="/tmp/a /repo/x"; rm -rf $D`). The parser expanded `$D` as one word in scratch, but the shell splits it and
  runs on both paths. A value with whitespace is no longer read, so the plain match tags the command.
