import { describe, expect, test } from 'claude-code/testing'
import type { On } from 'claude-code'

import { FACTORY_RE, FAILURES_FOR_RETRO, HINTS, INSPECT_RE, opensPullRequest } from '../hooks/register'

// The engine beneath: what reached it beside each prompt, and a tool that fails on demand.
function engine(on: On) {
  const contexts: string[][] = []
  on('prompt.submit', (_, e) => {
    contexts.push([...(e.context ?? [])])
    return { text: e.text, context: e.context } as never
  })
  on('tool.call', (_, e) => {
    if ('command' in e && String(e.command).startsWith('deny')) return { deny: 'not here' } as never
    const failing = 'command' in e && String(e.command).startsWith('false')
    return { result: failing ? 'exit 1' : 'ok', isError: failing } as never
  })
  return contexts
}

describe('which prompts are routed', () => {
  const INSPECT = [
    'why does the masker keep breaking on Windows?',
    'this keeps breaking after every fix',
    'it fails again, same test',
    'the upload broke again',
    'find the root cause of these regressions',
    'למה זה שוב נשבר?',
    'נשבר שוב אחרי המיזוג',
    'תחקור את ההיסטוריה',
  ]
  const FACTORY = ['add a new command that lists the queue', 'Build a panel for the board', 'new feature: export to csv', 'תוסיף פיצ\'ר של ייצוא', 'פיצ\'ר חדש לבורד']
  // Neighbours that share words but ask for neither.
  const NEITHER = ['fix the typo in README', 'add tests for decide.py', 'run the suite again', 'what does premerge.py print?', 'תעשה release', 'הבדיקה עברה', 'make it shorter']

  test('inspector phrases match and nothing else does', () => {
    for (const t of INSPECT) expect([t, INSPECT_RE.test(t)]).toEqual([t, true])
    for (const t of [...FACTORY, ...NEITHER]) expect([t, INSPECT_RE.test(t)]).toEqual([t, false])
  })

  test('factory phrases match and nothing else does', () => {
    for (const t of FACTORY) expect([t, FACTORY_RE.test(t)]).toEqual([t, true])
    for (const t of NEITHER) expect([t, FACTORY_RE.test(t)]).toEqual([t, false])
  })
})

describe('which commands open a pull request', () => {
  const OPENS = [
    'gh pr create --draft --title x',
    'gh api repos/Amitro123/claudemod/pulls -f title=x -f head=b -f base=main',
    'gh api -X POST repos/a/b/pulls --input body.json',
    'gh api --method POST "repos/a/b/pulls" -F draft=true',
  ]
  const NOT = [
    'gh api repos/a/b/pulls',
    'gh api repos/a/b/pulls?state=open',
    'gh api -X GET repos/a/b/pulls -f state=open',
    'gh api -X POST repos/a/b/pulls/12/ccr/ready_for_review',
    'gh api repos/a/b/pulls/12/comments -f body=x',
    'gh api repos/a/b/issues/3/comments -f body=pulls',
    'git push -u origin feat/router',
  ]
  test('each form', () => {
    for (const c of OPENS) expect([c, opensPullRequest('Bash', c)]).toEqual([c, true])
    for (const c of NOT) expect([c, opensPullRequest('Bash', c)]).toEqual([c, false])
    expect(opensPullRequest('mcp__github__create_pull_request')).toBe(true)
    expect(opensPullRequest('Read')).toBe(false)
  })
})

test('a recurring-bug prompt gets the inspector hint once per session', async ($, on) => {
  const contexts = engine(on)
  await $.prompt.submit({ text: 'why does this keep breaking?' } as never)
  await $.prompt.submit({ text: 'it broke again, still failing' } as never)
  await $.prompt.submit({ text: 'fix the typo' } as never)
  expect(contexts).toEqual([[HINTS.inspect], [], []])
})

test('a feature request gets the factory hint, and the two hints are independent', async ($, on) => {
  const contexts = engine(on)
  await $.prompt.submit({ text: 'add a new command for the queue' } as never)
  await $.prompt.submit({ text: 'למה זה שוב נשבר' } as never)
  await $.prompt.submit({ text: 'new feature: csv' } as never)
  expect(contexts).toEqual([[HINTS.factory], [HINTS.inspect], []])
})

test('context already on the prompt is kept', async ($, on) => {
  const contexts = engine(on)
  await $.prompt.submit({ text: 'keeps breaking', context: ['from another plugin'] } as never)
  expect(contexts).toEqual([['from another plugin', HINTS.inspect]])
})

test('opening a PR attaches the pre-merge hint to that result, once', async ($, on) => {
  engine(on)
  const first = await $.tool.call({ tool: 'Bash', command: 'gh pr create --title x' } as never)
  const second = await $.tool.call({ tool: 'Bash', command: 'gh pr create --title y' } as never)
  const other = await $.tool.call({ tool: 'Bash', command: 'ls' } as never)
  expect(first.context).toEqual([HINTS.premerge])
  expect(second.context ?? []).toEqual([])
  expect(other.context ?? []).toEqual([])
})

test('a failed PR command gets no pre-merge hint', async ($, on) => {
  engine(on)
  const r = await $.tool.call({ tool: 'Bash', command: 'false && gh pr create' } as never)
  expect(r.context ?? []).toEqual([])
})

test(`the retro hint comes on the ${FAILURES_FOR_RETRO}th failure, once`, async ($, on) => {
  engine(on)
  const seen: (readonly string[])[] = []
  for (let i = 0; i < FAILURES_FOR_RETRO + 2; i++) {
    const r = await $.tool.call({ tool: 'Bash', command: `false ${i}` } as never)
    seen.push(r.context ?? [])
  }
  expect(seen.map(c => c.length)).toEqual([0, 0, 0, 0, 1, 0, 0])
  expect(seen[FAILURES_FOR_RETRO - 1]).toEqual([HINTS.retro])
})

test('a denied call passes through untouched and is not counted', async ($, on) => {
  engine(on)
  for (let i = 0; i < FAILURES_FOR_RETRO; i++) {
    const r = await $.tool.call({ tool: 'Bash', command: 'deny gh pr create' } as never)
    expect([r.deny, r.context]).toEqual(['not here', undefined])
  }
  // None of the denials counted: one real failure brings no retro hint.
  const r = await $.tool.call({ tool: 'Bash', command: 'false' } as never)
  expect(r.context ?? []).toEqual([])
})

test('slash commands get no hint', async ($, on) => {
  const contexts = engine(on)
  await $.prompt.submit({ text: '/inspector:inspect why does it keep breaking', command: { name: 'inspector:inspect' } } as never)
  expect(contexts.flat()).toEqual([])
})
