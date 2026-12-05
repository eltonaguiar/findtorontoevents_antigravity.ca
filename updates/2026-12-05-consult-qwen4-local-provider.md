# Local Qwen4 Ultra as a `consult` provider (2026-12-05)

## Why

`tools/strata_ai_menu.sh` can now start the isolated Qwen4 Ultra server
(`tools/ai_menu.sh strata-qwen4`), which serves an OpenAI-compatible endpoint on
`http://127.0.0.1:8082/v1`. Nothing in the consult tooling could talk to it, so
the only way to use the box's biggest local model was a raw `curl`.

## What changed

`tools/swarm/api_consult.py` — one new entry in `PROVIDERS` and one in
`SAMPLING_DEFAULTS`:

```python
"qwen4": {
    "url": "http://127.0.0.1:8082/v1/chat/completions",
    "model": "qwen4-35b-a3b-ultra",
    "key_envs": (),          # local server, no auth
    "max_tokens_field": "max_tokens",
    "max_tokens": 4000,
},
```

- No new dispatch code: `call_openai_compat()` already handles any `PROVIDERS`
  entry, and it skips the key lookup when `key_envs` is empty.
- Model is overridable with `QWEN4_MODEL` (the existing
  `<PROVIDER>_MODEL` convention) for when the server reports a different id.
- Sampling: temperature 0.2, top_p 1.0, max_tokens 4000. Note the server caps
  *thinking* separately (it reserved 24,576 of a 32,768 budget during testing),
  so a small `--max-tokens` can be consumed by reasoning before any answer
  tokens; use 200+ for one-line replies.

## Usage

```bash
bash tools/ai_menu.sh strata-qwen4 --port 8082      # start it (asks about RAM/GPU)
curl -s http://127.0.0.1:8082/v1/models | head -c 200   # confirm loaded
printf 'Reply with exactly: OK\n' | python3 tools/swarm/api_consult.py --provider qwen4
```

The provider only works while that server is running; there is no fallback, by
design — a dead endpoint should fail loudly rather than silently bill a cloud
provider.

## Verification (live, not mocked)

- `qwen4 in PROVIDERS` and `qwen4 in SUPPORTED_PROVIDERS` are both `True`.
- `--provider qwen4` against the running server returned `OK` in 2.6 s.
- Server reports `qwen4-35b-a3b-ultra`, `status: loaded`, `max_model_len`
  131072.
- `ollama_local`'s `num_predict` was left at its original 2500 (verified).

## Not done

`consult-local` and the multi-provider fan-out tools were left alone; they key
off their own provider lists. Wiring `qwen4` into those is a separate change.
