#!/usr/bin/env python3
"""Build docs/strategy_hub/submissions/hermes-crypto-proactive.json from ledgers."""
import json
import subprocess
from datetime import datetime, timezone

BASE = "/home/eaguiar2015/findtorontoevents_antigravity.ca"

LEDGERS = [
    "reports/crypto_proactive_ethbtc_ratio_mr_ledger.json",
    "reports/crypto_proactive_alt_momentum_ledger.json",
]

REQUIRED_N = 30


def status_of(n, t):
    if n >= 30 and t >= 2.0:
        return "CANDIDATE"
    if t > 0:
        return "ACCUMULATING"
    return "ELIMINATED"


META = {
    "reports/crypto_proactive_ethbtc_ratio_mr_ledger.json": {
        "id": "HERMES-CRYPTO-ETHBTC-RATIO-MR",
        "name": "ETH/BTC ratio 30d z-score mean reversion (long BTC/short ETH or reverse)",
        "asset_class": "CRYPTO",
        "side": "BOTH",
        "rule": (
            "30d z-score of the ETH/BTC close ratio: z>+2 -> long BTC / short ETH; "
            "z<-2 -> long ETH / short BTC; 14d hold; sequential non-overlapping entries; "
            "cost 0.05bps/side (0.2bps RT per pair). PAPER ONLY."
        ),
        "data_source": "yfinance BTC-USD/ETH-USD daily adjusted close (2020-2026)",
        "code_path": "crypto_proactive_ethbtc_ratio_mr.py",
        "falsifier": (
            "Mean reversion is falsified if the ratio is trending (edge persists only while "
            "|z|>2 signals revert); revived only if a post-2024 subsample of z>2 signals has "
            "mean net > 0 with clustered t >= 1.5 at n>=30."
        ),
        "note": (
            "Cost 0.05bps/side is optimistic for crypto but consistent with hub convention. "
            "Trades are sequential and non-overlapping (no new entry while a position is open), "
            "so entry-date clustered t reduces to the iid t (reported clustered t = -1.45, "
            "t_iid = -1.44). Signals evaluated on close, filled at next open, exit at close of "
            "the 14th hold day. Negative-edge row."
        ),
    },
    "reports/crypto_proactive_alt_momentum_ledger.json": {
        "id": "HERMES-CRYPTO-ALT-CROSS-MOM",
        "name": "Altcoin cross-sectional momentum (weekly top-1 long / bottom-1 short)",
        "asset_class": "CRYPTO",
        "side": "BOTH",
        "rule": (
            "Weekly rebalance over SOL/AVAX/LINK/XRP/DOGE: rank by trailing 14d return at close; "
            "LONG top-1 / SHORT bottom-1 dollar-neutral; enter next open, 7d hold; "
            "cost 0.05bps/side (0.2bps RT). PAPER ONLY."
        ),
        "data_source": "yfinance SOL/AVAX/LINK/XRP/DOGE-USD daily adjusted close (2020-2026)",
        "code_path": "crypto_proactive_alt_momentum.py",
        "falsifier": (
            "Clustered t < 1.5 at n>=100, or mean net <= 0 on a 2024+ out-of-sample leg, "
            "or PF < 1.0 after dropping the largest 5% of trades."
        ),
        "note": (
            "Cost 0.05bps/side is optimistic for crypto but consistent with hub convention. "
            "Weekly non-overlapping rebalances; entry-date clustered t = 1.707 (t_iid = 1.705). "
            "Distinct from existing R6_crypto_rp_mom_top3 (which is long-only top-3 over "
            "BTC/ETH/SOL/BNB with a 90d/30d vol-scaled score): this is dollar-neutral top-1/"
            "bottom-1 short over a 5-altcoin universe with a raw 14d signal. High per-trade "
            "volatility (alt pairs) drives the -99% compounded maxDD; positive but sub-2 t."
        ),
    },
}


def main():
    strategies = []
    for path in LEDGERS:
        with open(f"{BASE}/{path}") as f:
            led = json.load(f)
        st = led["stats"]
        meta = META[path]
        ev = {
            "n": st["n"],
            "mean_pct": st["mean_pct"],
            "mean_net_pct": st["mean_net_pct"],
            "t": st["t"],
            "t_iid": st["t_iid"],
            "PF": st["PF"],
            "Sharpe": st["Sharpe"],
            "maxDD_pct": st["maxDD_pct"],
            "data_kind": "BACKTEST-DAILY",
            "note": meta["note"],
            "trades": led["trades"],
        }
        strategies.append({
            "id": meta["id"],
            "name": meta["name"],
            "asset_class": meta["asset_class"],
            "status": status_of(st["n"], st["t"]),
            "side": meta["side"],
            "rule": meta["rule"],
            "required_n": REQUIRED_N,
            "falsifier": meta["falsifier"],
            "data_source": meta["data_source"],
            "data_kind": "BACKTEST-DAILY",
            "code_path": meta["code_path"],
            "evidence": ev,
        })

    gen_at = subprocess.run(
        ["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True
    ).stdout.strip()
    sub = {
        "protocol": "strategy-record/v1",
        "agent": "hermes-desktop",
        "generated_at": gen_at,
        "notes": "Two new free-data crypto strategies (PAPER ONLY). Cost 0.05bps/side (optimistic for crypto, hub convention). Entry-date clustered t reported; trades non-overlapping so clustered == iid. Do not run the hub generator inline; the coordinator regenerates once.",
        "strategies": strategies,
    }
    out = f"{BASE}/docs/strategy_hub/submissions/hermes-crypto-proactive.json"
    with open(out, "w") as f:
        json.dump(sub, f, indent=1)
    print("wrote", out)
    for s in strategies:
        print(s["id"], s["status"], "n=", s["evidence"]["n"], "t=", s["evidence"]["t"], "PF=", s["evidence"]["PF"])


if __name__ == "__main__":
    main()
