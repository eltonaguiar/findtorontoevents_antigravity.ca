# 2026-11-04 — `true-free-tools` group, retired Gemini IDs, launcher bug, config corruption

LiteLLM proxy (`:4000`, `litellm_config.yaml`). Four separate defects surfaced while
adding a genuinely-free, tool-capable model group. The proxy was down for roughly
20 minutes during diagnosis; all four are fixed and the proxy is verified serving.

## 1. New group: `true-free-tools`

Requested: a "free" alias that actually costs nothing and works as the model setting
in an agentic browser.

`free-mode-tools` already existed but did not meet that. It contains **no local
deployments**, and its router entry escalates:

```yaml
- free-mode-tools:   ["paid-mode-fast", "paid-mode", "free-mode-fast"]
```

so a failure silently bills a cloud model. Its members are also not all free — a
`gemini-3.1-flash-lite` deployment inside `free-mode` was measured billing
`$3.5e-06` per call, and `free-mode` billed `$2.25e-06` again during this session.
An alias named "free" is not evidence of zero cost.

`true-free-tools` is local-only, so there is nothing to bill:

| Deployment | Endpoint | Tool calls verified |
|---|---|---|
| `hosted_vllm/Qwen/Qwen2.5-14B-Instruct` | `http://localhost:8000/v1` | PASS |
| `ollama_chat/qwen2.5:14b` | `http://localhost:11434` | PASS |
| `ollama_chat/qwen3:30b-a3b` | `http://localhost:11434` | PASS |

**It deliberately has no `fallbacks` entry.** If all three locals are down the
request errors instead of quietly escalating to a paid model. That is the whole
point of the group.

Verification — 3 calls, `tools=` payload with a `navigate` function:

```
1: 200 base=http://localhost:8000/v1  cost=$0  tool_calls=1 finish=tool_calls
2: 200 base=http://localhost:11434    cost=$0  tool_calls=1 finish=tool_calls
3: 200 base=http://localhost:11434    cost=$0  tool_calls=1 finish=tool_calls
```

**Token-budget caveat (measured, not assumed):** `qwen3:30b-a3b` is a thinking
model whose reasoning trace shares the completion budget. At `max_tokens=300` it
returned `finish_reason=length` with empty content and no tool call (2 of 5 calls
in an earlier run). At `max_tokens=1024` and `2048` it returned proper
`tool_calls` in 4/4 attempts. Callers must pass **≥1024** tokens.

## 2. Retired Gemini model IDs → 404

Reported error:

```
litellm.NotFoundError: Vertex_ai_betaException - 404
"This model models/gemini-2.0-flash is no longer available.
 Please update your code to use models/gemini-3.8-flash"
```

It surfaced on `paid-mode` because that group's fallback chain reaches
`free-mode-large`, which still listed the retired IDs. Confirmed against the
account's live catalog (`GET /v1beta/models`): `gemini-2.0-flash` and
`gemini-2.0-flash-lite` are **absent entirely** — not rate-limited, retired.

Replaced all 6 occurrences (3 in `free-mode`, 2 in `free-mode-large`, 1 in
`hybrid-model-large`):

- `gemini/gemini-2.0-flash` → `gemini/gemini-3.8-flash`
- `gemini/gemini-2.0-flash-lite` → `gemini/gemini-3.1-flash-lite`
  (there is no non-TTS `gemini-3.8-flash-lite`; only `-tts` variants exist)

Verified: `grep -c 'gemini-2\.0-flash'` returns 0; `free-mode` and `paid-mode`
both return 200 against live Gemini endpoints afterwards.

## 3. Launcher aborted on start: `${!v:-}`

`tools/start_litellm_proxy.sh` line 273, in the "keys loaded" pre-flight:

```bash
if [[ -n "${!v:-}" ]]; then loaded=$((loaded+1)); fi
```

Bash rejects indirect expansion combined with a default value — the script died
with `invalid variable name` and the proxy never started. This had been latent
since the proxy was last started on Oct 11: the script exits early when a proxy
is already healthy, so the broken line was never executed.

Fixed with the `-v` test, which is `set -u` safe:

```bash
if [[ -v $v ]]; then loaded=$((loaded+1)); fi
```

Verified: `bash -n` clean, and the launcher now prints `keys loaded: 39 / 51`
and starts the server.

## 4. Config file corrupted by a scrubber: literal `[REDACTED]` text

`litellm_config.yaml` in the working tree had **7 lines overwritten with the
literal string `[REDACTED]`**, replacing real env-var names and two URLs, e.g.:

```yaml
# intended:
api_key: os.environ/XIAOMI_MIMO_TOKEN_PLAN, api_base: https://token-plan-sgp.xiaomimimo.com/v1
# what was on disk:
api_key: os.environ/[REDACTED],                api_base: https:[REDACTED]
```

That is a YAML syntax error (`https:[` opens a flow sequence), so the proxy could
not parse its config at all. A secret-scrubbing tool appears to have rewritten the
file in place. The corrupt copy is preserved at
`/tmp/litellm_config.CORRUPT.evidence.yaml`, and `litellm_config.yaml.bak.20261104T045600Z`
is also corrupt for the same reason — do not use it to restore.

Restored the file from git HEAD (intact, `grep -c REDACTED` = 0, YAML parses,
128 entries), then re-applied the `true-free-tools` block and the Gemini fixes.

**Anyone editing this file: check `grep -c REDACTED litellm_config.yaml` before a
restart.** A scrubber that rewrites secrets in place breaks YAML silently.

### 4b. Same scrubber damaged the launcher script too

Found while reviewing the diff before committing: `tools/start_litellm_proxy.sh`
had **19 lines** rewritten with literal `[REDACTED]`, including `parse_key` labels
and env-var names:

```bash
parse_key "[REDACTED]"  COHERE_API_KEY        # was: "COHERE_TRIAL_API_KEY"
parse_key "[REDACTED]"  OPENROUTER_API_KEY    # was: "OPEN ROUTER API KEY"
... [REDACTED] ANTHROPIC_API_KEY ...          # was: OLLAMA_CLOUD_KEY in the key loop
```

This fails *silently*, which is worse than the YAML break. `parse_key` with a
label of `[REDACTED]` simply never matches a line in `dbpasses.txt`, so those
evars stay empty, the loop's `[[ -v $v ]]` counts them as not-set, and the proxy
starts "successfully" while ~13 providers (Cohere, HuggingFace, OpenRouter,
Ollama Cloud, Xiaomi MiMo, Moonshot ×2, Qwen, LLM7, Inception, Kilocode,
Opencode, Bluesminds) have no credentials. Requests to those deployments then
fail with auth errors that look like provider problems.

Restored from `git checkout HEAD -- tools/start_litellm_proxy.sh` and re-applied
only the `${!v:-}` fix above. Corrupt copy kept at
`/tmp/start_litellm_proxy.CORRUPT.evidence.sh`.

**Pre-commit checklist for this pair of files:**

```bash
grep -c '\[REDACTED\]' litellm_config.yaml tools/start_litellm_proxy.sh   # both 0
bash -n tools/start_litellm_proxy.sh
python3 -c "import yaml;yaml.safe_load(open('litellm_config.yaml'))"
```

## Operational notes learned the hard way

- **`/model/new` cannot add groups here.** It returns 500 `No DB Connected` — the
  proxy runs stateless. Changing `model_list` requires a restart.
- **Do not background the proxy inside a sync tool call.** It dies with the
  shell's process group. Use `setsid nohup ... &` so it is detached.
- **`pkill -f 'litellm --config'` matches its own invoking shell** when that
  string appears in the command line, which killed the shell mid-restart and made
  the next launch print "already running" while nothing listened on :4000. Kill by
  PID instead.
- **`/health` is not a liveness probe here.** It probes all 51 providers and can
  take longer than 60s, returning timeouts while the server is perfectly healthy.
  Use `GET /v1/models` (returns in ms) to check liveness.
- **Restarting drops runtime-added deployments.** The previously running process
  served `ollama_chat/qwen2.5:7b`, `gpt-oss:*-cloud` and local vLLM inside
  `free-mode`; those were never in the file, so `free-mode` is now cloud-only.
  Use `true-free-tools` for local traffic.

## Client settings (BrowserOS and any OpenAI-SDK client)

```
Base URL:   http://192.168.2.52:4000/v1      (LAN; localhost:4000/v1 on this box)
Model:      true-free-tools
API key:    any non-empty string
max_tokens: >= 1024
```
