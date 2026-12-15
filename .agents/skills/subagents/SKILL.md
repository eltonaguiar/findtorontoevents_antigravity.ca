---
name: subagents
description: Delegate work to Pi subagents — one child, parallel/scripted workflows, async runs, resume/steer/stop, worktree isolation. Use when the operator asks for delegation or when independent sub-tasks exist.
---

# Subagents Skill — pi-subagents

Delegate work to Pi subagents after the operator requests it in the current request or through applicable project instructions. Task size, complexity, risk, tool-call count, recipe fit, or an available specialist does **not** independently authorize delegation.

## When to Use

- The operator explicitly asked you to delegate or spawn subagents
- You have 2+ independent tasks with no shared state or sequential dependencies (use `workflow: "parallel"`)
- Later steps depend on earlier results (use `workflow: true` scripted workflow)
- You need resume/steer/stop control over a long-running child
- You need worktree isolation for a feature branch

## Calls

```typescript
// One child — async by default
subagent({ agent: "worker", task: "<brief>" })

// Independent parallel children
subagent({
  workflow: "parallel",
  args: { tasks: [{ agent, task, cwd?, model?, label? }] }
})

// Scripted workflow (dependent steps, resume/steer/aggregate)
subagent({ workflow: true })   // with a ```js workflow block in this reply
subagent({ workflow: "./lane.js", args })

// Control
subagent({ action: "status", id, options: { view: "fleet" } })
subagent({ action: "resume", id, message })
subagent({ action: "steer", id, message })
subagent({ action: "stop", id })
subagent({ action: "interrupt", id })
subagent({ action: "list" })
subagent({ action: "models" })
subagent({ action: "validate", workflow: "./lane.js" })
subagent({ action: "doctor" })
```

## Workflow Scripts

Write one ```` ```js workflow ```` block in the reply and call `subagent({ workflow: true })` in the same reply.

```js workflow
const scan = await runs.run("scan", { label: "Map auth flow", agent: "scout", task: "..." });
const reviews = await runs.all([
  { key: "correctness", label: "Review auth correctness", agent: "reviewer", task: "... " + scan.output },
  { key: "tests", label: "Review auth tests", agent: "reviewer", task: "..." },
]);
return reviews.map((review) => review.output);
```

- Scripts are statement bodies with an explicit `return`, top-level `await`, and plain helpers. Nested async functions, arrows, and methods are rejected.
- Every `runs.run` / `runs.all` item needs a stable `key`. Add a short verb + behavior `label`.
- Bind files with `output: "plans/x.md"` and return `outputReference` or `artifactPaths`. Never send reports to the repo root.
- When the task ends, delete scratch briefs, scripts and reports you wrote anywhere else; keep final deliverables.

## Resuming a Retained Child

```js workflow
let child = await runs.run("fix-1", { agent: "worker", task: "..." });
child = await runs.run("fix-2", { resume: child.runId, task: "Apply these accepted findings: ..." });
return child.output;
```

- Always resume the latest returned run id; every resume returns a new one.
- Use a new stable key for every resume pass.
- `resume` excludes `agent` and `gate`; the child keeps its agent, model, and tools.
- Resume a completed child; steer a live one. Top-level `{ action: "resume" }` is detached.

## Rules

- Only delegate when the operator asked, or per project instructions — task size/complexity alone doesn't authorize it.
- One writer per cwd or worktree. Parallelize read/review/validate.
- `worktree: true` needs a clean checkout (untracked files count; `.pi/subagents/` does not). For Pi extension repos, put lane worktrees outside `~/.pi/agent/extensions`, for example `~/.pi/agent/worktrees`.
- Children do not spawn subagents unless the parent delegated fanout and their resolved `tools` include `subagent`.
- Do not pass a hard `toolBudget` or tight `usageBudget` to mutation-capable workers. The default tool budget blocks read/search tools rather than mutation tools.
- `subagent`, `subagents_enable`, `subagent_supervisor`, `contact_supervisor`, and `structured_output` are model-only calls. Codemode scripts cannot reach them through `tools.*`, `ALL_TOOLS`, or `searchTools`.
- Route workers and scouts to a fast capable tier, serious reviews to a strong tier, top reasoning only to bounded read-only critique. When neither the user nor settings name a model, omit `model` so the child inherits the parent's.

## Briefs (Every Child Starts Cold)

Each child task states: goal; repo, explicit `cwd`, and ref; authority and edit boundary; relevant files, decisions, and evidence; success criteria; validation; expected output; and when to stop or ask.

Make parallel briefs differ by seam, evidence, and decision, not just an item number.

## Model-Only Tools (call as ordinary model tool calls)

- `subagent`
- `subagents_enable`
- `subagent_supervisor`
- `contact_supervisor`
- `structured_output`

## Known Failure Modes & Mitigations (from real fleet use)

These are patterns actually observed in this worktree's chat logs (memory/2026-06-13.md, memory/2026-11-14.md):

| Failure | Evidence | Mitigation |
|---|---|---|
| **Subagent stalls** — running, zero output | 2026-11-14: "Both crypto/equity subagents STALLED (running, zero output, 2-slot cap blocked peer-review subagents)" | Never rely on >1 long subagent in a session. If a subagent produces no output after ~2 turns, re-dispatch in-thread or with a narrowed scope. |
| **2-slot cap** — only 2 subagents run concurrently | 2026-11-14: "2-slot cap blocked peer-review subagents" | Limit parallel dispatches to 2. Queue additional subagents sequentially. |
| **Provider stream error** — subagent fails mid-stream | 2026-11-14: "Both stalled subagents FAILED on provider stream error; their work was already done in-thread." | On stream error, rotate to a different provider and re-dispatch with the same narrowed brief. |
| **Time limit reached** — call times out, no output | 2026-11-14: "QA/risk review #1 FAILED (\"call reached its time limit\", no output). Re-dispatched round 2 narrowed... output ≤120 lines" | Narrow subagent scope: single file, single question, output ≤120 lines. Re-dispatch with tighter constraints rather than retrying the same broad task. |
| **Provider content-filter** — request blocked | 2026-11-14: "round1 plan-review FAILED (provider content-filter, mimo); retry on deepai/glm-5.3-flash dispatched" | On content-filter failure, retry on a different provider (not the same model family). |
| **Parameter stringification** — nested object params get stringified | 2026-11-14: "target object param gets stringified by harness — use top-level model string instead" | Pass `model` as a top-level string field in `subagent()`, not nested inside `task` or options. |
| **Liveness dead** — provider not responding | 2026-06-13: "2 spawn_subagent for parallel review fallback (liveness dead)" | Probe liveness before dispatch. Keep a fallback provider identified. If liveness is dead, spawn a fresh agent rather than retrying. |
| **Work required in-thread** — subagent fails, work redone manually | 2026-11-14: multiple entries noting subagent work was "already done in-thread" | Treat subagent dispatch as best-effort parallelism, not a dependency. Be prepared to do the work in-thread if subagents stall or fail. |

## Package Locations

- `pi-subagents`: `/home/eaguiar2015/.pi/agent/npm/node_modules/pi-subagents/`
- `pi-herdsman`: `/home/eaguiar2015/.pi/agent/npm/node_modules/pi-herdsman/` (agent definitions, Coordinator profiles, machine pairing)
