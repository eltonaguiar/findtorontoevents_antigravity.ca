# SMART4 — the 6th battery: tie-breaking `py_expr_eval` and long-context recall

**Date:** 2026-12-05
**Scope:** `.bench_scratch/smart4.py`, `.bench_scratch/smart4_merge.py`, both benchmark pages
**Status:** run on all three Strata finalists; results published

## The problem

SMART3 + SMART3X ended in a **19/21 three-way tie** (IQ3_S @128k, Qwen4 Ultra MTP, Gyro-S TQ1_0),
each failing a different pair. A tie is not a rank, and the two shared failure families were each a
*single* task:

- `py_expr_eval` — one 16-assert task. A parser that never gets built and a parser with only
  `-2^2` wrong both score 0.
- `longctx_sum` — one task mixing retrieval, an ignore-VOID instruction and three-term addition.
  A wrong total cannot say which of the three broke.

## Design

Six tasks, one sub-skill each, all closed-form (no LLM judging), same prompts and `temp 0` on every
config.

| Task | Isolates |
|---|---|
| `expr_prec_basic` | `+ - * /` only: binding, left associativity, int-vs-float return shape |
| `expr_pow_assoc` | `^` right-associative, unary minus looser than `^` (`-2^2 = -4`), negative exponent |
| `expr_paren_space` | whitespace anywhere, repeated unary minus, deep nesting |
| `longctx_needle` | one approved code at ~70 % depth among three rejected decoys |
| `longctx_count_void` | exhaustive scan: 5 `STATUS=VOID` records out of 23, ~30k-char ledger |
| `longctx_supersede` | apply a far-away CORRECTION to a FINAL invoice, ignore VOID and DRAFT |

`smart4.py selftest` proves each grader accepts a correct answer **and** rejects the realistic
near-miss (`eval()` for `+ - * /` fails the int-shape assert, left-associative `^` fails
`2^3^2 = 512`, grabbing the first cutover code fails the decoy check, ignoring the correction fails
the total).

## Result — the tie survives

| config | SMART3 | SMART3X | SMART4 | 27-task | fails |
|---|---|---|---|---|---|
| IQ3_S @128k | 15/16 | 4/5 | **5/6** | **24/27** (88.9 %) | `arith_tiered`, `py_expr_eval`, `expr_pow_assoc` |
| Qwen4 Ultra MTP | 15/16 | 4/5 | **5/6** | **24/27** (88.9 %) | `py_expr_eval`, `py_regex_match`, `expr_pow_assoc` |
| Gyro-S TQ1_0 | 15/16 | 4/5 | **5/6** | **24/27** (88.9 %) | `py_atoi_strict`, `py_roman_strict`, `expr_prec_basic` |
| Swift IQ2_XS | 15/16 | 3/5 | not run | 18/21 (85.7 %) | `py_atoi_strict`, `py_expr_eval`, `py_roman_strict` |

The profiles now differ in a way the 21-task set could not show: **Gyro-S fails the *basic*
precedence probe**, while IQ3_S and Qwen4 pass basic and break on the power/unary grammar. That is a
lower-tier failure for Gyro-S, not a higher score. There is still no correctness winner, so the
default stays IQ3_S @128k on the other measured axes (91.8 TPS, 131k context, 6/6 mermaid).

## Two harness bugs found by running it

1. **4 of 5 VOID invoice IDs were outside the generated range** (`INV-5127/5139/5152/5164` vs
   `range(5101, 5124)`). The document contained exactly **one** VOID record while the task asked for
   five; IQ3_S and Gyro-S answered `1` — correctly — and were graded wrong. Fixed to
   `INV-5103/5107/5110/5114/5121`; the prompt now holds 5 VOID / 18 FINAL.
2. **512 max_tokens starved thinking models.** IQ3_S returned empty content on the count task (no
   `VOID_COUNT` in the reply). Raised to 2048 (the budget `longctx_sum` already uses) and re-ran the
   probe on all three configs.

A third measurement — assertion-level credit replayed from stored answers — was **discarded**: the
stored `answer` field is truncated at 6 000 chars, so replay reported `NameError: expr_eval is not
defined` on complete-in-the-server-run code. Its output (`smart4_expr_asserts.json`) was deleted so
it cannot leak into a ranking.

## Verification

- `python3 smart4.py selftest` → **PASS** (6/6 graders accept good, reject the near-miss).
- Prompt build check → 5 `STATUS=VOID`, 18 `STATUS=FINAL`, needle at 70 % depth, supersede total
  `2031.80`.
- `python3 smart4_merge.py` → 27-task ranking above (`results/smart4_ranking.json`).
- Both pages: `<table>`/`</table>` 7/7, `<tbody>`/`</tbody>` 7/7 after the patch.

## Files

- `.bench_scratch/smart4.py` — battery, graders, selftest, `iq3` / `qwen4` / `sweep` phases.
- `.bench_scratch/smart4_merge.py` — 27-task merge and ranking.
- `.bench_scratch/results/smart4_*.json` — per-config results (current).
- `/tmp/patch_smart4.py`, `/tmp/patch_smart4_text.py` — idempotent page patchers.

## Tier tests (Ollama) and Inkling 2 Mini

After the Strata matrix, the installed Ollama models were screened with a lighter 3-probe battery
(`expr_prec_basic`, `longctx_needle`, `longctx_count_void`, thinking disabled, 1024-token caps):

| model | disk | screen | TPS |
|---|---|---|---|
| qwen3-coder:30b | 18.6 GB | **3/3** | 70.0 |
| qwen3.5:35b-a3b | 23.9 GB | **3/3** | 69.2 |
| gpt-oss:20b | 13.8 GB | 2/3 | 54.9 |
| qwen2.5:7b | 4.7 GB | 1/3 | 46.4 |
| qwen2.5-coder:14b | 9.0 GB | 1/3 | 17.4 |
| qwen3:4b | 2.5 GB | 0/3 | 52.4 |
| Strata IQ3_S @128k | native | 2/3 (at the 1024 cap) | 71.2 |

Run at the **standard** SMART4 budget instead, the two leaders diverge sharply:

- `qwen3-coder:30b` → **5/6 (24/27) at 72.2 TPS**, failing `expr_pow_assoc` — the same probe IQ3_S,
  Qwen4 and Gyro-S fail. It genuinely ties the Strata leaders on correctness, ~21 % slower.
- `qwen3.5:35b-a3b` → **0/6**: its reasoning trace consumes the reply budget before the answer starts
  (it passes 3/3 with thinking disabled). A real cost, not a grading artifact.

**Inkling 2 Mini** (Thinking Machines, released 2026-11-20; 26.4B / 3.4B active looped-transformer MoE,
Apache 2.0, ~20 GB, `ollama run inkling-2-mini`) is real and in the Ollama library, but the manifest
requires **Ollama ≥ 0.40.18** and this box runs **0.40.13**. Upgrading Ollama is a system-wide change,
so it was not done unasked; no benchmark number is claimed for it.

Page: `/local-models-by-tier.html` on both benchmark sites, generated by `/tmp/build_tier_page.py`
from `.bench_scratch/results/*.json`.
