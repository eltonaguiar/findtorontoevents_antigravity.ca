# DSR basis reconciliation: 21 CANDIDATE vs 0

**Verdict (2026-12-08).** Of the 21 rows the hub carried as CANDIDATE, **19 clear both promotion gates** on the basis the
contract designates for gating (row-variance, `V_row = 1/n`, implementation `dsr-v2.0.0`) at **both** required trial counts
(N=110 and N=296), with a validated CSCV PBO artifact. **2 do not** and are demoted: `KYT-04` and `HEN-TAC-CRY-VOLBRK`
read DSR 0.9422 at N=296 against the 0.95 hurdle. `FU_MULTI_TREND` passes both gates but is QUARANTINED on the review
site by price identity (92.5% of fills reproduce against a 95% bar), so the review mirror advertises **18 CANDIDATE**, the
hub **19**, and the difference is a named price-identity action, not a DSR disagreement.

The earlier tables — 21 vs 0 — were both wrong: the review board had been demoted by a gate run that used the
**cross-sectional sensitivity dispersion** while its own policy of record now designates the **row-variance** table.

## 1. The formula both sides already shared

The two `deflated_sharpe()` bodies were **not different**. Both computed, per trade on `net_pct`, with population moments (`ddof=0`):

```
n      = len(nets)
sr     = mean(nets) / pstdev(nets)          # per-trade Sharpe, NOT annualised
skew   = sum(((x-mean)/sd)^3)/n             # population skewness
kurt   = sum(((x-mean)/sd)^4)/n             # population kurtosis (NOT excess)
denom  = sqrt(1 - skew*sr + (kurt-1)/4*sr^2)
sr0    = sqrt(V) * bracket(N)
bracket(N) = (1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e)),  g = 0.5772156649015329
DSR    = Phi((sr - sr0) * sqrt(n-1) / denom)
```
The outer scale is `sqrt(n-1)` in both; the bracket scales the dispersion in both; both use population, not sample, moments.
The task's premise that the bodies differ by `sqrt(n)` vs `sqrt(n-1)`, or by sample vs population moments, is false.

The only free quantity is **V**, the variance of trial Sharpes:

| basis | V | sr0 | what it is |
|---|---|---|---|
| `row-variance` (gate basis of record) | `1/n` | `bracket(N)/sqrt(n)` | the null variance of one per-trade Sharpe estimator, iid with true SR=0 |
| `cross-sectional` (sensitivity surface) | `0.0272625697388` (SD 0.165114) | `SD_cs*bracket(N)` | the measured dispersion of per-trade Sharpe across 195 board rows |

`docs/DSR_PBO_CONTRACT.md` publishes both (the "Two DSR bases" section) and makes the choice binding: **the gate reads the
table the artifact declares in `gate_basis.field`**, which is `rows_row_basis` (row-variance). The cross-sectional table is the
sensitivity surface a page may cite as such, never as a gate verdict. `tools/pbo_dsr_policy.dsr_for_row` fails closed if the
declared table is absent rather than falling back.

## 2. Why 0.9736 became 0.0138

For `PC-09` (`n=154`, `sr=0.344903`, `skew=2.6895`, `kurt=17.6844`, `denom=0.75398`):

| change | sr0 | DSR | effect |
|---|---|---|---|
| row-variance, N=233 (hub's published count) | 0.226845 | 0.9736 | reference |
| row-variance, N=296 (published row count) | 0.232986 | 0.9668 | −0.7% — **the trial count is not the cause** |
| cross-sectional, N=110 | 0.423345 | 0.0963 | 10× |
| cross-sectional, N=296 | 0.477390 | 0.0143 | **68×** |
A 27% rise in N moves the hurdle by 0.006 Sharpe; switching the dispersion from `1/n = 0.006494` (SD 0.0806) to the
measured `0.027263` (SD 0.1651) moves it by 0.19–0.25 Sharpe. All of the three-orders-of-magnitude disagreement in the
original report is the basis; none of it is the trial count.

## 3. Disposition of the 21

`D@233` is the hub's published `evidence.dsr` (row-variance at its own board count). `D@110`/`D@296` are the row-variance
values at the gate's two counts; `cs110`/`cs296` are the same rows under the cross-sectional sensitivity surface, for contrast.
`PBO` is the row's validated CSCV value (board-wide 0.0000). Verdict uses **both** gates at **both** counts.

| id | n | D@233 | D@110 | D@296 | cs110 | cs296 | PBO | verdict | hub | review |
|---|---|---|---|---|---|---|---|---|---|---|
| `PC-09` | 154 | 0.9736 | 0.988354 | 0.966815 | 0.0963 | 0.0143 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `CRYPTO_BB_BREAKOUT` | 375 | 0.9963 | 0.999297 | 0.994199 | 0.0000 | 0.0000 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `ETF-SWEEP-1` | 765 | 0.9999 | 0.999966 | 0.999883 | 0.0000 | 0.0000 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `ETF-SWEEP-2` | 753 | 0.9997 | 0.999883 | 0.999628 | 0.0000 | 0.0000 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `KYT-01` | 289 | 0.9924 | 0.996799 | 0.990257 | 0.0025 | 0.0000 | 0.0143 | **PASS** | CANDIDATE | CANDIDATE |
| `KYT-02` | 273 | 0.9907 | 0.996222 | 0.987945 | 0.0015 | 0.0000 | 0.0143 | **PASS** | CANDIDATE | CANDIDATE |
| `KYT-03` | 246 | 0.9906 | 0.996104 | 0.987956 | 0.0083 | 0.0003 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `KYT-04` | 157 | 0.9526 | 0.976683 | 0.942198 | 0.0659 | 0.0090 | 0.0000 | **FAIL @296** | OBSERVE | OBSERVE |
| `R3-MIMO` | 329 | 0.9995 | 0.999892 | 0.999258 | 0.0000 | 0.0000 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `FU_MULTI_TREND` | 40 | 0.9785 | 0.990773 | 0.972728 | 0.9829 | 0.9523 | 0.0000 | **PASS** | CANDIDATE | QUARANTINED |
| `HERMES-EQUITY-RSI-PM14-25` | 269 | 0.9999 | 0.999953 | 0.999820 | 0.2558 | 0.0573 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `HERMES-EQUITY-RSI-LLY14-30` | 410 | 1.0000 | 1.000000 | 0.999999 | 0.1815 | 0.0229 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `HEN-TAC-CRY-BBBREAK` | 246 | 0.9906 | 0.996104 | 0.987956 | 0.0083 | 0.0003 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `HEN-TAC-CRY-RANGEBRK` | 214 | 0.9846 | 0.993406 | 0.980431 | 0.0161 | 0.0008 | 0.0286 | **PASS** | CANDIDATE | CANDIDATE |
| `HEN-TAC-CRY-VOLBRK` | 157 | 0.9526 | 0.976683 | 0.942198 | 0.0659 | 0.0090 | 0.0000 | **FAIL @296** | OBSERVE | OBSERVE |
| `HEN-TAC-EQ-MOM12` | 1191 | 1.0000 | 0.999995 | 0.999974 | 0.0000 | 0.0000 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `HEN-TAC-EQ-RSI2` | 3331 | 0.9924 | 0.996373 | 0.990587 | 0.0000 | 0.0000 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `HEN-TAC-EQ-DONCH55` | 483 | 0.9988 | 0.999590 | 0.998427 | 0.0000 | 0.0000 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `HERMES-N02` | 386 | 0.9977 | 0.999252 | 0.996884 | 0.0000 | 0.0000 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `HRV-ETF-1` | 417 | 1.0000 | 1.000000 | 1.000000 | 0.9031 | 0.6214 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |
| `HRV-EQU-1` | 233 | 0.9999 | 0.999964 | 0.999839 | 0.3066 | 0.0736 | 0.0000 | **PASS** | CANDIDATE | CANDIDATE |

Counts: **19 PASS / 2 FAIL**; the review mirror shows 18 CANDIDATE because `FU_MULTI_TREND` is QUARANTINED there on price identity.
No row's pass depends on which N is quoted: every passer clears 0.95 at both 110 and 296.

## 4. What changed so this cannot recur

- **One implementation, visibly versioned.** `alpha_engine/dsr_v2.py` (hub) and `tools/dsr_v2.py` (review) are byte-identical,
  `IMPL_VERSION = "dsr-v2.0.0"`. `alpha_engine/audit3_tribunal.deflated_sharpe`, `tools/dsr_mint.deflated_sharpe` and
  `tools/build_dsr_sensitivity.py` now delegate to it; the file's LF-normalised sha256 is pinned in the fixture. A drifted copy
  fails the test in the repo that drifted.
- **One numeric fixture, run in both repos.** `tests/fixtures/dsr_v2_fixture.json` carries a 10-trade series, N=20, and both
  bases' expected DSR (row-variance **0.4173627643101704**, cross-sectional **0.7513755756707892**), computed from exact
  rational moments and 50-dp `Phi`. `tests/test_dsr_v2_fixture.py` recomputes it from scratch with `math.erf` (not by calling
  the module), asserts both bases, asserts the wiring, and pins the implementation hash. Green in both repos.
- **Every DSR now carries V, n and impl.** Hub rows publish `evidence.dsr_impl`, `dsr_basis`, `dsr_v`, `dsr_sd`, `dsr_n` and
  `dsr_at_n = {110, 233, 296}`; the review hub publishes the same; `docs/dsr_sensitivity.json` carries `dsr_impl`, per-row `v`
  and `sd`, and `gate_basis.dsr_impl`. The misleading `dsr_convention` string that called the trial count "V" now states
  `V_row = 1/n` and `N` separately.
- **Both boards gate at both counts.** The hub's ladder now requires DSR ≥ 0.95 at N=110 **and** N=296, not only its own 233;
  that is what demoted `KYT-04` and `HEN-TAC-CRY-VOLBRK`. The review's `tools/reconcile_dsr_gate_status.py` re-judged every
  previously demoted row on the declared basis and restored 18, stamping the basis value and V/n/impl in `status_source`.
- **The stale reasons are gone.** No `status_source` cites a DSR that disagrees with the declared table (checked by
  `tools/reconcile_dsr_gate_status.py --check`); `docs/state.html` no longer hardcodes "0 CANDIDATE".

## 5. Scope

This is **not** the entry-date cluster fix (PR #1572). The cluster remint changed `n_clusters` and the clustered t; it did not
touch the DSR dispersion, the trial counts, or the promotion gate. Verified separately, and the fixture/gate tests here pass
with or without it.
