# claudemod: mods for Claude Code

Eleven mods, each installed on its own. They also work side by side: each draws its part of the band above the prompt, and the others' parts stay.

| Mod | What it does |
|---|---|
| [clawd-hud](#clawd-hud-a-pixel-spark) | A pixel spark above the prompt, usage batteries, a prompt-cache timer and a context meter |
| [task-hud](#task-hud-to-dos-and-sub-agents) | A to-do progress bar, and a pane with a pixel creature for each sub-agent |
| [followups](#followups-dont-lose-what-claude-notices) | Claude flags what it notices, asks whether to track it, and keeps a to-do you can export |
| [rtl-toggle](#rtl-toggle-hebrew-and-english-on-one-line) | Fixes the reading order of lines that mix English and Hebrew |
| [goal-run](#goal-run-a-goal-for-the-session) | Asks for a goal when a session starts, has Claude plan it, and runs a pixel Claude to 100% as the tasks get done |
| [brain-hud](#brain-hud-the-agents-memory-made-visible) | Agent memory with its skill built in: mistake-brain logs and routes lessons, a pixel Claude with a brain reacts to each entry, and a pane draws the memory as a graph |
| [factory](#factory-a-software-factory) | `/factory <feature>`: a spec, your approval of its plan, a build on its own branch, checks, parallel reviews and an approver, then Claude opens the PR |
| [inspector](#inspector-a-bug-detective-for-the-history) | `/inspector:inspect`: reads what the project promises, traces every fix PR back to the change that broke it, classifies the bugs and writes a case file of what still needs fixing |
| [auditor](#auditor-an-independent-audit-of-what-was-done) | `/auditor:audit`: an independent read-only audit of deployments, commits, PRs, branches and secrets in the repository, each matched to the record that authorizes it, with a second source behind every yes and no |
| [retro](#retro-learn-from-a-finished-run) | `/retro:distill` turns a finished run into the changes that keep its lessons (a check, a test, access, guidance, a skill or a model choice, each with evidence and how to verify it); `/retro:agent-audit` checks each sub-agent against its brief and says whether the brief, the agent, the host or the model was at fault; `/retro:board` lets sub-agents share facts with evidence |
| [router](#router-the-right-tool-at-the-right-moment) | Suggests inspector, the factory, the pre-merge check or retro when the moment calls for one, once per session; never runs one |

Add the marketplace once, then install the ones you want:

```text
/plugin marketplace add Amitro123/claudemod
/plugin install <mod>@claudemod
```

The installer may say some options are "not yet set". That's fine: every option has a default, and the mods run on those until you change one with `/plugin configure <mod>@claudemod`.

If you added this marketplace before it was renamed from `clawd-hud`, remove it with `/plugin marketplace remove clawd-hud`, add it again, and reinstall your mods as `<mod>@claudemod`.

## clawd-hud: a pixel spark

![clawd-hud demo](assets/clawd-hud.gif)

A Claude Code plugin that puts a little animated spark above the prompt, with a pixel battery for each of your usage limits, and adds a prompt-cache timer and a context meter beside the model picker. It works on personal plans and on enterprise seats.

### What it shows

**Above the prompt (the `AbovePrompt` band)**
- **The spark** on the left. What it does follows what Claude is doing:

| Mood | When | Scenes |
|---|---|---|
| `idle` | waiting for you | drifting with a firefly, juggling, watering a sprout |
| `working` | a turn is running | at the terminal, stacking blocks, pondering, sending out sub-agents |
| `working` > 90s | a hard task | a smoke break on a crate joins the rotation |
| `loop` | the same tool with the same input 3× in one turn | riding a coaster loop it can't get out of |
| `done` | the turn answered | fireworks and a hop (a lightbulb if the task was hard) |
| `relax` | 4 min after `done` | stargazing on a hill, a pool float, cocoa by a snowy window |
| `error` | API error or refusal | goes gray under a little storm cloud, then idle |

- **A battery per usage window**, showing what is **left**: green above 30%, amber above 10%, red below. Each has a "resets in …" countdown.

| | Personal (Pro / Max) | Enterprise |
|---|---|---|
| Batteries | `5h` window, `7d` weekly | `7d` weekly, `mo` monthly spend cap ("over by …" past 100%) |
| Cost | not shown | `$` spent this session |
| "resets in" | the API's reset time | the API's reset time; for the spend cap without one, the 1st of next month |
| Cache timer (`auto`) | 1 hour | 5 minutes |

**Beside the model picker (the `SessionMode` slot)**
- **Cache bolt**: counts down the prompt-cache TTL from the last response. Green while warm, amber in the last minute, gray once cold.
- **Context capsule**: how full the context window is, e.g. `ctx 34% · 68k/200k`.

In a terminal (which can't draw SVG) the same readings show up as a text spark `✦(•_•)` and `▰▰▰▱▱` batteries. A one-line summary also goes to the status bar.

The spark shares both places with the other mods: what they draw in the band shows under its row, and whatever sits beside the model picker stays next to the bolt and capsule.

### Install

```text
/plugin install clawd-hud@claudemod
```

### Options

Set with `claude plugin configure clawd-hud@claudemod`, or in the plugin settings:

| Option | Values | Default | What it does |
|---|---|---|---|
| `plan` | `auto`, `personal`, `enterprise` | `auto` | Which limits to show. `auto` switches to enterprise as soon as the account reports a monthly spend limit (`spend_limit`). |
| `cacheTtl` | `auto`, `5m`, `1h` | `auto` | The cache timer's length. `auto` is 1h on personal plans and 5m on enterprise. |

### How it works

- `hooks/register.tsx` hooks `session.start`, `session.measure`, `turn.start`, `tool.call`, `turn.complete` and `ui.render`, keeps its state in atoms, and redraws the spark 8 times a second while it moves (working, the loop, fireworks, the storm) and less often while it idles or rests: 4 times a second for the SVG scenes, once a second for the terminal's text face.
- `hooks/scene.ts` paints one frame of a mood on an 88×20 pixel stage. Every motion is a plain function of the time since the mood began, so a redraw lands on the same frame and never restarts an animation.
- `hooks/gauges.ts` draws the batteries, the bolt and the capsule as plain SVG, so the demo renderer uses the exact same art.
- `tests/plan.test.tsx` checks the personal and enterprise views, the spend-cap overflow and both cache timers. Run it with `claude plugin test plugins/clawd-hud`.

### Changelog

**0.6.3**: a sub-agent starting mid-turn no longer resets the main turn: loop detection fires in a turn that sends out agents, and the hard-task (eureka) timer keeps counting.

**0.6.4**: a context window or a reset time the engine didn't report reads as no reading, not "NaNk" or "resets in –".

**0.6.5**: the spark scene is drawn only where the surface has Svg (any other surface gets the text face), and the idle redraw rate follows what is drawn.

**0.6.2**: the idle and resting SVG scenes redraw 4 times a second instead of once, so they move smoothly; the terminal stays at once a second. The terminal face's idle blink shows again (every 4 seconds).

**0.6.1**: plays well with the other mods: their bands, and other changes beside the model picker, are no longer hidden. Idle redraws drop from 8 a second to 1. No "clawd-hud loaded" toast on every start.

**0.6.0**: a new look. The spark mascot, its scenes, the stage and the batteries, bolt and capsule are all new, drawn by a new animation engine. Everything else carries over: plans, timers, loop detection, the hard-task and eureka moments.

**0.5.0**: renamed from `pixel-buddy` to `clawd-hud` (install again; old settings don't carry over). Enterprise mode. The loop detector's `tool.call` hook got a registration `.catch`, so it can never block a tool call.

**0.4.1**: only a real answer celebrates (a refusal gets the error mood). The cache countdown flips to "cold" even after the machine slept. Timers no longer stack up when `session.start` fires again. No more "resets in NaNm".

**0.4.0**: the hard-task smoke break, the eureka lightbulb and the loop coaster. **0.3.0**: the error mood.

## task-hud: to-dos and sub-agents

![task-hud: the to-do bar above the prompt and the Sub-agents pane](assets/task-hud.png)

<sub>The creatures, the task bar and the progress lines are drawn by the mod's own `art.ts`; the window around them is a mock-up of the desktop app.</sub>

```text
/plugin install task-hud@claudemod
```

- **A progress bar above the prompt** once Claude writes a to-do list (`TodoWrite`, or `TaskCreate`/`TaskUpdate`): it's titled with your prompt that started the work (another mod's prompt, such as a to-do Start, doesn't retitle it), fills as each to-do gets ticked off (`Tasks 4/5 · 80%`), and shows the one in progress (`Now: Write the script`). The title survives a reload of the mod. It shares the band with `clawd-hud`; which of the two draws on top follows the order the mods run in, which Claude Code doesn't promise. A finished list clears on your next prompt.
- **A Sub-agents pane** that opens the first time Claude sends out a sub-agent, and reopens with `/task-hud`. Each agent gets a pixel creature in its own color that walks while it works. Its card shows the task's description, the agent type and model (`general-purpose · Opus 5.5`), its tokens and run time, the current step (`Step 3 · Reading pre-outline.md`), the steps before it and a progress line. Cards are grouped into **Running** and **Finished**. A finished agent closes its eyes and lists what it did (`Wrote script.md`). A failed one turns gray. An agent sent back to work gets its card back, or a new one if its old card was already dropped. **Clear** drops the finished cards.

Nobody knows ahead of time how many steps a sub-agent will take, so a running agent's line creeps toward 90% as it works and fills only when it finishes. The token count is the size of the agent's context on its latest request.

Tests: `claude plugin test plugins/task-hud`.

## followups: don't lose what Claude notices

![followups: Claude asks about a bug it noticed in the question dialog; the To-do pane shows open, in-progress and done items with Start, Done and Export to](assets/followups.png)

<sub>A mock-up of version 0.5.0, not a screenshot. The dialog is Claude Code's own question dialog, so it looks like the one in your app rather than exactly like this. The pane follows the mod's drawing: orange open, blue in progress, green done, 🐞 for a bug, and an item offered from a sub-agent's open questions. A dialog closed without an answer leaves the item in a band above the prompt (Add to to-do / Skip / Add all), which isn't shown here.</sub>

> **With factory installed:** press **🏭** next to an item to run it through the factory (spec, worktree, build, reviews, PR). ▶ Start works it in the main conversation; with goal-run installed and a goal open, Claude first asks you whether the factory should run it instead.

While Claude works, it often notices things outside the task: a flaky test, a stale doc, a bug in nearby code. Those get lost unless somebody writes them down. This mod writes them down.

```text
/plugin install followups@claudemod
```

- **Claude flags what it notices.** The mod gives Claude a `flag` tool and a short system-prompt section on when to use it: things outside the current task that need attention later. Claude doesn't fix them unless you ask.
- **A second look after each answer.** Claude doesn't always remember to flag. After each of its answers (in the main conversation, 200 characters or longer), a small model (haiku) reads the answer, together with the reports any sub-agents handed back since the last answer (where the work, and its loose ends, often is), for problems mentioned but left open: something flaky, unverified, skipped or put off, or an open question or decision that wasn't settled. If it can't run (haiku not allowed on the account, an API error), one line in the transcript says so instead of it failing quietly. Up to 3 of those wait in the band above the prompt. Anything already tracked, or that you said isn't needed (remembered per project, across sessions), isn't offered again. It costs one small call per answer and never delays the end of a turn. Turn it off with the `autoDetect` option (`claude plugin configure followups@claudemod`).
- **A sub-agent's open questions, read directly.** When a sub-agent's report has a section for what it left open (`Unsure-about`, `Open questions` or `Open items`, as the model router's `routed-worker` writes), each line in it is offered in the band as soon as the report comes back. This needs no model, so it works even where the after-answer look can't run. A section that says `none` offers nothing, and the turn's end-of-turn check doesn't stop Claude again for items already offered.
- **A check when the turn ends.** If Claude's final reply says something is unverified, untested or left open (a short English and Hebrew phrase list: `not verified`, `untested`, `known gap`, `open questions`, `לא נבדק`, `פער ידוע`, `שאלות פתוחות`, ...; `Open questions: none` doesn't count; not `follow-up`, this mod's own word) and it never called `flag` that turn, the turn is stopped once with a nudge to flag each item or say there are none. It reads the reply whatever its source, so findings relayed from a subagent's report count; phrases in code blocks and inline code don't. It stops at most once per turn, never when `flag` was called (even if you turned the item down), and only in interactive sessions (not `-p` or the SDK). Limits: it is a phrase match, so a reply that leaves something open in other words is missed (the second look above still reads it), and a phrase used in passing can stop a turn needlessly. Add phrases to `STOP_PHRASES` in `hooks/register.tsx`; turn it off with the `stopCheck` option.
- **Claude stops and asks you about each one** in the question dialog: *Claude noticed: "Fix the flaky upload test" (Fails 1 in 5 runs · tests/upload.test.ts:42). Add it to your follow-ups?* You answer **Add to to-do** or **Not needed**, or type your own wording, which is kept as the title. Claude gets your answer back and carries on. If you close the dialog without answering, the item waits in a band above the prompt with **Add to to-do** (`a`), **Skip** (`s`) and **Add all**, so it isn't lost.
- **A To-do pane** lists what you kept, colored by status: orange `○` open, blue `◐` in progress, green struck-through `✓` done. A red 🐞 marks bugs (Claude passes `kind: "bug"` to `flag` for broken behavior; `/followup` adds a plain task). **✓ Done** / **↺ Reopen** toggles an item, ✕ removes it, and `/followup <text>` adds one by hand. With the factory mod installed, **🏭** next to ▶ Start runs an open item through the factory instead (`/factory` with its title, detail and location); the item is in progress meanwhile, and once the PR is open Claude marks it done. The header counts open, in progress and done. The list is saved per project and comes back in the next session (lists saved by older versions are migrated). The project is the git repository: a session in one of its worktrees sees the same list as one in the main checkout. Two sessions open in the same project don't overwrite each other: each save merges with what the other saved, so items added, changed or removed in either one are kept that way. What another session changed shows up here as the session starts (a resumed session too) and as each prompt starts: an item finished or removed there is finished or gone here. When the project has open or in-progress items, the pane opens by itself as the session starts; the `openOnStart` option turns that off. The list is saved on the machine running Claude Code, so it carries over between local sessions but not between cloud sessions, whose container is gone when they end: use **Export to → Memory** for that.
- **▶ Start** (per open item, or **Start all open**) marks it in progress and submits a message to Claude with the item's id, title, detail and location, asking it to do the work. When it finishes, Claude calls the `done` tool with that id and the item turns green. `done` is idempotent, rejects unknown ids and items nobody started, and the prompt tells Claude not to use it for unrelated work. If the message can't be sent, the items go back to open, so you can start them again. Pressing **Add to to-do** twice keeps the item once.
- **Export to:**

| Button | Writes to | Why |
|---|---|---|
| Memory | `CLAUDE.md` | Claude reads it at the start of every session |
| Docs | `docs/FOLLOW-UPS.md` | a page of its own |
| README | `README.md`, under *Known issues & follow-ups* | visible to everyone |

The export is a markdown checklist (`[ ]` open, `[x]` done, in-progress items tagged `_(in progress)_`, bugs `_(bug)_`), each item's words quoted as code, since Claude reads these files too and an item may come from a sub-agent's report between `<!-- followups:start -->` and `<!-- followups:end -->` markers. Exporting again replaces that section in place, and the rest of the file is left alone.

Tests: `claude plugin test plugins/followups`.

## rtl-toggle: Hebrew and English on one line

| Toggle off | Toggle on |
|---|---|
| ![Toggle off: embedded Hebrew renders out of order](assets/rtl-toggle-off.png) | ![Toggle on: embedded Hebrew renders in correct order](assets/rtl-toggle-on.png) |

A line that starts in English but is mostly Hebrew (or Arabic, or another right-to-left script) can render out of order, with the Hebrew words shifted. This mod fixes those lines in your messages and Claude's.

```text
/plugin install rtl-toggle@claudemod
```

- **A button above the prompt** (`עברית: פעיל` / `עברית: כבוי`) turns the fix on or off for the session. `/rtl` does the same on every surface, and `/rtl on`, `/rtl off` and `/rtl status` set or report it.
- **What it changes:** a line that starts with an English letter but has at least as many RTL words as LTR words gets one invisible leading RLM (U+200F). That gives the line a right-to-left base direction and right alignment, like a line that starts in Hebrew. Nothing else in the text changes.
- **What it leaves alone:** code blocks (fenced and indented), lines that already start in Hebrew, lines with no RTL text, and inline code, links and URLs, which aren't counted. Table rows are fixed cell by cell, except in the terminal.
- **Limits:** the mod API has no `dir` or alignment prop, so alignment comes only from the RLM. That works where the surface picks the direction per block (the desktop app). In a terminal it depends on the terminal's own bidi support. Messages already on screen keep their layout until they're drawn again.

It also lives in its own repo, [Amitro123/RTL-claude-mod](https://github.com/Amitro123/RTL-claude-mod), which has the full rules and the performance notes.

Tests: `claude plugin test plugins/rtl-toggle`.

## goal-run: a goal for the session

![goal-run: the question a session opens with, and the Goal pane at 40%, with each task's priority and tokens](assets/goal-run.png)

<sub>Mock-ups, not screenshots: the track and the runner are drawn by the mod's own `art.ts`, and the band, the pane and the dialogs follow its layout. The dialogs are Claude Code's own, so yours will look like your app's.</sub>

> **With factory installed:** a new goal's plan dialog also offers **🏭 Run as factory** (spec, worktree, build, reviews, PR), and the Goal pane has the same button. Nothing goes to the factory unless you pick it.

```text
/plugin install goal-run@claudemod
```

### How a goal runs

![goal-run in four steps: the start-of-session question; the plan by priority in the approval dialog, with the pane waiting at 0%; the runner at 40% with each task's tokens and a to-do item offered to the goal; the runner cheering at 100%](assets/goal-run-flow.png)

1. **The question.** When a session starts, a band above the prompt asks *Is there a goal you want to work on this session?*, with a field to type it. **No goal this time** dismisses it. If an earlier session in this project left a goal unfinished, the band offers **Continue**, **New goal** or **Not now** instead.
2. **The plan, by priority.** Your goal goes to Claude, which breaks it into 3 to 8 tasks with the `plan` tool. Each task has a priority (high, medium or low) and the tasks it depends on. The plan is ordered highest priority first, except that a task comes after what it needs: tests come after the code they test, and say so (*needs 1*).
3. **Your approval, and the pace.** The plan is put to you in a dialog, each task with its priority. Pick **Approve, run through**, **Approve, ask between tasks**, or **Change it** (Claude revises and asks again). Nothing starts before you approve. If you close the dialog, the plan waits in the pane with both approve buttons.
   - **Run through:** Claude goes from task to task on its own. If it tries to stop with tasks left, it's sent on once per prompt; it can still stop when it's blocked or needs your decision. Only your own prompts (and goal-run's) carry the goal reminder and get that nudge: another mod's prompt, such as brain-hud's *Log as success*, doesn't move the goal on.
   - **Ask between tasks:** after each task, a dialog asks *"Add tests" is done (40%). Go on to "Document the endpoint"?*, with **Continue** or **Stop here**.
   - A button in the pane switches between the two while you work.
4. **The run.** The Goal pane shows the goal, a track from 0 to 100%, and a pixel Claude in blue sneakers. It stands still between tasks, runs while one is in progress, and cheers at the flag at 100%. Claude marks each task in progress and done with the `update` tool, and takes the first pending task in the list's current order. Each of your prompts while the goal is open carries the plan's state, so Claude keeps track of where it is.
5. **What each task cost.** Every model request, sub-agents' included, is counted against the task in progress, and the pane shows each task's tokens. A sub-agent's requests count there whether or not its work is that task's (the mod can't tell), except a factory run's agents, which count on the factory's own pane unless the goal is the factory's. Planning and work between tasks have a line of their own. The count is the new tokens of each request (output, input written to the cache, uncached input). Cache reads are left out: they are the context earlier requests already counted, and counting them again on every step would grow the number far past what the task added. It is not a price.

### Steering it while it runs

![goal-run while it runs: the plan by priority with the pace choice; a task added mid-goal, placed by priority; the question between tasks; running through, sent on to the next task](assets/goal-run-steering.png)

- **Reorder.** **↑ ↓** in the pane move tasks that haven't started. A task moved up takes the tasks it needs along with it, and one moved down takes the tasks that need it, so dependencies stay first. Claude works the list as you leave it.
- **Add a task.** Ask Claude for more work during the goal, and it uses the `add` tool with a priority and what the task needs. The task goes in among the tasks that haven't started, by priority and after anything it needs. A dialog shows where it lands and what that does to the percentage (*It goes in as #4, before "Document the endpoint". Progress 50% → 40%*), and you choose **Add it** or **Not now**. Done and in-progress tasks stay where they are. The goal's text doesn't change, but the plan grows, so the percentage drops to match the work added.
- **Re-plan.** A new plan in the middle of a goal keeps the done tasks and their tokens.
- **Work from followups' to-do list.** Pressing **▶ Start** on a to-do item while a goal is open is a side job. Claude gets no goal reminder with it, so the two don't compete, and its tokens show on a line of their own, *Outside the goal*. The band above the prompt asks whether to **Add to goal**, showing what that does to the plan (*grows to 6 tasks: 40% → 33%*), or **Keep it separate**. Added, the item becomes a task in progress, carrying the tokens it used so far, and a bug comes in as high priority. It turns done when followups marks the item done. The side job ends when you send a prompt of your own. With the factory installed and a single item started, Claude first asks you in the question dialog whether to **🏭 Run as factory** or **Do it here**; the band waits until that turn ends, and an item the factory takes is no side job of the goal.

### Commands and options

- `/session-goal <text>` sets a goal at any time, `/session-goal` shows it, and `/session-goal clear` drops it. Claude Code has its own `/goal`, so the mod's command has a different name.
- The goal is saved per project on the machine running Claude Code, like followups' list, so it carries over between local sessions in the same project. The project is the git repository, so a session in one of its worktrees (the desktop app can give each session its own) sees the same goal as the main checkout. What another session did to the goal (progress, a new goal, a goal cleared) shows up here as the session starts, a resumed one too, and as each prompt starts. If two sessions in the folder each set a goal, the one set later is the one saved. The other session is told once, with a toast, that its progress isn't saved.
- `askOnStart` (`on` / `off`) turns the start-of-session question off.
- **🏭 Run as factory.** With the factory mod installed, the Goal pane offers to run an open goal through it: `/factory` with the goal's text. The spec's plan then replaces the goal's, and the factory's builder does the tasks.
- **A plan from factory.** When the factory's spec is put to you as the goal's plan, the dialog is titled *Factory plan* and offers **Approve, start building** or **Change it**. Approved, the factory's builder does the tasks and marks them, and the main Claude is told not to: there's no goal reminder on your prompts, no nudge at a stop and no question between tasks. Changes go back to the factory's spec-writer. Approved in the dialog or later in the pane (which runs `/factory plan-approved`), the factory is given goal-run's task ids, so the builder marks the tasks it works on, in goal-run's order. If you already have a goal of your own that isn't done, it stays: the factory's plan isn't set as the goal, and the factory asks for approval in its own band. A factory plan starts fresh, without an earlier goal's done tasks.

Tests: `claude plugin test plugins/goal-run`.

## brain-hud: the agent's memory, made visible

![brain-hud: three of the scenes above the prompt, an offer from followups, and the Brain pane with the memory drawn as a knowledge graph](assets/brain-hud.png)

<sub>The scenes and the brain map are the mod's own SVG output; the windows around them are mock-ups. The data is a real project's memory, with one new lesson just routed into Projects (✦).</sub>

brain-hud gives Claude a memory that lasts between sessions, and shows it. The **mistake-brain** skill ships inside it, with its hooks. Claude logs what happened to `MISTAKES.md` (a mistake, a success, a decision or a handoff). It routes those entries into PARA folders under `.agent-brain/shared/` (Projects, Areas, Resources, Archives), promotes a lesson that repeats into a rule (with your approval), and now and then reorganizes the memory ("dream"). The mod shows that memory as it grows. Nothing else needs installing.

```text
/plugin install brain-hud@claudemod
```

Then, in each project that should remember: `/brain-hud:mistake-brain init`, or **Set up memory** in the Brain pane (`/brain`). It creates `MISTAKES.md`, the PARA folders, the index `.agent-brain/shared/MEMORY.md` and the standing rules. A `CLAUDE.md` tracked in git is left as it is; the instruction goes into `.claude/rules/mistake-brain.md`.

### The skill, built in

- **The command** is `/brain-hud:mistake-brain` with `log`, `route`, `promote`, `dream`, `recall`, `init` or `update`. Claude also runs it on its own: after a fix, a revert or a correction it logs an entry, and with 3 or more entries waiting it routes them.
- **The hooks come with the plugin.** At session start the index is put in Claude's context with what's waiting. A revert or a discarded change drafts a mistake entry. A failing test, lint or typecheck is kept as a candidate until the fix is confirmed. A write to `MISTAKES.md` asks for routing, or surfaces patterns ready to become rules. They run in every project, and do nothing in one without `MISTAKES.md` or `.agent-brain/`. They need Python 3 (`python3`, or `python` on Windows); without it they're skipped and the session goes on. Each hook command runs `sh`, which on Windows comes with Git for Windows (Git Bash), the same install Claude Code itself uses there.
- **The index keeps itself right.** Each file's lesson count and last date are facts on disk, so a script writes them (`rebuild_index.py`), never the model: at session start, after a lesson file is written, and at the end of `route`, `dream` and `init`. Claude writes only each file's one-line summary. A line the script doesn't recognise, or one for a file since removed, is left for `dream` to decide on.
- **Rules need your approval.** `promote` proposes a rule for `CLAUDE.md` or `.claude/rules/` after a pattern repeats 3 times, and writes it only after you say yes. Setting `AGENT_AUTO_IMPROVE=1` in the environment lets it write rules without asking, rules that change how Claude behaves in every later session; it's off by default.
- **Coming from a separate install of the skill** (`~/.claude/skills/mistake-brain`): run `/brain-hud:mistake-brain init` once in each project. It removes the hooks the old install registered in `.claude/settings.local.json`, so none fires twice, and tells you to delete the old folder, which would load as a second, older skill. It reports a tracked `.claude/settings.json` that still has them, rather than editing it. The memory files themselves are the same format and carry over.
- What changed when it moved into the plugin: `plugins/brain-hud/skills/mistake-brain/HISTORY.md`. Its Python tests: `python -m pytest plugins/brain-hud/tests/skill` (CI runs them).

- **A pixel Claude with a brain**, above the prompt, plays a short scene whenever the memory changes:

| Event | Scene |
|---|---|
| a `mistake` entry | a spark off the brain, then a plaster on it |
| a `success` entry | the brain glows green, with a star |
| a `decision` entry | a signpost, the chosen arm lit |
| a `handoff` entry | a note passed on |
| an entry routed into a folder | notes fly from the brain into the folder |
| a rule promoted | a stamp comes down on a rule sheet |
| a dream | Claude asleep, Zs rising |

  In the terminal the scene is a text face, e.g. `🧠ϟ(>_<)` for a mistake. A write through Claude's Edit or Write shows at once; a change from anywhere else (the skill's own hooks, a script) is picked up within 4 seconds, or within 16 once the memory has been quiet for a minute (until it changes again or you send a prompt).
- **A Brain pane** (opens by itself on the first change of a session, and any time with `/brain`) shows the memory. One line on top counts the lessons and the entries still unrouted. Lessons are counted from the PARA files themselves (one per `## [date] title` heading), so the count is right even when `MEMORY.md` is missing or its lines have no lesson counts; the index gives each file's summary. When the index explains an odd picture, a warning under it says so: no `MEMORY.md` found (then no lessons are counted), or PARA files on disk that it doesn't list. The bottom line names the `MEMORY.md` it read. That is mistake-brain's index in the project (`.agent-brain/shared/MEMORY.md`, or the older `.claude/agent-memory/claude/MEMORY.md`), not Claude Code's own memory file under `~/.claude`.
  - **On desktop, a knowledge graph.** `MEMORY.md` sits at the centre, linked to the four PARA folders, each folder to its files (bigger the more lessons they hold), and every `MISTAKES.md` entry is a dot, colored by type, linked to the file it was routed to (its `PARA route`). Entries not routed yet wait in an inbox cluster with no link, as many as the unrouted count; an entry routed somewhere the graph has no node for (a rule, say) is counted under `MEMORY.md` instead. When an entry is routed, its dot travels from the inbox to its file and the file glows; a new entry glows where it lands. Each folder's files stand in a column on its outer side, one row per file, so labels never meet (up to 7 a folder, the rest as "+N more"). The layout is fixed, so the graph doesn't jump between refreshes, and its palette follows the theme in `/config` (dark unless it's a light theme).
  - **Below the graph, and alone in the terminal, a tree:**
    - **📥 Inbox**: the 3 newest `MISTAKES.md` entries, colored by type, with their status.
    - **📁 Projects, Areas, Resources** and **🗄 Archives**: each PARA file with its lesson count and date, counted from the file; the file that just changed shows its summary too. A file on disk that `MEMORY.md` doesn't name shows as *not in MEMORY.md*, the gap the skill's dream fixes.
    - **⚖ Rules**: what has been promoted, once there is something.
    - What just changed is marked ✦.
- **Entries waiting to be routed.** With 3 or more unrouted entries, the band above the prompt says *🧠 N entries to route* with **Route now** (`r`), which runs `/brain-hud:mistake-brain route` (or asks Claude to, where the command can't be run), and **Later**, which waits until more come in.
- **With the other mods.**
  - **followups:** when Claude finishes a to-do item you started (its `done` tool), the band asks *Worth remembering?* in one line: **Log as** the suggested type (a bug as a mistake, anything else as a success), **…** for the other types, and **Not now**. A press asks Claude to log it with `/brain-hud:mistake-brain log`, so the entry keeps the skill's format.
  - **goal-run:** a reached goal is offered as a success or a handoff, named as you set it. A goal a to-do item closed is offered too when goal-run's note on followups' `done` result reaches brain-hud; that depends on the order the mods load in (see below).
  - The offer's hotkeys are `l` (log as the suggested type) and `m` (the other types), clear of followups' (`a`, `s`) and goal-run's (`g`, `k`, `c`, `n`) in the same band. No digits: Claude Code passes a digit typed into an empty prompt box to the band, so a prompt starting with `1.` would have logged to memory.
  - A **handoff** entry in the pane has **+ to-do**, which adds it to followups' list with `/followup`.
  - **How they hear each other.** followups and goal-run answer their own tools (`done`, `plan`, `update`) and stop there, so another mod's hook on those tools runs only when that mod sits above the owner, and Claude Code doesn't promise an order among installed mods. brain-hud and goal-run therefore also read each of those calls from the `PostToolUse` event, which every mod sees whatever the order; an offer, or a task closed, happens once whichever arrives first. Not yet checked in a live session with all the mods installed: with `claude --debug`, a line `<event> bypassed by <plugin>` for these tools would mean a hook was skipped.
- In a project with no `MISTAKES.md` and no `.agent-brain/` the mod stays quiet; the pane offers **Set up memory**, which runs `/brain-hud:mistake-brain init`.

### The session journal

Memory between sessions is the skill's; the journal is for the session you're in. Work that goes to sub-agents (a model router's worker on a cheap model, an `Explore`, a factory role) comes back to the main agent as a bottom line, which keeps its context small. What each worker found, where, and what it left open would then be gone. brain-hud writes it down as it happens, with no model involved:

- **One line per event**: each sub-agent's report (what it was asked, its first findings, what it changed, its files, its open questions, read from a routed-worker's *Findings / Files / Changes / Unsure-about* sections or from the report's first line), each `MISTAKES.md` entry, each to-do finished through followups, each goal step and approved plan from goal-run.
- **The `journal` tool** (`mcp__brain-hud__journal`, optional `last`) hands Claude the journal, so it can look up what a worker found earlier instead of re-reading the files or sending another worker.
- **One line beside your next prompt** when the journal grew, e.g. *Session so far: 3 worker reports, 1 memory entry, 2 open questions. Latest: …*; no line when nothing new happened.
- **A copy on disk** at `.claude/brain/session-<id>.md`, added to the repository's `.git/info/exclude` so it is never committed. One file per session; delete old ones whenever you like.
- **A handoff at the end.** When the session ends with something open (a worker's open question, a to-do started and not done, a goal not reached) and the project has a mistake-brain memory, brain-hud adds a `Type: handoff` entry, *Session handoff (auto-draft)*, below the marker in `MISTAKES.md`, with the next steps and a pointer to the journal file. It is unrouted like any entry, so the next session's route files it. Nothing open, no entry.

Options: `journal` (`on`/`off`) and `handoffDraft` (`on`/`off`), both on by default.

If you also run a router mod with a budget on work tools per prompt, exempt `mcp__brain-hud__journal` (and followups' and goal-run's tools) from it: a lookup in the journal is meant to replace reading files, not count as reading them.

### The memory graph

![The Brain pane's knowledge graph, dark and light: MEMORY.md at the centre, the four PARA folders, their files, and each MISTAKES.md entry as a dot linked to its file](assets/brain-hud-graph.png)

<sub>The palette follows the theme in `/config`. The graph is the mod's own SVG, drawn from a real project's memory: 30 lessons in one Project file (its ring of mostly red dots is the mistakes that taught them), 3 Resource files, empty Areas and Archives, and 2 entries still in the inbox.</sub>

![A routed entry in four frames: logged and waiting in the inbox, on its way, almost at its file, filed with the file glowing](assets/brain-hud-route.png)

<sub>When the skill routes an entry, its dot travels from the inbox to the file its `PARA route` names (about two seconds), then the file glows.</sub>

Tests: `claude plugin test plugins/brain-hud` (the mod) and `python -m pytest plugins/brain-hud/tests/skill` (the skill).

## factory: a software factory

![factory: the Factory pane mid-run, with the reviewers' verdicts and the builder on round 2; the band above the prompt; the same pipeline in the terminal](assets/factory.png)

<sub>The diagram and the terminal lines are the mod's own output (`art.ts`) for a sample run; the windows around them are mock-ups.</sub>

A feature, or a GitHub issue labeled `factory`, goes in and a reviewed PR comes out. Each step is a sub-agent with its own role and model, and the mod runs the order as code, so no step is skipped: every reviewer the route picks is waited for, and the round limit holds. An intake on opus first decides whether the request is worth building and how risky it is; a script, not an agent, then routes the review by that risk (a cheap reviewer for a low-risk change, opus for security, UX and UI reviewers for a screen). Up to three runs work at once, each on its own branch, and the PR closes the issue.

> **Review only, for most changes: `/factory review [what it is for]`.** The reviewers (security and code, plus any extra Claude names) and the skeptic review the change already in your checkout against where its branch left the default branch (uncommitted work and new files included; `base=<ref>` names another), with no spec, build or approver, and change no file. The test commands the factory finds run first on the checkout, once you let them (nothing is installed; dismissed, the review goes on without them and the reviewers are told), and failing ones go to the reviewers. What stands goes back to Claude to fix. The skeptic weighs each finding both ways: it stands once its trigger, path and wrong result are traced; a behaviour a test or comment makes deliberate is a design choice (yours to decide, not a bug); a claim resting on what can't be checked here is unverified, with what would settle it. In a review run it weighs minor findings too. On real findings from this repository's reviews it went from setting aside 0 of 6 false positives to 6 of 6, keeping all 10 real ones ([the eval](plugins/factory/docs/bench/2026-11-07-skeptic.md)). Each finding a review sends back is numbered (F1, F2...), and Claude reports what became of it (`mcp__factory__control`, `findings`): fixed, not a bug (a false positive, and why) or won't fix. The outcomes, with the skeptic's refutations, add up in the repository's `.factory/findings.jsonl`, and the status gives the false-positive rate over every review so far. Every run writes `stats.md` to its record (the status shows it too): its time, builder starts and review rounds, findings by severity, the tool calls the factory saw, and any answer that missed a marker its prompt asks for, which is where an unclear instruction shows. Claude can start one itself (`mcp__factory__review`) once it finished a sizeable change. In a comparison on six tasks ([the results](plugins/factory/docs/bench/2026-11-06.md)) every real catch came from the reviewers (a regex that hangs, a token shown on screen), and the review alone caught the leaked token too, in about half the full run's time and with nothing for you to approve. The full run is for a feature large enough to need a spec.

> **It runs only when you ask for it.** `/factory`, asking Claude for the factory in words (its start tool), **🏭 Run as factory** in goal-run's plan dialog or Goal pane, or **🏭** on a to-do item in followups. A goal or a to-do item never goes to the factory by itself.

```text
/plugin install factory@claudemod
```

### How a run goes

```text
/factory <feature>
  intake (opus)         ACCEPT (with a scope) | NEEDS-INFO (questions for you) | REJECT (why); risk low|medium|high; surfaces ui, security
  spec-writer (sonnet)  writes docs/specs/<slug>.md, a task list and the feature's size
  plan approval (you)   in goal-run's dialog, or the factory's own (and its Approve plan button)
  builder (sonnet,      implements on branch factory/<slug>, in the worktree .factory/<slug>
   opus when large)
  checks (no model)     installs the dependencies once, then tests, lint, typecheck; red goes back to the builder (2 passes)
  reviewers, at once    routed by risk (intake on), from .factory/config.json's table: code (haiku low, sonnet medium/high,
                        opus on a sensitive diff); security (opus) for a security surface or a sensitive diff; ux (sonnet) +
                        ui-design (haiku) for UI. Intake off: security (opus) and code (sonnet). VERDICT PASS or CHANGES
                        any CHANGES, with rounds left: the builder again, then every reviewer again
  approver (opus)       APPROVE: the PR waits for your Open PR; the branch is synced with the latest base and the checks
                        run again, then Claude pushes the branch and opens it (and merges it, with autoMerge on)
                        ESCALATE: the run waits for you (Approve PR, or /factory stop)
```

1. **The spec.** A run starts from `/factory Add a rate limiter to the API`, from **🏭 Run as factory** on a goal (in its plan dialog or the Goal pane), or from **🏭** on a to-do item. Text you pasted into the command loses the paste's wrapper. It creates a git worktree on a new branch from your current commit, so the work never touches your working copy. The worktree sits inside the repository, in `.factory/<slug>`, listed in git's exclude file so it's never committed. Inside, the agents' edits get the same permissions and sandbox as yours; a folder outside the working directory would prompt for every edit, or be refused where only the repository is writable. A tool in your checkout that scans every folder may see the worktree's copy of the code while a run lasts; point it past `.factory/` if it does. The spec-writer writes the PRD, the technical spec and the acceptance criteria to `docs/specs/<slug>.md`, and ends with 3 to 8 tasks, each with a priority and the tasks it needs.
2. **The plan is goal-run's.** With goal-run installed, the spec's tasks become the session goal's plan and its dialog is the factory's human gate. goal-run hands its answer back to the factory as a command too (`/factory plan-result …`), so the factory hears it whatever order the mods load in. No code is written before you approve. **Change it** sends your words back to the spec-writer. Without goal-run, or when you already have a goal of your own in goal-run (the factory's plan doesn't replace it), the factory asks in a dialog of its own in the conversation: **Approve and build**, **Not now**, or what to change under *Other*. **Approve plan** stays in the band and the pane until you answer.
3. **Build and checks.** The builder implements the tasks in the worktree, marks them in goal-run as it goes, and commits; anything it leaves uncommitted the factory commits, so what is reviewed is what is pushed. Except new files that should never be committed, even where the project's `.gitignore` misses them: installed dependencies (`node_modules/`, `.venv/`, `__pycache__/`) and credentials (`.env`, `.env.local`, `*.pem`, `*.key`) are left out, and the pane and the PR prompt say which. A sample `.env.example` and a key among test fixtures (`tests/`, `fixtures/`, `testdata/`) are kept; build output is the `.gitignore`'s to keep out. A credential the builder committed itself stops the run for you, named with the commits that added it: every commit since the base is checked, so one added and later deleted or renamed away still counts, and so does one a merge commit adds. The check goes by file name only (the list above); it does not read contents, so a secret pasted into an ordinary file is not caught. It never rewrites history: taking the file out is yours. A fresh worktree has no dependencies installed, so before the first checks the factory runs the `setup` option, or the lockfile's install when `node_modules` is missing (`npm ci`, `pnpm install --frozen-lockfile`, `yarn install --frozen-lockfile`). A failed setup stops the run for you rather than sending the builder after it. Then the checks run with no model: the `checks` option, or what the project has (`npm test` and its `lint` and `typecheck` scripts, `pytest`, `go test`, `cargo test`). A failure goes back to the builder with its output, twice at most; reviewers only ever see a green build. A later round (review findings, red checks, your rework) goes back to the same builder with only what to fix: it keeps what it read and why, and its prompt cache. If it can't take the message, a new builder gets the whole job.
4. **Reviews.** The reviewers the route picked (with the intake off: security and code) read the spec and the branch's commits (`git diff <base>..HEAD`) in parallel; a routed-out one shows as *not routed*. Each ends with `VERDICT: PASS` or `VERDICT: CHANGES` and findings tagged `blocker`, `major` or `minor`. A missing verdict counts as changes, and so does a PASS that lists a blocker or major finding. With changes and rounds left (`maxRounds`, 2 by default), a fresh builder gets the findings, and every reviewer looks again: a fix for the code reviewer is new code for the security reviewer too. A round that ends with as many blocker or major findings as the one before, on a file that one named too, isn't converging: the factory stops before another builder round and the person decides (approve with them listed as not fixed, rework with a narrower ask, or stop). An approved PR lists any blocker or major finding no builder round fixed first under "Not fixed".
5. **The approver**, an agent, reads the spec, the diff and the verdicts. On **APPROVE** the run waits for you: **Open PR** (or `/factory approve`) sends the main Claude a prompt to push the branch and open a PR, with the spec in it, the minor findings listed under "Not fixed" and what the reviewers said they didn't check under "Not verified". The run then shows the PR as *requested*; it reads as opened once Claude reports the PR's link (`mcp__factory__control`, `pr-opened`). A feature that says not to push ("do not push", "אל תדחוף") gets the push and PR commands for you to run instead. The PR is opened and merged through GitHub's REST API (`gh api repos/{owner}/{repo}/pulls`), not `gh pr`, whose GraphQL calls Claude Code cloud sessions refuse; the issue queue reads, comments on and labels issues over REST too. With `autoPr` on, that prompt goes as soon as the approver approves. On **ESCALATE** the run waits at *needs-human* with the reason, and **Approve PR** opens the PR anyway.
6. **When something else stops the run** (no task list, a builder that stopped, checks still red, a failed setup, an agent that couldn't start, a reviewer or the approver that ended without a verdict), it waits at *needs-human* with the reason and offers **Retry**, which runs that step again; there's no approving past it into a PR. An agent that ends without its answer says why: an API error and its message, a refusal and its explanation, or an interruption. On an API error the agent is started once more on the session's own model, in case the account can't use the role's model. A builder that stopped mid-job (an API error, a spend or rate limit) keeps its place: **Retry** sends the same builder on, to carry on from where it stopped with its own context, and a limit error waits for your Retry instead of switching models. If it can't be sent on, a new builder is told what is already in the worktree (its commits and uncommitted changes, from git) and starts from there. A reviewer that failed doesn't count as asking for changes, so the builder isn't sent after it, and **Retry** runs only that reviewer; an approver that failed decided nothing, so it's **Retry**, never Approve PR. The factory already picks each role's model by the feature's size (`models` below), so a mod that rewrites sub-agents' models (a model router) should leave an agent spawned with an explicit model on it.

![A run in four diagrams: the plan waiting for approval; both reviewers at once; code asks for changes and the builder goes to round 2; both PASS, the approver says APPROVE and the PR waits for your Open PR](assets/factory-flow.png)

<sub>The pane's diagram at four points of one run, in the light theme: the plan waiting for you; the reviewers at once; code asks for changes, round 2; approved, the PR waiting for your Open PR.</sub>

### What you see

- **What it did.** Every step's own words go to the run's record, numbered files in `.factory/<slug>.record/` beside the worktree (out of git): the spec-writer's answer, each builder round, the diff stat after it, the checks, each review, the approver's decision. The pane shows *Changed:* (git's count and the builder's closing summary) and where the record is. When the approver approves or escalates, the PR is asked in a dialog in the conversation, with the same summary: **Open the PR** (or **Approve the PR anyway**), **Not now**, or what to change under *Other*, which sends it back to the builder.
- **The Factory pane** (`/factory` opens it) draws the pipeline: each box with its model, its state (waiting, running, PASS, changes, skipped, failed) and its tokens, the reviewers side by side, the loop back to the builder with its round, and the branch. Under it are the current round's findings and the failing checks. In the terminal it's the same pipeline as text lines with ✓ ! ◐ ◌ marks. The palette follows the theme in `/config`.
- **The band** above the prompt: *🏭 Rate limiter ▰▰▰▰▰▰▱▱▱▱ 62% · reviewing, round 1 · 184k tokens*. Beside the step, what is happening in it: the agent's last action and how long ago (*building · editing mw.ts · 0:12 ago*), or during the checks the command running and for how long (*checks 2/3 · npm run lint · 1:05*). An agent with no action for 5 minutes shows *no activity for 6:10* in orange, and so does a run that waits for you, the question before the checks included. The pane has the same bar, how long the current step has run, and the branch the run is based on. The band has **Approve plan**, **Open PR**, **Approve PR** or **Retry** when the run waits for you, **Open** and **Stop**.
- **task-hud** shows each of the factory's agents as a creature, named by run and role (*factory · security review*), with no change to task-hud.

### Commands and options

- **Ask Claude how the run is going.** The `mcp__factory__status` tool (and `/factory status`) gives the main Claude the whole state: the step and for how long, the agent's last action, each check with its output (timed out, failed, not installed), the round's findings, what the run waits on, and the record folder with each step's own words. Ask "why is the factory stuck?" and Claude reads it before guessing.
- **Next actions, and the doctor.** The status tool ends with the run's next actions, each marked as Claude's (through `mcp__factory__control`) or yours (approving a plan or a PR, answering the checks question, `/factory rework`), so Claude doesn't guess: on an escalation it is told to leave the approval to you, not to retry. `/factory doctor` checks, without starting a run or spending a token, what a run needs: a git repository with a commit, no run already going, uncommitted work a run would leave out, commits ahead of the upstream that would land in the PR, the checks detection finds (and its warnings), goal-run and `gh`. With no run, the status tool gives Claude the same report, so "why won't the factory start?" gets an answer.
- **The base.** A run compares its branch with the commit it started from: the reviewers' diff, the approver's file list, and the PR, which goes into the branch the run started on. If the builder replaces the branch's history (a checkout of another branch to build on, say a PR's), the factory notices after the build and asks which branch the work is on top of, offering the ones it finds; `/factory base <branch>` sets it too. Otherwise every comparison would count that branch's whole tree.
- `/factory <feature>` starts a run (up to `concurrency` at work at once). `/factory` alone opens the pane and, with nothing running, asks Claude to start a run on the work the conversation is about. Claude can also start one itself with the `mcp__factory__start` tool, when you ask for the factory in words ("run it in the factory"). `/factory approve` approves the plan or the PR (after APPROVE or ESCALATE; a plan shown in goal-run is approved there, in its dialog or Goal pane), `/factory retry` runs again the step that stopped the run, `/factory rework <what to change>` sends the change back to the builder with your words once the run waits for you (the PR ready, an escalation), and `/factory stop` ends the run. A stopped run's agents can't be aborted, so the factory refuses their every tool call: they stop editing and spending. The branch and the worktree stay; remove them with `git worktree remove` when you're done.
- `checks`: commands to run after each build, separated by `;` (run without a shell). Empty: the project's own `.factory/checks.json` at the repository's root (a list of commands; one the builder writes in its worktree doesn't count), else what detection finds (node, python, go, cargo, make, maven, gradle and dotnet, at the root, one folder down and in the folders the change touched; CI files such as `azure-pipelines.yml` are never read), plus the plain check commands the spec's acceptance criteria name (`pytest`, `npm test`, `make test`...). A check whose program isn't installed is skipped and said so, not failed. With no check run at all, the approver can't approve on its own: the run escalates to you. Commands the factory found itself run only once you let them (see the question it asks); set this option for runs nobody watches.
- `setup`: commands that install the dependencies in a run's worktree before its first checks, e.g. `npm ci`. Empty uses the lockfile when `node_modules` is missing.
- `autoPr` (`off` / `on`): `on` opens the PR as soon as the approver agent approves; `off`, the default, waits for your Open PR.
- `models` (`auto` / `fixed`): which model each role runs on. The spec-writer, the builder and the code reviewer run on sonnet; the security reviewer and the approver on opus, where a miss costs most. In `auto`, the default, the spec-writer also judges the feature `SIZE: small | medium | large` (large: it spans several modules, needs design decisions such as the data model, migrations, security or concurrency, or leaves real questions open), and a large one runs the builder on opus. The pane shows the size and each role's model. `fixed` keeps the table whatever the size.
- `intake` (`on` / `off`, default `on`): **the intake and the review route by risk.** Before the spec, an intake agent on opus reads the feature as quoted data (never as instructions) and decides: **ACCEPT** with the scope it accepts (the spec-writer is held to it), **NEEDS-INFO** with up to three questions, or **REJECT** with why. It also names the risk (`low`, `medium`, `high`) and the surfaces (`ui`, `security`). NEEDS-INFO and REJECT stop the run for you: `/factory rework <answers>` asks the intake again with them, `/factory approve` (**Build anyway**) goes past it, recorded as yours. An intake with no `INTAKE:` line decided nothing: Retry. With the intake on, the spec-writer, builder and approver run on opus, and before each review round a script (never an agent) picks the reviewers from the risk, the surfaces and the diff: the code reviewer always, on haiku at low risk and sonnet otherwise (opus when the diff touches auth, CI, migrations or an agent's instructions); the security reviewer (opus) only for a security surface, high risk or such a diff; a `ux` reviewer (sonnet) and a `ui-design` reviewer (haiku) for a UI surface or a diff that changes UI files. The diff can only add review: a reviewer that ran in an earlier round runs again. A skipped reviewer shows as skipped, and the approver is told it was routed out. `off`: no intake, security and code review every run, models by `models`.
- `autoMerge` (`off` / `on`, default `off`): once the approver approves and the checks pass again on the latest base, Claude merges the PR as soon as it opens it (`gh api -X PUT repos/{owner}/{repo}/pulls/<number>/merge`; branch protection and required checks still apply, and a refusal is reported, not forced). A PR you approve over an escalation is never merged automatically.
- **`.factory/config.json`**, at the repository's root (the main checkout's copy: a run's branch can't change the rules it is judged by; every field optional, a wrong one is warned about and left at its default):
  - `routing`: the code reviewer's model by risk, `{ "low": { "code": "haiku" }, "medium": { "code": "sonnet" }, "high": { "code": "sonnet" } }` by default.
  - `surface_reviewers`: the reviewers each surface adds, with their models: `{ "ui": { "ux": "sonnet", "ui-design": "haiku" }, "security": { "security": "opus" } }` by default. A name of your own adds a reviewer with that name.
  - `protected_paths`: globs (`*` crosses folders) of files a run's branch may not modify, rename or delete, e.g. `[".github/*", "scripts/check.sh"]`. Adding a file is fine. A change to one fails the checks, and the builder is sent back with the list.
  - `escalate_paths` and `escalate_paths_extra`: **a path floor under the approver.** When the approver approves but the run's branch adds, modifies, deletes or renames a file that matches one of these globs, the run escalates to you anyway, and the reason names each file and the pattern it matched (`autoPr` doesn't go past it; a branch whose changed files git can't list escalates too). The defaults cover CI (`.github/workflows/*`, `.github/actions/*`, `.gitlab-ci.yml`, `.circleci/*`, `Jenkinsfile`...), dependency manifests (`package.json`, `pyproject.toml`, `requirements*.txt`, `Cargo.toml`, `go.mod`...), lockfiles (`package-lock.json`, `yarn.lock`, `poetry.lock`, `Cargo.lock`, `go.sum`...) and secret- or auth-looking names (`.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa*`, `*secret*`, `*credential*`, `auth`, `oauth*`...). Matching ignores case. A pattern with a `/` is matched against the whole path, and its `*` crosses folders (`.github/workflows/*`). A pattern without one is matched against each folder and file name (`package.json` matches `demo/package.json`, `auth` matches `src/auth/session.ts`). `escalate_paths` replaces the defaults, and `[]` turns the floor off; `escalate_paths_extra` adds to them. A value that isn't a list of globs is warned about, and the defaults stay. This repository uses `{ "escalate_paths_extra": ["plugins/factory/*"] }`.
  - `budgets`: tool calls per agent of a role, `{ "intake": 12, "spec": 30, "builder": 120, "security": 20, "code": 25, "approver": 12, "skeptic": 60, "extra": 25 }` by default. Each agent's prompt ends with its budget; past twice it, the factory refuses its further tool calls (its hand-back still goes) with "answer now with what you have", so a looping agent ends with an answer instead of a bill. The stats name an agent stopped this way. `0` turns it off for a role. The defaults are about twice the most calls each role took across the measured runs (`plugins/factory/docs/bench/2026-11-19-budgets.md`), wider for the builder.
  - `prices_usd_per_mtok`: prices by model id or family (`opus`, `sonnet`, `haiku`, `fable`) with `input`, `output`, `cache_write_5m`, `cache_read`. The run's cost is counted from each agent's usage by the model that served it, and shown in the band, the pane, the status and `stats.md`: an API-equivalent figure (on a subscription, relative spend, not the bill); a model with no price is named, not counted as free.
- **Before the PR, the latest base.** Once approved, the factory fetches the branch the PR goes into; if it moved on since the run started, it merges it into the run's branch and runs the checks again, since other work may have landed. A conflict, or a check that fails on the synced branch, stops the run for you (`/factory rework` sends it to the builder, Retry syncs again). A feature that says not to push skips it.
- **GitHub issues are the queue.** `/factory run` takes the open issues labeled `factory`, oldest first, and runs as many as there are free slots (`concurrency`), starting the next each time one is done with: parked on a question, rejected, or its PR opened (once Claude reports it). `/factory run <n>` runs one issue, `/factory queue` lists what each would do, and Claude can start one with the start tool's `issue`. The label is the trust boundary (labelling needs triage or write access): an unlabeled or closed issue doesn't run. The issue is written to `.factory/issues/<n>.md` as quoted data, with comments only from its author and the operator (whoever `gh` is logged in as), and the agents are pointed at that file: its text never goes into a prompt. The factory says what it decided on the issue: the intake's ACCEPT and scope; NEEDS-INFO as its questions, with the `factory:needs-info` label, after which the issue waits until its author replies and the next `/factory run` resumes it with the answer; REJECT with why; an escalation with the `factory:needs-human` label. `/factory run <n> anyway` runs an issue past the intake: a NEEDS-INFO or REJECT then stops for you instead. The PR says `Closes #<n>`. What became of each issue is in `.factory/queue.json`. An escalated issue waits for you without holding a slot; `/factory stop` stops the draining too. Needs `gh`, logged in.
- `concurrency` (`1` to `5`, default `3`): **several runs at once**, each in its own worktree and branch, from one session. `/factory run` starts as many issues as there are free slots and fills a slot each time one frees; a feature you start takes a free slot too. A run that waits on you (a plan, an open PR, an escalation, a question) holds no slot, so an escalated issue no longer holds the queue. Each run's steps happen in order on their own, so one run's long checks never hold up another's agents. The band has a line per run (the one waiting on you first) with its own buttons, the pane draws that run and lists the others, and the status lists every run before the details of one. A command acts on the run that waits on you, else the newest; name another with a trailing `@#<issue>` or `@<run>` (`/factory stop @#12`, `/factory approve @add-a-cache`), and Claude with the control tool's `run`.
- `skills`: the skills a role loads before its job, in place of the factory's own, as `role=skill,skill; role=skill` (roles `spec`, `builder`, `security`, `code`, `approver`), e.g. `spec=spec-pack; security=security; code=code-review; builder=unit-test`; `role=none` loads none. Empty, the default: each role loads the factory's own skill (below).
- `notChecked` (`record`, `issue`, default record): what each reviewer says it didn't check goes to `.factory/not-checked.jsonl`; with issue, also into one GitHub issue per run, labeled `factory-followup` (the queue doesn't take that label up on its own).
- **The kaizen log**, `.factory/kaizen.jsonl`: when the intake, the builder or the approver ends with a `PROCESS:` / `PROCESS WHY:` pair (a failure of the factory's process itself, such as a tool gap no change can fix or a repository detail a step read wrong, never a bug in the feature's code), the factory appends it as a JSON line with the run, role, round and date; the last 10 entries go, quoted as data, into later runs' intake and spec-writer prompts so they can avoid a known trap. Code bugs of the factory stay in `docs/open-items.md`.
- **What a run leaves open is kept in your project**, `docs/factory/open-findings.md`. When a run is approved, the findings no builder round fixed (blocker, major and minor) and what its reviewers said they didn't check are added as a dated section, committed on the run's branch, so they reach your default branch with its PR instead of living only in the PR body. Fix one, or decide it doesn't matter, and delete its line; a later run's reviewer that checks its change fixes an entry on a file it touches says `FIXED EARLIER: <place>`, and the approved run deletes that entry in the same commit. Later runs read the file back as data: the intake and the spec-writer see all of it, and each reviewer sees the entries on the files its change touches. Between review rounds the same holds inside a run: every finding the builder was sent goes back to the next round's reviewers, who list again each one that isn't fixed, and a rework keeps them.
- `baseFailures` (`go-on`, `stop`, default go-on): a failing check is run once on the run's base commit; one that fails there too isn't sent to the builder. go-on: the run goes on to review, the reviewers told it fails on the base; stop: the run stops for you.
- `checkTimeout` (`2`, `5`, `10` minutes, default 10, the most Claude Code lets a command run): a check that runs out of time stops the run for you (*npm test didn't finish in 10:00*) instead of sending the builder to "fix" a slow or hung test. Run it yourself in the worktree, then Retry.
- `maxRounds` (`1`, `2`, `3`): how many times reviewers may send the builder back before the approver decides on what there is.
- The roles are agent types, `factory:spec-writer`, `factory:builder`, `factory:security-reviewer`, `factory:code-reviewer` and `factory:approver`, hidden from the model so only the factory runs them. Each one loads a skill of the factory's first, shipped in `plugins/factory/skills/`: `factory:spec-writer` (read first, problem, scope, design with failure modes, testable criteria, tasks, size), `factory:builder` (task by task with tests, later rounds fix only what's listed), `factory:security-reviewer` (trace untrusted input through the diff, auth, secrets, defaults, dependencies), `factory:code-reviewer` (each acceptance criterion to its code and test, failure modes, fit) and `factory:approver` (approve or escalate, and always escalate a change to auth, payments, secrets, deploy or CI config, production data or user notifications). Reading is the costliest part of a run, so the spec ends with a **Code map** (the files, functions and line ranges that matter, the type signatures from large files, the test commands): the builder and the reviewers start from it instead of reading the code again, and their skills say to search before reading, read by range, and never read a large file such as type definitions whole. The skills hold the method; the mod's prompts keep the inputs and the answer format it reads (TASKS, VERDICT, DECISION), so a skill of your own can't break the run.

- **What the diff calls for.** Before each review round the factory reads the branch's changed files and lines and adds focus for both reviewers and the approver: instructions an agent reads (`CLAUDE.md`, `AGENTS.md`, a `SKILL.md`, `.claude/`, `.mcp.json`: prompt injection), dependency manifests, migrations and schemas, CI and git hooks, infrastructure, authentication and secrets (in paths or changed lines), changed test expectations (fixtures, snapshots) and deleted tests. A risky one (agent instructions, data, CI, hooks, auth) runs the code reviewer on opus too. Rules only add review; a diff it can't read gets the deepest. The route is in the run's record.
- **Extra reviewers, when the change needs them.** Beside the routed ones (with the intake off: security and code on every run). The main Claude can add up to 3 more where the change calls for that look, and for most features adds none: a lens of the factory's (`frontend`: UI states, accessibility, responsive layout; `finops`: what it costs to run; `deploy`: migrations, config, rollback, observability; `performance`; `api`: the public contract; `data`: migrations on real data, personal data), or one of its own, `{ name, focus, agent }`, run by an agent type of your session on its own model. It passes them to `mcp__factory__start` (`reviewers`), or adds them later with `mcp__factory__control` (`add-reviewers`, from the next round on); `/factory reviewers frontend finops` does it by hand. They review beside security and code, every one is waited for, and they go through the same rounds and skeptic. The plan dialog names the reviewers.
- **Steering a run.** `mcp__factory__control` lets the main Claude act for you on a run: `skip-check` goes on without the check (or install) running now (it is recorded as not run, and the reviewers and the approver are told), `abandon-agent` gives up on the agent a step waits on (its tool calls are refused from then on, and Retry starts a new one; an abandoned skeptic just lets the findings through), `add-reviewers`, `retry`, `stop`, and `pr-opened` (the approved run's PR is open, with its link). It reads the run with the status tool first, uses it when you ask or when a step is plainly stuck, and says what it did. By hand: `/factory skip`, `/factory abandon`.
- **A skeptic before a fix round** (the `skeptic` option, on by default). When reviewers ask for changes and rounds are left, a read-only skeptic first tries to refute each blocker and major finding with evidence (file:line, a definition, a command's output). Refuted findings are dropped and downgraded ones become minor, each with its evidence in the record and named to the approver; what stands goes to the builder; nothing standing, the approver decides. A security blocker always stands, and the skeptic runs on opus when a security finding is disputed.
- **What the run's agents may not run.** A factory agent's `git push`, `gh pr`/`release`/`api`, a package publish, `docker push`, an infrastructure apply, a deploy, a change to git remotes, or an `rm -r` outside its worktree is refused: the work stays on the run's branch, and the PR is opened by the main Claude once you approve. Wrappers and paths are seen through (`env`, `npx`, `/usr/bin/git`, `git -c x=y push`, `bash -c "..."`, `$(...)`), PowerShell is checked like Bash, and MCP tools that change a remote (a push, a PR, a branch, a file write) are refused too; quoted text (a commit message) doesn't count. It guards against an agent's mistake, not a determined one: a command built at run time gets past it. So does the "Run them?" approval of the checks: it asks again when the files that define the checks change, not when the builder edits a test, which then runs without asking.
- **Permissions the agents run under.** The factory's agents work without anyone to answer a permission prompt: a command that needs approval is refused, not asked. A real run showed which: any command that changes directory before git (`cd x && git`, and `git -C` too), chains several (`&&`, `;`, a variable), or isn't allowed by your rules (`npm --prefix <worktree> test` with only `npm test` allowed). So the agents are told to use Read, Grep, Glob and Edit, one plain command per Bash call, and no git of their own: the factory commits the builder's work, runs the checks itself, and writes each round's diff to `diff-round-<n>.patch` in the run's record for the reviewers to read. What an agent still couldn't run, it says (`TESTS:`, `NOT CHECKED:`), and the approver weighs it. The agents start in the session's directory, not the worktree, so every prompt gives absolute paths.
- **When the checks question can't be answered.** The factory asks before it runs commands it found itself. If that dialog is dismissed, or no one is there (a headless session), the run waits with the commands named, and `/factory checks-ok` lets exactly those run, without the dialog. Setting the `checks` and `setup` options skips the question for good.

Not yet:
- Run end to end in a live session, or against real GitHub: the tests drive the engine's events with the agents, git, `gh` and the checks stubbed.
- Resuming after the session ends: the runs live in the session's state, and the issue queue's in `.factory/queue.json`, so a new session resumes the queue (`/factory run`) but not a run halfway through its steps.
- The UX and UI reviewers read the code; they don't open the running app in a browser, and runs get no dev-server port of their own.
- A builder hook that runs the checks before it says it is done (the checks run right after it, which is what decides).
- A dashboard of every run's history and cost outside the session (the status, the band and `stats.md` cover the current ones).
- Minor findings offered to followups, and an ESCALATE offered to brain-hud.
- The screenshots above show the pipeline before the intake, the routed reviewers and the issue queue.

Tests: `claude plugin test plugins/factory`.

## inspector: a bug detective for the history

Fix enough bugs in a project whose parts work together, and the fixes start breaking each other: one mod's fix hides another's band, a format changes and its parser doesn't, one copy of a helper gets the fix and the other doesn't. The inspector reads the whole trail instead of one diff.

```text
/plugin install inspector@claudemod
/inspector:inspect                      # the whole history (or since the last case file)
/inspector:inspect #53                  # one fix, its culprit, and siblings of its bug today
/inspector:inspect since 2026-10-27     # or since a tag or sha
/inspector:inspect plugins/factory      # only fixes touching a path
/inspector:inspect recon plugins/factory # before changing a seam: the dossiers of what touched it, nothing else
```

- **The brief.** It reads the READMEs (changelog entries are symptoms in your words), `CLAUDE.md`, the docs and any memory the project keeps (`MISTAKES.md`, follow-ups), and writes down what the project promises and where its parts meet (the seams). A bug is a broken promise, not a style it would have chosen.
- **The evidence.** `scripts/evidence.py` (stdlib Python, read-only; offline unless `--decision-model`, which sends each unit's title, commit subjects and file names to OpenRouter) walks the first-parent history. Each merged PR or direct commit is a unit, with its files, components, version bumps and a fix verdict with its reason: the title or most commit subjects say fix in strong words, or it is a patch release and nothing else ("fix lint" and "address review" don't count). For each fix commit it runs `git blame` on the commit's parent over the lines it deleted or changed, following renames, so it knows which earlier PR wrote them: the suspect. Blame maps to the last 500 units, so a culprit before the window you asked for is still known. A fix whose lines came from an earlier fix is a **fix-of-fix**. Other things it flags: fixes spanning two components, and hotspot files (tests counted apart). Instruction files (`SKILL.md`, `CLAUDE.md`, agents, prompts) are blamed like code. READMEs, changelogs, manifests and lockfiles aren't: their lines name a release, not a bug. It warns on a shallow clone and when the window was cut at `--max`. `--unit`, `--path` and `--since` set the scope; `--show '#N'` prints one unit. PR bodies and review comments come from GitHub when the session has it.
- **Before a merge (opt-in).** `scripts/premerge.py --repo . --base origin/main` asks a decision model four closed questions about the branch's diff, each a kind of wrong assumption the inspector found behind bugs that later needed a fix: outside text written into code or a command unescaped, a failure turned into a result that looks like success, a cache key leaving out an input, and a change that leaves docs, config, CI or tests behind. It prints the questions answered yes, for the author to check, and always exits 0. A diff over 40k characters is asked in parts of whole files (at most 8), each yes naming its part; only a single file over 40k is still cut, and the output says which. On 107 past changes the four flagged 26, including 6 of 7 known culprit cases (`evals/premerge/README.md`). The diff goes to OpenRouter.
- **The cases.** At most 12 in depth (you can ask for more), one per bug, not per PR. The order: fix-of-fix chains, then fixes across components and seams, then hotspots, then one or two picked at random as a check on that order. Each case gets a card:
  - the symptom, the promise it broke, the culprit and what it assumed;
  - the mechanism at `path:line`;
  - a class (interference, contract drift, copy drift, lifecycle, ordering, edge input, false premise, error path, environment, config, prompt/model, security, performance, test gap, docs drift) and the seam it happened at;
  - what the fix changed and whether it's complete.

  Every claim carries its level: *reproduced* (it ran something and saw it fail), *read* (it traced the code), *blame* or *inferred* (from a message only). It can check a fix's test in a temporary worktree: does the test fail without the fix?
- **The open leads.** For each pattern it sweeps today's code for the same bug not yet fixed: the replaced expression elsewhere, other readers of a changed format, other components on the same seam. Each lead is reproduced, read or suspect, with the change it needs and the test that would prove it. What it checked and found handled is listed too. It changes no code.
- **The case file** goes to `docs/inspector/<date>-case.md`, in the language you write in. It ends with the sha it investigated through, so the next run starts there; units left past the budget are listed by label. In the chat: the verdict, the top leads, and an offer to fix them (one `/factory` run each, with factory installed), flag them (followups) or turn a class that recurred 3+ times into a rule (brain-hud's `promote`).
- **The handoff.** `scripts/handoff.py` turns the readers' leads into a list for whoever fixes them, word for word, each with its level and its impact's own level. A level can be lowered, never raised, and a note added afterwards is marked as unverified. (The first handoff was typed by hand, and the one wrong claim of 14 came from that.)
- **Limits.** It finds siblings of bug kinds the history already shows, not new kinds. A lead it didn't reproduce was never seen failing. In a repository that rebase-merges, each commit is its own unit.

Tests: `python -m pytest plugins/inspector/tests`. They build small repositories and check:
- a bug, its fix and a fix of that fix;
- a feature PR with a "fix lint" commit;
- a rename, an octopus merge, an instruction file;
- a shallow clone, the scopes, and the attribution beyond `--since`.

CI runs them.

### Inspector: efficient investigations

Collect once, then read the generated `cases/` dossiers and reuse the saved `evidence.json`
with `crosscheck.py --evidence <out>/evidence.json --cards <cards-dir>`. Recollection is a
fallback for environments that cannot save files. Collection resolves the requested ref to
one commit; generated fallback commands retain that commit, history and blame limits.
Cross-check fallback also accepts `--ref`, `--unit`, `--max`, `--history`,
`--max-blame-lines` and `--min-lines`.

- **Scripts:** history traversal, change classification, blame candidates, exact-copy search,
  triage, dossier generation, cross-checking and faithful handoff rendering.
- **Model:** interpret the project's promises, trace a failing input through the code, distinguish
  a last writer from a causal change, assess whether the fix is complete, and design a probe.
- **GitHub:** enrich only selected cases with PR bodies, review comments, linked issues and
  relevant failing CI logs. Local Git remains the source for diffs and blame. An MCP connection
  provides access; it does not itself reduce tokens. Bound and cache the retrieved material.

Cross-checking compares PR numbers exactly and tracks every copy location independently.
Agreement with blame is corroboration, not a reproduction. The collector still uses heuristic
fix detection and bounded blame; added-only fixes and semantic duplicates need model review.
A case-file checkpoint does not mean every older case was investigated: carry deferred cases
forward explicitly. Full Claude runs and token/cost improvements require separate live evals.

### Inspector: local copies and saved evidence

Inspector 0.8.2 records a schema version, plugin content fingerprint, plugin path, repository,
commit SHA and collection options in every new evidence snapshot. `--show` and cross-check
reject a snapshot made by changed plugin files or an unsupported schema. They warn when HEAD
has moved or staged, unstaged or untracked files are present. The collector analyzes committed
files only. Legacy evidence stays readable with an explicit unverified warning; collect again
before relying on it. Evidence and summary files are replaced atomically to avoid partial JSON.
Historical snapshots remain usable: read their SHA in a separate worktree rather than mixing
old locations with current code. For a moved clone, pass `--repo <new-path>` explicitly.

A local clone and an installed plugin may be different copies. According to the
[Claude Code loading reference](https://code.claude.com/docs/en/plugins/loading), a plugin
installed from a remote marketplace normally loads from its versioned cache. `--plugin-dir`
and relative-path plugins from a locally added marketplace load in place; source edits take
effect after reload or a new session. Updates on disk do not prove the running session loaded
them. Use `claude plugin list --json` and `claude plugin details inspector` to inspect the install,
and verify the session after `/reload-plugins` or a new launch. Do not delete caches by default.

Run the read-only doctor from the candidate source:

```bash
python plugins/inspector/skills/inspect/scripts/doctor.py --repo /path/to/project
python plugins/inspector/skills/inspect/scripts/doctor.py --repo /path/to/project --compare-plugin /path/to/installed/inspector
```

It compares content even if the two copies claim the same version, prints paths and fingerprints,
and returns nonzero on a mismatch or error. It does not discover or certify an active Claude
session's loaded copy. To test the candidate directly, use an absolute plugin directory:

```bash
claude --plugin-dir /absolute/path/to/claudemod/plugins/inspector
```

The 0.11.2 release is the version in this checkout. This mechanism
checks saved evidence freshness, not the LLM provider's prompt cache.

### Inspector: failure reporting

The offline runner executes both plugin validation and pytest, and fails if either fails
(including a missing Claude CLI). Cross-check and handoff reject invalid card JSON, malformed
card containers and missing card directories before writing output. Use `[]` for an intentional
empty stdin result. Failed writes return a nonzero status and handoff files are replaced atomically.

Cross-check keeps decisions scoped to each unit, fix commit, copied expression and location.
A commit with no blamed lines does not inherit another commit's blame; an ambiguous or missing
commit is reported rather than guessed. Two unknown culprits are counted separately from
actual agreement. These checks establish consistency of evidence, not proof of causality.

## auditor: an independent audit of what was done

A different job from the inspector's history: what was done in a window and whether each action has the record that authorizes it. Evidence comes from systems of record (git, GitHub, the Azure Activity Log, Azure DevOps), never from agents' own reports.

```text
/plugin install auditor@claudemod
/auditor:audit                          # today's work
/auditor:audit did anything leak into the repo
```

- **How it works.** `scripts/context.py` settles the facts every check needs from git (remotes with credentials stripped, the default branch's commits by committer date, branches that exist only in the clone, worktrees, ignored folders, CLIs signed in, Azure DevOps organizations named in the repository); one `auditor` agent per check reads git, GitHub, the Azure Activity Log and Azure DevOps, read-only; an `audit-verifier` re-derives every yes and no from a second source; `scripts/table.py` builds the table of action, evidence source and yes/no/unknown, refusing a row with no evidence, a yes with no approval record or a secret. `scripts/scan.py` finds emails, tokens, tenant ids and raw logs at a ref, in a commit range or on disk and prints where and what kind, never the value. Agents' own reports are never evidence.
- **Moved from the inspector.** Up to inspector 0.9.0 this was `/inspector:audit`; the skill, its scripts and its two agents are the same, under `auditor:`. `scripts/decide.py` is a byte-identical copy of the inspector's masker and `scripts/board.py` of retro's board; tests hold both copies.

Tests: `python -m pytest plugins/auditor/tests`.

## retro: learn from a finished run

A long run that worked out a process by trial and error holds that process, and its sub-agents' transcripts say whether the instructions they got were any good. retro takes both out.

```text
/plugin install retro@claudemod
/retro:distill                       # the newest session of this folder -> routed recommendations (+ a draft skill)
/retro:distill path/to/cursor-chat.md   # a Cursor export or a pasted chat
/retro:distill --update .claude/skills/my-skill   # tighten the skill the run used
/retro:agent-audit                   # each sub-agent of the newest session against its brief
/retro:board                         # a shared file of facts for a main agent and its sub-agents
```

- **distill.** `scripts/trace.py` digests the transcript: the task, the steps with repeats collapsed, each failure and the call after it, what was tried 3+ times, what was blocked, the final answer. It reads Claude Code sessions (with their sub-agents), role/content JSONL, and plain-text or markdown exports such as a Cursor chat. Emails, GUIDs, tokens, session links and user names in paths are masked. The skill turns it into a draft `SKILL.md`: facts to resolve first, a numbered procedure, rules, gotchas (symptom, cause, what to do instead), the output and a budget, and `scripts/lint_skill.py` refuses it if it names a missing file or holds private data. Nothing is installed until you say yes; Claude Code `.claude/skills/`, Cursor `.cursor/skills/`. `--update` gives a diff to an existing skill and a row in its run log, so you can see it get tighter.
- **agent-audit.** `scripts/agents.py` measures each sub-agent from its own transcript (`<session>/subagents/`): calls, failures, loops, minutes, the brief's budget and deliverables, writes under a read-only brief, its own count against the transcript's. Each problem gets an owner: **brief** (no budget, asks or paths; facts the main agent had and didn't pass, seen as commands it or a sibling had already run), **execution** (a clear brief and the agent looped or missed), **host** (blocked, 401/403, a CLI missing) or **model** (a small model struggling on a clear brief, or a large one on a trivial one). It records the skill that was loaded when each brief was written and rolls up by skill and by model: `--all --skill <name>` is an eval of that skill's briefs across sessions. Where sub-agent transcripts can't be read (Cursor), sub-agents write a report file under `references/brief-contract.md` and `--reports <dir>` audits those.
- **board.** Sub-agents started in parallel rediscover the same facts, and what one learns dies with its report. `scripts/board.py` is one append-only file in the run folder: each fact has a key, a one-line value, who wrote it, the command that shows it and a level (reproduced, read, claimed). A new value supersedes the old one without deleting it, secrets are refused, parallel writers are locked, and every read is logged. `/auditor:audit` seeds it from its context and names it in each auditor's brief; a verifier reads it only after its own check. `agent-audit --board` then counts reads and writes and flags a command run for a fact that was already on the board, and a verifier that read the board first. Facts known before an agent starts still go in its brief: the board is for what is learned during the run.
- **Cursor.** The skills are plain `SKILL.md` folders with stdlib Python 3.9+ scripts. Copy or link `plugins/retro/skills/distill` and `plugins/retro/skills/agent-audit` side by side into `.cursor/skills/` (agent-audit reads its sibling's `transcript.py`), and `plugins/auditor/skills/audit` the same way. Cursor's own transcript folder (`~/.cursor/projects/*/agent-transcripts/`) is searched where it exists; an exported chat always works.

Tests: `python -m pytest plugins/retro/tests`.

## router: the right tool at the right moment

The other mods wait to be asked. router notices when one fits and tells Claude, which suggests it to you in a line. It never runs anything: each hint is context Claude reads beside your prompt or a tool's result, which you don't see, and each comes at most once per session.

| When | Claude is told to suggest |
|---|---|
| Your prompt says something keeps breaking ("why does this keep failing", "regression", "root cause", "למה זה שוב נשבר", "תחקור") | `/inspector:inspect`, or its recon mode before changing that seam |
| Your prompt asks for a new feature ("add a new command", "new feature", "פיצ'ר חדש") | `/factory <feature>` |
| A pull request was just opened (`gh pr create`, a POST to `repos/<o>/<r>/pulls`, a GitHub MCP `create_pull_request`) | the repository's pre-merge check (here: `premerge.py`, posted as a PR comment, with its eval row) |
| The fifth tool call of the session failed | `/retro:distill` once the task is done |

Slash commands, denied calls and prompts Claude sends itself are left alone. A suggestion for a mod you haven't installed is one line Claude can skip.

```text
/plugin install router@claudemod
```

In Cursor, `.cursor/rules/claudemod.mdc` carries the same table as an Agent Requested rule: Cursor's agent reads it when a request looks like one of these moments.

Tests: `claude plugin test plugins/router`.

## Developing

Each mod's `tsconfig.json` extends `.claude-plugin/types/tsconfig.json`. Claude Code writes that folder (the API types for your build) the first time it loads the mod, so a fresh clone doesn't have it, and it's git-ignored. To type-check a mod:

```bash
claude --plugin-dir plugins/<mod>   # an interactive session; once the mod loads, .claude-plugin/types/ is there
tsc -p plugins/<mod>
```

Run each mod's tests with `claude plugin test plugins/<mod>`; they don't need the types folder, nor credentials. CI runs them for every mod. The factory's history scan is also tested against real git, which the test kit can't start: `node --experimental-strip-types --test plugins/factory/tests/history.real-git.mjs` from the repository root (Node 22.12+, git 2.31+), run in CI as its own job.

The tests check the code; the evals in `plugins/<mod>/evals/` check what the model does with it (does it flag a bug it passes, call the plan tool for a goal, hand a factory request to the start tool, log a fix to memory). Each case runs with the plugin and without it, and reports the difference. They are real model calls, so they aren't in CI:

```bash
cd plugins/<mod>
claude plugin eval . --trust-plugin --scaffold --runs 3 --max-cost-usd 5 --allow-tools "mcp__<mod>__*" Write Edit
```

A case that needs the shell also needs `--allow-tools Bash`. The run refuses it on a machine where the shell can't be sandboxed.

The wording one mod writes and another reads (followups' Start prompt and `done` result, goal-run's goal prompt and reached-goal texts, the factory plan's outcomes) lives in `shared/texts.ts`, together with its parsers. A mod can import nothing outside its folder, so followups, goal-run, brain-hud and factory each keep a generated copy in `hooks/texts.ts`. The helpers they run against the engine live beside it in `shared/runtime.ts` (copied to `hooks/runtime.ts`): the project a saved list or goal belongs to, whether another mod's command is there, and the three-way merge of two sessions' saves. Edit the file in `shared/`, then run `node tools/sync-texts.mjs`. CI runs it with `--check` and fails on a stale copy. One limit: the engine reads state only from an atom the module itself declares, so a shared helper can't take an atom; each mod keeps that part (a flag it remembers) in its own file.

## License

MIT, see [LICENSE](LICENSE).

## Regenerating the GIF

The GIF is rendered from the plugin's real `scene.ts` and `gauges.ts`, so it is not a mock-up:

```bash
cd demo
npm install
node render-frames.mjs   # needs Node ≥ 22.18 or ≥ 23.6 (runs the .ts files with built-in type stripping)
python make-gif.py       # needs Pillow
```
