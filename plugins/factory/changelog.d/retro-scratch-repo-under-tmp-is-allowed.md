- Fixed: a reviewer's prompt asked it to check a parser against hard inputs "with a scratch input if you can build
  one", but never said where. Two reviewers on the same run wrongly believed the guard blocked any scratch repo and
  left the check NOT CHECKED. The prompt now says what each run kind allows: `mkdir /tmp/x` first, then a file or
  `git init` by absolute path; in a review run git add/commit/merge are refused and `git clone` gives a repo with
  history, in a feature run a scratch repo with commits is fine.
