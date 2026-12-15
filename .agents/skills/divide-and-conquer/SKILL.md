---
name: divide-and-conquer
aliases: ["subagents-with-capacity", "subagents-capacity"]
description: Dispatch Pi subagents with pre-flight provider-capacity checks — probe model liveness/quota/rate limits before assignment, route agents to live models, record assignments, and handle expiring/trial keys. Use before any multi-agent batch. Alias of subagents-with-capacity.
---

# Divide and Conquer — pre-checked subagent dispatch

This skill combines `pi-subagents` dispatch with `provider-capacity` pre-flight checks. Never dispatch a batch of subagents without first confirming the models they'll run on are live, routed, and have quota.

**Aliases:** `subagents-with-capacity`, `subagents-capacity` (all refer to this same skill).

## When to Use

- Before dispatching 2+ subagents in a batch
- When a provider has hit rate limits or quota errors
- When asked "which keys/models are we using" before starting work
- When you need to route different agent roles to different providers (diversify blind spots)
- When trial/expiring keys might be in play

## Phase 1 — Provider Capacity Pre-Flight (do this first)

### 1. Find the live proxy and its config

```bash
# locate the proxy
ss -ltnp 2>/dev/null | grep -E ':4000|:8000'
# read its actual config argument (authoritative)
tr '\0' '\n' < /proc/<PID>/cmdline | grep -A1 -- '--config'
```

Expected: a litellm process on `:4000` with `--config <path>`. Use that path.

### 2. Enumerate key names (never values)

```bash
cd ~   # dbpasses.txt commonly lives in the home dir
grep -oE '\b[A-Z0-9_]{4,}(API_KEY|_KEY|_TOKEN|_ROUTER|ROUTER_KEY)\b' dbpasses.txt \
  | sort -u

# verify presence without exposure
for n in $(grep -oE '\b[A-Z0-9_]{4,}(API_KEY|_KEY|_TOKEN)\b' dbpasses.txt | sort -u); do
  if grep -qE "^\s*(export\s+)?$n\s*=" dbpasses.txt; then echo "$n=set"; else echo "$n=missing"; fi
done
```

**Never print a secret value.** Print `NAME=set` / `NAME=missing`, never the value.

### 3. Get the authoritative routed model list (ground truth)

```bash
curl -s http://127.0.0.1:4000/v1/models \
  | python -c "import sys,json;print('\n'.join(sorted(m['id'] for m in json.load(sys.stdin)['data'])))"
```

Anything in config but absent here is **unrouted** — do not assign agents to it.

### 4. Probe liveness, latency, and rate limits

**The only valid liveness test is a minimal chat completion** (`max_tokens: 4`). `GET /v1/models` proves the endpoint is reachable, not that tokens can be generated.

```bash
probe() {
  local m="$1"
  local t0=$(date +%s%3N)
  local out
  out=$(timeout 45 curl -s -X POST http://127.0.0.1:4000/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"reply OK\"}],\"max_tokens\":4}")
  local ms=$(( $(date +%s%3N) - t0 ))
  if echo "$out" | grep -q '"content"'; then
    printf '%-34s LIVE   %5sms\n' "$m" "$ms"
  else
    printf '%-34s FAIL   %s\n' "$m" "$(echo "$out" | head -c 120)"
  fi
}
```

Check rate-limit headers:

```bash
curl -s -D - -o /dev/null -X POST http://127.0.0.1:4000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"'"$m"'","messages":[{"role":"user","content":"hi"}],"max_tokens":4}' \
  | grep -iE 'x-ratelimit|retry-after|ratelimit'
```

### 5. Failure taxonomy — read the error, don't retry blindly

| Symptom | Meaning | Action |
|---|---|---|
| `Invalid model name passed in` | group not routed | pick a routed group; do not retry |
| `401` / `invalid_api_key` | key dead or revoked | rotate provider now |
| `429` / `rate_limit` | provider throttling | back off, then rotate |
| `403` + credit/spend message | account-level limit (team-wide) | exclude group; retry after reset date |
| `403` + `Key limit exceeded` | per-key cap | another key may work; otherwise exclude |
| `402` / `insufficient_quota` | credits exhausted | rotate; do not retry |
| `403` + `error code: 1010` | browser-integrity challenge, not auth | record `UNKNOWN`, route around |
| `404` + "model not found" | model id wrong | list `/v1/models` and use real id |
| timeout / no response | provider slow or unreachable | one retry, then rotate |
| empty content, no error | model responded with nothing | treat as failure |

### 6. Beyond the proxy — aggregator fallbacks

| endpoint | auth | models | verified |
|---|---|---|---|
| `http://192.168.2.32:31415/v1` | `freellmapi-f...` key | ~740 | claude-haiku-4-5 590ms |
| `https://g4f.space/v1` | `g4f_u_...` key | ~153 | works, server-scoped ids only |

Both speak OpenAI chat-completions shape. Use freellm as highest-value fallback — it exposes Anthropic, Gemini, GLM, Qwen max that the proxy may not route.

---

## Phase 2 — Assign Providers to Agents

Rules that prevent a single-point-of-failure swarm:

1. **One provider per distinct role family, not per agent.** Authors, verifiers, synthesizers should not share a provider — a shared blind spot is invisible from inside.
2. **Spread bulk traffic onto free/cloud groups.** Reserve paid/single-key groups for coordinator and judgement calls.
3. **Switch only `waiting` members.** A mid-turn worker cannot be reassigned; wait for `status` to show `waiting`.
4. **Prefer a genuinely different architecture for adversarial review.** Same-family verification shares blind spots. A diffusion model or different vendor is worth more than a second run of the same model.
5. **Record the assignment** so a later reader can tell which model produced which artefact.

**Context windows are NOT uniform.** Before moving a worker holding a long conversation:
- Groq gpt-oss-20b: 131k
- Inception Mercury 2: 128k
- A worker that read a few large files + posted a dozen messages is ~100k tokens
- **Prefer rotating fresh agents over moving tired ones.** Kill and re-add with a short brief rather than switching model mid-conversation.

---

## Phase 3 — Dispatch Subagents

Only dispatch after Phase 1 confirms live models and Phase 2 assigns them.

```typescript
// One child — async by default, with assigned model
// IMPORTANT: pass `model` as a TOP-LEVEL string field, not nested inside `task` or options.
// Observed failure: "target object param gets stringified by harness — use top-level model string instead"
subagent({ agent: "worker", task: "<brief>", model: "<assigned-live-model>" })

// Independent parallel children, each with its own model
// Limit parallel dispatches to 2 — a 2-slot cap has been observed to block additional subagents.
subagent({
  workflow: "parallel",
  args: { tasks: [
    { agent: "worker", task: "...", model: "model-a", label: "task-a" },
    { agent: "reviewer", task: "...", model: "model-b", label: "task-b" },
  ]}
})

// Scripted workflow (dependent steps)
subagent({ workflow: true })   // with a ```js workflow block in this reply
```

### Briefs (Every Child Starts Cold)

Each child task states: goal; repo, explicit `cwd`, and ref; authority and edit boundary; relevant files, decisions, and evidence; success criteria; validation; expected output; and when to stop or ask.

Make parallel briefs differ by seam, evidence, and decision, not just an item number.

### Model-Only Tools (call as ordinary model tool calls)

- `subagent`
- `subagents_enable`
- `subagent_supervisor`
- `contact_supervisor`
- `structured_output`

---

## Phase 4 — Record Assignment

```
provider   group                     model           status  latency  role       notes
DeepSeek   deepseek-chat-direct      deepseek-chat   LIVE    900ms    author     coordinator only
Inception  mercury-direct            mercury         LIVE    1.4s     reviewer   trial, expires ~Dec 31
NVIDIA     ULTRA_FREE_NVIDIA         nemotron        LIVE    700ms    synth      free/cloud
Google     OLLAMA_CLOUD_GEMMA4_31B   gemma4          LIVE    1.8s     verifier   free/cloud
```

Never publish key fragments (`first5...last5`). Publish `sha256(key)[:12]` + length + provider family only.

---

## Phase 5 — Expiring / Trial Keys

- Assign trial keys to work that can be redone (drafts, exploration), not load-bearing tasks.
- Record the expiry next to the assignment.
- On any auth failure, 401/403, or `invalid_api_key`, rotate immediately — do not retry.
- Re-probe at the start of each session.

---

## Known Failure Modes & Mitigations (from real fleet use)

These are patterns actually observed in this worktree's chat logs (memory/2026-06-13.md, memory/2026-11-14.md). Harden against all of them.

| Failure | Evidence | Mitigation |
|---|---|---|
| **Subagent stalls** — running, zero output | 2026-11-14: "Both crypto/equity subagents STALLED (running, zero output, 2-slot cap blocked peer-review subagents)" | Never rely on >1 long subagent in a session. If a subagent produces no output after ~2 turns, re-dispatch in-thread or with a narrowed scope. |
| **2-slot cap** — only 2 subagents run concurrently, others blocked | 2026-11-14: "2-slot cap blocked peer-review subagents" | Limit parallel dispatches to 2. Queue additional subagents sequentially. |
| **Provider stream error** — subagent fails mid-stream | 2026-11-14: "Both stalled subagents FAILED on provider stream error; their work was already done in-thread." | Pre-check provider liveness (Phase 1). On stream error, rotate to a different provider and re-dispatch with the same narrowed brief. |
| **Time limit reached** — call times out, no output | 2026-11-14: 'QA/risk review #1 FAILED ("call reached its time limit", no output). Re-dispatched round 2 narrowed to risk-math independent recompute + applied-edit spot-check, output ≤120 lines' | Narrow subagent scope: single file, single question, output ≤120 lines. Re-dispatch with tighter constraints rather than retrying the same broad task. |
| **Provider content-filter** — request blocked by filter | 2026-11-14: "Subagents: round1 plan-review FAILED (provider content-filter, mimo); retry on deepai/glm-5.3-flash dispatched" | On content-filter failure, retry on a different provider (not the same model family). Record which provider blocked what. |
| **Parameter stringification** — harness stringifies nested object params | 2026-11-14: "(target object param gets stringified by harness — use top-level model string instead)" | When calling `subagent()`, pass `model` as a top-level string field, not nested inside a `task` object or options. Do not pass complex nested objects as parameters. |
| **Liveness dead** — provider not responding | 2026-06-13: "2 spawn_subagent for parallel review fallback (liveness dead)" | Always probe liveness before dispatch (Phase 1). Keep a fallback provider identified. If liveness is dead, spawn a fresh agent rather than retrying. |
| **Work required in-thread** — subagent fails, work redone manually | 2026-11-14: multiple entries noting subagent work was "already done in-thread" | Treat subagent dispatch as a best-effort parallelism optimization, not a dependency. Be prepared to do the work in-thread if subagents stall or fail. |

---

## Package Locations

- `pi-subagents`: `/home/eaguiar2015/.pi/agent/npm/node_modules/pi-subagents/`
- `provider-capacity`: `/home/eaguiar2015/.agents/skills/provider-capacity/SKILL.md`
- COMS client: `/home/eaguiar2015/.local/bin/COMS` (for broadcasting assignment results to fleet)

---

## Quick Pre-Flight Checklist

Before dispatching any subagent batch:

- [ ] Found live proxy and read its `--config` from `/proc/<pid>/cmdline`
- [ ] Enumerated key names (set/missing only, no values printed)
- [ ] Got routed model list from `GET /v1/models`
- [ ] Probed each candidate model with minimal chat completion (`max_tokens: 4`)
- [ ] Checked rate-limit headers on each model
- [ ] Assigned distinct providers to distinct role families
- [ ] Recorded assignments (model → role → agent)
- [ ] Checked for trial/expiring keys and noted expiry
- [ ] Identified aggregator fallback endpoints
