# Harden subagent skills from observed fleet failures (2026-12-15)

## What was broken

Pi agents were struggling with divide-and-conquer delegation. Review of chat logs in `memory/` revealed concrete failure modes:

- **Subagents stall**: `memory/2026-11-14.md` — "Both crypto/equity subagents STALLED (running, zero output, 2-slot cap blocked peer-review subagents)"
- **Provider stream errors**: same file — subagents FAILED mid-stream; work had to be redone in-thread
- **Time limit reached**: QA/risk review #1 FAILED ("call reached its time limit", no output); re-dispatched round 2 narrowed to output ≤120 lines
- **Content-filter blocks**: plan-review FAILED (provider content-filter, mimo); retried on deepai/glm-5.3-flash
- **Parameter stringification**: "target object param gets stringified by harness — use top-level model string instead"
- **Liveness dead**: `memory/2026-06-13.md` — spawn_subagent fallback needed when liveness is dead
- **2-slot cap**: only 2 subagents run concurrently; additional dispatches blocked

## What changed

Two skill files were hardened with a "Known Failure Modes & Mitigations" table:

- `.agents/skills/divide-and-conquer/SKILL.md` — added failure-modes table + `model` as top-level string warning in dispatch code comments + 2-slot cap comment
- `.agents/skills/subagents/SKILL.md` — added same failure-modes table under "Known Failure Modes & Mitigations"

Each failure row documents: the failure mode, the observed evidence (file + quote), and the concrete mitigation.

## How verified

- Read both skill files after edits to confirm the failure-modes table renders correctly
- Confirmed `grep -c "Known Failure Modes"` returns 1 in each file
- No runtime tests applicable — these are documentation/skill files, not executable code

No code was committed or pushed; all changes are in the working tree on branch `harden-subagent-skills`.