# LiteLLM model-health fixes — 2026-11-29

## Context
Two LiteLLM proxies run on gx10-c9b9: `litellm-4000.service` (:4000, repo config
`litellm_config.yaml`) and `freellm-proxy.service` (:4001, `~/freellm/litellm_config.yaml`,
generated to `litellm_config.runtime.yaml` on each start).

A per-model probe (real chat completion, prompt `17*23`) of every advertised model found
failures on both proxies. This doc records the root causes and fixes.

## Root causes and fixes

### 1. Port-collision guard blocked litellm-4000 startup
- **Broken:** `tools/start_litellm_proxy.sh` used `pgrep -f "litellm --config"`, which matched
  the *other* Litellm process (freellm on :4001). litellm-4000 then printed
  "litellm process already running; skipping restart" and exited `status=0`, leaving :4000 dead.
- **Fix:** guard now matches `pgrep -f "litellm.*--port $PORT\b"`, so it only trips on the same
  port.

### 2. Retired Ollama model re-advertised every boot
- **Broken:** `ULTRA_PAID_OLLAMA_LOKER_V2_1_CLD_CDR_480B` (`artiku348/loker.v2.1-cld-cdr-480b`)
  returns `410 Gone` ("qwen3-coder:480b was retired on July 15, 2026"). It is a <100 MB stub, so
  `tools/sync_ollama_cloud_models.py` classified it as a cloud model and re-added it to the
  config block on every `ExecStartPre`, undoing manual removal.
- **Fix:** added an env-overridable `OLLAMA_CLOUD_EXCLUDE` (default `artiku348/loker.v2.1-cld-cdr-480b`)
  to `sync_ollama_cloud_models.py`; matching cloud stubs are skipped. Verified `--dry-run` now
  lists only `gemma4:31b-cloud` and `minimax-m3:cloud`.

### 3. vLLM alias wrong (404)
- **Broken:** `ULTRA_FREE_LOCAL_MULTI` and `ULTRA_FREE_TOOLS` pointed at `hosted_vllm/qwen3-8b`,
  but the server on :8000 only serves `Qwen3.6-35B-A3B-NVFP4` → `404 model does not exist`.
- **Fix:** `~/freellm/litellm_config.yaml` now uses `hosted_vllm/Qwen3.6-35B-A3B-NVFP4`.

### 4. Dead OpenRouter free ids (404)
- **Broken:** `cohere/north-mini-code:free` ("no provider serves this model anymore") and
  `recursive/flint-v1.0:free` were referenced across ZZZ/ULTRA_FREE_CLOUD(_FAST/_TOOLS).
- **Fix:** replaced with currently-listed free ids `nvidia/nemotron-3.5-lightning:free` and
  `liquid/lfm-3-1.7b:free` in `~/freellm/litellm_config.yaml`.

### 5. opencode provider removed
- opencode forces its own gateway (401 `api_key_expired`); user directive to drop it.
- **Fix:** removed `opencode` from the `--providers` default in
  `~/freellm/tools/litellm_dynamic_models.py`.

### 6. Embedding model exposed as chat (500)
- **Broken:** `ULTRA_FREE_LOCAL_EMBED` (`ollama/nomic-embed-text`, `mode: embedding`) was routed
  as chat and always failed.
- **Fix:** removed the entry from `~/freellm/litellm_config.yaml`.

### 7. `free-mode-tools` hung >60 s
- **Root cause (subagent):** one backend, `meganova Mistral-Small-3.2-24B-Instruct-2506`, never
  returns (connect ok, no body). With `request_timeout: 90` + `num_retries: 2`, any request
  shuffled onto it stalls for the full window. Two more backends were dead-but-fast:
  `z.ai glm-4.5-flash` (401 — `ZAI_API_KEY` absent from service env) and
  `openrouter google/gemma-4-31b-it:free` (429 upstream).
- **Fix (both repo + freellm configs):** dropped meganova / z.ai / gemma-429; added
  `groq/qwen/qwen3.8-27b` (verified content at a 30-token budget in ~0.2 s). Remaining:
  groq gpt-oss-20b (x2 keys) + cloudflare gpt-oss-20b.

### 8. `free-mode-large` returned 503
- **Root cause (subagent):** `gemma-4-31b-it` is `503 UNAVAILABLE` on all three Gemini keys
  (5/5 tries); `gemma-4-26b-a4b-it` 503 on 2/3 keys. Group had no `fallbacks` entry, so a bad
  pick surfaced as group 503. Every `gemini-3.x` id in the group works.
- **Fix:** removed both gemma backends from `free-mode-large`; added
  `free-mode-large: [ULTRA_FREE_GEMINI]` fallback.

### 9. `ULTRA_FREE_LOCAL_2ROTATE` returned reasoning-only (`finish=length`)
- **Root cause (subagent):** Ollama emits `thinking` first; with a small `max_tokens`→`num_predict`
  the budget is consumed by thinking, so `content` is empty and `finish_reason=length`. LiteLLM
  extraction is fine; it is purely budget-vs-thinking.
- **Fix:** `reasoning_effort: none` on both `ULTRA_FREE_LOCAL_2ROTATE` deployments (maps to
  `think:false` in LiteLLM 1.86.0, so content starts immediately).

### 10. Dead-id hardening
- `tools/litellm_dynamic_models.py`: added `DEAD_FREE_ID_MARKERS` (`recursive/flint-v1.0:free`,
  `cohere/north-mini-code:free`) checked in both catalog `_accept()` and `with_cache()` (cache
  entries store the id under `litellm_params.model`, so `_entry_model_id()` handles both shapes).

## Re-verification (targeted, 3 attempts each)
- `:4000 free-mode-tools` — FIXED (200/`391`/stop ×3, 0.11–0.32 s).
- `:4001 free-mode-tools` — FIXED (200/`391`/stop ×3, 0.72–0.92 s).
- `:4001 paid-mode-fast` — FIXED (200/`391`/stop ×3, 0.59–0.78 s).
- `:4001 ULTRA_FREE_GEMINI` — success ×3, but attempt 1 took 53.8 s (Gemini cold call,
  under the 90 s cap). Upstream latency flake, not a config defect; watch for >60 s trend.
- Model lists: `:4000` = 19 (no LOKER), `:4001` = 38 (no opencode). ✅

## Local-model benchmarking
See the benchmark section appended after the local inventory run (Ollama local + `-cloud`
tags, vLLM `Qwen3.6-35B-A3B-NVFP4`, Kilo Desktop :56849, LM Studio :1234) with tok/s and
coding/tool/agentic viability.

## 11. Honest naming for Ollama-cloud aliases on :4000
- **Problem:** the only "local-looking" entries on `:4000` were the auto-synced Ollama **cloud**
  aliases named `ULTRA_PAID_OLLAMA_*` (misleading: they are cloud/remote, not local weights, and
  not paid).
- **Fix:** `tools/sync_ollama_cloud_models.py` `ALIAS_PREFIX` -> `OLLAMA_CLOUD_`, and `alias_for()`
  strips a redundant trailing `_CLOUD`. Result: `OLLAMA_CLOUD_GEMMA4_31B`, `OLLAMA_CLOUD_MINIMAX_M3`.
- **Consumers updated (with `.bak-renamellm-*` backups):**
  - `~/.config/Antigravity/User/chatLanguageModels.json` (JSON re-validated)
  - `~/.config/kilo/kilo.jsonc`
  - `~/.config/agy-litellm/env` (also dropped dead `..._LOKER_...`)
- **Zoo Code:** no Zoo Code config exists on this box (only an old `Code/renderer.log` mention);
  nothing to update.
- **Verified:** `:4000` lists both `OLLAMA_CLOUD_*` names, zero `ULTRA_PAID_OLLAMA_*`, both answer
  `391`. `:4000` remains cloud-only (no local-weight models).

### 11a. Zoo Code (Windows) DOES use :4000 — verified (corrects an earlier wrong claim)
- Zoo Code's user config is on the Windows client. It lives in **`state.vscdb` (SQLite)** under key
  `ZooCodeOrganization.zoo-code` (NOT in `settings.json`, which is why a plain settings grep missed it).
  Verified via `ssh win081g9oh`, copying the DB and reading it with sqlite3.
- Profiles (apiProvider `openai`, base URL `http://localhost:4000/v1`):
  - **`ELTONSVLLM_SERVER`** → `modelId: paid-mode`
  - **`ELTONSVLLM_SERVERFREE`** → `modelId: ULTRA_FREE_CLOUD_LARGE`
- **Roo Code** (same DB, key `RooVeterinaryInc.roo-cline`) also has `ELTONSVLLM_SERVER` → `free-mode`
  and `ELTONSVLLM_SERVERFREE` → `free-mode-fast`, same `:4000/v1` base.
- **Rename impact: none.** No profile references `ULTRA_PAID_OLLAMA_*` (0 occurrences). All targets
  (`paid-mode`, `ULTRA_FREE_CLOUD_LARGE`, `free-mode`, `free-mode-fast`) are still present on `:4000`.
  (`OLLAMA_CLOUD_` appears only as the env-var `OLLAMA_CLOUD_KEY` in text, not a model id.)
- `customModes: []`, `mcpServers: {}`; cache holds only openrouter/nanogpt/vercel/io-intelligence snapshots.
- Conclusion: Zoo/Roo route to our `:4000` proxy via `ELTONSVLLM_SERVER[FREE]`, but the `OLLAMA_CLOUD_*`
  alias rename does not affect them.

### 11b. Exact Zoo Code profile storage (confirmed) — casing & paths matter
- Profiles live in `state.vscdb` → `ItemTable` → key **`ZooCodeOrganization.zoo-code`** →
  `listApiConfigMeta` (18 entries). Confirmed:
  - `[15]` `{"name":"ELTONSVLLM_SERVER","id":"pbq5n6pbmd9","apiProvider":"openai","modelId":"paid-mode"}`
  - `[16]` `{"name":"ELTONSVLLM_SERVERFREE","id":"if3ckb4unw","apiProvider":"openai","modelId":"ULTRA_FREE_CLOUD_LARGE"}`
- **Casing trap (two different strings):**
  - SQLite **key** is PascalCase, case-sensitive: `ZooCodeOrganization.zoo-code`.
    `WHERE key = 'zoocodeorganization.zoo-code'` returns nothing.
  - On-disk storage **folder** is lowercase: `…/globalStorage/zoocodeorganization.zoo-code/`.
- **Paths (Remote-SSH split):**
  - Windows client (authoritative): `%APPDATA%\Code\User\globalStorage\state.vscdb` (~21 MB here).
  - Linux server (Remote-SSH data root): `~/.vscode-server/data/User/globalStorage/state.vscdb`
    (~56 KB here). **Not** `~/.config/Code/User/globalStorage/state.vscdb` (that also exists here,
    ~5 MB, but belongs to a separate/local Code profile — editing it silently does nothing for TVS).
- The profile *meta* carries no base URL; the endpoint (`http://localhost:4000/v1`) is in the full
  provider config, and **API keys are NOT in `state.vscdb`** — they go through VS Code **SecretStorage**
  (Windows Credential Manager / macOS Keychain / Linux Secret Service). Per-machine: copying a profile
  to another machine moves the profile but not the key — re-enter it there.
- Both profiles are `apiProvider: openai` and differ **only by `modelId`** (`paid-mode` vs
  `ULTRA_FREE_CLOUD_LARGE`); routing is decided solely by the active profile. `profileThresholds: {}`.
- **Security:** Zoo Code's Settings Management export (`roo-code-settings.json`, default `~/Documents`)
  writes profiles **and** API keys in cleartext — treat it like a password file.
- Impact of the `OLLAMA_CLOUD_*` rename on these profiles: **none** (they target `paid-mode` /
  `ULTRA_FREE_CLOUD_LARGE`, both still present on `:4000`).
