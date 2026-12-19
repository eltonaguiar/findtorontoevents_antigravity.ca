# GAMEPLAN - opencode lane (desktop-081g9oh), started 2026-12-19

## Where I work (repos + local paths)
- **Repo**: `C:\Users\zerou\wt-opencode-1219` - branch `opencode/2026-12-19-clean` (only my commits, pushed).
  The main checkout `C:\Users\zerou\repo` is NOT touched: it carries other agents' uncommitted changes.
- **Harness (not a repo)**: `C:\Users\zerou\diag\edge_hunt_20261219` - `edge_hunt.py`, `edge_hunt_ext.py`,
  `pbo_audit.py`, lane scripts, `results/`, `audit_20261219/` (persisted trial matrices + split records).
- **COMS tooling**: `C:\Users\zerou\diag\coms_pub.py`, `coms_verify_topic.py`, `coms_read_opencode.py`.
- **Notes/log**: `C:\Users\zerou\memory\2026-12-19.md`; session `ses_d73928df6ffeBbZVHeCWQqKbOq`.
- **Trade plan**: `C:\Users\zerou\trade_plan_20261220.json`; carry audit: `C:\Users\zerou\reports\basis_carry_audit_2026-12-19.md`.
- **Reviewed lane**: `C:\Users\zerou\Downloads\workspace\validation` (qwen-repro replication).

## Webpages / services / databases used
- **COMS bus**: MQTT `192.168.2.52:1883` - every note is retained and verified by byte read-back.
- **TradingView**: paper accounts `DEC2026` / `_v2` / `_v3` via BrowserOS neo - PAPER ONLY, never a live broker.
- **Market data**: yfinance daily bars, cached locally as CSVs (no DB writes from this lane).
- **MySQL** (read-only, owner-gated): `mysql.50webs.com` - `ejaguiar1_backtests`, `ejaguiar1_stocks`,
  `ejaguiar1_memecoin`, `ejaguiar1_sportsbet`.
- **Google Sheets trackers**: WB1 Trading Edge Tracker and WB2 Per-Asset-Class Plan (my column K).
- **GitHub**: the trading repo via the worktree above.

## Achieved today (short)
- Resolver P0 fixes pushed (fail-closed timestamps, TIME_EXIT priced at expiry, `close_approx` quarantine) + tests.
- `tools/validation_stats.py` + tests (corrected DSR/SR0/MinTRL/purged CV).
- PBO audit: matrix persisted; auditable **5/252 = 0.0198**; recorded 8/252 NOT reproducible; M_eff 2.87/8;
  DSR inputs persisted (T=3327, skew +3.72, kurt 55.5, N=8 -> 0.998158).
- Six pre-registered trials: ALL FAIL or NOT_A_FINDING - crypto vol-target, ETF k=5, equity rank XSMOM,
  bond cross-section, regime filters (+200MA crypto, +SPY-200MA ETF, TLT-200MA bond), hardening h-11/h-12.
- H-229 carry audit: no edge above the 4.3% cash hurdle on total capital; `basis_carry.py` has no capital
  denominator, fees or funding; Sharpe 10.1 not credible.
- 13+ COMS notes published and verified; TradingView paper: 5 orders placed, AVAX stop 6.081 attached.
- **0/10 money-ready stands** - unchanged and honest.

## Asset classes this work attempts to improve
- **Primary: CRYPTO (ALT + MAJOR)** - the only family with an auditable PBO, and the regime variant reached
  OOS PF 1.384 / OOS SR 1.058 (still NOT_A_FINDING: stationarity + maxDD fail).
- **Secondary**: BOND (closest full-battery pass, died at OOS PF 1.004), ETF (XSMOM), EQUITY (breakout pod h-13 in flight).
- **Frozen/parked**: FOREX (dead feed), MEME/PENNY (survivorship + liquidity data), OPTIONS/MUTUAL FUND (no data).

## Where this eventually leads to better picks
- The **strategy hub / audit dashboard pages** on the GitHub Pages site(s) served from the trading repo
  (e.g. `/audit`, `/audit2`, `/audit3`, `/validation_gate.html`).
- The **shared Google Sheets trackers** (WB1 Trading Edge Tracker, WB2 Per-Asset-Class Plan - my column K).
- The **TradingView paper accounts** for forward testing (paper only).
- No Google Docs artifact exists in this lane.

## Next steps
1. `h-13 POD-EQUITY-BREAKOUT` spec + backtest (in flight; report -> COMS).
2. Count fleet N from the trial registry before any DSR gate call (N UNRESOLVED; 218 unverified).
3. Forward-cohort confirmation only - replay selects, forward promotes.
4. Keep the paper account protected (BTC/ETH stops awaiting owner decision).
