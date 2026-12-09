# Fastest *and* smartest model on the gx10 (2026-12-07)

Three jobs: ship the top-6-expert model, find out whether a ~1B-active model is actually
available and usable on this box, and make the quality gate trustworthy enough that a fast
number cannot buy a passing grade.

---

## 0. The answers

| question | answer |
|---|---|
| Can we ship top-6 as a real model? | **Yes** — `qwen3-coder:30b-top6`, **99.6 → 114.8 tok/s (+15.2 %)**, quiz 16/16 → 15/16, executed code 27/27 unchanged. |
| Is a ~1B-active model available? | **Yes.** `llama3.2:1b` (1.24 B, Q8_0) runs at **209.0 tok/s**, `qwen3:0.6b` at **314.7 tok/s**. 200 tok/s was never a hardware limit. |
| Would it work on the GX10? | **It runs fine — it just isn't smart.** Same gate: 5/16 knowledge versus 16/16 for the 30 B. Fastest *and* smartest is the 30 B at top-6. |
| Is 200 tok/s available *and* smart? | **No.** Everything at 200+ scores ≤ 7/16 on facts. The frontier is flat at **115–119 tok/s** in every weight class — see §8. |
| Was the old gate trustworthy? | **No.** It scored three harness artefacts as model failures. Gate v2 fixes them and is now in the repo. |

---

## 1. Shipping top-6 as a model

The runtime override used in the previous investigation
(`--override-kv qwen3moe.expert_used_count=int:6`) is a llama.cpp flag. Ollama has no
equivalent: a Modelfile with `PARAMETER num_expert_used 6` is rejected outright —

```
$ ollama create moe-param-test -f Modelfile
Error: unknown parameter 'num_expert_used'
```

So the setting has to be baked into the weights file. The trick is that
`expert_used_count` is **header metadata, not tensor data**: the KV block sits before the
tensor-info block, so rewriting the existing `uint32` in place changes no offsets and no
tensor bytes.

```bash
# 1. copy the blob (never the original)
cp /usr/share/ollama/.ollama/models/blobs/sha256-1194192c... /tmp/gguf-deriv/coder30-top6.gguf

# 2. patch one u32 (Qwen3MoE metadata, type 4 = uint32)
python3 /tmp/gguf_patch_kv.py /tmp/gguf-deriv/coder30-top6.gguf qwen3moe.expert_used_count 6
# patched qwen3moe.expert_used_count: 8 -> 6 at byte offset 1185 (type 4)

# 3. register it as its own model
ollama create qwen3-coder:30b-top6 -f Modelfile   # FROM the patched copy + the stock template

# 4. drop the copy — the store now holds its own blob
rm /tmp/gguf-deriv/coder30-top6.gguf
```

Resulting model: `qwen3-coder:30b-top6`, 18.56 GB, Q4_K_M, 30.5 B parameters.

### Does the patch actually take effect through Ollama?

Same prompt, temp 0, seed 42, 220-token cap, 3 runs each:

| model | tok/s | delta |
|---|---:|---:|
| `qwen3-coder:30b` (top-8, shipped default) | 84.7 | — |
| `qwen3-coder:30b-top6` | 96.5 | **+13.9 %** |

Independent of the probe: the quality gate reports **99.6 → 114.8 tok/s (+15.2 %)**. That
matches the llama.cpp measurement of +14 % (89.3 → 101.9), so the gain is real and not an
engine artefact. Ollama runs ~11–13 % faster in absolute terms than the llama-server
harness did, most likely because this box sets `OLLAMA_KV_CACHE_TYPE=q4_0` where the
harness used q8_0 — same delta either way.

Quality cost: one knowledge item. Top-6 answers
*"three days after tomorrow, if today is Tuesday"* as **Thursday** instead of Saturday.
Executed code is 27/27 on both. All eight code tasks still compile and pass every assert.

---

## 2. The ~1B question: available, fast, and not smart

Everything below is measured through the Ollama API on the same box, same gate, same seed,
`temperature 0`, 8k context. "GB/token" is the model file size — for a dense model every
weight is read on every token; for the MoE it is the top-k experts plus the always-on
weights.

| model | params | file | GB/token | tok/s | implied GB/s | knowledge | code | tier |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `qwen3:0.6b` | 0.75 B | 0.52 GB | 0.52 | **314.7** | 163 | 5/16 | 14/27 | TOY |
| `llama3.2:1b` | 1.24 B | 1.32 GB (Q8) | 1.32 | **209.0** | 276 | 5/16 | 22/27 | USABLE |
| `qwen3:1.7b` | 2.03 B | 1.36 GB | 1.36 | **178.1** | 242 | 10/16 | 17/27 | USABLE |
| `qwen3:4b` | 4.02 B | 2.50 GB | 2.50 | 74.7 | 187 | 14/16 | 20/27 | USABLE |
| `qwen3-coder:30b-top6` | 30.5 B MoE | 18.56 GB | 1.65 | 114.8 | 189 | **15/16** | **27/27** | **BUILD-READY** |
| `qwen3-coder:30b` | 30.5 B MoE | 18.56 GB | 1.93 | 99.6 | 192 | **16/16** | **27/27** | **BUILD-READY** |

Three things fall out of that table.

**200 tok/s is reachable and was never a hardware question.** Every sub-2 B row clears it.
The previous report's 177 tok/s ceiling was a ceiling *for this 30 B model*, because its
always-on weights alone (attention + LM head + dense FFN) cost 0.83 GB/token. A 1.2 B model
reads 1.32 GB/token total and simply streams less.

**The 30 B MoE is bandwidth-starved by indirection, not by size.** It sustains ~190 GB/s,
while the 1.3–1.4 GB dense models hit 250–282 GB/s. Same memory system, same box. Expert
gather is a scattered read pattern; a dense model is one long sequential sweep. This is why
a 30 B-with-3.3-B-active does not behave like a 3.3 B dense model — the *bytes* are similar
but the *access pattern* is not.

**Below ~1 GB, the box is latency-bound, not bandwidth-bound.** `qwen3:0.6b` reads 0.52
GB/token and only sustains 163 GB/s — per-token kernel dispatch and launch overhead start to
dominate. So the practical sweet spot for raw speed sits around 1.2–1.4 GB, not as small as
possible.

And the quality column is the whole argument. The knowledge spread is brutal: 5/16 for
`llama3.2:1b` against 16/16 for the 30 B. `llama3.2:1b` is a code-shape memoriser — 22/27 on
executed code — that believes hex FF is 177, that 1+2+…+100 is 5053, and that 15 % of 240 is
14.4. It will write you a plausible function and be wrong about the arithmetic inside it.

`qwen3:4b` is the odd row: 14/16 knowledge, 20/27 code — respectable — but **0 on strict
JSON and 0/2 on format compliance**. It cannot stop reasoning long enough to emit a bare
`READY`, and its JSON arrives wrapped in prose. Capability without instruction-following is
not a drop-in replacement for an agent loop.

---

## 3. The trap: thinking models make tok/s meaningless

`qwen3:4b` looks respectable at 74.9 tok/s. It is not. It spends a median of **468 tokens
and 6.43 seconds to answer one short factual question**, because it reasons first and answers
after. Its reasoning frequently runs past 1,200 tokens and it will not answer at all until it
stops thinking.

| model | tok/s | tokens/answer | seconds/answer | answers per minute |
|---|---:|---:|---:|---:|
| `llama3.2:1b` | 209.0 | 2 | 0.02 | ~3,000 |
| `qwen3:1.7b` | 178.1 | 3 | 0.03 | ~2,000 |
| `qwen3-coder:30b-top6` | 114.8 | 3 | 0.08 | ~750 |
| `qwen3-coder:30b` | 99.6 | 3 | 0.08 | ~750 |
| `qwen3:4b` | 74.7 | **468** | **6.48** | **~9** |

So the "fast" small model is **80× slower per answered question** than the 30 B. Any
tok/s-only benchmark that includes a thinking model is reporting the speed of the wrong
quantity. The gate now records `tokens_per_answer` and `seconds_per_answer` for exactly this
reason — raw tok/s alone is in the JSON, but no tier is awarded on it.

The same defect explains `qwen3:4b`'s first code score. At a 2,500-token budget it appeared
to score 3/27 — but the code was not wrong, it never got written. Given 6,000 tokens it
produces a working `rle` at token 1,499, and the final score is **20/27**. The gate now
retries a truncated code task once at 6,000 tokens and records `retried: true`, so the cost
shows up as tokens instead of as a capability failure. Without that retry the published
number would have been 3/27 — a 7× understatement of the model, caused entirely by the
harness.

---

## 4. Gate v2 — and the three bugs it caught in the old one

`tools/local_model_quality_gate.py` scores six dimensions and **vetoes** the run on
degeneracy:

| dimension | weight | how it is scored |
|---|---:|---|
| knowledge | 25 | 16 short-answer items, extracted final answer, exact match |
| code | 30 | 8 tasks, generated Python **executed** against 27 asserts |
| json | 10 | strict `json.loads` + key/type validation, no fences allowed |
| format | 10 | exact single token; exactly four lines, no numbering |
| needle | 15 | a code hidden at 50 % depth in ~2.6 k tokens of filler |
| degeneracy | 10 | automatic scan of every response |

Hard vetoes: knowledge and code both near chance (a collapsed router), or more than 25 % of
responses degenerate (trigram loop, line loop, control characters, refusal).

Tiers: `BUILD-READY` (composite ≥ 80, code ≥ 7/8, needle found, no degeneracy),
`USABLE` (≥ 65, code ≥ 5/8), `TOY`, `GARBAGE`.

### Bugs it caught in the first gate — all three made models look worse than they are

1. **The gate was talking to `0.0.0.0`.** This box exports `OLLAMA_HOST=0.0.0.0` (a *bind*
   address, not a connectable one, and with no port). Every request failed and all six
   models scored `GARBAGE` with 0 tok/s. Now normalised to `127.0.0.1:11434`.
2. **A 64-token cap scored the reasoning trace as the answer.** `qwen3:4b` scored 0/16
   knowledge and reported `no function returned` on all eight code tasks. It was never
   truncation-aware, so the gate blamed the model for its own budget.
3. **Chain-of-thought leaks into `response`.** With `think=false` some models ignore the
   flag and emit their reasoning inline, then the answer. Answer extraction now prefers
   `\boxed{}`, then the last line, and strips an `answer:` prefix; it also reads the
   `thinking` field when `response` comes back empty, which is what happens when
   `think=true` succeeds.

A benchmark that only ever fails the model is not measuring the model. Each of these was
found by asking "is this result plausible?" before publishing it — the 0/16 for a 4 B
general model was the tell.

---

## 5. Verdict

| want | model | tok/s | quality |
|---|---|---:|---|
| **fastest that is still smart** | `qwen3-coder:30b-top6` | **114.8** | 15/16, 27/27 code, needle ok |
| maximum quality | `qwen3-coder:30b` | 99.6 | 16/16, 27/27 |
| best small model (see §8) | `granite4:micro` | 118.7 | 11/16, 24/27 — 2.10 GB, tool-calling |
| fastest usable chat | `llama3.2:1b` | 209.0 | 5/16, 22/27 — arithmetic unreliable |
| fastest at all | `qwen3:0.6b` | 314.7 | 5/16, 14/27 |

If the goal is throughput on short, well-specified code edits, `qwen3-coder:30b-top6` is the
pick: 15 % faster, all code tests pass, one knowledge item lost. For anything where the
model must reason about numbers or dates, the 1 B class is not a trade worth making: it is
2× faster per token but only one third as accurate on facts, and the 4 B thinking model that
is accurate spends 81× longer per answered question.

---

## 6. Reproduction

```bash
# the gate, on any set of installed models
python3 tools/local_model_quality_gate.py \
  --models qwen3-coder:30b,qwen3-coder:30b-top6,llama3.2:1b,qwen3:0.6b \
  --out reports/localmodelbench_2026-12-07/gate_v2.json

# re-run the shipped top-6 build from scratch
python3 tools/gguf_patch_kv.py <copy.gguf> qwen3moe.expert_used_count 6
ollama create qwen3-coder:30b-top6 -f Modelfile
```

Raw results: `reports/localmodelbench_2026-12-07/gate_v2.json` (per-item answers, executed
code, token counts, wall times).

---

## 7. Hygiene

* The original blob `sha256-1194192c…` was never modified: same size (18 556 688 736 B), same
  `ollama:ollama` owner, unchanged mtime (Nov 29 15:01) after the whole exercise.
* top-6 was built from a **copy** in `/tmp/gguf-deriv/`, registered as a new model, and the
  copy deleted once the store had its own blob. Free space never dropped below 61 GB.
* The new model is a separate tag (`qwen3-coder:30b-top6`); `qwen3-coder:30b` still points at
  the untouched 8-expert blob, so nothing that already references the default changes.
* **Disk cost:** the store now holds a second 18.56 GB blob for the patched copy
  (`sha256-39e2c024…`). That is the price of a first-class tag — Ollama will not share a blob
  whose digest changed. Free space 80 GB on a 916 GB volume; `ollama rm qwen3-coder:30b-top6`
  reclaims it, and the original model is unaffected.
* No model was re-quantized in this round, and no upstream file was touched.

---

## 8. Second pass — hunting a *smart* ~1B (later the same day)

The first ladder put 200+ tok/s only in models that fail the knowledge key, which raises the
obvious follow-up: does a *newer* small model do better per byte? Pulled the four strongest
candidates in the fast class and re-ran the identical gate. `qwen3:1.7b` is carried over as
the incumbent for comparison.

| model | params | file | tok/s | knowledge | code | json | format | needle | composite | tier |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `gemma3:270m` | 0.27 B (Q8_0) | 0.29 GB | **446.4** | 2/16 | 10/27 | 0 | 1/2 | ✓ | 44.2 | TOY |
| `gemma3:1b` | 1.00 B | 0.81 GB | **235.0** | 7/16 | 19/27 | 0 | 1/2 | ✓ | 62.0 | TOY |
| `qwen3:1.7b` (incumbent) | 2.03 B | 1.36 GB | 183.2 | 10/16 | 17/27 | 1 | 2/2 | ✓ | 79.5 | USABLE |
| `granite3.3:2b` | 2.5 B | 1.55 GB | 138.6 | 9/16 | 21/27 | 1 | 1/2 | ✓ | 77.4 | USABLE |
| **`granite4:micro`** | **3.4 B** | **2.10 GB** | **118.7** | **11/16** | **24/27** | 1 | 2/2 | ✓ | **88.9** | **BUILD-READY** |

**Nothing ≤ 1 GB is close.** `gemma3:1b` is the best 1 B tested and still fails strict JSON
and half the format checks; `gemma3:270m` answers 2 of 16 facts at 446 tok/s. The 200+ tok/s
band stays at 2–7/16 regardless of family — Qwen, Llama, Gemma alike. A 1 B model is not
"slightly worse"; it is a different capability class.

**`granite4:micro` is a real find, and it is not about speed.** 3.4 B, 2.10 GB, tool-calling
capable, and the **only model other than the 30 B coders to clear BUILD-READY**: 11/16
knowledge, 24/27 executed code, strict JSON, both format checks, needle recovered, no
degeneracy. It sustains 249 GB/s (2.10 GB × 118.7 tok/s), the same dense-streaming rate as
the other small denses.

Its 118.7 tok/s against top-6's 114.8 is a 3 % difference — inside run noise. What it buys is
**memory: 2.10 GB instead of 18.56 GB, an 8.8× reduction**, for 4 knowledge items and 3 code
asserts. On a box where a second 18.56 GB blob is real disk, that is the trade most
deployments actually want, and it is the model to reach for when the 30 B does not fit.

The frontier is therefore flat. **Smart tops out at ~115–119 tok/s on this hardware**, and
the decision at that speed is memory, not throughput: 18.56 GB for 15/16, or 2.10 GB for
11/16. 200 tok/s remains available — you just pay for it with the knowledge key.

```bash
python3 tools/local_model_quality_gate.py \
  --models granite4:micro,granite3.3:2b,gemma3:1b,gemma3:270m \
  --out reports/localmodelbench_2026-12-07/gate_v2_smart1b.json
```

---

## 9. Does a bigger total with a small active set break the frontier?

§8 left the smart frontier flat at 115–119 tok/s. The obvious remaining hope is a *large
total / small active* MoE: 20–35 B of weights with ~3 B active should cost the bandwidth of
3 B and buy the knowledge of 30 B. Three models of exactly that class were already on disk,
so they were put through the identical gate, one at a time, same seed, 8k context.

| model | total / active | file | tok/s | tok/answer | s/answer | knowledge | code | json | format | composite | tier |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `qwen3.5:35b-a3b` | 35 B / ~3 B | 22 GB | **87.9** | 3 | 0.15 | **15/16** | **27/27** | 1 | 2/2 | **98.4** | BUILD-READY |
| `qwen3:30b-a3b` | 30.5 B / 3.3 B | 18 GB | 85.2 | 265 | 3.45 | 14/16 | 24/27 | 1 | 0/2 | 83.5 | BUILD-READY |
| `gpt-oss:20b` | 21 B / 3.6 B | 12 GB | 60.5 | 73 | 1.39 | 14/16 | **27/27** | 1 | 0/2 | 86.9 | BUILD-READY |
| `qwen3-coder:30b-top6` (reference) | 30.5 B / top-6 | 18.56 GB | **114.8** | 3 | 0.08 | 15/16 | 27/27 | 1 | 2/2 | 98.4 | BUILD-READY |

**No. The frontier does not move.** The best of the class is 87.9 tok/s — **23 % slower**
than the top-6 coder — and the worst is 60.5, less than half. Nothing in the class reached
100, let alone 200.

**The 35 B is not just slower, it is dominated.** `qwen3.5:35b-a3b` ties `qwen3-coder:30b-top6`
exactly: same 98.4 composite, same 15/16 knowledge, same 27/27 executed code, same strict
JSON, same 2/2 format. It reaches that tie with a **22 GB** resident model instead of
18.56 GB and at **87.9 tok/s** instead of 114.8. There is no axis on which it wins.

**The other two only look BUILD-READY.** `qwen3:30b-a3b` and `gpt-oss:20b` pass the tier rule
on the strength of code and needle scores, but both score **0/2 on format compliance** and
both are thinking-bound: 265 and 73 tokens per answered question. `gpt-oss:20b` costs
**1.39 s per answer** against 0.15 s for the 35 B. A model that cannot emit a bare `READY`
and spends a second per short answer is not an agent-loop model, whatever its composite says.

### Why the class cannot win

§2 measured this box's expert-gather ceiling at **189–192 GB/s** on the 30 B MoE, against
250–282 GB/s for dense models of the same size. Throughput in this class is

```
tok/s  =  gather bandwidth  /  bytes moved per token
```

Adding *total* parameters at a constant *active* count does not add arithmetic per token — it
adds bytes: larger always-on attention and embedding weights, and a wider expert set to
gather from. The gather path is already saturated, so the only two ways out are more gather
bandwidth (not available on this box) or fewer bytes per token. That second lever is exactly
what the top-6 patch is: it drops one of eight experts per token and moves 99.6 → 114.8. It
is still the only change in this whole investigation that moved the number.

So the practical table for this box is now closed:

| you want | model | footprint | tok/s | knowledge |
|---|---|---:|---:|---:|
| smallest that is still an agent | `granite4:micro` | **2.10 GB** | 118.7 | 11/16 |
| fastest *and* smartest | `qwen3-coder:30b-top6` | 18.56 GB | **114.8** | 15/16 |
| max knowledge | `qwen3-coder:30b` | 18.56 GB | 99.6 | 16/16 |
| bigger MoE, no gain | `qwen3.5:35b-a3b` | 22 GB | 87.9 | 15/16 |

Caveat on this section: one gate run per model (~50 calls each, median tok/s), 8k context,
one box, models run individually. The 3 % gap between `granite4:micro` and top-6 is inside
noise; the 23 % gap between the second-best MoE and top-6 is not.

```bash
python3 tools/local_model_quality_gate.py \
  --models qwen3.5:35b-a3b,qwen3:30b-a3b,gpt-oss:20b \
  --out reports/localmodelbench_2026-12-07/gate_v2_moe35b.json
```
