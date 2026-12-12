- Fixed: `/retro:agent-audit` stopped tagging real changes to the checkout that the earlier plain match caught. The
  command parser added in the previous fix cleared constructs it did not model, such as `eval`, `bash -lc`, wrappers
  (`sudo`, `env`, `timeout`, `su -c`), `$(...)`, here-docs fed to a shell, `cd -`, a cd after `;`, `GIT_DIR`, and a
  `git push` from a scratch clone. It now reads only an allow-list: known heads, a cd joined by `&&`, plain
  words, and a line that is only `cat > <path> <<'EOF'`. Anything else keeps the plain match, so it never tags
  less than the plain match does. Scratch scripts with loops or `$(...)` are tagged again, as they were before the
  previous fix. `git checkout -- <path>` was never matched (the `\b` after `--`), and now it is.
