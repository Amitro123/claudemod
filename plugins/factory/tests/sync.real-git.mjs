// The sync before the PR fetches the run's base from the remote its baseRef names, against real git in disposable
// repositories (review of 2026-12-15, F3): `claude plugin test` can't start a process, so this runs in plain Node:
//   node --experimental-strip-types --test plugins/factory/tests/sync.real-git.mjs
// CI runs it in the factory-history job of .github/workflows/mods.yml. No network: the remotes are local bare repos.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { fetchBaseArgs, syncTarget } from '../hooks/sync.ts'

// A fork (origin) and the project it forked (upstream), each with `branches` that have moved apart, and a clone of
// the fork with both remotes, as a factory worktree sees them.
function setup(t, branches = ['main']) {
  const dir = mkdtempSync(join(tmpdir(), 'factory-sync-'))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  writeFileSync(join(dir, 'gitconfig'), '')
  const env = { ...process.env, GIT_CONFIG_GLOBAL: join(dir, 'gitconfig'), GIT_CONFIG_NOSYSTEM: '1' }
  const run = (cwd, ...args) => {
    const out = spawnSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', '-c', `core.hooksPath=${join(dir, 'no-hooks')}`, ...args], { cwd, env, encoding: 'utf8' })
    return { exitCode: out.status ?? 1, stdout: out.stdout ?? '', stderr: out.stderr ?? '' }
  }
  const git = (cwd, ...args) => {
    const out = run(cwd, ...args)
    if (out.exitCode !== 0) throw new Error(`git ${args.join(' ')}: ${out.stderr}`)
    return out.stdout.trim()
  }
  const seed = join(dir, 'seed')
  mkdirSync(seed)
  git(seed, 'init', '-q', '-b', 'main')
  writeFileSync(join(seed, 'a.txt'), 'base\n')
  git(seed, 'add', '-A')
  git(seed, 'commit', '-q', '-m', 'base')
  for (const b of branches.filter(b => b !== 'main')) git(seed, 'branch', b)
  const tips = {}
  for (const name of ['origin', 'upstream']) {
    const bare = join(dir, `${name}.git`)
    git(dir, 'clone', '-q', '--bare', seed, bare)
    const work = join(dir, `${name}-work`)
    git(dir, 'clone', '-q', bare, work)
    tips[name] = {}
    for (const b of branches) {
      git(work, 'checkout', '-q', b)
      writeFileSync(join(work, `${name}.txt`), `${name} on ${b}\n`)
      git(work, 'add', '-A')
      git(work, 'commit', '-q', '-m', `${name} moves ${b}`)
      git(work, 'push', '-q', 'origin', b)
      tips[name][b] = git(work, 'rev-parse', 'HEAD')
    }
  }
  const clone = join(dir, 'clone')
  git(dir, 'clone', '-q', join(dir, 'origin.git'), clone)
  git(clone, 'remote', 'add', 'upstream', join(dir, 'upstream.git'))
  return { dir, clone, run, git, tips }
}

const fetchAndRead = (s, baseRef) => {
  const target = syncTarget(baseRef)
  const fetched = s.run(s.clone, ...fetchBaseArgs(target))
  const tip = s.run(s.clone, 'rev-parse', '--verify', '--quiet', `${target.ref}^{commit}`)
  return { fetched, tip: tip.stdout.trim() }
}

test('a run built on upstream/main is synced with upstream, not with the fork', t => {
  const s = setup(t)
  const { fetched, tip } = fetchAndRead(s, 'upstream/main')
  assert.equal(fetched.exitCode, 0, fetched.stderr)
  assert.equal(tip, s.tips.upstream.main)
  assert.notEqual(tip, s.tips.origin.main)
})

test('a run built on origin/main is synced with origin', t => {
  const s = setup(t)
  assert.equal(fetchAndRead(s, 'origin/main').tip, s.tips.origin.main)
})

test('a branch with slashes in its name', t => {
  const s = setup(t, ['main', 'release/1.2'])
  const { fetched, tip } = fetchAndRead(s, 'upstream/release/1.2')
  assert.equal(fetched.exitCode, 0, fetched.stderr)
  assert.equal(tip, s.tips.upstream['release/1.2'])
})

test('the tracking ref is moved whatever the remote\'s configured refspec', t => {
  const s = setup(t)
  // The remote fetches nothing by its own config: a plain `git fetch upstream main` would update only FETCH_HEAD.
  s.git(s.clone, 'config', 'remote.upstream.fetch', '+refs/heads/none:refs/remotes/upstream/none')
  assert.equal(fetchAndRead(s, 'upstream/main').tip, s.tips.upstream.main)
})

test('a branch the remote does not have fails the fetch: a stale tracking ref is not read as fresh', t => {
  const s = setup(t)
  // A stale ref, as an earlier fetch would have left: the old code read it after a fetch that failed.
  s.git(s.clone, 'update-ref', 'refs/remotes/upstream/gone', s.tips.origin.main)
  const { fetched } = fetchAndRead(s, 'upstream/gone')
  assert.notEqual(fetched.exitCode, 0)
  assert.match(fetched.stderr, /couldn't find remote ref/)
})

test('an unreachable remote fails the fetch', t => {
  const s = setup(t)
  s.git(s.clone, 'remote', 'set-url', 'upstream', join(s.dir, 'missing.git'))
  const { fetched } = fetchAndRead(s, 'upstream/main')
  assert.notEqual(fetched.exitCode, 0)
})

test('no remote of that name: get-url fails, which the factory reads as nothing to sync with', t => {
  const s = setup(t)
  s.git(s.clone, 'remote', 'remove', 'upstream')
  assert.notEqual(s.run(s.clone, 'remote', 'get-url', 'upstream').exitCode, 0)
  assert.equal(s.run(s.clone, 'remote', 'get-url', 'origin').exitCode, 0)
})

// Factory review of fa12ae6, F3: before the fetch, ls-remote tells a branch the remote doesn't have (exit 2: nothing to
// sync with, the run goes on unsynced) from a remote that can't be reached (another code: the run stops).
const listed = (s, remote, branch) => s.run(s.clone, 'ls-remote', '--exit-code', '--heads', remote, `refs/heads/${branch}`).exitCode

test('ls-remote: a branch the remote has exits 0, one it lacks exits 2, a remote it can\'t reach neither', t => {
  const s = setup(t, ['main', 'release/1.2'])
  assert.equal(listed(s, 'upstream', 'main'), 0)
  assert.equal(listed(s, 'upstream', 'release/1.2'), 0)
  assert.equal(listed(s, 'upstream', 'never-pushed'), 2)
  // A commit named as the base is no branch on the remote.
  assert.equal(listed(s, 'origin', s.tips.origin.main), 2)
  // `refs/heads/<b>` matches that branch only, not one ending in the same name.
  assert.equal(listed(s, 'upstream', '1.2'), 2)
  s.git(s.clone, 'remote', 'set-url', 'upstream', join(s.dir, 'missing.git'))
  const code = listed(s, 'upstream', 'main')
  assert.ok(code !== 0 && code !== 2, `exit ${code}`)
})
