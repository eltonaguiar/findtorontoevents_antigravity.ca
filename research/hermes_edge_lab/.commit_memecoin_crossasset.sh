#!/usr/bin/env bash
# Commit MEMECOIN cross-asset regime candidate (#4) via git plumbing.
set -euo pipefail
cd /c/Users/zerou/fte_repo

HEAD=$(git rev-parse HEAD)
BR=refs/heads/hermes-strategy-search-2026-12-05

git read-tree "$HEAD"

FILES=(
  "research/hermes_edge_lab/memecoin_crossasset_fetch_4h.py"
  "research/hermes_edge_lab/memecoin_crossasset_engine.py"
  "research/hermes_edge_lab/submissions/memecoin_crossasset_regime_2026-12-05.json"
  "research/hermes_edge_lab/prereg_nextgen_2026-12-05.json"
)
for f in "${FILES[@]}"; do
  sha=$(git hash-object -w --path "$f")
  git update-index --add --cacheinfo 100644,"$sha","$f"
done

TREE=$(git write-tree)

MSG="MEMECOIN candidate #4: cross-asset regime filter (DOGE 4h lead-lag vs BTC)

MEMECOIN-CROSSASSET-01: sig = DOGE 4h return > +50bps -> long EW meme basket
(DOGE/SHIB/PEPE) + short BTC 0.5x, next 4h open, exit on signal flip or 24h,
40bps RT per leg (1.5x notional = 60bps RT/trade).

Backtest (2023-05-05 to 2026-12-05, all trades OOS per 2019 split):
n=1705, mean net -0.54%, t=-9.58, PF=0.47, compounded total -99.99%.
Lead-lag IS check (2019-07 to 2023-05, 8400 bars): corr(DOGE,BTC t+1)=-0.022,
t+2=+0.008; BTC 24h fwd sig1-sig0 diff t=0.99 (n.s.).
B&H EW meme basket over same window: -45.02%; excess -54.98pp -> bar NOT passed.
Verdict: ELIMINATED (falsifier: mean net <= 0 at n>=30).

4h klines fetched 2026-12-05 from binance spot; cached under
data/cache/ooshunt/CRYPTO/4h/ (gitignored; fetch script committed).
Prereg spec added to prereg_nextgen_2026-12-05.json."

C=$(git commit-tree "$TREE" -p "$HEAD" -m "$MSG")
git update-ref "$BR" "$C"

echo "committed $C on $BR (parent $HEAD)"
git log -1 --stat "$C" | head -20
