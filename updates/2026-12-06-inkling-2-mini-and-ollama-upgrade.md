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

## 21-task battery result — 16/21, the best local score (2026-12-06 08:43 UTC)

The 21-task set (SMART3 16 + SMART3X 5) was run on `inkling-2-mini:latest` at `num_ctx=32768`,
thinking off, one attempt, exact grading, on `:11435`:

| | |
|---|---|
| score | **16/21 (76.2%)** |
| before this run | 14/21 was the local ceiling (gpt-oss:20b, qwen3-coder:30b, qwen3.5:35b-a3b) |
| Strata leaders | 19/21 (IQ3_S @128k, Qwen4 Ultra MTP, Gyro-S TQ1_0) |
| wall time | 21 tasks in ~11 min (08:32:39 → 08:43:17) |

It is the **only local model to pass `py_roman_strict`, `py_flatten` and `mm_paren_label`** — tasks
that every other model on this box fails (all 11/11 fail `py_roman_strict` and `py_flatten`; 10/11 fail
`mm_paren_label` by emitting an unquoted `A[Process (v2)]`).

The five failures all have the **same signature**: `done_reason=length` with **zero characters of
content**, no `thinking` field, `eval_count` pinned to the task cap:

| task | prompt tok | eval tok (cap) | wall |
|---|---|---|---|
| `py_csv_quotes` | 174 | 3072 (3072) | 63.6 s |
| `py_expr_eval` | 224 | 3072 (3072) | 67.4 s |
| `py_version_cmp` | 175 | 3072 (3072) | 64.1 s |
| `mm_state_note` | 124 | 1536 (1536) | 36.0 s |
| `longctx_sum` | 8501 | 1024 (1024) | 27.2 s |

A direct re-run of `mm_state_note` reproduced it exactly — `message` keys `['content','role']`,
`content` length **0**, `thinking` length 0, `eval_count` 1536 — so this is a generation loop, not a
harness capture bug. **16/21 is therefore the single-attempt score**; the follow-up probe below shows
the loop is intermittent rather than task-specific, so this number carries roughly ±1-2 tasks of
noise.

## Probing the zero-token replies (2026-12-06 09:30-10:06 UTC)

Question: is the empty reply a think-mode artefact, a budget artefact, or genuine degeneration?
Twelve runs on `mm_state_note`, `py_expr_eval`, `py_version_cmp` and the passing control
`py_flatten` (`think=false`, `num_ctx=32768`, temp 0 unless stated):

| run | task | budget | think | done | eval | content | verdict |
|---|---|---|---|---|---|---|---|
| A baseline | `mm_state_note` | 1536 | false | length | 1536 | **0** | reproduces the failure |
| B | `mm_state_note` | 1536 | true | length | 1536 | **0** (5764 thinking chars) | thinking is not the fix |
| C | `mm_state_note` | 1536 | omitted | length | 1536 | **0** (5587 thinking chars) | same as B |
| D | `mm_state_note` | 6144 | false | **stop** | 2829 | 168 | answers, but drops the `(main)` label → still FAIL on grading |
| D2 | `mm_state_note` | 16384 | true | length | 16384 | **0** (63678 thinking chars) | 5 min, still nothing |
| E brevity nudge | `mm_state_note` | 1536 | false | **stop** | 997 | 151 | **would PASS** (correct one-line `note ... :` form) |
| F system prompt | `mm_state_note` | 1536 | false | length | 1536 | **0** | no effect |
| G | `py_expr_eval` | 6144 | false | length | 6144 | **0** | 2x budget does not help |
| H | `py_expr_eval` | 3072 | true | length | 3072 | **0** (8812 thinking) | no help |
| G | `py_version_cmp` | 6144 | false | **stop** | 6120 | 274 | **PASS** |
| H | `py_version_cmp` | 3072 | true | **stop** | 903 | 712 | stop, but budget-capped mid-answer |
| I control | `py_flatten` | 3072 | false | length | 3072 | **0** | **the task the battery records as PASS also loops** |

Then a 4x-budget rescore of the five failures plus the `py_flatten` control:

| task | 4x budget | done | eval | result |
|---|---|---|---|---|
| `longctx_sum` | 4096 | stop | 797 | **PASS** — `$4,854.50` |
| `mm_state_note` | 6144 | stop | 2104 | FAIL — content emitted, `(main)` parentheses dropped |
| `py_csv_quotes` | 12288 | length | 12288 | FAIL — 0 chars |
| `py_expr_eval` | 12288 | — | — | HTTP 500 from the daemon (retry needed) |
| `py_version_cmp` | 12288 | stop | 6120 | **PASS** |
| `py_flatten` (control) | 12288 | length | 12288 | FAIL — 0 chars, at a budget 4x larger than the one that passes |

**Conclusion: it is neither think-mode nor budget. It is an intermittent empty-generation loop.**
Evidence: the same task flips between a correct answer and 0 tokens across runs (D, E, and the
control I vs. the published PASS); output is **non-monotone in budget** (py_flatten passes at 3072 and
returns 0 at 12288); and one variant recovers only by accident. The model card's own family name is
`inkling2_loop`, which is consistent.

What this does **not** mean: the harness is fine (message keys, eval counts and grading are correct),
and 16/21 does not need correcting downward. What it does mean: a single-attempt score for this model
is noisy, and any fair comparison needs a retry-on-empty rule. `/tmp/rescore_inkling_retry.py` runs
each flaky task up to 3 attempts and records the flake rate, so the retry-adjusted number can be
published alongside the single-attempt one.

## The 1M needle is settled — full-depth retrieval verified (2026-12-06 12:29 UTC)

Three runs, in order:

| run (UTC) | config | result |
|---|---|---|
| 06:33 | 90-min client timeout | **timed out** — prefilled 829,952 / 1,048,576 tokens (80 %) in 5400 s, server cancelled the task |
| 10:06 | 9600 s timeout, `num_predict=64` | prefill **completed**: 1,036,885 prompt tokens in **8,346 s (124.2 tok/s)**; reply was **0 characters** after 64 tokens (`done_reason=length`) — the empty-output loop, not a retrieval failure |
| 12:29 | same prompt, `num_predict=2048` | **PASS — `ZEPHYR-9142`**, 280 eval tokens, `done_reason=stop`, 63.6 s wall with **0.6 s prompt eval** (the resident 1M-context runner reused its prefix cache, which also proves the prompt was byte-identical) |

Prompt-eval throughput by depth: **987.9 tok/s at 32k → 646 at 131k → 237 at 494k → ~156 at 830k →
124 average over the full 1.04M prefill**. The limit was always time (the first attempt's 90-minute
cap), never allocation or the window itself.

**So 1M-context retrieval is now verified**, not merely declared: 1,036,885 tokens ingested and the
passphrase planted at mid-document returned correctly. The earlier 518,460-token pass stays valid as a
cheaper data point.

The methodological lesson is the same as the 21-task battery: **never give this model a 64-token
reply budget.** Its first ~280 output tokens can be invisible, so a tight cap reads as "no answer"
when the model was about to answer. The retry cost almost nothing because Ollama caches the prefix.

## Retry-normalised scores for the other loop-prone models (2026-12-06 18:17 UTC)

The retry rule was applied to the two remaining models whose failures were empty replies rather
than wrong answers, using `/tmp/rescore_retry_generic.py` (same battery, same budgets, 3 attempts,
retry stops at the first non-empty reply):

| model | published | retried tasks | recovered | retry-normalised |
|---|---|---|---|---|
| `gpt-oss:20b` | 14/21 | 6 empty failures | **2** — `py_regex_match` (attempt 2, 796 chars), `mm_state_note` (attempt 2, 173 chars) | **16/21** |
| `qwen3:4b` | 5/21 | 8 (7 empty + 1 HTTP 500) | **0** | **5/21** |

`gpt-oss:20b` still produced **11 empty attempts out of 13**, so the loop dominates it; its honest score
is 16/21, level with Inkling's single attempt and still 3 behind IQ3_S.
`qwen3:4b` is a different failure: its retried tasks now return 6,000-14,800 characters of prose that
fails the structural graders, and `bigint_digits` stayed empty 3/3, so nothing improves.

**The general rule this confirms:** an empty reply is an infrastructure/model artefact worth one retry;
a wrong or unparseable answer is a real capability fail. Published on both tracker pages with this caveat.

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
# start the 0.40.21 daemon (port 11435) — ad-hoc, does not survive reboot
setsid /tmp/start_ollama_new.sh > /tmp/ollama_new.log 2>&1 &
# or, the persistent way (see below)
systemctl --user start ollama-11435.service
# use it
OLLAMA_HOST=127.0.0.1:11435 ollama run inkling-2-mini
```

Rollback is deletion only — the system service was never touched:

```bash
systemctl --user disable --now ollama-11435.service   # first, if the unit was installed
kill $(ss -lptn 'sport = :11435' | grep -o 'pid=[0-9]*' | cut -d= -f2)   # ad-hoc daemon instead
rm -rf ~/.local/ollama-0.40.21
ollama rm inkling-2-mini:latest   # if the 19 GB is not wanted
```

## Persistence — `ollama-11435.service` (user unit, added 2026-12-06)

The 0.40.21 daemon originally ran as `setsid /tmp/start_ollama_new.sh &`, which dies with the
machine (and anything in `/tmp` can be wiped). It is now a **systemd user unit** so it comes back on
boot without root:

`~/.config/systemd/user/ollama-11435.service`

```ini
[Unit]
Description=Ollama 0.40.21 side-by-side daemon (127.0.0.1:11435)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
Environment=OLLAMA_HOST=127.0.0.1:11435
Environment=OLLAMA_MODELS=/home/eaguiar2015/.ollama/models
Environment=OLLAMA_FLASH_ATTENTION=1
Environment=OLLAMA_KV_CACHE_TYPE=q8_0
Environment=OLLAMA_CONTEXT_LENGTH=16384
Environment=OLLAMA_LLM_LIBRARY=cuda_v13
Environment=LD_LIBRARY_PATH=/home/eaguiar2015/.local/ollama-0.40.21/lib/ollama
ExecStart=/home/eaguiar2015/.local/ollama-0.40.21/bin/ollama serve
Restart=on-failure
RestartSec=5
TimeoutStopSec=30

[Install]
WantedBy=default.target
```

The env block is a copy of `/tmp/start_ollama_new.sh`, so the unit no longer depends on that script
existing. The system 0.40.13 service on `:11434` is untouched — no sudo, no port change.

Installed with:

```bash
systemctl --user daemon-reload
systemctl --user enable ollama-11435.service     # symlink into default.target.wants
loginctl show-user eaguiar2015 -p Linger        # already Linger=yes
```

`Linger=yes` matters: without it a user unit only starts when the user logs in. It was already
enabled on this box, so no change was needed.

**State right now:** `enabled` **and `active (running)`**. It was enabled first and left inactive while
a bench run held `:11435`, then switched over once the GPU was idle:

```bash
kill $(ss -lptn 'sport = :11435' | grep -o 'pid=[0-9]*' | cut -d= -f2)   # stop the ad-hoc daemon
systemctl --user start ollama-11435.service
```

**Verified after the switch-over** (2026-12-06 08:49 UTC):

| check | result |
|---|---|
| `systemctl --user is-enabled` | `enabled` (symlink in `default.target.wants`) |
| `systemctl --user is-active` | `active` — `active (running) since Sun 2026-12-06 08:49:04 UTC`, Main PID 862771 |
| `curl :11435/api/version` | `{"version":"0.40.21"}` |
| `curl :11435/api/tags` | serves `inkling-2-mini:latest` (same model list as the ad-hoc daemon) |
| `curl :11434/api/version` | `{"version":"0.40.13"}` — system service unchanged |
| `systemd-analyze --user verify` | exits 0 |
| `loginctl show-user … -p Linger` | `Linger=yes` |

So the unit is not just enabled: it has been started from systemd itself and confirmed to answer on the
port, which is the part a reboot would otherwise test for the first time.

**Caveat — GPU**: the unit inherits no display/GPU env beyond what the env block sets. The ad-hoc
daemon's CUDA discovery worked with exactly these variables, so they are kept verbatim; if a
post-reboot start ever falls back to CPU, compare `journalctl --user -u ollama-11435 -n 50` against
`/tmp/ollama_new.log` for the `CUDA error: out of memory` line (a second model load during discovery
is the known trigger).
