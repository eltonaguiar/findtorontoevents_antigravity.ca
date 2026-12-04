# Pod A - `forward_trust_gate` - results - 2026-12-03

**Status:** read-only. No writes, no DDL/DML, no scanners, trainers, servers or bots; no orders.
Every number below comes from `SELECT` statements executed 2026-12-03 against
`ejaguiar1_stocks.trading_picks` on `mysql.50webs.com` by
[`trading_scan/pod_a_forward_trust_gate.py`](../trading_scan/pod_a_forward_trust_gate.py).
Credentials were resolved at runtime by `trading_scan/db_passes_loader.load_creds()`; no password
appears in this document, in the script, or in any command line.

Pre-registration: Pod A in [`updates/2026-12-03-extensive-scan-synthesis.md`](2026-12-03-extensive-scan-synthesis.md).
Unblock check: `trust_score` present in [`updates/2026-12-03-db-extended-scan.md`](2026-12-03-db-extended-scan.md) §3.

---

## 1. Data used

### Schema notes (differences from the task brief)

| Brief said | Actual column | Consequence |
|---|---|---|
| "status CLOSED" | **no `CLOSED` status exists**; resolved statuses are `TIME_EXIT`, `TP_HIT`, `LOST`, `SL_HIT`, `EXPIRED` (plus `OPEN`, `ACTIVE`) | the resolved filter is the status set below |
| `asset_class` | `category` | CRYPTO/FOREX/EQUITY/ETF/COMMODITY/INDEX/FUTURES/BOND/MEMECOIN |
| `score` | no `score` column; closest is `elite_score` (int) | used as the secondary comparison |
| `entry/exit` | `entry_price`, `exit_price`, `pnl_pct`, `created_at`, `closed_at` | `pnl_pct` is the PnL measure |

### Exact filter

```sql
SELECT id, symbol, strategy, direction, category, trust_score, elite_score,
       pnl_pct, created_at, closed_at, status
FROM trading_picks
WHERE status IN ('TIME_EXIT','TP_HIT','LOST','SL_HIT','EXPIRED')
  AND pnl_pct IS NOT NULL AND trust_score IS NOT NULL
  AND closed_at IS NOT NULL
ORDER BY closed_at, id LIMIT 200000
```

connect_timeout=10, read_timeout=60. The `LIMIT` is a hang guard - the query returned 39,481 rows,
well under it.

### Counts

| Step | Rows |
|---|---|
| all `trading_picks` rows | 157,946 |
| resolved status | 53,937 |
| resolved + `pnl_pct` | 53,513 |
| resolved + `pnl_pct` + `trust_score` | **39,481** |
| ... also `closed_at` non-null (the analysis set) | **39,481** |
| resolved + pnl + trust + `elite_score` | 28,497 |
| `OPEN` rows that already carry a pnl (excluded) | 16,318 |

`closed_at` range 2026-02-22 00:00:00 .. 2026-06-05 07:36:38; `created_at` 2026-02-17 .. 2026-05-31.
582 distinct strategies, 470 distinct symbols.
Trust distribution (resolved+pnl): value 1: 16, 2: 19,346, 3: 14,869, 4: 2,044, 5: 2, 6: 1,
7: 2,954, 9: 249. **`trust>=5` is effectively the set {7, 9} (plus 3 rows)** - a two-point
comparison, matching the synthesis's "two-point trust curve" caveat.

### Time split

Rows were ordered by `closed_at, id` and split 50/50 (a date cutoff was considered but the
distribution is not uniform in time, so a quantile split is the more neutral choice):

| | rows | distinct days | notes |
|---|---|---|---|
| first half (train, not evaluated) | 19,740 | 87 | 12,657 rows on 2026-06-04 |
| second half (forward, evaluated) | 19,741 | **2** | 2026-06-04 13:34:48 .. 2026-06-05 07:36:38; 16,254 rows (82.3%) on 2026-06-04 |

**This split is chronological in the ledger's own ordering, not a calendar-clean forward window.**
The ledger was backfilled/resolved in bulk on 2026-06-04, so the "forward" half is two days of
resolutions, and both halves overlap on 2026-06-04. The split is honest with respect to *when the
outcome was recorded*, but it does not simulate a 90-day paper window. This is the main caveat of
the whole report and is why the verdict is read as a ledger test, not a deployment test.

---

## 2. Primary comparison - forward half only

Win = `pnl_pct > 0`, loss = `< 0`, scratch = `= 0` (counted as neither). Wilson lower bound at 95%.
Bootstrap = percentile CI on the mean PnL, 2,000 resamples, seed 42. Thirds = chronological thirds of
the arm, positive-third count.

| arm | n | WR | Wilson lo | PF | avg PnL | median | payoff | boot CI (mean) | thirds + |
|---|---|---|---|---|---|---|---|---|---|
| **trust>=5** | **708** | **0.490** | **0.453** | **0.969** | **-0.003** | -0.004 | 1.008 | **[-0.023, +0.020]** | **2/3** (+0.005, -0.014, 0.000) |
| trust<5 | 19,033 | 0.525 | 0.518 | 1.117 | +0.024 | +0.004 | 0.965 | [+0.010, +0.038] | 2/3 |
| trust>=3 | 11,114 | 0.508 | 0.498 | 0.847 | -0.031 | +0.003 | 0.776 | [-0.047, -0.014] | 2/3 |
| trust<3 | 8,627 | 0.544 | 0.533 | 1.460 | +0.092 | +0.005 | 1.186 | [+0.070, +0.114] | 3/3 |
| elite_score>=50 | 7,495 | 0.527 | 0.515 | 1.180 | +0.043 | +0.004 | 0.986 | [+0.018, +0.068] | 2/3 |
| elite_score<50 | 9,486 | 0.510 | 0.500 | 1.081 | +0.015 | +0.003 | 1.002 | [-0.003, +0.034] | 2/3 |

The direction is **reversed**: on the forward half `trust>=5` has the *worst* average PnL,
the only PF below 1 among the primary arms, and the only bootstrap CI of the trust arms that
straddles zero on the negative side. `trust<3` is the best arm (PF 1.46, 3/3 thirds positive).

---

## 3. Gates (trust>=5, forward half)

| gate | requirement | measured | verdict |
|---|---|---|---|
| G1 | n >= 100 | 708 | **PASS** |
| G2 | Wilson lower > 50% | 0.453 | **FAIL** |
| G3 | bootstrap CI on mean PnL excludes 0 | [-0.023, +0.020] | **FAIL** |
| G4 | >= 2/3 thirds positive | 2/3 | **PASS** |

### Robustness gates

| check | requirement | measured | verdict |
|---|---|---|---|
| ex-top-strategy | still passes | top strategy `prediction_market_consensus` = 508/708 (71.8%); ex it n=200, WR 0.505, Wilson 0.436, PF 0.977, avg -0.003, boot [-0.062, +0.059], thirds 1/3 | **FAIL** |
| ex-top-symbol | still passes | top symbol `BNBUSDT` = 508/708 (71.8%) - the same 508 rows; ex it identical to ex-strategy (n=200, boot [-0.062, +0.059], thirds 1/3) | **FAIL** |

**Final verdict: FAIL** (G1 and G4 pass; G2, G3, ex-top-strategy and ex-top-symbol fail; the point
estimate is negative).

---

## 4. Per asset class (forward half)

A cell is reported only when both arms reach n>=30; otherwise INSUFFICIENT_N.

| class | trust>=5 n | trust>=5 WR / Wilson / PF / avg / boot | trust<5 n / WR / avg | status |
|---|---|---|---|---|
| CRYPTO | 646 | 0.492 / 0.454 / 0.978 / -0.002 / [-0.025, +0.022], thirds 1/3 | 2,508 / 0.506 / +0.014 | **OK** - no edge |
| FOREX | 62 | 0.468 / 0.349 / 0.707 / -0.009 / [-0.032, +0.013], thirds 1/3 | 9,388 / 0.550 / +0.008 | **OK** - negative |
| COMMODITY | 0 | - | 3,982 | INSUFFICIENT_N |
| EQUITY | 0 | - | 1,987 | INSUFFICIENT_N |
| FUTURES | 0 | - | 382 | INSUFFICIENT_N |
| INDEX | 0 | - | 384 | INSUFFICIENT_N |
| ETF | 0 | - | 279 | INSUFFICIENT_N |
| BOND | 0 | - | 118 | INSUFFICIENT_N |
| MEMECOIN | 0 | - | 5 | INSUFFICIENT_N |

Every `trust>=5` row on the forward half is CRYPTO or FOREX. The synthesis's crypto
`trust>=5` PASS does **not** replicate on this forward half (WR 0.492, Wilson 0.454).

---

## 5. Is trust_score predictive at all? (forward half)

| pair | n | Spearman rho | approx p |
|---|---|---|---|
| trust_score vs pnl_pct, forward half | 19,741 | **-0.0368** | < 0.001 |
| trust_score vs pnl_pct, forward half, CRYPTO only | 3,154 | +0.0023 | - |
| trust_score vs pnl_pct, full population (context) | 39,481 | -0.0421 | - |

The rank correlation is **significantly negative but negligible in size** (-0.04): trust_score
slightly *anti*-predicts PnL. It is nowhere near the positive correlation a quality gate would need.
The p-value is reported only to show the sign is not noise - at n=19,741 a rho of -0.037 is
detectable, which is exactly why a tiny effect cannot be sold as an edge.

Context, full population (not the forward test): `trust>=5` n=3,206, WR 0.476, PF 1.499, avg +0.064,
boot [+0.017, +0.130]; `trust<5` n=36,275, WR 0.505, avg +0.020. So the full-population average PnL
favours trust>=5 through a fat right tail while WR is below trust<5 - and that advantage is absent
on the forward half.

---

## 6. Concentration notes

- `trust>=5` on the forward half is 71.8% one strategy AND one symbol: `prediction_market_consensus`
  on `BNBUSDT` (508 of 708 rows). Removing it leaves n=200, thirds 1/3, PF 0.977.
- 82.3% of the forward half resolves on a single day (2026-06-04). Excluding that day,
  `trust>=5` is n=672, WR 0.494, Wilson 0.456, PF 0.970, avg -0.003, thirds 1/3 - unchanged.
- `trust>=5` is a two-point comparison ({7, 9} plus 3 rows), not a curve.

---

## 7. Pre-registration of the next step (NOT started)

The brief asks for this only if a passer exists. **No passer exists**, so no next step is
pre-registered and no forward paper is started. The pre-registered Pod A protocol in the synthesis
(90-day forward paper with the same gates) remains the only registered plan; this report supplies no
evidence to accelerate it.

If the pod is revisited, the one change worth pre-registering first is a **calendar-clean forward
window** (resolutions after a fixed date, with no overlap between train and forward halves), because
the 50/50 ledger split here collapses to two resolution days.

---

## 8. Verdict

**FAIL** - `trust>=5` on the forward half: n=708, WR 0.490, Wilson 0.453, PF 0.969, boot CI
[-0.023, +0.020], 2/3 thirds positive; ex-top-strategy n=200, thirds 1/3; Spearman(trust, pnl)
= -0.037. The trust tier is not a quality signal on this forward half.
