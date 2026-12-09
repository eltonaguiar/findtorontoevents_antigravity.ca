# Box-local model services (GB10)

Two systemd **user** units back the box-local aliases. Both are copies of what is
installed under `~/.config/systemd/user/`; edit the installed copy and the copy here
together, or the next person will install a stale unit.

| unit | serves | consumed as |
|---|---|---|
| `litellm-4000.service` (+ drop-ins) | the fleet router on `127.0.0.1:4000` | `hybrid-model`, `local-*` |
| `llama-server-8081.service` | `qwen3-4b-instruct` q4_K_M + `qwen3:0.6b` draft + stacked arithmetic LoRAs | `local-balanced-tuned` |
| `local-alias-health.timer` (+ `.service`) | 5-minute probe of the alias; a red unit when it degrades | `systemctl --user --failed` |

## Install

```bash
cp tools/local_models/systemd/llama-server-8081.service ~/.config/systemd/user/
cp tools/local_models/systemd/local-alias-health.{service,timer} ~/.config/systemd/user/
cp tools/local_models/systemd/30-after-llama-8081.conf \
   ~/.config/systemd/user/litellm-4000.service.d/
# the probe unit runs the installed copy, so it survives deleting this worktree
cp tools/local_models/check_local_alias.py ~/build/
systemctl --user daemon-reload
systemctl --user enable --now llama-server-8081.service
systemctl --user enable --now local-alias-health.timer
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

### The alias health probe

`check_local_alias.py` checks both ways the alias can be silently broken: `:8081`
unreachable, and `:8081` up but answering from the base weights. It writes
`/tmp/local_balanced_tuned_health.json` and exits non-zero, so
`local-alias-health.timer` leaves a failed unit behind (visible in
`systemctl --user --failed`) rather than a quiet degrade. `Wants=`/`After=` on
`litellm-4000` orders the router after the backend; deliberately not `Requires=`,
because losing the 4B must not take down the 137 other aliases.

```bash
python3 tools/local_models/check_local_alias.py            # 0 healthy, 1 unhealthy, 2 no key
systemctl --user list-timers local-alias-health.timer
systemctl --user --failed
```

Verified 2026-12-07 both directions: with `llama-server-8081` stopped the probe
exits 1 and the unit reports `Result=exit-code / failed`; after restart the probe
returns 0 within ~3 s. The untuned `local-balanced` and `local-small` fail the
same check (they reason out loud instead of emitting `391`), so the probe is not
vacuously true.

### Character-level questions

The model cannot count letters inside tokens — base and both LoRA ranks answer
`2` for the `r`s in `strawberry` (see §7 of the update doc). Use code instead:

```bash
python3 tools/local_models/letter_count.py strawberry r        # 3
python3 tools/local_models/letter_count.py --json mississippi s
python3 tools/local_models/letter_count.py --self-test         # 11/11
```

## Caveats

- The GGUF paths are **symlinks into the Ollama blob store**
  (`/usr/share/ollama/.ollama/models/blobs/`). `ollama rm qwen3:4b-instruct-2507-q4_K_M`
  or `ollama rm qwen3:0.6b` breaks this unit; the `ExecStartPre` test makes that an
  immediate, visible failure rather than a confusing one.
- `--no-warmup` is deliberate: warmup doubles start time and the first real request
  pays the same cost anyway.
- Adapters are applied at load time to a **4-bit** base — verified identical accuracy to
  the bf16 HF merge, so no re-quantization step is needed.
