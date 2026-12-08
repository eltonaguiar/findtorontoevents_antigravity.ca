# H-324 (resid+gate) pre-registered, and the keyed fill reordered onto the largest blocks

2026-12-08 · PAPER ONLY · branch `fix/consult-multi-key-repair`

Three threads from one request: (1) give the `resid`+gate lb21 cell a forward clock *if
it deserves one*, (2) extend the keyed fill to the largest remaining unpriced blocks
and report coverage movement, (3) review retiring the 21-bar family (separate doc:
`2026-12-08-lb21-family-retirement-review.md`).

---

## 1. H-324 filed — as a differential, not a standalone claim

`tools/preregister_pit_breadth.py` now takes `--variant {breadth,resid_gate}`.
`breadth` is H-323 as before (re-running prints "already registered as H-323 …
nothing to do"). `resid_gate` filed **H-324**
(`lb21_top10_h63_resid_gate_forward`):

| cell (PIT membership, 10 bps, hold 63) | n | mean % | t_raw | t_clustered |
|---|---|---|---|---|
| `ret` k=10, no gate — **H-323** | 3710 | 4.16 | 7.66 | 5.02 |
| `ret` k=10, gate | 2790 | 3.98 | 9.16 | 5.62 |
| `resid` k=10, no gate | 3710 | 4.55 | 7.90 | 5.55 |
| `resid` k=10, gate — **H-324** | 2790 | 4.27 | 8.68 | **6.03** |

It is the maximum cell of the 64-cell grid, so it was selected on the data it is scored
on. Decomposed, the two mechanisms do different work:

* **the residual carries the mean** — `ret`→`resid` at fixed gate: +0.29 pp, t +0.41;
* **the gate carries the t-stat and costs mean** — at fixed residual: mean 4.55→4.27,
  t 5.55→6.03, trades 3710→2790.

So the gate is pre-registered as **risk control**, never as extra return per trade.
Because every one of its trades is also an H-323 trade on the same month-ends, H-324 is
filed with `nested_variant_of: lb21_top10_h63_forward` and an acceptance criterion the
sibling does not need:

```
beats_sibling: on the SAME forward month-ends, mean net must exceed
               lb21_top10_h63_forward's, at >= 24 paired entry-month clusters
```

and a matching kill clause (f). A regime gate that does not pay forward is noise, and a
higher backtest t is not a substitute for that comparison.

Registry delta: **+86 lines, 0 deletions** (`git diff -U0 … | grep -c '^-[^-]'` → 0).
Idempotent: second run → "already registered as H-324 … nothing to do".

**Caveat:** the numbers above come from the committed sweep artefact, generated against
**792** priced constituents. Coverage is now 796. A re-run will move them by a hundredth
of a t at most, and the forward clock re-runs the same code from zero anyway, so the
artefact was not regenerated for this note.

---

## 2. The keyed fill: order was the allocation policy

`--fetch-keyed` walked the queue **alphabetically** — the first 40 letters of the
alphabet, not the 40 names that cost the PIT test the most visibility. With ~40
answers/hour and 414 names left, order *is* the policy.

New `tools/keyed_fill_blocks.py` ranks the unpriced ex-members by **unpriced
member-months** (month-ends on which the ticker was an index member and had no series)
and reports them in blocks:

| era (last index year) | tickers | unpriced member-months |
|---|---|---|
| 2010s | 121 | 16,606 |
| 2000s | 170 | 13,636 |
| 2020s | 54 | 8,672 |
| 1990s | 69 | 1,802 |

| if the top N were priced | projected median | gain |
|---|---|---|
| N = 10 | 78.1 % | +2.0 |
| N = 20 | 80.1 % | +4.0 |
| N = 40 | 84.5 % | +8.0 |

Top of the queue: `BK×364, MMC×360, K×359, IPG×358, WBA×355, HES×354, MRO×346,
CMA×341, PKI×328, GPS×313, SEE×308, JWN×293, RTN×291, CBS×287, TMK×283, CA×274,
CTXS×274, PX×273, TWX×269, TGNA×257`.

Two things this made visible:

* the ranking and the fetcher must not disagree, so the weight lives in
  `index_constituents.unpriced_ranked()` and both callers import it;
* the tool must not publish a second "median coverage" — it quotes the **published PIT
  figure** and shows only its own projection *gain*. Its own calendar month-end basis
  reads 76.1 % against PIT's 76.3 % on the trading calendar; that 0.2 pt is now printed
  as a labelled basis difference instead of two rival numbers.

Crontab `:05` line changed: `--fetch-keyed --limit 40` → `--fetch-keyed --ranked 40`
(an explicit `--tickers` list still wins, because a named set encodes a judgement a
weight cannot).

**Quota:** both manual batches this cycle stopped at
`STOP: keyed source out of hourly quota after 0/12 (0 OK)` and `0/3 (0 OK)`. Per the
existing design nothing was recorded for the unasked ticker — a config/quota stop is not
a data verdict, so it must not become `FAILED`.

---

## 3. Coverage that cost no quota: local rename adoption

The top block is mostly names that changed ticker rather than died, and their successors
are **already cached** — so the old symbol can be rebuilt locally by clipping the
successor's bars to the old symbol's membership window. New
`index_constituents.py --adopt-renames` does exactly that, `same_entity` rows only
(an acquisition mapping would invent a return nobody could have earned).

Added two verified rows to `data/index_constituents/ticker_renames.json`:

| from | to | changed | why same entity |
|---|---|---|---|
| `PKI` | `RVTY` | 2023-05-16 | PerkinElmer renamed Revvity; upstream ends PKI exactly on the rename date |
| `PX` | `LIN` | 2018-10-31 | Praxair was the surviving legal entity of the Linde merger and was renamed Linde plc |

Result: `PKI ← RVTY` 7,167 bars, `PX ← LIN` 6,026 bars, `PCLN ← BKNG` 4,759 bars;
`VIA → PARA` **skipped** (0 bars — PARA's own history starts after VIA left the index).

### A defect this exposed, and the fix

`PCLN` and `VIA` have **no end date** in the upstream membership table, so the first run
adopted bars through **2026-12-07** — a series that never stopped trading under a symbol
that did. Harmless to the test (neither is a current member, so neither can be ranked at
a month-end), but it writes a fabricated continuing series.

Fix: the rename row's `changed` date is the old symbol's real end —
`hi = min(membership_end, changed)` — via a new `load_rename_rows()`. Both bad files were
moved out (to `/tmp/adopt_undo/`), the manifest entries reset, and the adoption re-run:
`PCLN` now stops at **2018-02-27**. `VIA` yields nothing and is skipped with a message
rather than an empty file.

---

## 4. Coverage movement (measured, not claimed)

| metric | baseline 2026-12-07 | now | change |
|---|---|---|---|
| priced constituents | 774 | **796** | +22 |
| unpriced ex-members | 435 | **414** | −21 |
| rename-mappable left | 11 | **0** | −11 |
| priced via a rename | 1 | **4** | +3 |
| median monthly coverage | 73.8 % | **76.9 %** | +3.1 |
| worst month | 56.5 % | **57.3 %** | +0.8 |

Manifest: 796 OK · 113 PENDING · 302 FAILED (of 1,211).

## 5. Verdicts — no class moved

| spec | t_clustered | n | mean % | verdict |
|---|---|---|---|---|
| `lb21_top1` | 1.82 | 371 | 7.34 | **UNIVERSE_DEPENDENT** |
| `lb21_top2` | 2.22 | 742 | 5.14 | **UNIVERSE_DEPENDENT** |
| `lb63_top1` | 3.33 | 371 | 6.65 | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top2` | 4.65 | 742 | 5.81 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top1` | 3.69 | 371 | 6.63 | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top2` | 5.47 | 742 | 7.09 | HOLDS_ON_PIT_UNIVERSE |

Coverage is still an **upper bound**: the names missing are disproportionately losers.

---

## Verification actually run

* `python3 -m pytest tests/test_lb21_rule_sweep.py tests/test_index_constituents.py tests/test_forward_clock_pit.py -q` → **33 passed**.
* `python3 tools/preregister_pit_breadth.py --check` → "already registered as H-323 …; would file … resid_gate n=2790 t_clustered=6.03".
* registry diff: +86 / −0; second run is a no-op.
* `--fetch-keyed --ranked 3` printed `ranked queue: BK, MMC, K` and then stopped on quota — the code path works, the network did not.
* `--adopt-renames` re-run prints `VIA -> PARA: 0 bars inside … skipped`, i.e. the cutoff fix behaves.
* **Not run:** `tests/test_preregistration_verifier.py` — it imports `scipy`, which is not installed in this environment (`ModuleNotFoundError`). That is an environment gap, not a pass.

PAPER ONLY. No picks, no orders, no capital.
