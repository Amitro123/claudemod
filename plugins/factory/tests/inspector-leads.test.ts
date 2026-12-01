import { describe, expect, test } from 'claude-code/testing'

import { NOTHING_RAN } from '../hooks/checks'
import { approvePrompt, forbidsPush, parseTasks } from '../hooks/flow'
import { linesByFile, touchesUi } from '../hooks/intake'

// Four leads an inspector run on plugins/factory reproduced and verified (docs/inspector/2026-12-01-case.md,
// L1 L5 L12 L17), each a parser that read one shape of its input and dropped the rest. One table per parser:
// the reported rows, the neighbours the bug points to, and controls that must not change.

// `git diff -U0 --cached` exactly as git 2.43 printed it (core.quotepath at its default) for a repository whose
// changed files are named as below. Git ends a name holding a space with a tab, and C-quotes a name holding a
// byte over 0x7f, a quote or a tab, with octal escapes inside the quotes.
const REAL_DIFF = "diff --git a/Plain.tsx b/Plain.tsx\nindex 8fcd24c..fab2038 100644\n--- a/Plain.tsx\n+++ b/Plain.tsx\n@@ -1 +1 @@\n-export const A = 1\n+export const A = () => <div className=\"x\" />\ndiff --git a/logic only.tsx b/logic only.tsx\nnew file mode 100644\nindex 0000000..0c4db18\n--- /dev/null\n+++ b/logic only.tsx\t\n@@ -0,0 +1 @@\n+export const L = 2\ndiff --git a/my comp.tsx b/my comp.tsx\nindex 8fcd24c..fab2038 100644\n--- a/my comp.tsx\t\n+++ b/my comp.tsx\t\n@@ -1 +1 @@\n-export const A = 1\n+export const A = () => <div className=\"x\" />\ndiff --git \"a/old \\327\\240\\327\\231\\327\\241\\327\\225\\327\\231.tsx\" \"b/old \\327\\240\\327\\231\\327\\241\\327\\225\\327\\231.tsx\"\ndeleted file mode 100644\nindex 8fcd24c..0000000\n--- \"a/old \\327\\240\\327\\231\\327\\241\\327\\225\\327\\231.tsx\"\t\n+++ /dev/null\n@@ -1 +0,0 @@\n-export const A = 1\ndiff --git \"a/quo\\\"te.tsx\" \"b/quo\\\"te.tsx\"\nindex 8fcd24c..fab2038 100644\n--- \"a/quo\\\"te.tsx\"\n+++ \"b/quo\\\"te.tsx\"\n@@ -1 +1 @@\n-export const A = 1\n+export const A = () => <div className=\"x\" />\ndiff --git \"a/tab\\tx.tsx\" \"b/tab\\tx.tsx\"\nindex 8fcd24c..fab2038 100644\n--- \"a/tab\\tx.tsx\"\n+++ \"b/tab\\tx.tsx\"\n@@ -1 +1 @@\n-export const A = 1\n+export const A = () => <div className=\"x\" />\ndiff --git \"a/\\327\\247\\327\\225\\327\\236\\327\\244\\327\\225\\327\\240\\327\\240\\327\\230\\327\\224.tsx\" \"b/\\327\\247\\327\\225\\327\\236\\327\\244\\327\\225\\327\\240\\327\\240\\327\\230\\327\\224.tsx\"\nindex 8fcd24c..fab2038 100644\n--- \"a/\\327\\247\\327\\225\\327\\236\\327\\244\\327\\225\\327\\240\\327\\240\\327\\230\\327\\224.tsx\"\n+++ \"b/\\327\\247\\327\\225\\327\\236\\327\\244\\327\\225\\327\\240\\327\\240\\327\\230\\327\\224.tsx\"\n@@ -1 +1 @@\n-export const A = 1\n+export const A = () => <div className=\"x\" />\n"
// The same names as `git diff --name-status -z` gives them: raw, what touchesUi is matched against.
const NAMES = ['Plain.tsx', 'my comp.tsx', 'קומפוננטה.tsx', 'quo"te.tsx', 'tab\tx.tsx']

describe('linesByFile: file names as git really prints them (L1)', () => {
  const lines = linesByFile(REAL_DIFF)
  for (const name of NAMES) {
    test(`a JSX change to ${JSON.stringify(name)} is UI`, () => {
      expect(lines[name]).toEqual(['export const A = 1', 'export const A = () => <div className="x" />'])
      expect(touchesUi([{ path: name, status: 'M' }], lines)).toBe(true)
    })
  }
  test('a logic-only .tsx with a space in its name stays not UI (the control)', () => {
    expect(lines['logic only.tsx']).toEqual(['export const L = 2'])
    expect(touchesUi([{ path: 'logic only.tsx', status: 'A' }], lines)).toBe(false)
  })
  test('a deleted file keeps its quoted old name', () => {
    expect(lines['old ניסוי.tsx']).toEqual(['export const A = 1'])
  })
  test('no key is left in git\'s quoted or tab-ended form', () => {
    expect(Object.keys(lines).filter(k => k.includes('\\') || k.startsWith('"') || k.startsWith('a/') || k.startsWith('b/') || k.endsWith('\t'))).toEqual([])
  })
})

describe('parseTasks: the dependency list in its common shapes (L5)', () => {
  const rows: [string, string, number[]][] = [
    ['reported: three with "and"', '1. [high] C (needs 1 and 2 and 3)', [1, 2, 3]],
    ['reported: three with "&"', '1. [high] C (needs 1 & 2 & 3)', [1, 2, 3]],
    ['Oxford comma', '1. [high] C (needs 1, 2, and 3)', [1, 2, 3]],
    ['a colon after needs', '1. [high] C (needs: 1)', [1]],
    ['numbers written as #N', '1. [high] C (needs #1, #2)', [1, 2]],
    ['"depends on" for "needs"', '1. [high] C (depends on 1)', [1]],
    ['control: the template\'s own form', '1. [high] C (needs 1, 2)', [1, 2]],
  ]
  for (const [why, line, deps] of rows) {
    test(why, () => {
      expect(parseTasks(`TASKS:\n${line}`)).toEqual([{ title: 'C', priority: 'high', dependsOn: deps }])
    })
  }
  test('control: a parenthesis that is not a dependency stays in the title', () => {
    expect(parseTasks('TASKS:\n1. [low] Add a cache (optional)')).toEqual([{ title: 'Add a cache (optional)', priority: 'low', dependsOn: [] }])
  })
})

describe('forbidsPush: the ways a person says not to push (L12)', () => {
  const rows: [string, string, boolean][] = [
    ['reported: a curly apostrophe', 'Fix the router. Don’t push.', true],
    ['reported: must not', 'You must not push this branch', true],
    ['mustn\'t', 'You mustn\'t push it', true],
    ['reported: should not', 'It should not push anything', true],
    ['reported: shouldn\'t', 'Shouldn\'t push yet', true],
    ['a curly apostrophe before the PR', 'Don’t open a PR', true],
    ['should not open a pull request', 'You should not open a pull request', true],
    ['control: the plain form', 'Fix the router. Do not push.', true],
    ['control: Hebrew', 'תתקן את הראוטר, אל תדחוף', true],
    ['control: push notifications', 'It should not push notifications at night', false],
    ['control: no need is not a ban', "You don't need to push twice", false],
    ['control: nothing about pushing', 'Rate limiter', false],
  ]
  for (const [why, feature, want] of rows) test(why, () => expect(forbidsPush(feature)).toBe(want))
})

describe('approvePrompt: a finding fixed during review is not filed under "not fixed" (L17)', () => {
  const finding = (where: string) => ({ severity: 'major' as const, where, text: 'bad' })
  const run = { feature: 'f', specFile: 's.md', branch: 'b', base: 'abcdef0123456789', round: 1, reviews: [], checks: [], checksNote: NOTHING_RAN,
    refuted: [{ role: 'code', finding: finding('a.ts:1'), ruling: 'fixed', why: 'the guard is in now' },
              { role: 'code', finding: finding('b.ts:2'), ruling: 'refuted', why: 'the caller checks it' }] } as never
  const lines = approvePrompt(run).split('\n')
  const headerOf = (where: string) => {
    const i = lines.findIndex(l => l.includes(where))
    for (let j = i - 1; j >= 0; j--) if (!lines[j]!.startsWith('- ')) return lines[j]!
    return ''
  }
  test('the fixed one sits under a header that says it was fixed', () => {
    expect(headerOf('a.ts:1')).toContain('fixed since')
    expect(headerOf('a.ts:1')).not.toContain('not fixed')
  })
  test('control: the refuted one stays set aside', () => {
    expect(headerOf('b.ts:2')).toContain('not fixed, on purpose')
  })
})
