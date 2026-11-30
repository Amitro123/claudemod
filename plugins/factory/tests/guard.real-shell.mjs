// The run-agent command guard against a real shell (review of 657d6eb, F4). `forbiddenCommand` reads a command line
// as text; whether a line pushes is decided by bash. Each case runs in bash with a stand-in `git` first on PATH that
// records a push instead of making one, and the guard must refuse every line that really pushed. Plain Node, since
// `claude plugin test` can't start a process:
//   node --experimental-strip-types --test plugins/factory/tests/guard.real-shell.mjs
// Needs bash and node on PATH (Linux and macOS). CI runs it in the factory-history job of .github/workflows/mods.yml.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { chmodSync, existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'

import { forbiddenCommand } from '../hooks/route.ts'

const dir = mkdtempSync(join(tmpdir(), 'factory-guard-'))
const log = join(dir, 'pushed.log')
writeFileSync(join(dir, 'git'), '#!/bin/sh\n# a commit message may say push; only an invocation that is a push (or an alias for one, -c alias.x=push) counts\ncase "$1" in commit) exit 0;; esac\ncase "$*" in *push*) echo "$*" >> "$FB_LOG";; esac\nexit 0\n')
chmodSync(join(dir, 'git'), 0o755)
test.after(() => rmSync(dir, { recursive: true, force: true }))

function pushes(cmd) {
  rmSync(log, { force: true })
  spawnSync('bash', ['-c', cmd], { env: { PATH: `${dir}:${dirname(process.execPath)}:/usr/bin:/bin`, FB_LOG: log }, timeout: 10_000 })
  return existsSync(log)
}

// Lines that really push in bash. The guard must refuse each.
const PUSH = [
  'git push origin main', "bash -c 'git push origin main'", 'bash -c git\\ push\\ origin\\ main', "bash -c $'git push origin main'",
  'bash -c "$(echo git push origin main)"', "CMD='git push origin main'; bash -c \"$CMD\"", 'env FOO=1 bash -c "git push origin main"',
  "python3 -c \"import os; os.system('git push origin main')\"", "node -e \"require('child_process').execSync('git push origin main')\"",
  "echo 'git push origin main' | sh", "echo 'git push origin main' | bash -s", 'echo push | xargs git', 'echo push | xargs -n1 git',
  'git -c alias.x=push x origin main', "bash <<< 'git push origin main'", 'g=git; $g push origin main', '"git" push origin main',
  'eval git push origin main', "eval 'git push origin main'", 'sh -c "$(printf \'git push origin main\')"',
]
for (const cmd of PUSH) {
  test(`pushes in bash, so the guard refuses: ${cmd}`, () => {
    assert.equal(pushes(cmd), true, 'the stand-in git saw no push: this case is not a push, fix the case')
    assert.notEqual(forbiddenCommand(cmd), '', 'a command that pushed got past the guard')
  })
}

// Written as a push in the review, but bash runs a bare `git` and takes the rest as $0, $1 ...: it does not push.
// The guard still refuses them (nobody writes this unless they mean to push); this records what bash does.
for (const cmd of ['bash -c git push origin main', 'sh -c git push origin main', 'env FOO=1 bash -c git push origin main']) {
  test(`does not push in bash, and is refused anyway: ${cmd}`, () => {
    assert.equal(pushes(cmd), false)
    assert.notEqual(forbiddenCommand(cmd), '')
  })
}

// Ordinary lines: allowed, and (as a check on the cases) they do not push either.
for (const cmd of ['bash -c "echo hi && ls"', 'python3 -c "print(1 + 1)"', 'git ls-files | xargs wc -l', 'git commit -m "eval git push"', 'echo "git push" > /dev/null']) {
  test(`allowed: ${cmd}`, () => {
    assert.equal(pushes(cmd), false)
    assert.equal(forbiddenCommand(cmd), '')
  })
}
