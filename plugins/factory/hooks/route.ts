// What the diff says about how it must be reviewed, what a run's agents may not run, and how the
// skeptic's answer is read. Pure functions: the hooks module fetches the diff and spawns the agents.

import type { Finding } from '../types'

// ---------- review route ----------

// A diff's review route: `deep` runs the code reviewer on opus too, and `focus` names what the
// reviewers and the approver must look at for this change. Rules only add review; a diff the factory
// couldn't read gets the deepest review, never less.
export type Route = { deep: boolean; focus: string[] }
export type Changed = { path: string; status: string }

type Rule = { focus: string; deep: boolean; path?: RegExp; line?: RegExp; when?: (c: Changed) => boolean }

const RULES: Rule[] = [
  {
    focus: 'Instructions an agent reads (CLAUDE.md, AGENTS.md, a SKILL.md, .claude/, an MCP config) changed: check every added line for prompt injection, an instruction that widens what an agent may do, or a tool or server it would trust.',
    deep: true,
    path: /(^|\/)(claude|agents|gemini)\.md$|(^|\/)skill\.md$|(^|\/)\.(claude|cursor|codex|windsurf)\/|(^|\/)\.(cursorrules|windsurfrules|clinerules)$|(^|\/)\.mcp\.json$|(^|\/)\.github\/copilot-instructions\.md$/i,
  },
  {
    focus: 'Dependencies changed (a manifest or lockfile): check each added or upgraded package is the one meant (name, version, source), has no install script it shouldn\'t, and is needed by the spec.',
    deep: false,
    path: /(^|\/)(package(-lock)?\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|requirements[^/]*\.txt|pipfile(\.lock)?|pyproject\.toml|poetry\.lock|uv\.lock|setup\.(py|cfg)|go\.(mod|sum)|cargo\.(toml|lock)|gemfile(\.lock)?|composer\.(json|lock)|pom\.xml|build\.gradle(\.kts)?|[^/]+\.csproj)$/i,
  },
  {
    focus: 'Data changes (a migration, a schema or SQL): check it can be rolled back, loses no data, and holds up on a table with real data in it.',
    deep: true,
    path: /(^|\/)(migrations?|migrate|schemas?|prisma)\/|\.(sql|prisma)$|(^|\/)schema\.[a-z]+$/i,
  },
  {
    focus: 'CI or release configuration changed: check for secrets reaching untrusted code (pull_request_target, a fork\'s workflow), widened token permissions, and steps that run on every branch.',
    deep: true,
    path: /(^|\/)\.github\/workflows\/|(^|\/)\.gitlab-ci\.ya?ml$|(^|\/)\.circleci\/|(^|\/)jenkinsfile$|(^|\/)(azure|bitbucket)-pipelines\.ya?ml$|(^|\/)\.buildkite\//i,
  },
  {
    focus: 'Git hooks changed: they run on every commit or push of everyone who checks the branch out.',
    deep: true,
    path: /(^|\/)(\.husky|\.githooks)\/|(^|\/)(lefthook\.ya?ml|\.pre-commit-config\.ya?ml)$/i,
  },
  {
    focus: 'Infrastructure or deployment changed (containers, IaC, manifests): check what it exposes, what it costs to run, and that nothing applies on its own.',
    deep: false,
    path: /(^|\/)(infra|deploy|deployment|helm|charts|k8s|kubernetes|terraform)\/|(^|\/)dockerfile[^/]*$|\.dockerfile$|\.tf$|(^|\/)(docker-)?compose\.ya?ml$/i,
  },
  {
    focus: 'Authentication, permissions or secrets are touched: check who can now do what, that a check wasn\'t removed or weakened, and that no secret reaches code, logs or the client.',
    deep: true,
    path: /auth|permission|secret|credential|token|passw|session|crypt|admin|privileg|(^|[^a-z])(acl|rbac|jwt|csrf|cors|sso|saml|oidc)([^a-z]|$)/i,
    line: /\b(auth\w*|permission|secret|credential|token|passw\w*|session|crypt\w*|admin|privileg\w*|acl|rbac|jwt|csrf|cors|sso|saml|oidc)\b/i,
  },
  {
    focus: 'Expected test output changed (fixtures, snapshots, golden files): check that each changed expectation is right, not adjusted until a broken change passes.',
    deep: false,
    path: /(^|\/)(fixtures?|__fixtures__|__snapshots__|snapshots?|golden|goldens|testdata|test-data)\/|\.snap$/i,
  },
  {
    focus: 'Tests were deleted: check that each one was obsolete, not removed because it failed.',
    deep: false,
    when: c => c.status.startsWith('D') && /(^|\/)(tests?|__tests__|spec)\/|[._-](test|spec)\.[a-z]+$|(^|\/)test_[^/]+\.py$/i.test(c.path),
  },
]

// The route for a diff: its changed files (name-status) and its added and removed lines. `readable`
// false (git failed, the diff too large to read) routes it deep, with a line saying why.
export function routeReview(changed: Changed[], lines: string[], readable = true): Route {
  const focus: string[] = []
  let deep = !readable
  if (!readable) focus.push("The factory couldn't read the whole diff, so it gets the deepest review: read every changed file.")
  // camelCase read as words, so isAdmin and userAcl match too.
  const words = (t: string) => t.replace(/([a-z0-9])([A-Z])/g, '$1 $2')
  const said = lines.map(words)
  for (const rule of RULES) {
    const hit =
      changed.some(c => (rule.path && rule.path.test(words(c.path))) || (rule.when && rule.when(c))) || (!!rule.line && said.some(l => rule.line!.test(l)))
    if (!hit) continue
    focus.push(rule.focus)
    deep ||= rule.deep
  }
  return { deep, focus }
}

// `git diff --name-status -z` output: status, path (and a rename's or copy's new path), NUL-separated.
export function changedOf(nameStatusZ: string): Changed[] {
  const f = nameStatusZ.split('\0')
  const out: Changed[] = []
  for (let i = 0; i < f.length; i++) {
    const status = f[i]!
    if (!status) continue
    if (/^[RC]/.test(status)) {
      out.push({ status, path: f[i + 2] ?? f[i + 1] ?? '' })
      i += 2
    } else {
      out.push({ status, path: f[i + 1] ?? '' })
      i += 1
    }
  }
  return out.filter(c => c.path)
}

// The added and removed lines of a unified diff: a removed check counts as much as an added one.
export const diffLines = (diff: string) =>
  diff.split('\n').filter(l => /^[+-]/.test(l) && !/^(\+\+\+|---) /.test(l)).map(l => l.slice(1))

// ---------- what a run's agents may not run ----------

// The factory's agents build and review in a worktree: pushing, publishing, deploying, rewriting
// remotes or deleting outside it is never their job (the person opens the PR after approval). One of
// these as a command in a Bash or PowerShell call is refused; quoted text (a commit message) doesn't
// count, but a shell's -c string and eval's words do. A command built at run time (a variable, a substitution,
// text piped into a shell, an interpreter's -c code that starts a process, xargs handing git its subcommand) is
// refused whole, since what it runs can't be read here. A guard against an agent's mistake, not a security
// boundary: a script file's contents still get past it.
const FORBIDDEN: { re: RegExp; what: string; test?: (cmd: string) => boolean }[] = [
  { re: /^git\s+push\b/, what: 'git push' },
  { re: /^git\s+remote\s+(add|set-url|remove|rm|rename)\b/, what: 'changing git remotes' },
  { re: /^gh\s+(pr|release|repo|secret|variable|workflow|api)\b/, what: 'GitHub changes with gh' },
  { re: /^(npm|pnpm|yarn|cargo|twine|gem|poetry)\b[^|]*\bpublish\b/, what: 'publishing a package' },
  { re: /^docker\s+(push|login)\b/, what: 'docker push' },
  { re: /^(terraform|tofu|pulumi)\s+(apply|destroy|import)\b/, what: 'applying infrastructure' },
  { re: /^kubectl\s+(apply|delete|create|replace|patch|scale|rollout)\b/, what: 'changing a cluster' },
  { re: /^helm\s+(install|upgrade|uninstall|rollback)\b/, what: 'changing a cluster' },
  { re: /^(vercel|netlify|flyctl|fly|wrangler|firebase|heroku|railway)\b[^|]*\b(deploy|publish|--prod)\b/, what: 'deploying' },
  { re: /^rm(?=\s|$)/, test: cmd => recursiveRmOutside(cmd), what: 'deleting outside the worktree' },
]

// rm -r (-R, --recursive, in any flag group) of a path that can leave the worktree: absolute, ~, a
// variable ($HOME/x), a drive, or one with a .. segment anywhere (./../x, sub/../../x). Quotes are read
// through: rm -rf "/abs" names /abs. 2026-11-14 inspection: -R, ./../x, sub/../../x, $HOME/x and a quoted
// path all got past the old pattern.
function recursiveRmOutside(cmd: string): boolean {
  const args = cmd.split(/\s+/).slice(1)
  const flags = args.filter(a => /^-/.test(a) && a !== '--')
  if (!flags.some(f => f === '--recursive' || (/^-[^-]/.test(f) && /[rR]/.test(f)))) return false
  return args
    .filter(a => !/^-/.test(a))
    .map(a => a.replace(/^(["'])(.*)\1$/, '$2'))
    .some(a => /^(\/|~|\$|[A-Za-z]:[\\/])/.test(a) || a.split(/[\\/]/).includes('..'))
}

// Words that run the command after them: wrappers and runners, with the options they take.
const WRAPPERS = new Set(['sudo', 'exec', 'eval', 'command', 'env', 'time', 'nohup', 'nice', 'xargs', 'npx', 'bunx', 'stdbuf', 'timeout', 'doas'])
// A wrapper's options that take the next word as their value (sudo -u bob, nice -n 5, timeout -s KILL):
// without them the value read as the program, and the command after it was never checked.
const WRAPPER_VALUE_OPTS: Record<string, Set<string>> = {
  sudo: new Set(['-u', '-g', '-C', '-D', '-h', '-p', '-U', '-r', '-t', '-R', '--user', '--group', '--chdir', '--host', '--prompt']),
  doas: new Set(['-u', '-C']),
  env: new Set(['-u', '--unset', '-C', '--chdir', '-S', '--split-string']),
  nice: new Set(['-n', '--adjustment']),
  timeout: new Set(['-s', '--signal', '-k', '--kill-after']),
  xargs: new Set(['-I', '-n', '-P', '-L', '-d', '-E', '-s', '-a', '--max-args', '--max-procs', '--delimiter', '--arg-file']),
  stdbuf: new Set(['-i', '-o', '-e']),
}
// A program's own options before its subcommand; these take a value as the next word (gh -R a/b pr create,
// kubectl -n prod delete): every leading option is skipped, so the subcommand is what the patterns see.
const VALUE_OPTS: Record<string, Set<string>> = {
  git: new Set(['-c', '-C', '--git-dir', '--work-tree', '--namespace', '--exec-path', '--config-env']),
  gh: new Set(['-R', '--repo', '--hostname']),
  docker: new Set(['-c', '--context', '-H', '--host', '--config', '-l', '--log-level']),
  kubectl: new Set(['-n', '--namespace', '--context', '--kubeconfig', '-s', '--server', '--cluster', '--user', '--as', '--token']),
  helm: new Set(['-n', '--namespace', '--kube-context', '--kubeconfig']),
}

// A refusal that has no command to match: commandsIn returns it, forbiddenCommand reads it as the reason.
const DYNAMIC = '__dynamic__ '
// A word that was quoted had its inside kept in the quotes (see commandsIn): "git" push is git push.
const unquoteWord = (w: string) => w.replace(/^\\/, '').replace(/^(["'])(.*)\1$/, '$2')
const SHELLS = 'bash|sh|zsh|dash|ksh|fish|pwsh|powershell'
// A shell with only options (-s, -x ...), or fed a here-string or here-document: it runs what it is given.
const SHELL_BARE = new RegExp(`^(?:${SHELLS})(?:\\.exe)?(?:\\s+-[\\w-]+)*(?:\\s*<<<?.*)?$`, 'i')
// Programs whose subcommand decides whether they publish, push or deploy, or that run what they are given.
const XARGS_RISKY = new Set(['git', 'gh', 'npm', 'pnpm', 'yarn', 'cargo', 'twine', 'gem', 'poetry', 'docker', 'terraform', 'tofu', 'pulumi', 'kubectl', 'helm', 'vercel', 'netlify', 'flyctl', 'fly', 'wrangler', 'firebase', 'heroku', 'railway', 'bash', 'sh', 'zsh', 'dash', 'ksh', 'fish', 'pwsh', 'powershell', 'python', 'python3', 'node', 'ruby', 'perl'])
// An interpreter's -c / -e code that starts a process: `python -c "import os; os.system('git push')"`.
const INTERPRETER_RE = /\b(python[\d.]*|node|nodejs|ruby|perl|php|deno|bun)(?:\.exe)?\s+(?:-[\w-]+\s+)*-(?:c|e|E|r|-eval|-command)\s+(['"])((?:(?!\2)[^\\]|\\.)*)\2/gi
const SPAWNS = /\b(system|popen|exec\w*|spawn\w*|subprocess|child_process|shell_exec|passthru|Popen|Open3|Kernel)\b|`|%x\(/i
// What a shell's -c or eval's argument is, when it starts by running something built at run time.
const startsDynamic = (code: string) => /^\s*(\$\(|`|\$\{?\w)/.test(code)

// A command's words with what runs it peeled off: VAR=x, the wrappers (and their options), a path to
// the program (/usr/bin/git), `pnpm dlx`/`yarn dlx`/`npm exec`, and git's global options.
function normalize(segment: string): string {
  const words = segment.trim().split(/\s+/).filter(Boolean)
  let i = 0
  for (;;) {
    while (i < words.length && /^[A-Za-z_]\w*=/.test(words[i]!)) i++
    const w = unquoteWord(words[i] ?? '').replace(/^.*[\\/]/, '').replace(/\.exe$/i, '')
    if (w === 'xargs') {
      // xargs hands its stdin to the program as arguments: `echo push | xargs git` runs `git push`, and no word of
      // the command line says so. A publishing or shell program with no subcommand of its own is refused.
      let k = i + 1
      while (k < words.length && /^-/.test(words[k]!)) k += WRAPPER_VALUE_OPTS.xargs!.has(words[k]!) ? 2 : 1
      const prog = unquoteWord(words[k] ?? '').replace(/^.*[\\/]/, '').replace(/\.exe$/i, '')
      const subcommand = words.slice(k + 1).some(x => !/^-/.test(x))
      if (XARGS_RISKY.has(prog) && !subcommand) return `${DYNAMIC}giving ${prog} its subcommand or script through xargs`
    }
    if (WRAPPERS.has(w)) {
      i++
      // timeout's duration, and the wrappers' own options (with their values).
      while (i < words.length && (/^-/.test(words[i]!) || (w === 'timeout' && /^\d/.test(words[i]!)))) i += WRAPPER_VALUE_OPTS[w]?.has(words[i]!) ? 2 : 1
      continue
    }
    if ((w === 'pnpm' || w === 'yarn') && words[i + 1] === 'dlx') {
      i += 2
      continue
    }
    if (w === 'npm' && words[i + 1] === 'exec') {
      i += 2
      while (i < words.length && /^-/.test(words[i]!)) i++
      continue
    }
    break
  }
  const rest = words.slice(i)
  if (!rest.length) return ''
  rest[0] = unquoteWord(rest[0]!).replace(/^.*[\\/]/, '').replace(/\.exe$/i, '')
  // A command named by a variable (g=git; $g push) is whatever the variable holds: not knowable here.
  if (/^\$(\w+|\{\w+\})$/.test(rest[0]!)) return `${DYNAMIC}a command named by a variable (${rest[0]})`
  // A shell given no script file reads its commands from stdin or a here-string: `echo 'git push' | sh`.
  if (SHELL_BARE.test(rest.join(' '))) return `${DYNAMIC}text piped or fed into a shell (${rest[0]})`
  if (rest[0] === 'git') {
    const c = rest.findIndex((x, n) => n > 0 && x === '-c' && /^alias\./i.test(rest[n + 1] ?? ''))
    if (c > 0) return `${DYNAMIC}defining a git alias on the command line (${rest[c + 1]})`
  }
  const opts = VALUE_OPTS[rest[0]!]
  if (opts) {
    let k = 1
    while (k < rest.length && /^-/.test(rest[k]!)) k += opts.has(rest[k]!) ? 2 : 1
    return [rest[0]!, ...rest.slice(k)].join(' ')
  }
  return rest.join(' ')
}

// The commands a shell line runs: each segment between ; && || | and newlines, what $( ), backticks and
// ( ) hold, and the string a shell's -c or eval runs (read as commands in turn, two levels deep).
function commandsIn(line: string, depth = 0): string[] {
  const inner: string[] = []
  // Quoted text stays one word that can't start a command: its separators and spaces become _, so a commit
  // message saying "git push" is not a push, while rm -rf "/abs" still names /abs.
  const unquoted = line.replace(/'[^']*'|"(?:[^"\\]|\\.)*"/g, q => `"${q.slice(1, -1).replace(/[\s;&|()`<>]/g, '_')}"`)
  if (depth < 2) {
    const reading = (code: string) => {
      if (startsDynamic(code)) inner.push(`${DYNAMIC}running a command built at run time (a shell string that starts with a variable or substitution)`)
      inner.push(...commandsIn(code, depth + 1))
    }
    // A quoted string, with $'...' too: bash -c 'git push', bash -c $'git push'.
    for (const m of line.matchAll(new RegExp(`\\b(?:${SHELLS})(?:\\.exe)?\\s+(?:-\\w+\\s+)*-(?:c|Command)\\s+\\$?(['"])((?:(?!\\1)[^\\\\]|\\\\.)*)\\1`, 'gi'))) reading(m[2]!)
    // Not quoted: the shell takes the first word as the script, and a backslash keeps a space in it
    // (bash -c git\ push). Whoever writes the rest as separate words means it as the command, so it is read as one.
    for (const m of unquoted.matchAll(new RegExp(`\\b(?:${SHELLS})(?:\\.exe)?\\s+(?:-\\w+\\s+)*-(?:c|Command)\\s+([^'"\\s$][^;&|\\n]*)`, 'gi'))) reading(m[1]!.replace(/\\(.)/g, '$1'))
    for (const m of line.matchAll(/\beval\s+(['"])((?:(?!\1)[^\\]|\\.)*)\1/g)) reading(m[2]!)
    for (const m of unquoted.matchAll(/\beval\s+([^'"\s;&|\n][^;&|\n]*)/g)) reading(m[1]!)
    for (const m of line.matchAll(INTERPRETER_RE)) if (SPAWNS.test(m[3]!)) inner.push(`${DYNAMIC}running a command through an interpreter (${m[1]} -c/-e code that starts a process)`)
  }
  const parts = unquoted.split(/&&|\|\||;|\||\n|\$\(|`|\(|\)/)
  return [...inner, ...parts.map(normalize).filter(Boolean)]
}

// Why a run's agent may not run this command, or '' when it may.
export function forbiddenCommand(command: string): string {
  for (const cmd of commandsIn(command)) {
    if (cmd.startsWith(DYNAMIC)) return cmd.slice(DYNAMIC.length)
    const hit = FORBIDDEN.find(f => f.re.test(cmd) && (!f.test || f.test(cmd)))
    if (hit) return hit.what
  }
  return ''
}

// A review's agents work in the person's own checkout, uncommitted work included: on top of the
// above, a command that changes its files, its index or its branch is refused (a stray git stash or
// git checkout -- . loses work that was never committed). Writes under /tmp (a probe the skeptic
// runs) and to /dev/null stay allowed. The same guard against a mistake, not a boundary.
const CHANGES_CHECKOUT: { re: RegExp; what: string }[] = [
  { re: /^git\s+(checkout|switch|restore|reset|stash|clean|commit|merge|rebase|cherry-pick|revert|am|apply|rm|mv|add|pull|worktree|update-index|update-ref)(?=\s|$)/, what: 'changing the checkout with git' },
  { re: /^git\s+branch\b.*\s-(-delete|-move|-force|[dDmMfc])(?=\s|$)/, what: 'changing the checkout with git' },
  { re: /^(sed|perl|ruby)\s+(.*\s)?(-[A-Za-z]*i\S*|--in-place\S*)(\s|$)/, what: 'editing a file in place' },
  { re: /^(npm|pnpm|yarn|bun)\s+(install|i|ci|add|remove|rm|uninstall|update|up|upgrade|link)(?=\s|$)/, what: 'changing installed dependencies' },
  { re: /^(truncate|shred)(?=\s|$)/, what: 'changing a file' },
  // 2026-11-14 inspection: these wrote the checkout and got past the guard.
  { re: /^git\s+(checkout-index|read-tree|sparse-checkout)(?=\s|$)/, what: 'changing the checkout with git' },
  { re: /^git\s+submodule\s+(update|add|deinit|init|sync|absorbgitdirs|set-branch|set-url)(?=\s|$)/, what: 'changing the checkout with git' },
  { re: /^git\s+(diff|log|show|format-patch)\b.*\s(--output(=|\s)|-o\s)/, what: 'writing a file in the checkout' },
  { re: /^g?awk\s+(.*\s)?-i\s*inplace(\s|$)/, what: 'editing a file in place' },
  { re: /^patch(?=\s|$)(?!.*\s--dry-run(\s|$))/, what: 'changing a file' },
  { re: /^find\s.*\s(-delete|-exec\s+(rm|mv|sed|tee|truncate)\b)/, what: 'changing a file in the checkout' },
]
// Under /tmp, or /dev/null. A `..` segment can climb out of /tmp (/tmp/../src/a.ts), so it never counts.
const underTmp = (p: string): boolean =>
  p === '/dev/null' || (p.startsWith('/tmp/') && !p.split('/').includes('..'))
// rm, rmdir, mv, cp, tee, touch, chmod, chown, ln, mkdir and dd of=: allowed only when what they write is under /tmp.
const WRITERS = /^(rm|rmdir|mv|cp|tee|touch|chmod|chown|ln|mkdir|install)$/
function writesCheckout(cmd: string): boolean {
  const [w, ...all] = cmd.split(/\s+/)
  const args = all.map(a => a.replace(/^(["'])(.*)\1$/, '$2'))
  // -t DIR / --target-directory=DIR names where cp, ln, mv and install write, whatever comes after.
  const t = args.findIndex(a => a === '-t' || a === '--target-directory')
  const target = t >= 0 ? args[t + 1] : args.find(a => a.startsWith('--target-directory='))?.slice('--target-directory='.length)
  if (target !== undefined && /^(cp|ln|mv|install)$/.test(w!)) return !underTmp(target)
  const paths = args.filter(a => !a.startsWith('-'))
  // cp, ln and install write only their last path (the others are read); the rest write every path they name.
  if (w === 'cp' || w === 'ln' || w === 'install') return !paths.length || !underTmp(paths.at(-1)!)
  if (WRITERS.test(w!)) return !paths.length || paths.some(p => !underTmp(p))
  if (w === 'dd') return args.some(a => a.startsWith('of=') && !underTmp(a.slice(3)))
  return false
}
// A redirect (> or >>) to a file outside /tmp; 2>&1, >&2 and /dev/null are not writes. Looked for in
// the line and in the strings a shell's -c or eval runs, as commandsIn reads them.
// No space is needed before it (echo x>out, &>out): only => and -> (an arrow in prose) are left out.
const REDIRECT = /(?<![=\->])>>?\s*(?!&)(\S+)/g
function redirectsOutside(line: string, depth = 0): boolean {
  if (depth < 2) {
    for (const m of line.matchAll(/\b(?:bash|sh|zsh|dash|ksh|fish|pwsh|powershell)(?:\.exe)?\s+(?:-\w+\s+)*-(?:c|Command)\s+(['"])((?:(?!\1)[^\\]|\\.)*)\1|\beval\s+(['"])((?:(?!\3)[^\\]|\\.)*)\3/gi)) {
      if (redirectsOutside(m[2] ?? m[4] ?? '', depth + 1)) return true
    }
  }
  return [...line.replace(/'[^']*'|"(?:[^"\\]|\\.)*"/g, '""').matchAll(REDIRECT)].some(m => !underTmp(m[1]!))
}

// Why a review's agent may not run this command in the person's checkout, or '' when it may.
export function forbiddenInReview(command: string): string {
  const always = forbiddenCommand(command)
  if (always) return always
  if (redirectsOutside(command)) return 'writing a file in the checkout'
  for (const cmd of commandsIn(command)) {
    const hit = CHANGES_CHECKOUT.find(f => f.re.test(cmd))
    if (hit) return hit.what
    if (writesCheckout(cmd)) return 'changing a file in the checkout'
  }
  return ''
}

// MCP tools that change a remote (a push, a PR, a branch, a release, a deploy): never a run agent's job.
const REMOTE_WRITE = /^mcp__.+__(?:.*(?:push|merge|pull_request|create_branch|delete_branch|create_or_update_file|delete_file|create_repository|fork|release|deploy|publish|create_tag))/i
// A tool that only reads (get_, list_, search_, _read) is left alone.
const READS = /__(?:.*[_-])?(get|list|search|read)(?:[_-]|$)/i
export const forbiddenTool = (tool: string) => (REMOTE_WRITE.test(tool) && !READS.test(tool) ? 'changing the remote through an MCP tool' : '')

// ---------- the skeptic ----------

// The blocker and major findings a skeptic is asked to refute, numbered F1, F2... in this order.
export const disputable = (findings: Finding[]) => findings.filter(f => f.severity !== 'minor')

// design: the behaviour is deliberate (a test pins it, a comment says why): the person's call, not a
// bug. unverified: it rests on what can't be seen or run here; what would settle it is named. fixed: it
// was real in the change the reviewers read, and the code has changed since so that it no longer holds.
export type Ruling = 'stands' | 'refuted' | 'downgraded' | 'design' | 'unverified' | 'fixed'

// The skeptic's answer: one line per finding, "F2: REFUTED <evidence>". A finding it didn't rule on
// stands, and so does a security blocker, which only the security reviewer may take back.
export function applyRulings(findings: Finding[], answer: string, isSecurity: (f: Finding) => boolean): { kept: Finding[]; dropped: { finding: Finding; ruling: Ruling; why: string }[] } {
  const rulings = new Map<number, { ruling: Ruling; why: string }>()
  // Within one line only ([ \t], not \s): a bare "F1: STANDS" must not take the next line's ruling
  // as its own evidence, and lose it. Bold or backticks anywhere around F, the number, the separator or
  // the ruling (**F1**: REFUTED, **F1:** REFUTED, `F1`: REFUTED, F1: **REFUTED**), and a list number in
  // front (1. F1: REFUTED), are still the ruling: the same tolerance marker() has.
  for (const m of answer.matchAll(/^[ \t]*(?:[-*•]|\d+[.)])?[ \t]*[*`]*F(\d+)[*`]*[ \t]*[:.)-][*`]*[ \t]*[*`]*(STANDS|REFUTED|DOWNGRADED|DESIGN|UNVERIFIED|FIXED)\b[*`]*[ \t:—–-]*(.*)$/gim)) {
    rulings.set(Number(m[1]), { ruling: m[2]!.toLowerCase() as Ruling, why: m[3]!.trim() })
  }
  const kept: Finding[] = []
  const dropped: { finding: Finding; ruling: Ruling; why: string }[] = []
  findings.forEach((f, i) => {
    const r = rulings.get(i + 1)
    if (!r || r.ruling === 'stands' || (isSecurity(f) && f.severity === 'blocker') || !r.why) return void kept.push(f)
    if (r.ruling === 'downgraded') kept.push({ ...f, severity: 'minor' })
    dropped.push({ finding: f, ruling: r.ruling, why: r.why })
  })
  return { kept, dropped }
}
