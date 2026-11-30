# IT-28: making the thick-book arm identifiable (2026-11-30)

The bookDepth fetch for SOL/BNB/XRP/DOGE landed last pass and the thick arm was *still* empty.
Fetching more symbols was never going to fix it, because the cause was not missing symbols — it
was the definition of "thick".

## Why the arm was empty

The registered definition ranks depth with a past-only **expanding** 33rd/67th percentile over a
30-day minimum. On BTCUSDT:

| window | median depth | median q67 it is compared against | rows above q67 |
|---|---|---|---|
| IS | 432,725,130 | 425,750,033 | 54.7 % |
| OOS | **324,838,116** | **435,982,912** | **7.3 %** |

Depth fell ~25 % into the OOS window while the percentile stayed anchored on the deeper, earlier
days. So in the OOS period almost everything is "thin" (77.9 % of rows), the thick cell has
41 non-overlapping hourly rows — under the 60-row floor — and the arm returns
`too few non-overlapping rows`. Call it a regime shift, not a data gap. SOL showed the same shape
(median depth 47.1 M → 39.9 M, 6.4 % thick).

## What was tried

| variant | thickness threshold | thick share OOS | thick arm n |
|---|---|---|---|
| `expanding` (sealed prereg) | expanding, 30-day minimum | 5–24 % | **41 / 30 / 36 — too few** |
| `rolling30d` | 30-day rolling window, past-only | 3–17 % | 61–97 (estimable, barely) |
| `rolling5d` | 5-day rolling window, past-only | 21–31 % | **171–246 in all six** |

A 30-day window does not help because depth declines *inside* every window too — the current value
is still below most of the trailing month. A 5-day local rank is the right measure for a trending
conditioning variable: it asks "is the book thick relative to the last few days", which is what
adverse-selection logic means anyway.

`rolling5d` is a **declared deviation from the sealed prereg** (`prereg_it23_30_2026-11-30.md`
specified expanding). It is reported as a separate variant; the sealed verdict stays the expanding
one. Both live in `research/TAKER_DEPTH_CONDITIONAL_2026-11-30.json` under `variants`.

## Result — the conditional is refuted on a properly populated sample

`rolling5d`, OOS, non-overlapping hourly rows, 4 bp round trip:

| symbol | unconditional | thin n | thin bp | thin t | thick n | thick bp | thick t |
|---|---|---|---|---|---|---|---|
| BTCUSDT | −14.0 | 330 | −2.5 | −0.20 | 187 | −3.3 | −0.27 |
| ETHUSDT | +2.1 | 305 | −19.4 | −1.72 | 226 | +14.4 | +1.09 |
| SOLUSDT | +0.1 | 321 | −4.0 | −0.28 | 240 | +7.8 | +0.58 |
| BNBUSDT | −9.8 | 382 | −7.5 | −0.52 | 193 | +0.7 | +0.04 |
| XRPUSDT | −6.2 | 332 | +10.5 | +0.86 | 246 | −5.6 | −0.58 |
| DOGEUSDT | +2.7 | 372 | −2.8 | −0.25 | 171 | −13.5 | −1.06 |

**No cell reaches |t| ≥ 1.8**, no cell is both ≥ 4 bp better than its unconditional and
sign-consistent IS→OOS, and **all three specifications return 0/6 PASS**.

### The two "hints" from the previous pass were artifacts

| hint (expanding, near-empty arm) | same cell under `rolling5d` |
|---|---|
| SOL thin **+26.9 bp** (t 1.56, IS unmeasurable, n=231) | **−4.0 bp** (t −0.28) |
| DOGE thick **+35.5 bp** (t 1.41, IS +1.6) | **−13.5 bp** (t −1.06) |

Both were produced by an arm holding ~6–17 % of rows — a tail selected by a stale threshold, not a
conditional effect. They are withdrawn.

## Verification

- `python3 tools/research/taker_depth_conditional.py` → three variants, `0/6 PASS` in each.
- Panel diagnostics reproduced above (depth medians, q67 medians, thick share) are stored per
  symbol in the JSON as `depth_median_*`, `q67_median_*`, `frac_thick_*`.
- `pytest tests/test_paper_vol_sizing.py` unaffected (no shared code path).

## Limits

- Three specifications were tried. None passes, so the search was not directed at finding
  significance — but any future PASS under any variant must be discounted for that: it would need
  t ≥ 2.5, not 2, to mean the same thing.
- The panel is still two months with ~24 OOS days (2026-10-01 → 2026-11-29). Even the populated
  arms are ~200 independent hourly observations per cell.
- The 5-day local rank deliberately gives up the ability to detect "historically thick vs
  historically thin"; that question cannot be answered on a sample where the level moves 25 %.
- bookDepth's ask bands are frozen on 5–7 days of 89 (issue #496); the bid side used here freezes
  on 1 day per symbol, so the cells are unaffected.
