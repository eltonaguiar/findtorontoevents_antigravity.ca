# `local-heavy` now serves the measured Q4_K_M build

**Date:** 2026-12-07
**Files:** `~/build/litellm_fleet_2026-12-07.yaml` (host config), Ollama model `qwen3-4b-instruct-2507-qt-q4km`

## What changed

```yaml
- model_name: local-heavy
  litellm_params:
    model: ollama_chat/qwen3-4b-instruct-2507-qt-q4km   # was ollama_chat/qwen3-coder:30b-top6
    api_base: http://localhost:11434
    api_key: ollama
```

The served weights are the exact file the quant sweep measured
(`~/build/gguf/qt/qwen3-4b-q4_k_m.gguf`, 2.50 GB, llama-bench 82.28 tok/s decode,
PPL 13.998 on the fixed corpus), imported into Ollama so the alias keeps using the
same runtime as the other `local-*` entries:

```bash
cat > /tmp/Modelfile.qt-q4km <<'EOF'
FROM /home/eaguiar2015/build/gguf/qt/qwen3-4b-q4_k_m.gguf
PARAMETER num_ctx 8192
EOF
ollama create qwen3-4b-instruct-2507-qt-q4km -f /tmp/Modelfile.qt-q4km
```

The unit was restarted (`systemctl --user restart litellm-4000`); LiteLLM reads the
config only at boot.

## Verification

| Check | Result |
|---|---|
| Unit + proxy | `litellm-4000 active`, `/health/liveliness` 200 in 5 s |
| Alias resolves | `local-heavy` returns `model=local-heavy`, usage populated |
| Warm answer | "Multiply 37 by 43" → `1601` (correct), 0.08–0.09 s |
| Decode through the alias, 220 tokens × 3 | 76.2 / 77.5 / 77.4 tok/s end-to-end |
| Raw `llama-bench` on the same file | 82.28 tok/s (≈6 % of the gap is HTTP + prefill) |
| Alias probe (`check_local_alias.py`) | `local-balanced-tuned: healthy`, `17 * 23 -> 391`, exit 0 |
| Other aliases untouched | `local-small`, `local-balanced`, `local-balanced-tuned` unchanged |

## Two things to know before relying on it

1. **`local-heavy` is now a 4B, not a 30B coder.** The alias used to point at
   `qwen3-coder:30b-top6` (18 GB). This is a deliberate speed/内存 trade, but it is a
   real capability downgrade for coding and long-context work. Rollback:
   `cp /tmp/litellm_fleet_before_heavy_swap.yaml ~/build/litellm_fleet_2026-12-07.yaml`
   then restart the unit. If "heavy" must stay 30B, the right move is to add a new
   alias (e.g. `local-coder`) instead of reusing this name.
2. **The base 4B gets 17 × 23 wrong, deterministically.** Five greedy runs through
   `local-heavy` all returned `401`; so do five through `local-balanced` (Ollama's own
   q4_K_M of the same model). Only `local-balanced-tuned` — the same weights plus the
   arithmetic LoRAs — returns `391`. So this is a property of the base model, not of the
   GGUF import or the quant. The measured quant sweep is unaffected (PPL is computed
   over the corpus, not arithmetic), but any caller that needs arithmetic accuracy
   should keep using `local-balanced-tuned`.

## Why not serve it through llama.cpp instead

The bench numbers came from `llama-server`/`llama-bench` with `-ngl 99` and no
speculative decoding, which is what 82.3 tok/s measures. Serving the GGUF through
Ollama costs ~6 % of that in the router path and keeps the alias mechanism identical to
`local-small` / `local-balanced` — no extra systemd unit, no extra port to babysit. If
the last few percent matter, the pattern to copy is `llama-server-8081` (plus
`--spec-type draft-simple`, worth +39 % on this box).
