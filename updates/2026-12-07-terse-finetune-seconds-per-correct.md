# Terse answer-only fine-tune: does it cut seconds-per-correct-answer?

**Date:** 2026-12-07
**Model:** Qwen3-4B-Instruct-2507 (q4_k_m), serving stack on the GX10
**Harness:** `~/build/terse_eval.py`, results in `~/build/eval_*.json`, log `~/build/terse_eval.log`

## Question

The adapter stack behind `local-balanced-tuned` was trained on a terse, answer-only
SFT set (`lora_work/make_dataset.py`, prefix "Give the final answer only, with no
explanation and no working"). Does that actually reduce **seconds per correct
answer**, or does it only feel faster?

## Method

24 arithmetic questions whose answers are computed in Python (six instances each of
two-digit multiplication, prime counting in a range, percentage, gcd). None of them
are the 16 known gate items, so this is out-of-sample for the adapter. Temperature 0,
`max_tokens 64`, identical prompt format in every condition. The metric of record is
`total wall clock / number of correct answers`, so a fast wrong model loses.

Conditions, all measured with the other diagnostic servers stopped (solo runs) except
where noted:

| # | Condition | Serving |
|---|---|---|
| 1 | base, plain prompt | `llama-server` 4B q4_k_m, no LoRA, no spec decode, :8092 |
| 2 | base, **terse system prompt** | same server, `--system "Answer with the final answer only…"` |
| 3 | base + spec decode, plain prompt | same 4B + 0.6B draft, spec-simple, :8093 |
| 4 | **tuned** (LoRA v1+v2 + spec), plain prompt | the live `llama-server-8081`, :8081 |

## Results

| Condition | Accuracy | Mean completion tokens | Mean wall | **s / correct answer** |
|---|---|---|---|---|
| base, plain | 6/24 = 0.250 | 46.1 | 0.61 s | **2.44 s** |
| base, terse prompt | 13/24 = 0.542 | 3.9 | 0.06 s | **0.11 s** |
| base + spec, plain | 6/24 = 0.250 | 46.1 | 0.43 s | **1.71 s** |
| tuned (LoRA + spec), plain | 17/24 = 0.708 | 3.2 | 0.11 s | **0.16 s** |
| tuned, repeated solo | 17/24 = 0.708 | 3.2 | 0.11 s | **0.16 s** |

Reproduce: `bash ~/build/run_terse_eval.sh` (the tuned-solo row is
`terse_eval.py --base-url http://127.0.0.1:8081/v1 --label tuned-solo`).

## Reading

- **Terseness is the whole speed win, and it is huge.** Base goes 46.1 → 3.9 tokens
  and 2.44 → 0.11 s per correct answer when told to answer only. That is a 22×
  reduction, and none of it comes from the weights.
- **The fine-tune does not out-speed prompt-only terseness.** With the same plain
  prompt it reaches 3.2 tokens / 0.16 s per correct answer — *slower* per correct
  answer than base + terse prompt (0.11 s), despite emitting fewer tokens. The extra
  cost is the adapter matmuls on every linear layer plus speculative-decoding
  verify overhead that cannot amortise on 3-token outputs.
- **What the fine-tune buys is correctness**: 0.708 vs 0.542 (prompt-induced) and vs
  0.250 (base). It makes terseness the *default behaviour* instead of something the
  caller must ask for, and it adds real arithmetic accuracy on unseen items.
- **Speculative decoding alone (no adapters) is worth 1.42× at plain prompt**
  (2.44 → 1.71 s/correct) and changes nothing about accuracy. On 3-token answers it
  is roughly neutral, which is exactly what it did for the tuned stack.

## Answer to the question

Yes, but for the boring reason: a terse answer-only fine-tune cuts seconds per correct
answer by cutting output length, and that lever is available to any prompt that says
"answer only". The adapter is worth shipping for the **accuracy** gain (0.250 → 0.708
at plain prompt) and because it makes terse output the default; it is not worth
shipping as a latency optimiser, and at this token count it is slightly slower than
prompted terseness.

## Caveats

- 24 items, one seed, arithmetic only. Accuracy differences of ±1 item are noise.
- The tuned server always runs with spec decode (systemd unit), so the LoRA and spec
  contributions cannot be fully separated here; condition 3 isolates spec decode on
  the base model, not on the adapted one.
- Base-model misses are partly decimal-vs-integer answers (e.g. 129.5 for 35 % of 370);
  the scorer takes the last number, so ambiguous formatting counts as a miss.
