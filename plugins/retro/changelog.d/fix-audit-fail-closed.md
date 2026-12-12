- Fixed: `/retro:agent-audit` stopped tagging real changes to the checkout that the earlier plain match caught. The
  command parser added in the previous fix cleared constructs it did not model: `eval`, `bash -lc`, wrappers such
  as `sudo`/`env`/`timeout`, `$(...)`, `cd -` or `cd ~/…`, `pushd`, subshells and if/loop bodies, and a `git push`
  run from a scratch clone. It now fails closed: it clears only what it understands, and anything else keeps the
  plain match. Here-docs written to a file, a `$(...)` that changes nothing and variables set earlier in the
  command are modelled, so scratch work stays clear. `git checkout -- <path>` was never matched (the `\b` after
  `--`) and now is.
