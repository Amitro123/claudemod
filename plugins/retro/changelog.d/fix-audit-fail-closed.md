- Fixed: `/retro:agent-audit` stopped tagging real changes to the checkout that the earlier plain match caught. The
  command parser added in the previous fix cleared constructs it did not model, such as `eval`, `bash -lc`, wrappers
  (`sudo`, `env`, `timeout`, `su -c`), `$(...)`, here-docs fed to a shell, `cd -`, a cd after `;`, `GIT_DIR`, and a
  `git push` from a scratch clone. It now reads only an allow-list: known heads, a cd joined by `&&`, plain
  words, and a line that is only `cat > <path> <<'EOF'`. A comment, a variable set behind `&&`/`||`/`|`, or a
  flag carrying a path (`mv --target-directory=`) is not read. Anything else keeps the plain match, so it never tags
  less than the plain match does. Scratch scripts with loops or `$(...)` are tagged again, as they were before the
  previous fix. `git checkout -- <path>`, `mv ./a ./b`, `mv -f`, `rm -fr` and `rm -f` were never matched (a `\b`
  after a non-word character), and now they are. `git --git-dir=<scratch>` with no `--work-tree` counts for
  `reset`, `checkout` and `clean`, whose work tree is where the command runs.
