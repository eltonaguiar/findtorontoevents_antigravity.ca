# Local AI: what is loaded, what is available, and how to call it (2026-12-09, gx10-c9b9)

Measured live on this host at 03:30Z. Every port and model name below was read
from a running process, a listening socket, or an endpoint response — not from
memory.

## 1. Loaded right now (4 resident processes + 1 proxy)

| What | PID / bind | Provider URL | Model name to pass | Notes |
|---|---|---|---|---|
| llama.cpp server #1 | 3284 · `127.0.0.1:8081` | `http://127.0.0.1:8081/v1` | `/home/eaguiar2015/build/gguf/qwen3-4b-instruct-q4km.gguf` | up 1d09h; draft model `build/gguf/qwen3-0.6b.gguf` |
| llama.cpp server #2 | 177216 · `127.0.0.1:8082` | `http://127.0.0.1:8082/v1` | `/home/eaguiar2015/build/gguf/qt/qwen3-4b-q4_k_m.gguf` | `-c 4096 -ngl 99`, speculative `draft-simple` |
| Ollama | `*:11434` | `http://127.0.0.1:11434` (native `/api/*`) or `/v1` | `granite4:micro` (currently hot) | 2.99 GB in VRAM, 16384 ctx |
| LiteLLM proxy | 1696311 · `0.0.0.0:4000` | `http://localhost:4000/v1` | 37 model groups (see §4) | requires an API key — bare call returns `401 Authentication Error`; `/health/readiness` = healthy |
| openshell-gateway | 4559 · `127.0.0.1:8080` + `172.18.0.1:8080` | — | — | not an LLM endpoint |

Note on `curl` to llama.cpp: it reports its model id as the **full gguf path**
(`{"models":[{"name":"/home/eaguiar2015/build/gguf/..."}]}`). The `model` field is
ignored by llama-server, so any string works; the path is what it echoes back.

Ollama "loaded" is transient — it unloads after `keep_alive`. Currently resident:
`granite4:micro` (expires 03:30:34Z). Ask `GET /api/ps` for the live answer.

## 2. Available on Linux (not loaded)

**`~/strata-models/` — 78G, one model left:**

| File | Size | Note |
|---|---|---|
| `IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-0000{1,2}-of-00002.gguf` | 52G + 27G | the kept local quant of Qwen3.8-Flash-Next |

Moved to Windows this session (verified, then deleted locally): `Swift_IQ2_XS`
(65G), `Gyro_S` (55G), `Qwen4-Ultra` (48G).

**`/usr/share/ollama` — 93G, 19 models** (was 132G / 23 models before the 2026-12-09 prune below):

| Model | Size | Verdict |
|---|---|---|
| `qwen3.5:35b-a3b` | 23G | **best all-rounder** — 76.4 tok/s, 12/14 coding, tools PASS, 262k ctx, ~25.3 GiB resident (bench `.bench_scratch/README.md`) |
| `qwen3-coder:30b-top6` | 18G | the coder; plain `qwen3-coder:30b` was removed as its duplicate |
| `gpt-oss:20b` | 13G | — |
| `qwen2.5-coder:14b` / `qwen2.5:14b` | 9G each | older pair |
| `qwen2.5vl:7b` | 6G | only vision model installed |
| `qwen2.5:7b` | 4.7G | — |
| `qwen3:4b-instruct-2507-q4_K_M` | 2.5G | the only 4B build kept — pulls no thinking prefix, wired to `local-balanced` |
| `granite4:micro` 2.1G · `llama3.2:3b` 2G · `qwen2.5:3b` 1.9G · `granite3.3:2b` 1.5G · `qwen3:1.7b` 1.4G · `llama3.2:1b` 1.3G · `gemma3:1b` 806M · `qwen3:0.6b` 522M · `gemma3:270m` 291M · `nomic-embed-text` 274M | — | small / embedding |
| `gemma4:31b-cloud`, `minimax-m3:cloud` | cloud | no local weights |

**`~/.ollama` — 18G:** `inkling-2-mini` (17.63G model + 0.64G projector + 0.75G
draft), with a valid manifest at
`~/.ollama/models/manifests/registry.ollama.ai/library/inkling-2-mini/latest`.
It is **not** an orphan: a second, user-level `ollama serve`
(`/home/eaguiar2015/.local/ollama-0.40.21/bin/ollama serve`, pid 3254) uses this
store, so the system `ollama list` (`:11434`) cannot see it. Remove it with
`OLLAMA_MODELS=~/.ollama/models ollama rm inkling-2-mini`, not by deleting blobs.

**`~/build/gguf/` — 17G:** the four ggufs the two llama-servers read, plus
`qt/qwen3-4b-f16.gguf` (7.5G) which is only an intermediate quant source.

## 3. Available on Windows `F:` (moved this session)

```
F:\BACKUP_FOR_LINUX_MODELS\
  Swift_IQ2_XS\   68,152,168,536 B  (2 gguf shards + SHA256SUMS)
  Gyro_S\         58,487,015,808 B  (1 gguf)
  Qwen4-Ultra\    51,107,149,680 B  (1 gguf + 3 .strata sidecars)
  9 files, 177,746,334,027 B total; 1,495,029,944,320 B free on the volume
```

Verified: byte sizes exact on both sides, and
`SHA256 Swift-...-IQ2_XS-00001-of-00002.gguf = ca3b302d3d1eb6eddce3ea4acc79854e6cc5fdc0583e374a6a8b6bb67327743b`
matches the publisher's `SHA256SUMS`, the local file, and Windows `certutil`.

## 4. LiteLLM model groups (`/home/eaguiar2015/build/litellm_fleet_2026-12-07.yaml`)

103 `model_name` entries → **37 unique groups** across 10 provider families
(`nvidia_nim`, `openrouter`, `fireworks_ai`, `mistral`, `cohere`, `deepseek`,
`together_ai`, `xai`, `openai`, `ollama_chat`).

**Local-backed groups** (these keep traffic on this machine — use them when you do
not want cloud calls):

| Group | Backing model | Provider URL |
|---|---|---|
| `local-small` | `ollama_chat/granite4:micro` | `http://localhost:11434` |
| `local-balanced` | `ollama_chat/qwen3:4b-instruct-2507-q4_K_M` | `http://localhost:11434` |
| `local-coder` | `ollama_chat/qwen3-coder:30b-top6` | `http://localhost:11434` |
| `local-code` | `ollama_chat/qwen3-coder:30b-top6` | `http://localhost:11434` |
| `local-heavy` | `openai/qwen3-4b-heavy-q4km` | `http://127.0.0.1:8082/v1` |
| `local-prose` | `openai/qwen3-4b-heavy-q4km` | `http://127.0.0.1:8082/v1` |
| `local-balanced-tuned` | `openai/qwen3-4b-arith` | `http://127.0.0.1:8081/v1` |

`local-heavy` / `local-prose` and `local-balanced-tuned` carry model names
(`qwen3-4b-heavy-q4km`, `qwen3-4b-arith`) that do **not** match the file names the
two llama-servers actually loaded (`qwen3-4b-q4_k_m.gguf`,
`qwen3-4b-instruct-q4km.gguf`). llama-server ignores the name so it still answers,
but the label is misleading — rename it in the config to avoid confusion.

**Cloud/free groups:** `free-mode`, `free-mode-fast`, `free-mode-tools`,
`free-mode-large`, `hybrid-model`, `hybrid-model-large`, `paid-mode*`,
`ULTRA_PAID_*`, plus provider passthroughs
(`nvidia-deepseek-v4-pro`, `apinex-*`, `mercury-direct`, `nous-solar-free`,
`openrouter-free`, `openrouter-ring-1t`, `kilocode-router`, `g4f-auto`,
`freellmapi-*`, `cloudflare-llama`, `amd-token-factory`, `amd-tokenlab`,
`novita-deepseek-v4-pro-direct`, `deepseek-chat-direct`).

## 5. Quick recipes

```bash
# llama.cpp #1 (instruct 4B, draft-accelerated)
curl -s http://127.0.0.1:8081/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"qwen3-4b-instruct-q4km","messages":[{"role":"user","content":"hi"}]}'

# llama.cpp #2 (heavier 4B, speculative decoding)
curl -s http://127.0.0.1:8082/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"qwen3-4b-heavy-q4km","messages":[{"role":"user","content":"hi"}]}'

# Ollama native
curl -s http://127.0.0.1:11434/api/chat -d '{"model":"qwen3.5:35b-a3b","messages":[{"role":"user","content":"hi"}],"stream":false}'
curl -s http://127.0.0.1:11434/api/ps          # what is actually resident

# LiteLLM (needs the proxy key; bare requests 401)
curl -s http://localhost:4000/v1/models -H "Authorization: Bearer $LITELLM_KEY"
```

Memory ceiling on this box: the GB10 has ~121 GiB unified. One 78G model
(`IQ3_S`) fits, or `qwen3.5:35b-a3b` (~25.3 GiB) leaves room for the two 4B
llama-servers and an embedding model. That is why only one strata quant stays
local.

## 6. Pruned on 2026-12-09 (39G reclaimed)

| Removed | Size | Why |
|---|---|---|
| `qwen3:30b-a3b` | 18G | 0/14 coding + long-context JSON fail in the bench |
| `qwen3-coder:30b` | 18G | duplicate of `:30b-top6`, which is the one LiteLLM wires up |
| `qwen3:4b` | 2.5G | duplicate of `qwen3:4b-instruct-2507-q4_K_M` |
| `qwen3-4b-instruct-2507-qt-q4km` | 2.5G | custom re-import of the same weights |

Effect: `/` free went 412G → 451G (49% used) and the model store went
132G → 93G. `ALT_PARALLELSWARM/agents.yaml` had named `qwen3:30b-a3b`; it was
repointed at `qwen3.5:35b-a3b` so no config dangles.

## 7. What is still purgeable (owner decision)

1. `~/.ollama/inkling-2-mini` 18G — real model on the *user-level* store, unused by the fleet
2. `build/gguf/qt/qwen3-4b-f16.gguf` 7.5G — intermediate quant source
3. `~/.gemini/antigravity-cli` 11G — old brains/conversations
4. Active runners' `_work` 13.6G — regenerates; only when idle
5. `Strata-data/mtp` + `packs` 11G — derived tensors
6. 6 orphan docker volumes 2.5G
7. `qwen2.5-coder:14b` + `qwen2.5:14b` 18G — both six months old, superseded by `qwen3.5:35b-a3b`
