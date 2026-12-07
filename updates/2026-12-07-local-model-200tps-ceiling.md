# Can `qwen3-coder:30b` reach 200 tok/s on the gx10? (2026-12-07)

Question: 89.1 tok/s is the current decode rate — is that the maximum? Could we reverse-engineer
the model, cut out bulk, or push part of it to the CPU and go faster? Target: **200 tok/s while
staying smart.**

Short answer:

* 89.1 is **not** the maximum. The best *quality-safe* setting is **101.9 tok/s** (+14 %), and the
  best *usable-at-all* setting is **~119 tok/s** (+34 %) at a measured capability cost.
* **200 tok/s is not reachable** for this model on this box. Not "hard" — structurally ruled out:
  the weights the model reads on *every* token, before a single expert is selected, already cost
  more time than a 200 tok/s budget allows. Fitted asymptote with *zero* expert traffic: **177 tok/s**.
* Moving part of the model to the CPU cannot help: the GB10 has one memory pool, and CPU-only
  decode is 35.3 tok/s (2.5× slower), hybrid is 57 (1.6× slower). There is no second bandwidth to add.

Everything below is measured on this host, `llama.cpp 0.8.0-dev (39febd2ad)`, CUDA v13 backend,
`-fa on`, q8_0 KV, 8k ctx, temp 0. Raw runs:
`reports/localmodelbench_2026-12-06/quant_sweep_results_2026-12-07_200tps.json`.

---

## 1. Where the bytes actually are

Parsed the GGUF header directly (`/tmp/gguf_info.py`, stdlib only) instead of guessing from the
parameter count:

| fact | value |
|---|---|
| architecture | `qwen3moe`, 48 layers, 262k context |
| parameters | 30.53 B total, ~3.3 B active |
| experts | 128 per layer, **8 used per token**, expert FFN width 768 |
| attention | 32 heads / 4 KV heads, head dim 128 |
| on-disk | 18.56 GB, 4.86 BPW (Q4_K_M) |
| **expert weights** | **17.55 GB = 94.6 % of the file** (144 tensors, Q4_K) |
| attention | 0.52 GB |
| LM head (151 936 × 2048, Q6_K) | 0.24 GB |
| dense FFN | 0.05 GB |

So a decode step reads ~1.10 GB of experts (8/128 of 17.55 GB) **plus 0.83 GB of always-on
weights** (attention + LM head + dense) = **~1.93 GB per token**. At 89.3 tok/s that is
**~172 GB/s**, against a ~273 GB/s peak for the unified LPDDR5X pool — i.e. the baseline is already
at ~63 % of theoretical peak, which is a normal-to-good figure for MoE gather traffic.

## 2. Experiment A — fewer active experts (no file change)

`--override-kv qwen3moe.expert_used_count=int:N` is a pure runtime metadata override: no byte of
the model file is touched, nothing is re-quantized, and the original blob is only ever opened
read-only. Quality is scored two ways — the 16-item answer key, and **4 executed Python tasks**
(the returned code is run against asserts, so a plausible-looking but broken answer fails).

| experts used | bytes/token | tok/s | vs base | quiz | code |
|---:|---:|---:|---:|---:|---:|
| **8 (shipped)** | 1.93 GB | **89.3** | — | 14/16 | 4/4 |
| **6** | 1.65 GB | **101.9** | **+14 %** | 14/16 | 4/4 |
| **4** | 1.38 GB | **119.3** | **+34 %** | 14/16 | 3/4 |
| **2** | 1.10 GB | 141.8 | +59 % | **5/16** | **0/4** |

Top-2 is the interesting row: it is the fastest coherent-looking number on the box and it is
**garbage** — 17×23 produced a 77-digit integer, the code test produced `def runs(p Honest
Stack-…)`. This is why speed numbers without a capability gate are worthless.

Top-6 is the free lunch: **+14 % with the same 14/16 and the same 4/4 code.** Top-4 gains another
18 % but starts failing the `topk` tie-break task.

## 3. Experiment B — lower-bit expert tensors, on a copy

Because 94.6 % of the bytes are expert tensors, re-quantizing *only* those is the surgical
version of "cut out the bulk". Built two derived copies with `llama-quantize --tensor-type`
(dense, attention and LM head stay at Q4_K/Q6_K):

```
llama-quantize --allow-requantize \
  --tensor-type ffn_gate_exps=Q3_K --tensor-type ffn_up_exps=Q3_K --tensor-type ffn_down_exps=Q3_K \
  <original blob> /tmp/gguf-deriv/coder30-q3exp.gguf Q4_K_M 8
```

| variant | file | BPW | tok/s | vs base | quiz | code |
|---|---|---:|---:|---:|---:|---:|
| Q3_K experts, top-8 | 12.83 GB | 3.53 | 96.1 | +7.6 % | 15/16 | 4/4 |
| Q3_K experts, top-4 | 12.83 GB | 3.53 | 123.3 | +38 % | 14/16 | 3/4 |
| Q2_K experts, top-8 | 10.02 GB | 2.75 | 112.6 | +26 % | 12/16 | 4/4 |
| Q2_K experts, top-4 | 10.02 GB | 2.75 | 137.5 | +54 % | 11/16 | 2/4 |

Two things to note:

* **Sub-Q4 quantization pays much less than the byte savings promise.** Q3_K removes 16 % of the
  expert bytes and returns only 7.6 %; Q2_K removes 33 % and returns 26 %. The Q3_K/Q2_K dequant
  kernels spend compute that Q4_K doesn't, so part of the bandwidth win is handed straight back.
* **Q2 at top-8 (112.6, 12/16) is dominated by Q4 at top-6 (101.9, 14/16)** on quality and nearly
  matched on speed — i.e. on this box it is better to *use fewer 4-bit experts* than to use more
  2-bit ones. That is a genuinely useful result, and the opposite of the usual "drop the quant" reflex.

Caveat: the copies are re-quantized **from Q4_K_M** (double quantization), so these Q3/Q2 quality
scores are a lower bound versus a Q3_K/Q2_K built from F16.

## 4. The cost model, and why 200 is impossible

Fitting the four Q4_K_M expert points (bytes/token → ms/token) gives:

```
t_ms = 1.45 + 5.05 × GB/token        (5.05 ms/GB ⇒ 198 GB/s marginal)
```

It predicts all four rows within 0.5 % (89.4/102.0/118.8/142.2 vs 89.3/101.9/119.3/141.8), which is
why the rest of this can be reasoned about rather than guessed.

* 200 tok/s ⇒ **5.00 ms/token**.
* The fixed 1.45 ms leaves 3.55 ms for weights ⇒ **0.70 GB/token budget**.
* The **always-on weights alone are 0.83 GB/token** — attention, LM head, dense FFN. They are read
  even if the model selects *zero* experts.
* Extrapolating to zero expert bytes: **177 tok/s**. That is the hard ceiling, and it is 13 % short
  of the target — before any quality consideration.

**To hit 200 tok/s you need a model that reads ≲0.7 GB per token, i.e. roughly 1–1.1 B active
parameters at 4.5 BPW.** Not a smaller quant of this model.

## 5. Why "put some of it on the CPU" makes it worse, not better

The GB10 is a unified-memory part: the CPU and the GPU draw from the same ~273 GB/s LPDDR5X pool.
Offloading layers does not add a second bandwidth; it adds a slower participant and a handoff.

| config | tok/s | vs all-GPU |
|---|---:|---:|
| all 48 layers on GPU (top-8) | 89.3 | — |
| `-ncmoe 30` (30 layers' experts on CPU) | 60.0 | −33 % |
| **CPU only** (`-ngl 0`, 8 threads) | **35.3** | **−60 %** |

The CPU-only number is the informative one: the entire 20-core CPU arm can only reach 35 tok/s on
the same weights, so there is no bandwidth hiding on the other side of the bus to borrow.

## 6. And "just use a smaller, dumber model" doesn't buy 200 either

Measured through the Ollama API on the same box, same prompt, 220-token cap:

| model | class | tok/s |
|---|---|---:|
| `qwen2.5:3b` | 3 B dense | 97.8 |
| `llama3.2:3b` | 3 B dense | 98.1 |
| `qwen3:4b` | 4 B dense | 77.3 |
| `qwen3-coder:30b` | 30 B MoE, 3.3 B active | 89.3 |

A **3-billion-parameter dense model is only 10 % faster** than the 30 B MoE, because decode cost
tracks *bytes read per token*, not parameter count: the 3 B dense reads ~1.9 GB/token at Q4 while
the MoE reads ~1.93 GB. The 4 B dense is *slower* than the 30 B MoE. This is the whole argument in
one table — the 30B-A3B is already sitting on the efficiency frontier of this memory system.

## 7. Verdict

| target | achievable? | config | quality |
|---|---|---|---|
| 89 → 102 tok/s (+14 %) | **yes, today, zero risk** | `expert_used_count=6` | 14/16, 4/4 — unchanged |
| ~120 tok/s (+34 %) | yes | `expert_used_count=4` | 14/16, 3/4 — one code task breaks |
| ~137 tok/s (+54 %) | yes | Q2_K experts + top-4 | 11/16, 2/4 — clearly degraded |
| **200 tok/s** | **no** | needs ≲0.7 GB/token ≈ 1 B active | would be a different, much smaller model |

Recommendation: keep the shipped top-8 default for review/agent work. If throughput matters more
than the last few percent of routing fidelity, `--override-kv qwen3moe.expert_used_count=int:6`
(equivalently `num_expert_used` in a Modelfile) is free speed with no measured capability loss. Do
not go below top-4, and do not bother re-quantizing below Q4 — it is dominated by simply using
fewer 4-bit experts.

## 8. Safety / hygiene

* The original blob `sha256-1194192c…` (18 556 688 736 B, owner `ollama`) was never modified, moved
  or re-registered; it is only ever opened read-only. Verified by timestamp/owner after the runs.
* Derived models were new files under `/tmp/gguf-deriv/` (13.4 GB and 9.8 GB), never added to
  Ollama's store, and **deleted after measurement** — free space went 109.6 → 78 GB → back to 101 GB.
* `ollama ps` empty and no `llama-server`/`llama-quantize` processes left running.
