# Heretic-style weight surgery, speculative decoding, and why some 2 GB models are smart (2026-12-07)

Follow-up to `updates/2026-12-07-fastest-smartest-local-model.md`. The question behind it:
the smart frontier on this box sits at **115–119 tok/s** and the ask was 200. Are there
techniques — [heretic](https://github.com/p-e-w/heretic) and the ideas around it — that buy real
speed *without* giving up capability, and what is actually going on with small models that punch
above their weight?

Three findings, in order of usefulness:

1. **Speculative decoding is the only technique in this space that cannot cost quality** — and it
   is not available on this box through Ollama. Measured, with the server-log reason.
2. **Tok/s is the wrong target.** On the same gate, a 2.10 GB model answers in **0.04 s** and a
   "faster" model takes **6.48 s**. Effective speed is seconds per correct answer, and the box
   already wins that race by ~160×.
3. **Heretic does not increase decode speed at all** — it edits weights without changing their
   byte count. One of its ideas (output-length shaping) is genuinely speed-relevant, but the
   models that would benefit are the ones whose thinking is the reason they are smart.

---

## 1. Heretic: what it actually does, and what transfers

Heretic (AGPL-3.0, **now archived**) is *training-free model modification*. Its own framing is
accurate: it does not train, it uses "a collection of mathematical techniques to steer behavior
based on contrasting example prompts and matching scorers."

The pipeline:

| piece | what it is |
|---|---|
| **modifier** | **ARA** (Arbitrary-Rank Ablation, default, purpose-built for Heretic) or classic **directional ablation** ("abliteration") with a per-layer ablation-weight kernel, projected abliteration and norm preservation (MPOA) |
| **optimizer** | Optuna **TPE** search over the ablation hyperparameters (rank, per-layer weights) — no gradients, no epochs |
| **scorers** | pluggable; default pair is a **refusal keyword rate** (minimize) and **KL divergence from the base model** (minimize) — i.e. "change the behaviour, stay close to the original distribution" |
| **config presets** | `config.default.toml` (refusals), `noslop`, `nosyco`, `nohumor`, `emotions`, `piqa`, `classifier`, and **`terse`** (shorten responses) |
| **cost** | ~30–40 min on an RTX 3090 for Qwen3-4B; optional `bnb_4bit` to fit VRAM; reproduces byte-identically via ~9 KB manifests ("Grimoire") |

### What does not transfer

**It does not make a model faster.** ARA and abliteration are rank-reducing orthogonalizations
of weight matrices. They change what directions the model can represent; they do not delete
tensors, shrink the file, or reduce the bytes read per token. Decode cost on this box is
`bytes_read_per_token ÷ gather bandwidth` (measured in the precursor report: 1.93 GB/token at
~172 GB/s for the 30B). A heretic build of `qwen3-coder:30b-top6` would read the same 1.93 GB per
token and run at the same ~115 tok/s. Anyone hoping abliteration is a speed trick is going to be
disappointed.

**The practical path is also closed on this box today.** Heretic needs PyTorch/HF weights (or a
HF repo id) plus GPU memory for the full unquantized model, then an export and a re-quantize to
GGUF for Ollama. For the 30B that is a multi-hour detour to arrive at the same throughput.

### What does transfer

**1. The method, not the tool.** Heretic's real lesson is the loop *measure a behaviour with a
cheap scorer → perform one surgical parameter edit → re-measure to prove nothing else broke*.
That is exactly the loop that produced the only speed win in this whole investigation: patching
`qwen3moe.expert_used_count` 8→6 at byte offset 1185, then re-running the gate to show 15/16 and
27/27 were intact. Same discipline, different knob. When we next touch a model, the Heretic
pattern is the right template: define the scorer first (our gate), then edit, then prove.

**2. Output-length shaping is the one speed-adjacent behaviour.** `config.terse.toml` optimizes
for shorter responses. Since wall-clock = `tokens ÷ tok/s`, halving response length halves
latency at constant throughput — a bigger win than any throughput tweak we have found. But look at
what the gate says about our own models:

| model | tok/answer | s/answer |
|---|---:|---:|
| `granite4:micro` | 2 | 0.04 |
| `qwen3-coder:30b-top6` | 3 | 0.08 |
| `qwen3:30b-a3b` | **265** | **3.45** |
| `qwen3:4b` | **468** | **6.48** |

The models we ship already answer in 2–3 tokens. The verbose ones are verbose *because* they
think, and their thinking is what buys them 14/16 instead of 11/16. Ablating the thinking to save
3 seconds makes them a worse `granite4:micro`. There is a real research question in *training a
model to stop thinking when it is done*, but the evidence says it is not a behaviour you can
simply ablate away: on-policy distillation experiments find that distillation "transfers solving
but in thinking mode not stopping", and "the smaller the student, the less of this ability
survives" ([arXiv 2609.37326](https://arxiv.org/html/2609.37326)).

**3. Refusal removal is a reliability win, not a speed win.** A refusal is a wasted turn — the
full cost of the answer with none of the value. On an agent loop that is real money, but it is
not tok/s, and none of the models we ship refuse our gate prompts.

---

## 2. Speculative decoding — the one technique that could actually break the frontier

Speculative decoding is special in this whole space because it is **lossless by construction**:
a small draft model proposes N tokens, the target verifies them in one batched forward pass and
keeps the prefix it agrees with. The output distribution is unchanged. Every other speed lever we
have tested (fewer experts, lower bits, smaller model) trades capability for throughput; this one
does not.

Ollama 0.40.13 has the machinery: an **undocumented `DRAFT` Modelfile instruction** (present in
the parser, absent from the public Modelfile reference) plus `PARAMETER draft_num_predict` (the
parameter *is* documented). `DRAFT` takes a **local GGUF path**, not a registry name.

So it was built and measured:

```bash
cat > /tmp/Modelfile.draft <<EOF
FROM qwen3-coder:30b-top6
DRAFT /usr/share/ollama/.ollama/models/blobs/sha256-7f4030143c1c...  # qwen3:0.6b
PARAMETER draft_num_predict 4
EOF
ollama create qwen3-coder:30b-top6-draft -f /tmp/Modelfile.draft
```

`qwen3:0.6b` is the only installed model that shares the Qwen3 tokenizer with the coder (the
draft must share the target's vocabulary), and it is the fastest coherent thing on the box at
314.7 tok/s.

Same prompt, 300 tokens, 8k ctx, temp 0, model stopped between runs:

| model | tok/s | load | tokens |
|---|---:|---:|---:|
| `qwen3-coder:30b-top6` | **95.0** | 5.07 s | 300 |
| `qwen3-coder:30b-top6-draft` | 94.1 | 8.12 s | 300 |

No gain — and the reason is in the server log, not in the noise:

```
common_speculative_init_result: loading draft model '...sha256-7f4030143c1c...'
spec common_specu: no implementations specified for speculative decoding
```

Ollama **loads** the draft, then reports that this bundled llama.cpp has **no speculative
decoding implementation compiled in**. The feature is a no-op on this CUDA build; the manifest
keeps the `DRAFT` line and the runtime silently ignores it. The 0.9 % difference is noise, and
load time went *up* because a 0.52 GB second model is read for nothing.

**What it would take:** a self-built llama.cpp with `--model-draft`/`-md` (and, for a real win,
EAGLE-3 or an MTP head — llama.cpp's `docs/speculative.md` documents both), served alongside
Ollama or pointed at the same GGUF. Ollama's own release notes show speculative decoding landing
first on the **MLX/Apple** path; the Linux/CUDA path here lags.

**And 200 tok/s would still not be reachable for this model.** The precursor report fitted
`t_ms = 1.45 + 5.05 × GB/token` and showed the always-on weights alone are 0.83 GB/token, which
puts the asymptote with *zero* expert traffic at **177 tok/s**. Perfect speculation cannot beat
that asymptote for `qwen3-coder:30b-top6`; ~150 tok/s is the realistic ambition. Beating 200
requires a model that reads ≲0.7 GB/token, i.e. roughly 1–1.1 B active parameters at 4.5 BPW —
a different model, not a faster one.

---

## 3. The metric that should replace tok/s

The gate already records it. Ranked by **seconds per answer** (all gate v2, same box, same seed):

| model | tok/s | tok/ans | s/ans | knowledge | code | composite | tier |
|---|---:|---:|---:|---:|---:|---:|---|
| `llama3.2:1b` | 209.0 | 2 | 0.02 | 5/16 | 22/27 | 77.3 | USABLE |
| `gemma3:270m` | 446.4 | 3 | 0.02 | 2/16 | 10/27 | 44.2 | TOY |
| `qwen3:1.7b` | 183.2 | 3 | 0.03 | 10/16 | 17/27 | 79.5 | USABLE |
| `qwen3:0.6b` | 314.7 | 7 | 0.04 | 5/16 | 14/27 | 63.4 | TOY |
| `gemma3:1b` | 235.0 | 4 | 0.04 | 7/16 | 19/27 | 62.0 | TOY |
| `granite3.3:2b` | 138.6 | 3 | 0.04 | 9/16 | 21/27 | 77.4 | USABLE |
| **`granite4:micro`** | **118.7** | **2** | **0.04** | **11/16** | **24/27** | **88.9** | **BUILD-READY** |
| `qwen3-coder:30b` | 99.6 | 3 | 0.08 | **16/16** | **27/27** | **100.0** | BUILD-READY |
| `qwen3-coder:30b-top6` | 114.8 | 3 | 0.08 | 15/16 | 27/27 | 98.4 | BUILD-READY |
| `qwen3.5:35b-a3b` | 87.9 | 3 | 0.15 | 15/16 | 27/27 | 98.4 | BUILD-READY |
| `gpt-oss:20b` | 60.5 | 73 | 1.39 | 14/16 | 27/27 | 86.9 | BUILD-READY |
| `qwen3:30b-a3b` | 85.2 | 265 | 3.45 | 14/16 | 24/27 | 83.5 | BUILD-READY |
| `qwen3:4b` | 74.7 | 468 | 6.48 | 14/16 | 20/27 | 69.1 | USABLE |

Read the last three rows against the seventh. `qwen3:4b` **is** 3 more points of knowledge than
`granite4:micro` and takes **162× longer per answer**. A 200 tok/s model that thinks for 400
tokens still loses to a 119 tok/s model that answers in 2 tokens — by two orders of magnitude.
The 200 tok/s wish was a proxy for "feels instant while being right", and on that proxy the box
is already past the target.

The honest caveat: seconds-per-answer is measured on *gate prompts* — short factual and
code-completion questions with a terse expected format. On a genuinely hard question the 30B
would spend its tokens and the small model would simply be wrong, and "fast and wrong" is
infinitely slow. The right reading is the one the role config already encodes: `small_fast` for
the 90 % of agent calls that are short and mechanical, `heavy_code` when 27/27 matters.

---

## 4. Why some 2 GB models are smart, and where the ceiling really is

`granite4:micro` is 2.10 GB (about 3.3 B parameters at 4-bit) and scores 11/16 knowledge, 24/27
code, 88.9 composite — it beats `qwen3:4b` (8 GB class, thinking) on code and beats
`qwen3:1.7b` on both, at 118.7 tok/s. That is not an accident; it is the visible tip of four
things the literature is now clear about.

**1. Distillation, not just pretraining.** Qwen3's sub-4B models are produced by an explicit
"Strong-to-Weak Distillation" pipeline — off-policy distillation from teacher outputs in both
think and no-think modes, then on-policy training — for 0.6B, 1.7B, 4B, 8B and 14B
([Qwen3 tech report](https://arxiv.org/html/2505.09388)). A 1.7B model scoring 10/16 on
arithmetic and 17/27 on executed code is a *distilled* artifact; the same parameter count trained
from scratch on the same tokens would be far worse. The teacher's competence is transferred
through the *outputs*, which is much cheaper than transferring it through parameters.

**2. The data recipe matters more than the data volume.** MobileLLM-R1 shows that strong
sub-billion reasoning emerges from ~2 T **curated** tokens (4.2 T with resampling) rather than
the >10 T assumed necessary ([ICLR 2026 paper](https://proceedings.iclr.cc/paper_files/paper/2026/file/c62fb98c25c2318bf3aca24d3b0fc85e-Paper-Conference.pdf)).
The sharper result is Phi-4-Mini-Reasoning: the same 3.8B model with naive high-quality-data
distillation *degrades* — AIME 10.0 → 6.7 with LIMO, → 3.0 with S1K — while the full recipe takes
it to **57.5**, beating DeepSeek-R1-Distill-Qwen-7B by 3.2 points on Math-500
([arXiv 2504.21233](https://arxiv.org/html/2504.21233)). Small-model capability is a *recipe*
problem. The corollary is uncomfortable: a small model's failures are usually baked into how it
was trained, not fixable by prompting it better.

**3. They are unusually tunable.** An independent 12-model benchmark of fine-tunability finds the
ranking *inverts* size: Llama-3.2-1B and Qwen3-0.6B gain the most from fine-tuning, and 8B models
rank near the bottom because they start strong
([distil labs](https://www.distillabs.ai/blog/we-benchmarked-12-small-language-models-across-8-tasks-to-find-the-best-base-model-for-fine-tuning)).
And the specific weakness our gate keeps finding — arithmetic — is cheap to move locally: 21k
synthetic GSM8K variants fine-tuned with **LoRA on an Apple M4 with 16 GB** took Qwen3-0.6B from
36.5 % → 49.1 % and Qwen3-1.7B from 53.5 % → 66.5 % exact match, with the 0.6B beating an 8-bit
Mistral-7B baseline ([arXiv 2607.18266](https://arxiv.org/html/2607.18266v1)). That is a
consumer-hardware fix for precisely the 5 items `granite4:micro` misses.

**4. There is a hard ceiling, and it is not data.** On-policy distillation work finds every
student improves up to "two ceilings", the first of which is **the student itself**: distilled
single-attempt accuracy stays below the `p@n` the student could already reach in n samples, and
"the smaller the student, the further it stays below the teacher"
([arXiv 2609.37326](https://arxiv.org/html/2609.37326)). This is the best explanation for our
gate's flat pattern: 0.6B → 5/16, 1.7B → 10/16, 2B → 9–11/16, 4B → 14/16, 30B → 15–16/16.
Compositional arithmetic and date reasoning need working memory that 2 B parameters do not have;
format compliance, code synthesis and instruction following fit early. IBM's own numbers show the
same split — `granite-4.0-h-micro` posts IFEval 85.5, HumanEval 80, MBPP 72 but GPQA 30.1 and
MMLU-Pro 44.5 ([model card](https://huggingface.co/ibm-granite/granite-4.0-h-micro)): strong at
surface-level competence, thin on deep knowledge. Our 11/16 is the same phenomenon measured with
a stricter key.

So: small models are smart because they were *distilled from* something smart and *tuned on the
right distribution*, and they stay dumb at exactly the tasks that require holding intermediate
state. No amount of clever inference gets around that; the two legitimate fixes are (a) route the
hard 10 % to the 30B, which `config/local_model_routing.json` now does, or (b) fine-tune the small
model on the failing distribution, which the LoRA result says is a few GPU-hours rather than a
research project.

---

## 5. Test: the non-thinking Qwen3 4B

The worst-looking result for a *capable* small model was `qwen3:4b`: 14/16 knowledge — more than
`granite4:micro` — but 468 tokens and **6.48 s per answer**, because it answers every question by
writing a reasoning trace first. `qwen3:4b-instruct-2507` is the same family with thinking mode
removed. Same gate, same box:

| model | tok/s | tok/ans | s/ans | knowledge | code | json | format | composite | tier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `qwen3:4b` (thinking) | 74.7 | 468 | 6.48 | 14/16 | 20/27 | 0 | 0/2 | 69.1 | USABLE |
| **`qwen3:4b-instruct-2507`** | **94.3** | **3** | **0.06** | 12/16 | **25/27** | **1** | **2/2** | **91.5** | **BUILD-READY** |

Disabling thinking bought **+22.4 composite**, **+5 executed code asserts**, valid strict JSON,
both format checks recovered, and **108× lower latency** — for the price of 2 knowledge items.
It also beats the incumbent default on every capability axis:

| | `granite4:micro` | `qwen3:4b-instruct-2507` |
|---|---:|---:|
| composite | 88.9 | **91.5** |
| knowledge | 11/16 | **12/16** |
| code | 24/27 | **25/27** |
| format | 2/2 | 2/2 |
| tok/s | **118.7** | 94.3 |
| resident | **3.0 GB** | 3.3 GB |
| s/answer | **0.04** | 0.06 |

This is the concrete shape of "small but somehow smart": the 4-billion-parameter model was never
the problem, **the thinking tax was**. The same weights that scored 69.1 with a chain of thought
score 91.5 without one, because the gate's questions and most agent calls do not need deliberation.

It is now role **`balanced`** in `config/local_model_routing.json` (alias `local-balanced`). The
`small_fast` default deliberately stays `granite4:micro`: it was chosen for memory-constrained
agent work, it is still the smaller and faster resident, and swapping a default under a fleet that
is already routing to it is a decision for the operator, not a side effect of a benchmark.

---

## 6. Verdict

**On speed:** nothing here beats ~115 tok/s for the 30 B class except using fewer experts per token,
which is already shipped. Speculative decoding is the only *lossless* lever and this Ollama/CUDA
build cannot do it; a self-built llama.cpp with `--model-draft` is the next realistic attempt, with
a ceiling of ~150 tok/s for this model (177 asymptote, minus imperfect acceptance).

**On 200 tok/s:** it is not a property this box can reach with a 30 B target. Reaching it means
≲1 B active parameters — a different model — and that model now exists in miniature: 12/16 and
25/27 at **0.06 s per answer**. The 200 tok/s wish was a proxy for "instant and right", and on that
proxy the box is already past the target, in 3.3 GB.

**On heretic:** keep the discipline, skip the tool. Its real contribution is the loop *score a
behaviour → make one surgical edit → re-score to prove nothing else moved*, which is exactly how
the only speed win in this investigation was found. Its mechanics (rank reduction, directional
ablation) change what a model can represent, never how many bytes it reads, so they cannot make
anything faster. Do the surgery without a scorer and you get `expert_used_count=2`: 141.8 tok/s,
5/16 knowledge, 0/4 code.

**On small models being smart:** they are distilled from something smart, trained on far more
curated tokens than scaling laws suggest, unusually responsive to fine-tuning, and hard-capped by
their own parameter count on tasks that need intermediate state. That last point is the whole
explanation for our 5-missed-items pattern, and the GSM8K LoRA result says those 5 items are a few
GPU-hours of synthetic data away rather than a different model.

### What is worth doing next, in order

1. **Self-built llama.cpp with `--model-draft`** — the only lossless speed lever left. `qwen3:0.6b`
   is a valid draft (shared Qwen3 tokenizer); measure acceptance rate on code, not just tok/s.
2. **LoRA the 4–5 missed knowledge items** into `balanced` using the synthetic-arithmetic recipe
   ([arXiv 2607.18266](https://arxiv.org/html/2607.18266v1)) — consumer-GPU scale, and the gate is
   already the acceptance test.
3. **EAGLE-3 / MTP drafts** if a target with a published draft head appears (llama.cpp supports
   both; Ollama's own MTP work is MLX-first).

---

## 7. Reproduction

```bash
# speculative decoding attempt
ollama show qwen3:0.6b --modelfile | grep '^FROM'     # blob path for DRAFT
ollama create qwen3-coder:30b-top6-draft -f /tmp/Modelfile.draft
python3 /tmp/bench_draft.py                            # 95.0 vs 94.1 tok/s
journalctl -u ollama --no-pager | grep -i 'speculative'

# token efficiency table (no new compute)
python3 - <<'PY'
import json, glob
rows = {}
for f in glob.glob('reports/localmodelbench_2026-12-07/gate_v2*.json'):
    for r in json.load(open(f))['results']:
        rows[r['model']] = r
for m, r in sorted(rows.items(), key=lambda kv: kv[1]['seconds_per_answer']):
    print(f"{m:26} {r['tok_s']:7.1f} {r['tokens_per_answer']:8} {r['seconds_per_answer']:7.2f} {r['knowledge']}")
PY
```
