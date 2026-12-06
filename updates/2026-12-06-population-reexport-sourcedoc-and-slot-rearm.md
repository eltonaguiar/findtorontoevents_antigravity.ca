# Population re-export, source_doc repairs, and the crypto slots re-armed on an R basis

**Date:** 2026-12-06
**Agent:** buffy
**Type:** data repair + one behaviour change in a paper sim. Paper only; no orders, no capital.

Three asks, in order: (1) re-export the seven `hermes-ooshunt-nextgen` rows and the two FX
rows so invariant 4 reaches zero; (2) register the crypto slot re-sizing as a
hypothesis-registry amendment and re-arm the three halted slots; (3) arm the integrity gate
once invariants 1, 3 and 4 are clean. Plus the eight `source_doc missing` validation errors.
(3) is **not** done — see §6: invariants 1 and 3 are still non-zero, so the condition for
arming has not been met.

---

## 1. Root cause: a half-committed render

`trade_log.csv` and `all_trades.json` are written by `tools/strategy_hub.py` in the same pass
as `strategies_hub.json`. They were one render behind:

| commit | payload rows | payload trades | `trade_log.csv` rows |
|---|---:|---:|---:|
| `37ca4f4c2b47` 2026-12-05T20:06 | 279 | 69,121 | 69,121 |
| `67052f3a2038` 2026-12-06T01:10 | **286** | **79,365** | 69,121 (unchanged) |

`67052f3a2038` committed `strategies.html`, `strategies_hub.json` and three submission files —
and **not** `trade_log.csv` or `all_trades.json`. So the page counted 79,365 closed trades
while the durable export carried 69,121, and the seven `hermes-ooshunt-nextgen` rows (which
arrived with that render) had no ledger rows at all. This is not a writer bug: at the 20:06
render the two artefacts agreed exactly.

## 2. The re-export

Re-derived both artefacts from the **committed 01:10 payload** using the repo's own writers
(`trade_records()` → `write_trade_log()`, `write_all_trades()`) — no re-measurement, no
network, no new numbers:

- `trade_log.csv`: 69,121 → **79,365** rows (+10,244, −1 replaced)
- `all_trades.json` / `all_trades.csv`: 69,121 → **79,365** entries
- the one replaced row is `buffy:CR-09:146`, whose exit advanced from 2026-12-05 to 2026-12-06
  (net −19.3652 → −16.7051) — i.e. the payload had already closed it a day later than the
  stale CSV said. Every other existing row is byte-identical.

Verified before writing: 0 old rows would be lost, the 10,244 additions are exactly the nine
row-ids named in `updates/2026-12-06-hub-gate-warnonly-invariant4-and-crypto-halts.md` §2a, and
the only field-level difference on pre-existing rows was float/string formatting that the CSV
writer reproduces identically.

### Gate after the re-export

| invariant | before | after |
|---|---|---|
| 4 population identity | 10,244 missing | **0** (79,365 = 79,365; intraday 2,567/2,567, date_only 71,901/71,901, unknown 4,897/4,897) |
| 1 ledger presence (no ledger) | 41 rows | **34 rows** (the 7 nextgen rows are now backed) |
| 1 ledger presence (`n` ≠ ledger) | 2 rows (FX-02, FX-09) | **0** |
| 3 clustered `t` without a clock | 27 rows | 27 rows |
| 2 aggregate reconciliation (`hub_ledger_export.py --check`) | 17 DRIFT + 41 NO_LEDGER | **16 DRIFT + 34 NO_LEDGER** |

## 3. The eight `source_doc missing` errors

Two of the eight in the reported list no longer had a live referent, so the list is stale:
`research/theory_lab/etf_momentum_sweep.json` **exists** (never flagged against `origin/main`
today), and `scratch/harvest_results_20261205.json` is referenced by no row in the payload.
The live defect was **6 distinct strings across 118 rows**:

| claimed `source_doc` | rows | resolution |
|---|---:|---|
| `research/theory_registry_2026_12_03.py` | 101 | → `research/theory_lab/registry_daily_ledger.json` — exists, and contains `CR-01`, `BD-01`, `FU-01` et al. |
| `investments/live-monitor/research/live-vs-research.html` | 5 | → `live-monitor/research/live-vs-research.html` — the file exists, one spurious `investments/` segment |
| `scripts/pc01_pc11_measure.py` | 2 | → `reports/pc01_pc11_yf_backtest_ledger.json` — has the `pc01` and `pc11` blocks these rows publish |
| `research/theory_lab/futures_param_sweep.json` | 1 | → `tools/futures_param_sweep.py` — see §4: the artefact could never be produced |
| `tools/poc/poc_harvest_trades_v2.py; tools/poc/poc_engine.py` | 8 | cleared + `blocked_reason`: `tools/poc/` does not exist on `origin/main` at all (nor does the row's `code_path`, `tools/poc/poc_strategies.py`) |
| `paper_trading/theory_lab/README.md` | 1 | cleared + `blocked_reason`: `paper_trading/theory_lab/` is absent (its `book_state.json` too) |

For the two cleared groups the pointer is replaced by the absence, following the hub's own
convention for `code_path` ("name the absence instead of printing a dead path"). Those rows
stay visibly weak: `NO_CODE` still fires, and the reason is on the row. Nothing was invented
to satisfy the validator.

Result: `SOURCE_DOC_MISSING` **118 rows → 0**. The same edits were applied to the six
submission files that carry them (surgical text replacement, so `hermes.json`'s diff is 8
lines rather than 76k) and to `strategies_hub.json` so the published artefact reflects them
before the next cron render.

## 4. Bug found while resolving FU-06-V1: the sweep could never write its output

`tools/futures_param_sweep.py` crashed at line 162 —
`TypeError: unsupported format string passed to NoneType.__format__` — because a variant that
never traded has `mean_net_pct = None`. The crash happens **before** line 174 writes
`research/theory_lab/futures_param_sweep.json`, so the file FU-06-V1 cites as its `source_doc`
had never been produced by any run of its own generator. Fixed with a `_f()` formatter that
prints `---` for an absent metric.

After the fix the sweep runs (144 variants) but every variant is `n = 0` with
`"symbols": []`, because it reads `data/cache/futures_roll/*_CONT_1d.csv`, which is not
committed. So the artefact still cannot be produced from a clean clone, and the empty-cache
output was **not** committed — publishing a zero-trade sweep as evidence would be worse than
the missing file. FU-06-V1 now points at its generator; the run that produces the JSON needs
the futures-roll cache.

## 5. Crypto slots: risk in R, and the re-arm

### 5a. Registry amendment (M-107 discipline)

`reports/hypothesis_registry.json` gains an `amendments` entry on each of `H-2026-11-19-01`,
`-02` and `-07`. Pre-registered fields (`description`, `acceptance_criteria`,
`data_sample_lock`, `result`) are untouched: the amendment records a guardrail/risk-unit
change, states `signal_unchanged: true` and `evidence_note: "no backtest was re-run and no
published statistic was reinterpreted"`.

### 5b. What changed in `verified_strategies/paper_pilot/crypto_intraday_sim.py`

| | before | after |
|---|---|---|
| drawdown measure | sum of per-trade **percent** returns | sum of **R** multiples (return / the slot's own stop: 4 % close-only, 2 % bracket) |
| account conversion | none — percent was treated as account | `RISK_PCT_PER_R = 0.5 %` of account per R |
| halt threshold | 10 % of the raw curve = **2.5–5R** | 10 % of account = **20R** |
| daily loss pause | 3 % of the raw curve | 3 % of account = **6R** |
| re-arm | none: `HALTED` was terminal | `--rearm NOTE` recomputes on the current basis and records `status_before` / `status_after` / `max_dd_equity_pct` in `state["rearms"]` |

`pnl_pct` on the CLOSE rows is **unchanged** (still the raw price return), so
`tools/pilot_forward_bridge.py`, the forward ledger and the audit3 gate see exactly what they
saw before. The guardrail numbers sit beside it: `max_dd_pct` now means account-% (the halt
basis), `max_dd_raw_pct` is the old figure, and `cum_r`/`max_dd_r`/`stop_pct`/
`risk_pct_per_r` are new.

### 5c. Re-armed

```
slot              status  max_dd_r  max_dd_equity_pct   (was)
vwap_reversion    ACTIVE    2.8807        1.4404       HALTED at 11.52 %
bollinger_mr      ACTIVE    6.0023        3.0011       HALTED at 24.01 %
btc_4h_rsi_macd   ACTIVE    6.0000        3.0000       HALTED at 12.00 %
```

`state["rearms"]` holds one record naming the amendment and the pre-rearm statuses. The next
`cron '7,37 * * * *'` tick resumes entries; nothing was opened by this change.

Note the honest read: 20R is still a small sample (20 losing trades at 1R each), and at
n = 2–8 none of the three slots has evidence either way. Re-arming starts the clock; it does
not make the strategies good.

## 6. The gate is NOT armed — and why

Condition set for arming: invariants 1, 3 and 4 all at zero. Measured after this change:

- invariant 4 = **0** ✅
- invariant 1 = **34 rows** that publish `n > 0` while carrying `evidence.trades == []` ❌ —
  these cannot be repaired by any export: there is no trade list to export. They need their
  owning agents to supply the ledger, or the claim withdrawn.
- invariant 3 = **27 rows** that publish a non-zero `t` from `n_clusters == 1` ❌ — same shape:
  the statistic exists, the clock behind it does not.
- invariant 2 (delegated) = 16 DRIFT + 34 NO_LEDGER ❌

Arming today would block every render on 61 rows that I cannot honestly fix from here. The
gate therefore stays `--warn-only`, and the cron prints the count daily. The one-word change
is documented in both cron drivers.

## 7. Verification

| check | command | result |
|---|---|---|
| sim tests | `pytest tests/test_crypto_intraday_sim.py -q` | **21 passed** (5 rewritten/added for the R basis) |
| gate + ledger + reports tests | `pytest tests/test_hub_flaw_audit_invariants.py tests/test_hub_ledger_export.py tests/test_reports_json_parseable.py -q` | **77 passed** (all four files together) |
| population identity | `hub_flaw_audit.py … --check` | invariant 4 clean: 79,365/79,365, all three stamp splits equal; rc 2 only for invariants 1 and 3 |
| live gate | `hub_ledger_export.py --no-sidecars --check` | 16 DRIFT + 34 NO_LEDGER, rc 2 |
| `source_doc` | same predicate as `hub_pick_audit.py:374-376` over `strategies_hub.json` | **0 rows / 0 distinct** |
| submissions | `json.load` on every `docs/strategy_hub/submissions/*.json` | all parse |
| payload shape | row count | 286 rows, unchanged (`generated_at 2026-12-06T01:10Z`) |
| re-export fidelity | old CSV rows vs regenerated | 0 lost, 1 updated (CR-09), 10,244 added |
| sweep fix | `/usr/bin/python3 tools/futures_param_sweep.py` | prints table, writes the JSON, no traceback in the print path; `symbols: []` without the cache (reported, not committed) |

Not verified: a full `strategy_hub.py` render (network + 79k trades) — the payload was
deliberately not regenerated, only its two derived exports, to avoid a new lineage. The next
scheduled render will rewrite all three from the corrected submissions.

## 8. Two CI failures inherited from main

The first CI run on this branch was red for reasons that were not in its diff:

1. **Protected-path guard** reported `updates/2026-12-06-active-picks-single-owner.md`
   deleted. That file was added to `main` *after* this branch's merge-base, so the guard's
   `base..head` range saw it as a deletion. Resolved by merging current `main` into the
   branch; the guard now reports clean against the same base the runner used
   (`10543c8d6e..HEAD`).
2. **`test_reports_json_parseable`** failed at 471 artifacts against a pinned 470. This is
   **pre-existing on `main`**: `cbc2d7d35e8c` ("audit: sign-coherence nightly snapshot")
   added `reports/sign_coherence_2026-12-06.json` without bumping the pin — the exact failure
   mode the test's own comment describes. The pin is bumped to 471 here, with the reason
   recorded next to it, because that commit had already landed.

Neither was caused by this change, but both had to be cleared to land it.

PAPER ONLY. No orders, no capital, not investment advice.
