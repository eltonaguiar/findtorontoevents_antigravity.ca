# 2026-12-06 — Ollama 0.40.21 side-by-side install + Inkling 2 Mini measured

## What was blocked

`ollama pull inkling-2-mini` failed on 2026-12-05 with:

```
Error: model requires ollama version v0.40.18 or newer (current version is v0.40.13)
```

`ollama show` on the pulled manifest confirms it — the model itself carries
`requires 0.40.18`:

```
architecture      inkling2_loop      parameters   26.1B
context length    1048576            quantization IQ4_NL
capabilities      completion, vision, tools, thinking (default: high)
```

The previous conclusion on the benchmark pages was "not installable here; upgrading Ollama is a
system-wide change, so it was not done unasked". That is now resolved: the user asked for the
upgrade and the test.

## Why it was not a system-wide upgrade

`sudo -n true` fails on this box (`sudo: a password is required`), so the root-owned
`/usr/local/bin/ollama` + `ollama.service` unit cannot be replaced non-interactively. Replacing the
service binary would also re-point every other consumer on the box (the Windows/LAN fleet and the
OpenAI-compat endpoint at `192.168.2.52:11434`) at a new engine mid-experiment.

Instead the new release runs **side-by-side**:

| | system install | new install |
|---|---|---|
| version | 0.40.13 | **0.40.21** |
| binary | `/usr/local/bin/ollama` | `~/.local/ollama-0.40.21/bin/ollama` |
| endpoint | `:11434` (systemd) | `:11435` (user process) |
| model store | `~/.ollama/models` | **same directory** (shared) |

Both daemons read the same blob store, so every existing model stays usable on both ports and the
new pull is visible to the old daemon too.

## What was done

1. Downloaded `ollama-linux-arm64.tar.zst` (v0.40.21, 1.74 GB, aarch64 — the box is a GB10 Grace
   Blackwell iGPU) from the official GitHub release and extracted it to
   `~/.local/ollama-0.40.21/`.
2. Started it with the same tuning the system unit uses, on `:11435`:

```bash
export OLLAMA_HOST=127.0.0.1:11435
export OLLAMA_MODELS=/home/eaguiar2015/.ollama/models
export OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0
export OLLAMA_CONTEXT_LENGTH=16384 OLLAMA_LLM_LIBRARY=cuda_v13
export LD_LIBRARY_PATH=/home/eaguiar2015/.local/ollama-0.40.21/lib/ollama
~/.local/ollama-0.40.21/bin/ollama serve
```

3. `ollama pull inkling-2-mini` against `:11435` → 19 GB, success.

### Gotcha found during startup

The first launch happened while a benchmark held the GPU, so device discovery aborted with
`CUDA error: out of memory` and the daemon **silently fell back to CPU** (`inference compute
id=cpu`, `total_vram="0 B"`). The discovery result is cached for the process lifetime — restarting
the daemon once the GPU was idle produced the correct line:

```
inference compute id=0 library=CUDA compute=12.1 name=CUDA0 description="NVIDIA GB10" ... type=iGPU
```

If a side-by-side daemon reports CPU inference on this box, check for a competing process and
restart it; do not trust the numbers from the CPU run.

## Measured results (SMART4 battery, temp 0, exact grading)

| setting | score | mean TPS |
|---|---|---|
| tier screen (3 probes, 1024 caps, thinking off) | **1/3** | 49.0 |
| SMART4, default thinking (`high`), 1024 caps | **2/6** | 51.7 |
| SMART4, `think:false`, 1024 caps | **3/6** | 52.6 |
| SMART4, `think:false`, 4096 cap on expression probes | **4/6** (ceiling) | — |

Failure profile:

* **All three long-context probes pass** — needle at ~70 % depth, exhaustive VOID count, and the
  supersede/correction task. Its 1M-token context is the largest of anything local.
* **All three expression probes fail.** With `think:false` the failed replies are a **literal empty
  string**, `done_reason=length`, i.e. the model emits nothing at all within the cap.
* `expr_prec_basic` does answer with a 4096-token budget (1796 chars, `done_reason=stop`) — so that
  one is a pacing/budget issue.
* `expr_pow_assoc` and `expr_paren_space` still return **0 characters after 8192 tokens**
  (~150 s each). That is a generation loop, not a short budget, and it is why 4/6 is the ceiling.

`think:false` itself is supported (verified: `content='OK'`, `thinking_len=0`); the model's default
`high` reasoning is what eats the reply. Both settings are reported rather than only the flattering
one.

### Also re-measured

* **qwen3-coder:30b on `expr_pow_assoc`** (the single probe it fails): FAIL again, same cause —
  it emits `^` as a Python operator and the grader rejects the source with
  `ValueError: Invalid character: ^`. Reproduces the full-battery failure exactly. (TPS in that
  one-off run was 10.7, anomalously low from a cold load; use the full-run 72.2 for speed.)
* **Every remaining installed model screened** (3 probes, 1024 caps): `qwen3:30b-a3b` 0/3 (70.2 TPS),
  `qwen2.5:14b` 1/3 (22.4), `qwen2.5vl:7b` 1/3 (45.8), `llama3.2:3b` 1/3 (81.8), `qwen2.5:3b` 1/3
  (87.1). Only `qwen3-coder:30b` and `qwen3.5:35b-a3b` clear 3/3.

## Follow-up: the 1M context, tested instead of assumed

"1M-token context" was a manifest value (`ollama show`), not a measurement. It is now two separate
facts, because they are two separate claims:

**1. The allocation is real.** A request with `num_ctx=1048576` is accepted in 3.5 s and `/api/ps`
reports `context_length=1048576` with `size_vram=8.59 GB` (KV cache + compute only — the daemon runs
`--load-mode dio`, so weights are mmapped, not resident). An earlier 300 s "failure" at this size was
load/unload timing, not a hard limit, and a 64-token cap on a 131k prompt was a cap bug, not a context
failure.

**2. Retrieval works at depth, at least to 518k.** A passphrase was planted mid-document and recovered
in full:

| depth | prompt tokens | wall | prompt eval | out | result |
|---|---|---|---|---|---|
| 524,288 target | **518,460** | 2328 s (38.8 min) | ~237 tok/s sustained | 392 tok | **PASS** — returned `ZEPHYR-9142` |
| 1,048,576 target | — | still running at publication | — | — | not claimed |

Prompt processing degrades with depth (988 tok/s at 32k, 646 at 131k, 237 at 494k), so a full 1M needle
pass is a ~90–120 min job, not a few minutes. That is why the two claims are separated: **518,460 tokens
is the deepest verified retrieval depth; 1M-depth retrieval is unmeasured** and is not stated anywhere
on the pages.

Probe: `/tmp/inkling_1m.py` (allocation test with a tiny prompt, then needles at 524288 and 1048576,
`num_predict=512`, `keep_alive=45m`), results in `/tmp/inkling_1m.json`. It must be launched detached
(`nohup setsid ... &`) — an interrupted tool call kills the client and wastes the whole prompt eval.

## Verdict

No change to the pick. **Strata IQ3_S @128k remains the champion: 91.8 TPS, 5/6 SMART4 (24/27),
131k context.** Inkling 2 Mini's best achievable is 4/6 at 52.6 TPS — slower than `qwen3-coder:30b`
(72.2 TPS, 5/6) at lower correctness. Its differentiators are the 1M context and a vision projector,
not coding or arithmetic correctness. (1M context is now verified to 518k retrieval depth; 1M depth itself
is still unmeasured.)

## Published

* `https://eltonaguiar.github.io/BROKENMERMAIDTEST/fleet-bench-results.html` — SMART4 row #4,
  note, changelog, model inventory.
* `https://eltonaguiar.github.io/BROKENMERMAIDTEST/local-models-by-tier.html` — rebuilt, 12
  screened models + Inkling card.
* `https://eltonaguiar.github.io/AIModelBenchmarks/bench_results.html` — mirrored.
* `https://eltonaguiar.github.io/AIModelBenchmarks/local-models-by-tier.html` — mirrored.

## Verification

* `ollama --version` on the new binary → 0.40.21; `/api/version` on `:11435` → `0.40.21`.
* `/api/ps` shows `inkling-2-mini:latest` loading on the CUDA device after the restart.
* Page row counts and values checked against `.bench_scratch/results/*.json` (12/12 screen rows,
  5-row SMART4 table on both pages); both pages fetched live after push.

## How to reproduce / operate

```bash
# start the 0.40.21 daemon (port 11435)
setsid /tmp/start_ollama_new.sh > /tmp/ollama_new.log 2>&1 &
# use it
OLLAMA_HOST=127.0.0.1:11435 ollama run inkling-2-mini
```

Rollback is deletion only — the system service was never touched:

```bash
kill $(ss -lptn 'sport = :11435' | grep -o 'pid=[0-9]*' | cut -d= -f2)
rm -rf ~/.local/ollama-0.40.21
ollama rm inkling-2-mini:latest   # if the 19 GB is not wanted
```
