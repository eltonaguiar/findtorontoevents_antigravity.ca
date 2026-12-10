# claude-gainer-ml-live: the book is empty because its floor is above the model's ceiling

## What was broken

`claude-gainer-ml-live` has run on schedule every ~2 h and concluded **success** while
`claude_gainer_ml/tracker/claude_live_picks.json` held `picks: []`, `total_active: 0`,
`total_resolved: 0`. The file was fresh (`updated_at` 2026-12-10T00:58:42Z), so this was not staleness:
the producer ran and emitted nothing, and nothing in the log or the file said why.

## Root cause (run 48443444142, 2026-12-10T00:51Z)

Measured from the run's own output:

| quantity | value |
|---|---|
| coins with features | 340 |
| highest `pump_probability` | **0.474** (`CRWVB`, +101.3%) |
| `threshold` (adaptive/default) | 0.65 |
| `sell_threshold = max(threshold - 0.05, 0.15)` | **0.60** |
| `RELATIVE_RANKING_FLOOR` (the fallback) | **0.50** |

So `candidates = [c for c in ranked if p >= 0.60]` is empty, the relative-ranking fallback filters at
`p >= 0.50` and is **also** empty because the best coin is 0.474, and `generate_picks` returns `[]`.

The source records that this exact failure has happened before, at line 114:

```
# ── Adaptive Threshold (v1.5: rebalanced — v1.4 was unreachable, 0 picks for 12 days) ──
```

and line 116: `# v1.5: Reduced boost — model max output ~25%, old 0.55+0.10=0.65 was impossible`.
The fallback that was meant to prevent recurrence was itself "raised from 0.15" to `0.50`, which put a
floor **above the attainable output** once more. A threshold above the model's range cannot be fixed
by a fallback that sits above it too.

## What this change does

No trading behaviour is altered — the thresholds are left exactly as they are, because lowering them is
a quality decision for the owner, not a bug fix. Instead the emptiness becomes **legible**:

1. `generate_picks` prints a `::warning title=claude-gainer book stays empty::` naming the sell
   threshold, the relative floor, and the highest probability across all ranked coins.
2. `claude_live_picks.json` gains `top_probability`, `relative_floor` and `empty_reason`, so every one of
   the file's consumers can tell "nothing qualified" from "the scanner is healthy".

Before: a green run, an empty book, no explanation. After: the same book, with the reason recorded.

## Verification

- `py_compile` clean on the patched file.
- Validated by dispatching this workflow on the branch (`gh workflow run claude-gainer-ml-live.yml --ref
  fix/gainer-empty-book-277`) and reading the run log for the new warning plus the new keys in the
  committed JSON — a fix here is not claimed until that run shows them.

## Not fixed, deliberately

The thresholds themselves. 0.65 was already recorded as impossible ("model max output ~25%") and the
observed ceiling is 47.4%, so the current configuration cannot emit a pick. Choosing the replacement is
a strategy decision with real money implications; this change only guarantees that the next reader is
told the truth instead of seeing a green scanner with an empty book.
