# `tools/local_model_fanout.py` — and what the local fleet is actually good for

**Date:** 2026-12-08
**File:** `tools/local_model_fanout.py` (new), `tests/test_local_model_fanout.py` (new)

## Why

Two local-consult tools already existed and neither could do this job:

- `tools/consult_multi.py` wraps **nine cloud providers**; it has no Ollama provider.
- `tools/local_gguf_ollama_consult.py` runs the **money-ready prompt** over GGUF paths; the
  prompt is not a parameter.

So there was no way to send an arbitrary prompt to the local fleet, which is the only
inference on this box that costs no quota. `local_model_fanout.py` is that missing piece:
stdlib only, no keys, one model in memory at a time (`keep_alive=0`) so a 12GB card does
not thrash, and every answer written to `--out-dir` with a `manifest.json`.

## Three measured uses

**1. Code review — earned its keep.** Asked two models to red-team the new `check_T1`
logic in `tools/verify_action_plan.py`. Both flagged a crash path; one was real:
`int(summ.get("runnable") or 0)` raises `ValueError` on a non-numeric registry count and
kills the whole 14-row report. Fixed with `_as_int()` (FAIL the row instead of raising).
Their other two claims were false — `jload()` swallows its own errors and the timestamp
parse is already guarded — so 1 of 3 findings survived checking.

**2. Market-data adjudication — not usable.** Asked whether the T4 fill-convention table
proves the ledger is look-ahead or is legitimately fill-stamped. Both models answered
with confidence that it proves the fill-date reading. That claim was **already withdrawn**
in this repo (cycle 50): the two readings predict the same numbers, so the table cannot
separate them. A confident wrong verdict on evidence is worse than no verdict.

**3. Falsifier triage — complementary, not authoritative.** 9 pre-registered strategy
rows (8 real from `docs/strategy_hub/submissions/buffy.json` + 1 synthetic control whose
falsifier is "the strategy stops working"), graded against a hand-checked key:

| model | accuracy | flagged not-testable | flags that survived |
|---|---|---|---|
| `qwen3-coder:30b-top6` | 7/9 | 1 (the control) | 1/1 |
| `qwen3-4b-instruct-2507` | 5/9 | 7 | 3/7 (43%) |
| `qwen3:4b` | — | no answer: spent the whole 700-token budget thinking | — |

The 30B is precise but blind to subtle ambiguity (`20-bar-ATR break-even`, `carry earned`
both passed); the 4B over-flags four genuinely testable falsifiers. Usable as a
**disagreement detector** — where the two disagree, a human should look — not as a verdict.

## Operational notes

- `OLLAMA_HOST` on this box is `0.0.0.0`, a **bind** address with no port. Taken
  literally it yields an unconnectable URL and every run dies with "no models reachable"
  while `ollama` works by hand. `resolve_host()` adds the scheme, defaults the port to
  11434, and maps wildcard binds to loopback.
- qwen3's thinking variants can exhaust `num_predict` before answering; the runner
  surfaces that as `[thinking only]` plus the trace instead of an empty answer.

## Verification

- `python3 tests/test_local_model_fanout.py` — host resolution (wildcard bind, bare host,
  bare IPv6 wildcard, IPv6 loopback, port default, passthrough), installed-model probe
  against an unreachable port, and a full run against a stub HTTP server asserting
  per-model files and `manifest.json`. Two real defects were found by writing this test:
  `OLLAMA_HOST=::` raised inside `urlsplit`, and an IPv6 loopback host was formatted as
  `http://::1:11434` without the brackets a URL requires.
- 3/3 test(s) passed; `python3 -m py_compile tools/local_model_fanout.py` clean.
- Live: 3 models answered in 5.7 s / 11.7 s / 11.0 s; answers and manifest under
  `/tmp/triage_out`.
