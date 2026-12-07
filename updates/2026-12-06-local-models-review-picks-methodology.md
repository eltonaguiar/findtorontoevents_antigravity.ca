# Local models vs the picks methodology — three-way review (2026-12-06)

Target: `https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html`
(`best-picks.html` + `overview.html` are the pages that actually carry the methodology).

Reviewers: the two fastest reachable models on the gx10 box, measured today —

| Model | Decode TPS on gx10 | 21-task smartness | Note |
|---|---:|---|---|
| `qwen3-coder:30b` | 88.6 | 14/21 | fastest Ollama model on Linux |
| `qwen3.5:35b-a3b` | 77.6 | 14/21 | MoE, 3B active, 262k ctx |

Strata `lin_strata_iq3s_128k` (91.8 TPS, 19/21) is not reachable over the Ollama API on
`:11434`, so it was excluded from the panel rather than scored on a different transport.

Prompt design: identical brief, five fixed questions (sound controls / biggest hole /
is consensus a pick method / one change and its predicted effect / is "0 forward validated"
failure or honesty), temp 0.2, 1,400-token budget, retried once on empty output. Then each
model was shown the other's review and asked to attack it.

---

## 1. What both models got right

Both independently rejected "most agent agreement" as a proxy for edge, and both used the
page's own numbers to do it: SPY (11 agents) is index beta, BTCUSD (8 agents) has PF 0.917
and a 35.8 % intrabar win rate, AAPL (3 agents) scores DSR 0.318 against a 0.95 gate. That
is the single most useful observation available on the page, and it is also the page's own
disclaimer — so the models read the evidence rather than the framing.

Both also endorsed the hub's refusal to rank Options and Futures without a data layer, and
the EURUSD call (dead feed since 2026-02-09, 0/35 FX cells passing CI + permutation at 5 bp).

## 2. Where both models were wrong

**Both misread "62 kill conditions TRIGGERED" as a control that is working.** It is the
opposite: 62 of 296 published claims failed their own falsifier. `qwen3-coder:30b` called it
"real risk management being applied" and later "the elimination of 146 flawed strategies
cleanly removes survivorship bias". `qwen3.5:35b-a3b` made the same move — "prevents
survivorship bias from inflating the dataset". Elimination of failed *strategies* is not the
same thing as correcting a survivorship-biased *universe*; only the latter threatens the DSR.

Other specific errors:

- `qwen3-coder:30b`: "23 unmeasurable FX picks" — the 23 is rows with a missing buy-and-hold
  comparator, not FX. FX is the separate 0/35 line.
- `qwen3-coder:30b`: proposed k-fold cross-validation on forward tests. `qwen3.5:35b-a3b`
  caught this correctly — forward tests are sequential by construction; folding them
  destroys the temporal integrity that makes them forward tests.
- `qwen3-coder:30b`: "79,440 trades imply sufficient data for statistical inference" —
  volume across 296 strategies says nothing about independent validation epochs.
- `qwen3.5:35b-a3b`: claimed walk-forward analysis "would almost certainly remove BTCUSD" —
  BTCUSD is already KILL. It would remove nothing that the current pipeline has not removed.
- `qwen3-coder:30b` attacking the other review: claimed "no data supports" the ta_momentum
  -1.35 %/18 % figure. That figure is printed on the page (method audit, 126 closed paper
  picks), so this critique is itself wrong.

## 3. What neither model found (the two real holes)

**(a) A third of the falsifiers were never run.** Kill-condition accounting: 123 evaluated
and did not fire, 62 TRIGGERED, **52 "unparsable prose"**, 23 not evaluable for a missing
benchmark. The 52 are published hypotheses whose kill condition is prose the page cannot
parse — so the hub cannot falsify 17.6 % of its own inventory, and those rows still sit in
CANDIDATE / ACCUMULATING. Neither model noticed that bucket exists.

**(b) The DSR gate has no visible trial count.** DSR is only meaningful as a *deflated*
statistic: the deflation depends on how many attempts were scored. The page shows
"DSR 0.318 against a 0.95 gate" for the best attempt of a vote-selected nominee in a class,
with 19 agent entries × 10 classes of possible attempts upstream. Without the trial count,
0.318 cannot be reproduced or compared across classes — it is a number, not a gate. This is
also why "consensus is not evidence" is only half the fix: the pick is selected by votes and
*then* tested, and the test is reported without its multiplicity correction.

## 4. My own answer to Q4 and Q5

**One change:** publish `n_trials` next to every DSR and rank classes by gated DSR, not by
vote count; and convert the 52 prose kill conditions into machine-evaluable predicates or
move those rows to BLOCKED_ON_DATA. Predicted effect: AAPL-style 0.318 falls further once
the trial count is honest, CANDIDATE (79) shrinks, BLOCKED_ON_DATA rises from 34 toward ~86,
and the "best attempted pick" table shrinks to the classes that can actually be scored.

**On "0 forward validated":** the number is honest but the denominator is wrong. Seven
pre-registered tests against 296 strategies is not a hurdle, it is a queue that cannot drain:
at 7 concurrent slots and a multi-month horizon the funnel needs years to touch the
inventory, so "0 validated" is guaranteed by throughput regardless of edge. The correct
statement is not "the strategies failed" or "the hurdle is right" — it is "the validation
capacity is two orders of magnitude below the hypothesis count". Fix the throughput, not
the hurdle.

## 5. Cross-critique verdicts

Each model graded the other *worse than itself*. That is a known self-preference bias and
should be discounted; the useful signal is which specific objections survived.

| Objection | Raised by | Survives? |
|---|---|---|
| Consensus ≠ alpha | both | yes — and it is the page's own point |
| 62 TRIGGERED = good pruning | both | **no** — 62 failed claims |
| k-fold on forward tests | coder proposed, 3.5 killed | 3.5 is right |
| WFA would remove BTCUSD | 3.5 | no — already KILL |
| "79,440 trades = enough data" | coder | no — 3.5 is right |
| Data-snooping at generation time | coder (in critique) | yes, and it is the root cause of (b) |
| Post-hoc pruning biases the survivor set | 3.5 (in critique) | partly — that is (a) restated |

## 6. Did this produce useful insight?

Partly. Both models found the consensus flaw and both argued about validation honestly;
neither found the unparsable-kill-condition bucket or the missing DSR trial count, and both
misread the triggered count the same way - a *shared* blind spot, which is the failure mode
that makes a same-family panel (both Qwen, both 14/21) less useful than a diverse one.

Verdict on capability: 88 TPS local models can produce a critique a human would have to
edit, not accept. They are usable as a first pass that surfaces the obvious objection, and
they are not yet a substitute for one reviewer who knows what "deflated" means.

Raw model output: `/tmp/picks_review/reviews.json` (regenerate with
`/tmp/picks_review_runner.py 1` then `... 2`).

---

## 7. Efficiency re-ranking (after the clarification "most efficient, not fastest")

Useful throughput = (smartness ÷ 21) × decode TPS. Re-ranked on that basis:

| Model | Smart | TPS | Useful | Reachable? |
|---|---:|---:|---:|---|
| `lin_strata_iq3s_128k` | 19/21 | 91.8 | **83.1** | no — Strata is `generate --pack` only, no chat API |
| `lin_strata_qwen4_mtp` | 19/21 | 81.7 | 73.9 | no — same |
| `qwen3-coder:30b` | 14/21 | 88.6 | **59.1** | yes |
| `qwen3.5:35b-a3b` | 14/21 | 77.6 | **51.7** | yes |
| `gpt-oss:20b` | 16/21 | 58.1 | 44.3 | yes |
| `inkling-2-mini` | 16/21 | 52.6 | 40.1 | yes (separate daemon) |

So the panel used was already the top two by efficiency among models that can actually be
queried. The #1 by this metric, Strata, is a token-in/token-out engine (`strata generate
--pack ... --tokens`), not an HTTP chat endpoint, and launching it would take ~83 GB and
evict the ~49 GB of other agents' models currently resident on the box. Excluded on those
grounds, not because it scored badly.

### Does the efficiency ordering pick a good panel? Partly — a diversity test

The two efficiency winners are both Qwen and both 14/21, and they shared a blind spot
(section 2). A third reviewer from a different family, `gpt-oss:20b` (44.3 useful), was run
on the same brief:

- It **explicitly surfaced the "52 unparsable prose" bucket** — the hole both Qwen models
  missed — though it misjudged it as a *good* control ("actively filters out untestable
  strategies") rather than 17.6 % of hypotheses the hub cannot falsify.
- It invented a number: claimed the comparator fix would "raise the evaluated count from 123
  to 146". 123 + 23 = 146, but those 23 sit outside the 296-row kill-condition audit; the
  arithmetic is neat and the premise is wrong.
- Its critique-of-both-reviews task returned **0 chars at budgets 400, 700 and 1,600** — the
  documented empty-output defect, here at task level. Per the retry rule, three empty
  attempts is a capability failure on that task, recorded rather than retried forever.

Conclusion: rank the panel by useful throughput, but **force at least one cross-family
member**. Efficiency alone selected two siblings, which is what produced the shared blind
spot; the 15-point efficiency gap to `gpt-oss:20b` bought the only reviewer that saw the
unfalsifiable bucket at all.

---

## 8. Depth ladder closed (2026-12-06 21:10Z)

The two slots left open on the fleet page are now measured. Single needle at 50 %,
plus a two-needle 10 % / 90 % pass at the model's own maximum context.

| Model | Max ctx | 32k | 131k | 258k | Two-needle at max | Prefill @max |
|---|---|---:|---:|---:|---|---:|
| `qwen3.5:35b-a3b` | 262,144 | pass | pass | pass (258,258 tok) | both recovered | 1,615 tok/s |
| `qwen3-coder:30b` | 262,144 | pass | pass | pass (258,254 tok) | not run (single-needle only) | 567 tok/s |
| `gpt-oss:20b` | 131,072 | pass | pass (129,191 tok) | n/a | both recovered | 2,680 tok/s |

Prefill decay across depth for qwen3.5: 2,992 → 2,204 → 1,615 tok/s (46 % retained at 262k).
The earlier qwen3-coder 262k "failure" was the 600 s foreground tool bound, not the model:
the same slot passes in 464 s when run in the background, which is what the fleet page now says.

Consequence for the earlier verdict: depth is not a differentiator between these three — all
three retrieve at their ceiling. The differentiator remains the 21-task smoking score
(19 strata / 16 gpt-oss+inkling / 14 coder+qwen3.5) and prefill throughput.

---

## 9. Launch-flag sweep: `-ncmoe 30` / `-fa on` / `-t 8` (2026-12-07)

Question: can the local models be made faster *without* losing quality by changing launch
flags? Measured on the GB10 with llama.cpp 0.8.0-dev (Ollama's bundled `llama-server`, CUDA
backend loaded via `GGML_BACKEND_PATH=cuda_v13/libggml-cuda.so`), ctx 8192, temp 0, median of
three 220-token decodes. The baseline reproduces the earlier Ollama figure (89.8 here vs 88.6
via the API), so the two harnesses agree.

### `qwen3-coder:30b` (48-layer MoE, 3B active)

| Launch flags | Decode tok/s | Prefill tok/s | 16-item quiz |
|---|---:|---:|---|
| defaults (`-fa auto`, 20 threads) | 89.8 | 3018 | 14/16 |
| `-fa on` | 89.9 | 3005 | — |
| `-fa on -t 4` | 89.5 | 3019 | — |
| `-fa on -t 8` | 89.7 | 3033 | — |
| `-fa on -t 20` | 89.7 | 3047 | — |
| `-fa on -t 8`, f16 KV | 89.1 (92.6 on the first pass) | 3057 | 14/16 |
| `-fa off -t 8` (f16 KV only) | 85.9 | 2268 | — |
| `-ncmoe 30 -fa on`, default threads | **15.2** | 1595 | — |
| `-ncmoe 30 -t 4` | 53.5 | 1613 | — |
| `-ncmoe 30 -t 8` | 60.0 (56.7 repeat) | 1620 | 14/16 |
| `-ncmoe 30 -t 10` | 56.3 | 1617 | — |
| `-ncmoe 30 -t 12` | 54.9 | 1614 | — |
| `-ncmoe 30 -t 16` | 50.8 | 1616 | — |
| `-ncmoe 24 -t 8` | 63.5 | 1768 | — |

### `qwen3.5:35b-a3b` (MoE)

| Launch flags | Decode tok/s | Prefill tok/s | 16-item quiz |
|---|---:|---:|---|
| defaults (`-fa auto`, 20 threads) | 79.2 | 2409 | 12/16 |
| `-fa on -t 8` | 78.9 | 2375 | — |
| `-fa on -t 8`, f16 KV | 75.1 | 2274 | — |
| `-ncmoe 30 -t 8` | 57.2 (55.7 repeat) | 1146 | 12/16 |

### What each flag actually does

- **`-fa on` buys nothing.** Flash attention is already what `auto` selects, so forcing it is a
  no-op (89.84 → 89.92). `-fa off` costs 4 % decode and 25 % prefill, and cannot even start with
  the q8_0 V-cache this box uses — llama.cpp refuses to create the context. Keep FA on.
- **`-t 8` is a no-op when the model is GPU-resident** (89.5–89.9 across 4, 8 and 20 threads). It
  matters only when CPU does real work, and then it matters enormously: `-ncmoe 30` at the default
  20 threads gave **15.2 tok/s**, while `-t 8` gave **60.0** — a 3.9× difference from a flag that
  costs nothing. The curve peaks at 8 (t4 53.5, t10 56.3, t16 50.8): the box has 10 Cortex-X925
  performance cores and 10 Cortex-A725 efficiency cores, and every MoE barrier stalls on the slow
  ones. Confirmed independently on a dense CPU-only model through Ollama: `num_thread: 20`
  21.5 tok/s vs `num_thread: 8` 38.2 tok/s (1.8×).
- **`-ncmoe 30` is a straight loss here.** It costs 30–33 % of decode and ~47 % of prefill on both
  models. It exists to move expert weights off a full VRAM pool; on GB10 the CUDA allocator draws
  from the same 128 GB unified memory (112 GB was free), so nothing is gained. Prefill matters more
  than decode for our actual use case — long methodology documents — so offload is doubly wrong for
  the review panel.
- **f16 KV is not a win.** The 92.6 tok/s first pass did not repeat (89.1), and on the 35B model
  f16 was 5 % *slower*. q8_0 KV stays the default; it is also what makes long context affordable.

### Quality: unchanged

The 16-item answer-key quiz is identical under every config: `qwen3-coder:30b` 14/16 for
defaults, f16-KV and `-ncmoe 30`, missing the same two items each time; `qwen3.5:35b-a3b` 12/16
for both defaults and `-ncmoe 30`, again the same four items. None of these flags change what the
model knows — only how fast it says it.

### Why no flag can get much faster

`qwen3-coder:30b` runs at ~90 tok/s because of memory bandwidth, not scheduling: 3B active
parameters at ~4.7 bpw is ~1.76 GB read per token, so 90 tok/s already pulls ~158 GB/s of the
~273 GB/s the GB10 can theoretically supply. Flags cannot exceed that ceiling. The only thing that
does is speculative decoding — which is exactly what Strata's `--spec 4` MTP does, and why it leads
the useful-throughput table at 83.1 despite slower raw decode.

### What to actually run

1. Keep the defaults: flash attention on, q8_0 KV, all layers on GPU. No `-ncmoe` for ≤35B models.
2. If anything ever spills to CPU — a bigger model, a long context, an offload experiment — always
   pin 8 threads. In Ollama that means `"num_thread": 8` in the request options, because its own
   default on this box is 20 and that lands on the efficiency cores.
3. Never `-fa off`, and do not bother switching to f16 KV hoping for speed.

Harness: `reports/localmodelbench_2026-12-06/flag_sweep.py`; raw runs in
`reports/localmodelbench_2026-12-06/flag_sweep_results_2026-12-07.json`.

---

## 10. Follow-up: thread headroom, affinity and speculation (2026-12-07)

Section 9 left two questions open — is `-t 8` really the right number, and can speculative
decoding get past the bandwidth ceiling? Both are answered, and the first one has a sharper
answer than expected.

### The core layout explains the thread curve

The GB10 has 20 cores in two clusters, and they are not numbered in order:

| cluster | cores | cpus | max clock |
|---|---|---|---|
| Cortex-X925 (performance) | 10 | 5-9, 15-19 | 3.9 GHz |
| Cortex-A725 (efficiency) | 10 | 0-4, 10-14 | 2.808 GHz |

Thread curve on `qwen3:4b`, forced CPU-only (`num_gpu: 0`), warm-up run discarded first,
median of three 64-token generations:

| `num_thread` | tok/s |
|---|---:|
| default (Ollama picks 20) | 26.3 |
| 4 | 24.8 |
| 6 | 31.9 |
| 8 | 36.2 |
| **10** | **39.3** |
| 12 | 36.8 |
| 16 | 37.6 |
| 20 | 30.6 |

Ten threads is the peak, eight is within noise of it, and the default of 20 is 25 % below the
best achievable — Ollama's own journal confirms it reads "n_threads = 20" when the request does
not set one. `-t 4` is the worst non-default value because threads 0-3 are all efficiency cores.

### The real rule: threads must not equal the cores available

Pinning the MoE-offload run to the ten performance cores did **not** help, and pinning ten
threads to those ten cores collapsed it:

| `-ncmoe 30` config | decode tok/s |
|---|---:|
| 8 threads, unpinned | 60.0 / 56.7 / 56.8 / 55.3 |
| 8 threads, pinned to the 10 big cores | 56.8 / 55.3 |
| 10 threads, unpinned (20 cores visible) | 56.3 / 56.0 |
| **10 threads, pinned to exactly 10 cores** | **13.6 / 15.4** |
| **20 threads on 20 cores** | **15.2** |

Two independent configurations land on ~15 tok/s, and both are exactly "as many threads as the
process has CPUs". Leaving two cores free restores 55-60 tok/s. So affinity is not the lever —
headroom is. ggml's workers spin between MoE barriers, and once every core is occupied the
scheduler preempts a spinning worker, so every barrier pays for a context switch.

**Recipe: `-t 8` / `"num_thread": 8`, no `taskset`.** It is the value that both matches the
measured optimum and leaves the headroom the barrier code needs.

### `-ncmoe` generalises, and still loses

| model | full GPU | `-ncmoe` | decode delta | prefill delta |
|---|---:|---:|---:|---:|
| `qwen3:30b-a3b` (30 of 48 layers) | 87.5 | 56.9 | −35 % | 3008 → 1544 |
| `gpt-oss:20b` (12 of 24 layers) | 60.3 | 48.7 | −19 % | 3798 → 2270 |
| `qwen3.5:35b-a3b` at 32k (30 of 48) | 78.6 | 56.3 | −28 % | 2511 → 1204 |

The 32k run is the one that could have justified offload, and the full-GPU version is healthy
there: no OOM, 2511 tok/s prefill, 78.6 decode. With 112 GB free there is no context size that
forces experts onto the CPU, so offload remains a pure loss.

### Speculative decoding: nothing for prose, and a weak draft is a trap

The first attempt at this measured "no change" and was wrong — this llama.cpp build requires an
explicit `--spec-type`. Without it, the draft model loads, llama.cpp logs
`no implementations specified for speculative decoding`, and silently decodes normally:

| config | decode tok/s | vs baseline |
|---|---:|---:|
| baseline `qwen3-coder:30b` | 89.1 | — |
| `--spec-type draft-simple`, draft `qwen3:4b` | **31.2** | −65 % |
| `--spec-type ngram-simple` (no draft) | 86.9 | −2.5 % |
| `--spec-type ngram-simple` on `qwen3:30b-a3b` | 85.4 | −2.4 % |

A 4B draft model is not free — it has to be run and its tokens checked — and on free-form prose
the two models diverge immediately, so almost nothing is accepted and the whole thing is slower
than plain decoding. Self-speculation from context n-grams finds nothing to accept either.
Speculation pays on code and repetitive structure with a matched draft; it does not help the
review workload. The ~90 tok/s bandwidth ceiling stands.

### Net effect on the panel

Nothing changes: keep the defaults with all layers on the GPU, set 8 threads the moment CPU does
work, never `-ncmoe` and never `-fa off`. Affinity and speculation are both dead ends here, and
the ceiling is memory bandwidth, not scheduling.

Harness gained `--ctx`, `--filler`, `--draft` and `--spec-type`; annotated runs in
`reports/localmodelbench_2026-12-06/flag_sweep_results_2026-12-07b.json`.

## 11. Can it reach 200 tok/s? Fewer experts, fewer bits, or offload (2026-12-07)

Operator question: is 89.1 the maximum, could we reverse-engineer the model to cut bulk, or move
part of it to the CPU? Target: 200 tok/s while staying smart. Full report:
[`2026-12-07-local-model-200tps-ceiling.md`](2026-12-07-local-model-200tps-ceiling.md).

Parsing the GGUF header rather than guessing from the parameter count: 48 layers, 128 experts,
**8 used per token**, expert FFN 768, and **17.55 GB of the 18.56 GB file is expert weights
(94.6 %)**. A decode step therefore reads ~1.10 GB of experts plus **0.83 GB of always-on weights**
(attention 0.52, LM head 0.24, dense FFN 0.05) — ~1.93 GB/token, which at 89.3 tok/s is ~172 GB/s
of a ~273 GB/s pool.

| config | bytes/token | tok/s | vs base | quiz | code |
|---|---:|---:|---:|---:|---:|
| Q4_K_M, top-8 (shipped) | 1.93 GB | 89.3 | — | 14/16 | 4/4 |
| Q4_K_M, top-6 | 1.65 GB | **101.9** | +14 % | 14/16 | 4/4 |
| Q4_K_M, top-4 | 1.38 GB | 119.3 | +34 % | 14/16 | 3/4 |
| Q4_K_M, top-2 | 1.10 GB | 141.8 | +59 % | 5/16 | 0/4 |
| Q3_K experts, top-8 | 1.65 GB | 96.1 | +7.6 % | 15/16 | 4/4 |
| Q3_K experts, top-4 | 1.24 GB | 123.3 | +38 % | 14/16 | 3/4 |
| Q2_K experts, top-8 | 1.47 GB | 112.6 | +26 % | 12/16 | 4/4 |
| Q2_K experts, top-4 | 1.15 GB | 137.5 | +54 % | 11/16 | 2/4 |
| CPU only (`-ngl 0`) | 1.93 GB | 35.3 | −60 % | — | — |

Quality is now scored with the 16-item key **plus 4 executed Python tasks** — the code is run
against asserts, so a confident-looking but broken answer fails. That is what exposes top-2 and
Q2+top-4: 137 tok/s that cannot write a working `topk`.

The four Q4 points fit `t_ms = 1.45 + 5.05 × GB` within 0.5 % (198 GB/s marginal). At 200 tok/s the
budget is 0.70 GB/token, but the always-on weights alone are 0.83 GB — so even *zero* expert
traffic tops out at **177 tok/s**. 200 requires ~1 B active parameters, i.e. a different model.
Sub-Q4 quantization is also a poor trade on this box: Q3_K saves 16 % of the bytes for 7.6 % speed,
so Q4 top-6 (102, 14/16, 4/4) dominates Q3 top-8 and Q2 top-8 on quality-at-speed.

Offload still loses (CPU-only 35.3, hybrid 60.0): one memory pool, no second bandwidth. And
"use a smaller model" does not help either — `qwen2.5:3b` 97.8, `llama3.2:3b` 98.1, `qwen3:4b` 77.3,
because a 3 B dense reads ~1.9 GB/token, the same as the 30B-A3B. The MoE is already at the
efficiency frontier.

**Recommendation:** top-6 is free (+14 %, no measured loss) via
`--override-kv qwen3moe.expert_used_count=int:6`; do not go below top-4; do not re-quantize below
Q4. 200 tok/s is not a tuning problem on this host. Derived GGUFs were built under
`/tmp/gguf-deriv/` from read-only copies and deleted afterwards; the original blob was never touched.
