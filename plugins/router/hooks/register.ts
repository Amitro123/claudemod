import { atom, read, update } from 'claude-code'
import type { Register, StateDollar } from 'claude-code'

// Suggest only: every hint is context the model reads beside a prompt or a tool
// result, never shown to the person and never a command run for them.

const shown = atom({ plugin: 'router', key: 'shown' } as const, [] as string[])
const failures = atom({ plugin: 'router', key: 'failures' } as const, 0)

export const FAILURES_FOR_RETRO = 5

// Recurring breakage, in English and Hebrew. No \b around Hebrew: JS word
// boundaries only know ASCII letters.
export const INSPECT_RE =
  /\b(keeps?|still|again)\s+(break|breaking|broken|failing|fails)\b|\b(breaks|broke|broken|fails|failed|failing)\s+again\b|\bwhy\s+(does|did|do|is|are)\b.{0,60}\b(break|broke|broken|fail|failing|regress)|\bregress(ed|ion|ions)?\b|\broot[- ]cause\b|\bpost-?mortem\b|שוב\s+נשבר|נשבר\s+שוב|למה\s+(זה\s+)?(שוב\s+)?נשבר|כל\s+הזמן\s+נשבר|שוב\s+(באג|תקלה)|באג\s+חוזר|תחקור/i

// A request to build something new.
export const FACTORY_RE =
  /^\s*(please\s+)?(add|build|implement|create|make)\s+(a|an|the)?\s*(new\s+)?(feature|command|mod|plugin|option|flag|pane|panel|setting|endpoint)\b|\bnew\s+feature\b|\bfeature\s+request\b|פיצ'ר\s+חדש|(תוסיף|תבנה|תממש)\s+(פיצ'ר|פיצר|אפשרות|פקודה|פלאגין|מוד)/i

// Opening a pull request: gh pr create, or a write to a repository's pulls list
// through gh api (gh api sends POST once it is given a field or an input).
export function opensPullRequest(tool: string, command?: string): boolean {
  if (/create_pull_request$/.test(tool)) return true
  if (tool !== 'Bash' || !command) return false
  if (/\bgh\s+pr\s+create\b/.test(command)) return true
  const api = /\bgh\s+api\b[^\n|;&]*?\brepos\/[^\s/]+\/[^\s/]+\/pulls(?=["'\s]|$)[^\n|;&]*/.exec(command)
  if (!api) return false
  const call = api[0]
  if (/(-X|--method)[\s=]*["']?GET\b/i.test(call)) return false
  return /(-X|--method)[\s=]*["']?POST\b/i.test(call) || /\s(-f|-F|--field|--raw-field|--input)[\s=]/.test(call)
}

export const HINTS = {
  inspect:
    "[router] The user's message points at breakage that keeps coming back. Before patching this one spot, " +
    'suggest /inspector:inspect (it reads the history of fixes, names the kinds of bugs and the open leads); ' +
    'on a seam about to change, its recon mode. Suggest it in one line; run it only if the user agrees.',
  factory:
    '[router] The user is asking for a new feature. If the factory plugin is installed, mention that /factory ' +
    'runs it through spec, build, checks and reviews on its own branch. Suggest it in one line; build it ' +
    'yourself if the user prefers.',
  premerge:
    '[router] A pull request was just opened. If this repository asks for a pre-merge check (claudemod: ' +
    'plugins/inspector/skills/inspect/scripts/premerge.py, its output posted unchanged as a PR comment and ' +
    'its row in plugins/inspector/evals/premerge/rows/), remind the user or do it as the repository says.',
  retro:
    `[router] ${FAILURES_FOR_RETRO} or more tool calls have failed this session. When the task is done, ` +
    "suggest /retro:distill to turn this session's stumbles into tests, rules or docs. Suggest it once; " +
    "don't stop the current work for it.",
} as const

export type HintId = keyof typeof HINTS

// Marks the hint shown and says whether it was new.
async function once($: StateDollar, id: HintId): Promise<boolean> {
  if ((await read($, shown)).includes(id)) return false
  await update($, shown, ids => [...ids, id])
  return true
}

export const register: Register = on => {
  on('prompt.submit', async ($, e, next) => {
    if (e.command || e.isMeta) return next(e)
    const id: HintId | undefined = INSPECT_RE.test(e.text) ? 'inspect' : FACTORY_RE.test(e.text) ? 'factory' : undefined
    if (!id || !(await once($, id))) return next(e)
    return next({ ...e, context: [...(e.context ?? []), HINTS[id]] })
  })

  on('tool.call', async ($, e, next) => {
    const ran = await next(e)
    if (ran.deny !== undefined) return ran
    const add: string[] = []
    if (ran.isError === true) {
      const n = await update($, failures, v => v + 1)
      if (n >= FAILURES_FOR_RETRO && (await once($, 'retro'))) add.push(HINTS.retro)
    } else if (opensPullRequest(e.tool, 'command' in e ? String(e.command) : undefined) && (await once($, 'premerge'))) {
      add.push(HINTS.premerge)
    }
    return add.length ? { ...ran, context: [...(ran.context ?? []), ...add] } : ran
  })
}
