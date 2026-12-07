# LiteLLM fleet config: key-label prefix matching + dead upstream models

**Date:** 2026-12-07
**Files:** `tools/start_litellm_proxy.sh` (repo), `~/build/litellm_fleet_2026-12-07.yaml` (host config)

## What was broken

Two unrelated causes made the same symptom — `free-mode-fast` returning errors and
falling all the way through to paid tiers — even though the proxy itself was healthy.

### 1. Two provider keys were never exported

`parse_key()` matched labels with an **exact** string compare. Rotating a key renames
its label in `~/dbpasses.txt`:

| Label in the file | Label the script searched for | Result |
|---|---|---|
| `DEEPSEEK_API- ROTATED DEC 5 2026` | `DEEPSEEK_API` | no match → `DEEPSEEK_API_KEY` never exported |
| `BLUESMIND API KEY, BLUEMINDS_API_KEY` | `BLUESMIND API KEY` | no match → key never exported |

So `deepseek/deepseek-chat` and every `bluesmind` entry ran with no credential. The
DeepSeek key itself was fine when tested directly (`/v1/models` → 200).

**Fix:** `parse_key()` now does two passes — exact label first, then **prefix** match.
Exact-first keeps `GROK:` and `GROK_SUPER` distinct; prefix covers rotation suffixes
and comma-separated alias labels.

### 2. Three upstream models had been retired

Checked against each provider's live `/v1/models` + a 1-token completion:

| Config entry | Upstream reality | Replaced with |
|---|---|---|
| `groq/llama-3.1-8b-instant` (7 entries) | not in the Groq catalogue (HTTP 404) | `groq/openai/gpt-oss-20b` (200 OK) |
| `cerebras/llama3.1-8b` and `cerebras/qwen-3.8-27b` | account returns **402 payment required** on every model | entries removed (2 blocks) |
| `nvidia_nim/meta/llama-3.1-8b-instruct` (5 entries) | not in the NVIDIA catalogue | `nvidia_nim/nvidia/nemotron-3.5-lightning-30b-a3b` (200 OK) |

The Cerebras account has no free quota left, so keeping the entries only guaranteed
one failed attempt before every fallback. They were deleted rather than reordered.

`deepseek/deepseek-chat` needs no model change — upstream still accepts that id
(it now serves `deepseek-flash`) once the key is actually exported.

## Verification

| Check | Result |
|---|---|
| `keys loaded` in `/tmp/litellm_proxy.log` | 32 / 51 → **39 / 51** |
| `DEEPSEEK_API_KEY` in the litellm process env | present (len 35) |
| `BLUESMIND_API_KEY` in the litellm process env | present (len 51) |
| `POST :4000/v1/chat/completions model=free-mode-fast` ×3 | `OK`, `OK`, `OK` — 0.37 s / 0.28 s / 0.16 s |
| Dead references left in the config | `grep -c 'llama-3.1-8b-instant|cerebras/'` → 0 |
| Unit after restart | `active`, liveliness 200 in 5 s |

## Still broken upstream (not fixable in config)

- **Bluesmind key is 401** — `GET https://api.bluesminds.com/v1/models` → 401 with the
  file's key. The env var is now exported, but the credential is dead; every
  `bluesmind` entry (`paid-mode-fast`, `paid-mode-large`, …) will fail until it is
  rotated. Not removed, because those are paid tiers and reordering them changes
  spend behaviour.
- Groq's free catalogue no longer contains any Llama 3.x model.

## Notes

- The config lives outside the repo; a pre-edit copy is at
  `/tmp/litellm_fleet_2026-12-07.yaml.bak`.
- After editing the config the unit must be restarted (`systemctl --user restart litellm-4000`);
  LiteLLM reads it only at boot.
