# Box-local model services (GB10)

Two systemd **user** units back the box-local aliases. Both are copies of what is
installed under `~/.config/systemd/user/`; edit the installed copy and the copy here
together, or the next person will install a stale unit.

| unit | serves | consumed as |
|---|---|---|
| `litellm-4000.service` (+ drop-ins) | the fleet router on `127.0.0.1:4000` | `hybrid-model`, `local-*` |
| `llama-server-8081.service` | `qwen3-4b-instruct` q4_K_M + `qwen3:0.6b` draft + stacked arithmetic LoRAs | `local-balanced-tuned` |

## Install

```bash
cp tools/local_models/systemd/llama-server-8081.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now llama-server-8081.service
```

For the LiteLLM side, the fleet config is the main checkout's `litellm_config.yaml`
plus the `local-*` block from this repo's config. `merge_local_aliases.py` builds it:

```bash
python3 ~/build/merge_local_aliases.py \
  --src ~/findtorontoevents_antigravity.ca/litellm_config.yaml \
  --block /tmp/wt-review/litellm_config.yaml \
  --out ~/build/litellm_fleet_2026-12-07.yaml
```

`litellm-4000.service.d/20-box-local-aliases.conf` then points `CONFIG` at that file and
replaces `ExecStart` with `~/build/litellm_service_run.sh`. This drop-in exists because
the working copy of `tools/start_litellm_proxy.sh` had a broken port guard
(`ss -ltn | grep -q ": "` — `${PORT}` lost, matches every socket); see
`updates/2026-12-07-speculative-decoding-lora-and-fleet-aliases.md` §4. If that script is
fixed, the drop-in can be reduced to just `Environment=CONFIG=…`.

## Verify

```bash
systemctl --user is-active litellm-4000 llama-server-8081
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:4000/health      # 401 = auth on
journalctl --user -u llama-server-8081 -o cat | grep -i 'speculative\|draft model'
```

`local-balanced-tuned` must answer `17 * 23` with `391` — if it answers `401`, the
adapters are not loaded and the request is hitting the base model.

## Caveats

- The GGUF paths are **symlinks into the Ollama blob store**
  (`/usr/share/ollama/.ollama/models/blobs/`). `ollama rm qwen3:4b-instruct-2507-q4_K_M`
  or `ollama rm qwen3:0.6b` breaks this unit; the `ExecStartPre` test makes that an
  immediate, visible failure rather than a confusing one.
- `--no-warmup` is deliberate: warmup doubles start time and the first real request
  pays the same cost anyway.
- Adapters are applied at load time to a **4-bit** base — verified identical accuracy to
  the bf16 HF merge, so no re-quantization step is needed.
