- Fixed (retro:distill run on this session, 2026-12-11): a reviewer's prompt asked it to check a parser against hard inputs "with a scratch input if you can build one", but never said where it may build one. Two independent reviewers on the same run both wrongly believed the factory's guard blocked a scratch git repo under `/tmp` and reported the check as NOT CHECKED, when `/tmp` writes are in fact allowed. The prompt now says so.
- Fixed (review of this PR, factory code round 1, major): the first wording of that sentence told reviewers
  to "cd there, git init" -- which contradicts SHELL_LINE, the same prompt's own "no cd, no git -C" rule (the
  harness refuses both for every Bash call, not only in the checkout), so following it would either be
  refused outright or run the next command back in the person's checkout by mistake. It also referenced an
  undefined "probe", and implied a scratch git history with real commits could be built this way, when
  `git add`/`commit`/`merge` are refused under /tmp too, wherever they point (route.ts's `CHANGES_CHECKOUT`).
  The sentence now asks only for what the guard and SHELL_LINE actually allow: one absolute-path write per
  Bash call (a file, or `git init /tmp/x`), no history. A test pins the wording.
