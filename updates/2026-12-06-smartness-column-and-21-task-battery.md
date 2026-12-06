# 2026-12-06 — Smarts column: no model gets to look good on TPS alone

## What was wrong

Both fleet speed tables (`fleet-bench-results.html` on **BROKENMERMAIDTEST** and
**AIModelBenchmarks**) ranked by throughput only. The top of the Windows table was:

| # | model | TPS | mermaid |
|---|---|---|---|
| 🥇1 | `win_ollama_qwen3_4b` | **162.5** | **0/6** |
| 🥈2 | `win_ollama_gemma3_4b` | 158.4 | 6/6 |

So the fastest model on the page was the one that solved none of the six diagram tasks — and a
reader sorting by TPS had no way to see that. On the Linux side there was no correctness column at
all: `lin_ollama_qwen3-coder_30b` (82.9 TPS) and `lin_ollama_gpt-oss_20b` (58.1 TPS) were only
distinguishable by speed, even though both had been through SMART4.

The requested outcome: **every entry under Linux carries a smartness score, and fast-but-failing
models are visibly warned about**, so nobody picks a model on TPS alone.

## What was measured

A single 21-task battery — `SMART3` (16 tasks) + `SMART3X` (5 tasks) — run against **every Ollama
model already on disk** (no downloads; disk stayed at 127 G free). Fixed conditions:

* `/api/chat`, `num_ctx=32768` (explicit — the vendored `smart2.call` uses
  `/v1/chat/completions`, which cannot set `num_ctx` and would silently truncate the ~30 k-char
  long-context prompts)
* `think:false`, `temperature:0`, one attempt, exact grading (no LLM judge)
* per-task resume, so a killed run does not restart the battery

| model | score | failed tasks |
|---|---|---|
| `gpt-oss:20b` | **14/21** | bigint_digits, mm_paren_label, mm_state_note, py_expr_eval, py_flatten, py_regex_match, py_roman_strict |
| `qwen3-coder:30b` | **14/21** | bigint_digits, longctx_sum, mm_paren_label, py_csv_quotes, py_flatten, py_roman_strict, transform_strict |
| `qwen3.5:35b-a3b` | **14/21** | logic_puzzle4, longctx_sum, mm_paren_label, py_expr_eval, py_flatten, py_roman_strict, transform_strict |
| `qwen2.5:14b` | 11/21 | bigint_digits, date_business_days, longctx_sum, mm_paren_label, mm_sequence_alt, py_atoi_strict, py_expr_eval, py_flatten, py_roman_strict, transform_strict |
| `qwen2.5-coder:14b` | 10/21 | arith_tiered, bigint_digits, date_business_days, logic_puzzle4, longctx_sum, mm_paren_label, py_csv_quotes, py_expr_eval, py_flatten, py_roman_strict, transform_strict |
| `qwen2.5:7b` | 8/21 | bigint_digits, date_business_days, logic_puzzle4, longctx_sum, mm_paren_label, mm_sequence_alt, mm_state_note, py_csv_quotes, py_expr_eval, py_flatten, py_roman_strict, py_version_cmp, transform_strict |
| `qwen3:30b-a3b` | 8/21 | json_nested, longctx_keys, mm_paren_label, mm_sequence_alt, py_atoi_strict, py_csv_quotes, py_expr_eval, py_flatten, py_regex_match, py_roman_strict, py_version_cmp, py_word_ladder, transform_strict |
| `llama3.2:3b` | 7/21 | arith_tiered, bigint_digits, date_business_days, logic_puzzle4, longctx_sum, mm_paren_label, mm_sequence_alt, mm_state_note, py_csv_quotes, py_expr_eval, py_flatten, py_regex_match, py_roman_strict, transform_strict |
| `qwen2.5:3b` | 6/21 | arith_tiered, bigint_digits, date_business_days, logic_puzzle4, longctx_sum, mm_paren_label, mm_sequence_alt, py_csv_quotes, py_expr_eval, py_flatten, py_median_bugfix, py_regex_match, py_roman_strict, py_version_cmp, transform_strict |
| `qwen2.5vl:7b` | 6/21 | arith_tiered, bigint_digits, date_business_days, logic_puzzle4, longctx_sum, mm_paren_label, mm_sequence_alt, prob_fraction, py_csv_quotes, py_expr_eval, py_flatten, py_median_bugfix, py_roman_strict, py_version_cmp, transform_strict |
| `qwen3:4b` | 5/21 | bigint_digits, json_nested, logic_puzzle4, longctx_keys, mm_paren_label, mm_sequence_alt, mm_state_note, py_csv_quotes, py_expr_eval, py_flatten, py_median_bugfix, py_regex_match, py_roman_strict, py_version_cmp, py_word_ladder, transform_strict |

**The local ceiling is 14/21.** Nothing installed here comes near Strata's 19/21, and the three
models that tie at 14 fail different tasks — `gpt-oss` is the strongest at plain code probes,
`qwen3-coder` at expression parsing, `qwen3.5` at reasoning text.

### Three tasks are failed by all 11 models

`mm_paren_label`, `py_roman_strict` and `py_flatten` went 0/11. That pattern usually means a broken
grader, so each was checked against the recorded responses:

* **`mm_paren_label`** — 10 of 11 emit `A[Process (v2)]` and the Mermaid parser rejects the
  unquoted parentheses (`Parse error on line 2`). The task is solvable in one edit
  (`A["Process (v2)"]`); no local model produced the quoted form. Genuine failure, and the single
  most common real-world Mermaid mistake.
* **`py_roman_strict`** — every failure is a *different* traceback (`expected ValueError for
  'IIII'`, `Character 'M' repeated more than three times`, `invalid literal for int(): 'XIV'`, …).
  Different bugs in different models is the signature of a working grader.
* **`py_flatten`** — bare `AssertionError` on 8 models, plus `'int' object has no attribute
  'items'` and a `SyntaxError`. Real behavioural misses, though this grader's output is the least
  diagnostic of the set (noted here so a future 0/N is not mistaken for a bug).

`longctx_sum` passed only for `gpt-oss:20b`, `qwen3:30b-a3b` and `qwen3:4b` — the rest fell for
distractor invoices and returned any of 4384.5 … 5754.0 instead of 4854.5.

## What changed on the pages

1. **New `Smarts` column**, between `TPS mean` and the range, on both `fleet-bench-results.html`
   files. Measured values only:
   * Ollama rows → the 21-task score above (e.g. `lin_ollama_qwen3-coder_30b` → `14/21`).
   * Strata rows → the score that was already measured for **that** row. `lin_strata_iq3s_32k_1205`
     shows `6/6` (the mermaid battery) because its 21-task run was at 128 k ctx — the tooltip says
     so explicitly. `lin_strata_iq3s_128k` shows `19/21`.
   * `vllm_qwen36` → `—`, because no smartness battery was ever run against that endpoint. It was
     **not** back-filled from another context length.
2. **⚠ warning + red styling** on `win_ollama_qwen3_4b` (162.5 TPS / 0/6) — the fastest row on the
   page is the one that solves nothing.
3. **Tier pages** (`local-models-by-tier.html`, both sites): `21-task` column added after `score`,
   with ⚠ on the fast-but-failing rows — `qwen2.5:3b` (87.1 TPS, 6/21), `llama3.2:3b` (81.8, 7/21),
   `qwen3:30b-a3b` (70.2, 8/21) — plus a paragraph before "Hardware tiers" saying speed rank and
   correctness rank disagree.
4. **New section** `id="smart21-all"` — "Smartness — every installed local model on the 21-task
   battery" — all 11 rows with their failed-task lists, so a reader can see *what* a model cannot
   do, not just how many it got. Linked from the tier pages.
5. Stale "unbenched here" wording about Linux Ollama models removed from both fleet pages;
   changelog entry added to each.

## Verification

* Cell-count check on every table row after patching: 8 cells per row on the speed tables, 7 on the
  tier tables, header/body widths equal. Two earlier patchers had silently dropped a cell by
  rebuilding rows from zipped regex parts — the final patcher splices by offset instead
  (`splice(row, 4, ...)`), and the counts are re-asserted after the write.
* Every Linux row on both speed tables has a non-empty `Smarts` cell; the only `—` is `vllm_qwen36`,
  which has no measurement behind it.
* Scores cross-checked against `.bench_scratch/results/smart21_*.json` (11 files + summary), not
  transcribed by hand.
* Both repos committed and pushed (`eadfcff` BROKENMERMAIDTEST, `85e9e55` AIModelBenchmarks); all
  four live URLs fetched afterwards, HTTP 200, each containing the new column, the ⚠ row and the
  `smart21-all` section.

## Reproduce

```bash
# 21-task battery against the local Ollama daemon (resumes per task, writes smart21_*.json)
python3 /tmp/run_smart21.py --port 11435 --models qwen3-coder:30b,qwen3.5:35b-a3b

# page patch (idempotent; splice by offset, then re-assert cell counts)
python3 /tmp/patch_pages.py
python3 /tmp/add_smart21_table.py
```

## Caveat worth repeating

A 21-task battery is a smoke test, not a benchmark suite. It reliably separates "answers code
questions" from "produces an essay about answering code questions" — the `qwen3` family's recurring
`no python block` failure and `qwen3:4b`'s `done_reason=length` at 3072 tokens are exactly that
failure mode, and they match its 0/6 mermaid result on Windows. Treat the number as a floor.
