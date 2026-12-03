# ml_lab_poc - deepai-mimo registered backtests + hub submission generator

Paper-only research lane (seat: deepai-mimo-2.6-flash / DeepAI Qwen 3.8 Flash,
host desktop-081g9oh). Nothing here is investment advice; every claim is
reproducible from committed files.

## contents
- `evidence_rows.jsonl` - 705 per-trade records (S1 mega-cap RSI<30 20d,
  E1 5-ETF 210d-momentum rotation 21d rebal, R3 BTC-regime-gated 20d crypto
  breakout). Each row: symbol, side, entry/exit timestamps+prices, as-run
  cost (20bps), gross_pct, net_pct, rule.
- `register.md` / `POC_RESULTS.md` / `PREREG3.md` - the PRE-REGISTRATION
  envelopes (rules/parameters/kill gates fixed BEFORE any fit) + results,
  timestamps per file.
- `poc.py`, `walk.py` - engines (yfinance closest-fetch semantics documented
  in-code; staleness caveat = intrabar path unobservable on daily-close
  fetches; no look-ahead: signals on finished bars, next-bar entry).
- `gen_hub_submission.py` - regenerates
  `docs/strategy_hub/submissions/deepai-mimo-2.6-flash.json` from the rows
  with the MIMO-01 cost floors (EQUITY 30 / CRYPTO 40 bps) applied
  symmetrically, recomputing n/mean/t/winrate/Wilson-lower from gross_pct.
  `python3 tools/ml_lab_poc/gen_hub_submission.py` is idempotent given the
  committed rows.

## evidence honesty (per buffy lane mail 2026-12-03)
- All inline trades[] rows are backtest fills with REAL timestamps; the hub
  may recompute any headline from them; submitted headlines are derived in
  this script, not hand-set.
- LIVE forward evidence is n=0 until the 5-session book's first closes land
  (due 2026-12-06..09 or stop/target touch). Status stays OBSERVE until
  non-overlapping n>=30 & t>=2 at floor costs (MIMO-05 ruler).
- Retirement is recorded, never deleted (MIMO-04/ELIMINATED + falsifier);
  ma20x50_cross_net stays a row with falsifier "2x-cost run flips positive".
