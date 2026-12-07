# local-coder alias, a spec-decode backend for local-heavy, wider alias probe — plus measured GB10 tuning notes

**Date:** 2026-12-07
**Host config:** `~/build/litellm_fleet_2026-12-07.yaml`, `~/.config/systemd/user/llama-server-8082.service`,
`~/build/check_local_alias.py`, `~/build/coding_eval.py`

## 1. Alias layout now

| alias | backend | weights | why |
|---|---|---|---|
| `local-small` | Ollama `granite4:micro` | 2.1 GB | unchanged |
| `local-balanced` | Ollama `qwen3:4b-instruct-2507-q4_K_M` | 2.5 GB | unchanged |
| `local-heavy` | **llama.cpp `:8082` + 0.6b spec draft** | quant-sweep `qwen3-4b-q4_k_m.gguf` (no LoRA) | the measured build, now served with speculative decoding instead of through Ollama |
| `local-coder` | Ollama `qwen3-coder:30b-top6` | 18 GB | **new** — the old `local-heavy` model, kept so coding work did not lose the 30B |
| `local-balanced-tuned` | llama.cpp `:8081` + LoRAs | 4B + arithmetic adapters | unchanged |

`merge_local_aliases.py` had a hard-coded `ALIASES` set of four names; `local-coder` was added there too,
otherwise the merge script would silently drop the alias on the next regeneration.

## 2. Why llama.cpp for `local-heavy`, and where Ollama still makes sense

Measured on this box, same weights, same prompt, same greedy settings:

| path | decode |
|---|---|
| Ollama `qwen3-4b-instruct-2507-qt-q4km` through :4000 | 76.2 / 77.5 / 77.4 tok/s |
| llama.cpp `:8082`, same GGUF + `--spec-type draft-simple` | 187.9 / 202.3 / 203.0 tok/s via the router, 187–207 direct |

That is ~2.6×, not the 6% I estimated earlier. The earlier 6% came from comparing Ollama against the
*raw* `llama-bench` number (82.3 tok/s, no drafting); speculative decoding is what supplies the rest.

Ollama is kept for `local-small`, `local-balanced` and `local-coder` because it swaps many models in and
out of one daemon without extra units, and the 30B reaches 94 tok/s there — in line with the 89 t/s
published for Qwen3-30B-A3B on GB10. Ollama does not batch concurrent requests, so anything that will be
hit by several agents at once belongs on llama.cpp.

## 3. Extended alias probe

`check_local_alias.py` used to assert only `local-balanced-tuned` (`17 * 23` must contain `391`). It now
walks a descriptor list:

* `llama_server_8081` + `local-balanced-tuned` → must answer `391` (still the adapter-missing canary)
* `llama_server_8082` + `local-heavy` → backend must be up **and** the alias must return a non-empty answer
* `ollama_11434` + `local-small` → same, because Ollama can be healthy while this model is evicted

`local-heavy` deliberately has no arithmetic assertion: the base 4B answers `17 * 23` as `401`
(deterministically, on both the Ollama and llama.cpp paths), so asserting it would make the timer fail
forever. State file path is unchanged, so `local-alias-health.timer` needed no edit.

Verified: all six checks `ok`, exit 0.

## 4. Coding battery (10 tasks / 26 executable assertions)

`coding_eval.py` asks for one function or class, extracts the fenced code, execs it, and runs each test as a
short program assigning `RESULT`. Prompt is identical for every model; `temperature 0`.

| model | tests | tasks fully passed | decode | s / passed test |
|---|---|---|---|---|
| `local-coder` (30B-A3B) | **26/26** | 10/10 | 94.2 tok/s | 0.386 |
| `local-heavy` (4B Q4_K_M, spec) | 25/26 | 9/10 | **121.5 tok/s** | 0.395 |
| `local-balanced-tuned` (4B + LoRA) | 22/26 | 8/10 | 105.9 tok/s | 0.348 |

Notes that matter:

* The single 4B miss is `topo_sort` on the acyclic case (the Kahn implementation counts in-degree in the
  wrong direction and returns `[]`); 30B's DFS post-order is correct.
* `local-balanced-tuned` is **worse at code** than the untuned 4B: it returns tuples from
  `merge_intervals` and mis-parses `1h30m` (21601800 s). The arithmetic LoRAs are not free — keep coding
  traffic off that alias.
* Wall-clock per passed test is nearly identical across the two tiers, so the 30B's accuracy edge costs
  little in practice; the 4B wins on prose-shaped output and on memory (2.5 GB vs 18 GB).
* My first run reported `topo_sort` failures for all three models — that was a bug in *my* assertion
  (dependency direction inverted), not in the models. Fixed before the numbers above.

## 5. Optimizations checked, with numbers

| lever | state | measurement |
|---|---|---|
| GPU offload | on (`-ngl 99`, CUDA build sm_121, `GGML_CUDA=ON`) | `-ngl 0` → 5.2/5.4 tok/s vs `-ngl 99` → 204/209 tok/s (~39×) |
| flash attention | `-fa auto` → on | `-fa off` 169/199/202 vs on 189/205/211; FA is not costing anything |
| speculative decoding | `--spec-type draft-simple`, n-max 8, p-min 0.6 | acceptance 1.00, mean run 8.72 tokens; 82 → ~205 tok/s on prose |
| spec width | n-max 4 / 6 / 8 | prose 155 / 181 / 206; code 92 / 84 / 91 → keep 8 |
| concurrency | 4 slots, `--cont-batching` implicit | 4 parallel requests: 558 tok/s aggregate, 140 tok/s each |
| KV cache dtype | f16 (default) | q8_0/q4_0 kernels exist, but at 4k ctx there is no memory pressure to relieve; community data shows q4_0 costs 37–92% at 64k–110k and gains nothing short |
| ubatch | default 512 | published sweeps show flat 512–2048 on GB10 |

Remaining levers, not applied: `--spec-type draft-dspark` (needs a DSpark draft for this model),
imatrix quantization of the 4B, and `--parallel` > 4 for heavier fleet fan-out.

## 6. Task-shaped ideas (proposed, not implemented)

**SQLite answer/verdict cache.** One table keyed by `(kind, key, hash)` with columns `value`, `ok`,
`seen`, `last_ts`, plus an outcome log `(kind, key, sha, conclusion, ts)`. The rules that pay off:

* exact-hit replay for deterministic questions (`17*23`, "what does workflow X do") — returns in ~0 ms and
  never re-burns GPU time;
* **flaky suppression for GitHub Actions**: a failed run of job J on commit S is downgraded to "ignore"
  when the same `(workflow, job, sha)` has a later passing attempt, or when J has ≥10 later successes and
  the failure is isolated. That is the industry rule (fail→pass on the same SHA is the only ground truth),
  and it maps directly onto the `(kind='gha_job', key=workflow/job, sha)` rows;
* never cache across a code change: the SHA is part of the key.

**Coding/debugging tasks:** cheap deterministic gate before accepting a model answer — `py_compile` or
`ruff check`, then the task's own test — so retries are driven by compiler output rather than by a second
LLM opinion. This is what the coding battery already does; wiring it into the agent loop would cut the
"looks right but doesn't run" class of retries.

**Web/browse tasks (email check, auto-login click):** the model is the wrong bottleneck; these need a
deterministic driver (Playwright/CDP) plus a rules file, with the LLM only choosing the next selector. A
prompt-template per site beats a bigger model here.

**GitHub/Actions debugging:** use `gh api repos/O/R/actions/runs?head_sha=…` and
`.../runs/{id}/jobs?filter=all` (the default `latest` hides the earlier attempt — the single most common
mistake), reuse the repo's existing `tools/gha_health_audit.py` / `gha_qa.py` instead of a new library, and
classify with the fail→pass rule above. No new dependency is needed; `PyGithub` only if the code has to run
without `gh`.

Sources for the GB10 numbers above: llama.cpp discussion #16578 (DGX Spark perf), NVIDIA DGX Spark forum
benchmark thread (Ollama vs vLLM concurrency), DandinPower `llama.cpp_bench` DGX Spark report
(30B MoE 89 t/s, 32B dense 10.7 t/s), Memoriant KV-cache benchmark (q8_0 vs q4_0 vs f16), and the
GB10 tuning gist (spec width, ubatch, KV dtype). Flake rules: mlflow `dev/detect_flaky_tests.py`,
Flake-doctor design notes, GitHub Actions REST docs for `jobs?filter=all`.
