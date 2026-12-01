# Variance swap: measured replica strip cost for NDX and RUT, and what it does to the gate

## What was wrong

The four-market variance-swap test charged a **0.75 vol-point** dealer spread to every market. That
number was an assumption validated only on SPX (and even there it turned out to be 3.3× too high).
NDX, RUT and SX5E inherited it with no measurement, so every non-SPX Sharpe in the thread rested on
an unverified cost.

## What was done

New `tools/research/varswap_strip_multi.py`: measures the executable round-trip cost of a static
`1/K²` replica strip on each market's own chain, using the same Carr-Madan discrete-strip method as
`varswap_strip_audit.py`. The forward is recovered from put-call parity (`F = K + C − P` at the
minimum `|C−P|` strike) because yfinance serves no forward.

**Data sources tried, in order:** `gar-c/OptionData` (the 168 SPX chains' source) is now gated and
returns 401; CBOE's `cdn.cboe.com` delayed-quote endpoint redirects to `cdn-api.cboe.com` and returns
a Cloudflare 403; Yahoo's v7 options API returns 429; `yfinance` (which handles the crumb) returns
full chains with bid/ask for `^SPX`, `^NDX` and `^RUT`. `^STOXX50E` returns no listed expiries, so
**SX5E remains unmeasurable from free sources**.

## Result (snapshot 2026-12-01, expiry 2026-12-31, 30 DTE)

| Market | strip mid | bid | ask | half-spread | vs 0.75 |
|---|---|---|---|---|---|
| SPX | 21.97 | 21.73 | 22.19 | **0.230** | 30.6 % |
| NDX | 30.80 | 29.42 | 32.12 | **1.350** | **180.0 %** |
| RUT | 24.26 | 23.55 | 24.95 | **0.699** | 93.2 % |
| SX5E | — | — | — | not measurable | — |

**Control:** SPX's snapshot value (0.230) matches the 168-chain median (0.228) and sits inside its
p10–p90 band (0.172–0.360), so the snapshot method is trustworthy as a level check.

## Effect on the sealed V2 gate (OOS, 82 months)

| Market | spread | Sharpe | Δ | ann % | MDD % | t |
|---|---|---|---|---|---|---|
| SPX | 0.230 | +1.18 | +0.19 | +50.39 | −60.11 | **+2.98** |
| NDX | 1.350 | +0.36 | −0.21 | +16.51 | −73.44 | +0.80 |
| RUT | 0.699 | +0.44 | +0.02 | +12.50 | −34.91 | +1.25 |
| SX5E | 0.750 *(still assumed)* | +0.81 | 0.00 | +40.00 | −76.25 | +1.86 |

- The assumption was wrong in **both** directions: SPX over-charged 3.3×, NDX under-charged 1.8×.
- SPX's t rises to 2.98, clearing the four-market Bonferroni threshold (2.498) it previously scraped.
- NDX's t falls to 0.80, i.e. NDX was never a candidate.
- **No clause verdict flips.** SPX still fails drawdown (−60.11 % vs a −39.7 % limit); the rest still
  fail two or more clauses.

## Changed files

- `tools/research/varswap_strip_multi.py` (new)
- `research/VAR_SWAP_STRIP_MULTI_2026-12-01.{md,json}` (new)
- `tools/agent_ownership.json` (registered the new paths)

## How it was verified

- SPX control against the existing 168-chain measurement: 0.230 vs 0.228, inside p10–p90. This is the
  check that separates "measured" from "assumed" — the same code path reproduces a known result.
- Two consecutive runs give SPX 0.229/0.230 and RUT 0.699/0.700, so the number is stable at the third
  decimal rather than noisy.
- `python3 tools/research/varswap_strip_multi.py` exits 0 and writes the JSON, including expiry, DTE,
  synthetic forward, OTM strike count and strip truncation for audit.
- The applied re-run uses the sealed engine unchanged via its `spread_vol_pts` parameter, so the
  comparison isolates cost and nothing else.

## Standing verdicts

- **V2: 4/5 CANDIDATE** on SPX, unchanged — now with a stronger t (2.98) and a confirmed cheaper cost,
  still failing the drawdown clause.
- **NDX: not a candidate.** Measured cost is 1.35 vol pts per roll, over half the average premium.
- **SX5E: unresolved.** Second-best on paper, cost entirely unverified; excluded from any conclusion
  rather than counted as supporting evidence.
- Ledger rows remain `pending`, expiry 2026-12-31.
