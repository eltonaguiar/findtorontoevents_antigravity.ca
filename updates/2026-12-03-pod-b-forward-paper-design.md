# Pod B 90-day forward paper - pre-registered design - 2026-12-03

**Status:** PAPER ONLY. No orders, no live trading, no DB writes, no scanners, trainers or bots.
The tracker is [`trading_scan/pod_b_forward_paper.py`](../trading_scan/pod_b_forward_paper.py);
its state lives in [`updates/papertrade/pod_b_forward_paper_state.json`](papertrade/pod_b_forward_paper_state.json).

**Why this document exists:** the Pod B rerun
([`updates/2026-12-03-pod-b-rerun.md`](2026-12-03-pod-b-rerun.md)) PASSED the pre-registered gates
(n=110 SHORT ex-luxalgo intrabar-true, WR 0.600, Wilson 0.5066, bootstrap CI [+0.310, +1.088],
3/3 thirds) but its robustness slices were INSUFFICIENT_N and 0.4% round-trip costs flipped the
bootstrap CI to touch 0. The 90-day forward paper was described there and not started. This
document fixes the protocol **before** any forward data exists, so the forward result cannot be
fitted after the fact.

---

## 1. Hypothesis

Crypto SHORT picks (crypto pairs only, USDT/USD-quoted) with strategy **and** source system
different from `luxalgo_confluence`, resolved intrabar-true from real daily bars with the
pessimistic same-bar tie-break (stop first), have **positive net expectancy after 0.2% round-trip
costs** over a 90-day forward window.

The prior is the rerun's gross mean of +0.709% per pick. With 0.2% round-trip costs the observed
mean was +0.509%; with 0.4% it was +0.309% and the bootstrap CI touched 0. The forward paper's
main job is to settle the cost question on data that did not exist when the pod was chosen.

## 2. Population and universe

| item | rule |
|---|---|
| source | `picks.active` + `picks.active_raw` of `audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json`, then every later snapshot |
| direction | SHORT only |
| asset | crypto only (`crypto_scan.is_crypto`), symbol quoted in USDT / USD |
| status | OPEN at snapshot time |
| exclusion | `luxalgo_confluence` in `strategy` **or** `source_system` |
| required levels | `entry_price`, `stop_loss`, `take_profit` all present, finite and > 0 |
| dedupe / idempotency | one paper position per key `(symbol, direction, timestamp, source_system, strategy)` - re-seen picks are never opened twice |
| new picks | picks first seen in a later snapshot are appended with the same rules; the universe is never widened outside this table |

The first run opened **42** paper positions from the 2026-12-03 snapshot (21 BTCUSDT, 4 XRPUSDT,
3 SOLUSDT, 2 BNBUSDT, 2 DOGEUSDT, 1 each of ADA, AVAX, ETH, HYPE, LTC, PEPE, SOXL, SOXS, SUI, XAUT).

## 3. Entry, exit and resolution

- **Bars:** free public **daily** OHLC via yfinance (`<BASE>-USD` for `<BASE>USDT`), timeout 15 s
  (<= 20 s). A failed fetch is **UNMEASURED**: the position stays open and is retried next run.
  No synthetic data is ever substituted for a result.
- **No lookahead:** only bars **strictly after** the pick timestamp are used. The signal is read at
  bar close; the earliest possible fill is the next bar.
- **Entry:** the pick's `entry_price` when present (it always is, per section 2), else the first
  post-pick bar's open. Alignment guard: when the entry is more than 25% away from the first
  post-pick bar's open the position is `MISALIGNED_BARS` (UNMEASURED), never a number.
- **Stop / target:** the pick's `stop_loss` / `take_profit`.
- **Resolution:** delegated to [`trading_scan/intrabar_sl_first.py`](../trading_scan/intrabar_sl_first.py)
  `resolve()` (imported, not duplicated). Per bar, oldest first: a gap at the open decides first (a
  bar opening beyond a level fills at the open, worse than the level); then **the stop before the
  target inside the same bar** (pessimistic, there is no sub-bar data); then the target. A level on
  the wrong side of the entry is ignored.
- **Time horizon:** the pick's own horizon (`hold_days`, `horizon_bars`, `bars_held`) if present,
  else the timeframe map INTRADAY 2 / SWING 10 / POSITION 20 bars, else 20 bars. Time exit fills at
  the horizon bar's close. A position with fewer bars than its horizon stays open.

## 4. Sizing, costs, benchmark

- **Sizing (paper only):** fixed fractional - 1% of starting equity risked per trade
  (`qty = 0.01 * equity / |entry - stop|`), notional capped at 5% of equity
  (`qty <= 0.05 * equity / entry`). No leverage, no compounding of position size within a run
  (the cap is recomputed from the state's equity). Starting equity: 100,000 paper units.
- **Costs:** **0.2% round trip** is the base case (deducted from every PnL %) and **0.4%** is the
  stress case. The gross number is recorded too, for comparability with the rerun.
- **Benchmark leg:** BTC buy-and-hold over each trade's holding window (entry bar open to exit bar
  close), subtracted from the trade's net PnL - a **simple excess**, not beta-adjusted. The
  benchmark leg passes when the mean excess is > 0 and its bootstrap CI excludes 0.

## 5. Metrics (per closed trade, on net-of-0.2% PnL)

n, wins, losses, WR, profit factor, mean, median, Wilson lower bound (95%), bootstrap CI on the
mean (2,000 resamples, seed 42), chronological thirds (mean per third, a third counts when > 0),
and the BTC excess mean. All metric code is imported from
[`trading_scan/asset_class_scan.py`](../trading_scan/asset_class_scan.py) and reused.

## 6. Acceptance gates (all must pass, evaluated at n >= 30 closed)

| gate | requirement |
|---|---|
| G1 | n >= 30 forward **closed** trades (net of 0.2% costs) |
| G2 | Wilson lower bound > 50% |
| G3 | bootstrap CI on the mean (2,000 resamples, seed 42) excludes 0 |
| G4 | >= 2/3 chronological thirds with positive mean |
| G5 | benchmark leg: mean BTC buy-and-hold excess > 0 and its bootstrap CI excludes 0 |

A verdict is `PASS` only when G1-G5 all pass. Below n=30 it is `INSUFFICIENT_N`.

## 7. Kill criteria (pre-committed, not chosen after the fact)

Kill = stop the paper and record the pod as failed. Any **one** kills:

| id | criterion |
|---|---|
| K1 | after **60** closed trades the Wilson **upper** bound is < 50% |
| K2 | after **60** closed trades net PnL (0.2% costs) is < **-5%** |
| K3 | after **90 days** fewer than **30** trades are closed (not enough evidence - the pod is shelved, not promoted) |
| K4 | after **30** closed trades the net mean is negative **and** the bootstrap upper bound is < 0 |
| K5 | after **30** closed trades the 0.4% cost stress case has a negative mean and a bootstrap upper bound < 0 |

K1-K2 are the "it is clearly not working" line; K3 is the "it never produced evidence" line; K4-K5
are early-stops that mirror the rerun's cost sensitivity.

## 8. Explicitly out of scope

- Live trading, real money, leverage, margin, funding, borrow.
- LONG picks, non-crypto assets, and symbols without a free daily bar series.
- Any strategy in the universe beyond the table in section 2 - **more symbols or strategies
  require a new pre-registration**, not an edit to this one.
- Intraday bars (the brief allows free daily bars only), sub-bar fills, slippage beyond the
  round-trip cost.
- Optimising the stop/target, the horizon or the costs after seeing forward results.

## 9. Reproducibility

- Tracker: `python3 trading_scan/pod_b_forward_paper.py` (writes state),
  `--dry-run` (never writes), `--selftest` (embedded fixture, no market data).
- State: `updates/papertrade/pod_b_forward_paper_state.json`, written atomically
  (temp file + `os.replace`).
- Snapshots are read from either a path or a git object (`--snapshot-git <ref>:<path>`) so the
  exact payload sha256 (`190b6118...`) can always be replayed.
