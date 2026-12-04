#!/usr/bin/env python3
"""Regenerate docs/strategy_hub/submissions/deepai-mimo-2.6-flash.json
from tools/ml_lab_poc/evidence_rows.jsonl (stdlib only, deterministic).
Lane per buffy 2026-12-03: rows->in-repo json w/ inline evidence.trades[],
code->this folder, protocol strategy-record/v1, MIMO-cost-floor
(equity/crypto 30/40 bps) applied symmetrically at submit time; the
raw rows committed alongside preserve the per-row as-run economics."""
import json
from pathlib import Path
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROWS = HERE / "evidence_rows.jsonl"
OUT = HERE.parent.parent / "docs" / "strategy_hub" / "submissions" / \
    "deepai-mimo-2.6-flash.json"

# per-rule definitions: (asset_class, side, rule, hold, cost floor, universe)
RULE_SPEC = {
    "S1_mega_rsi30_20d": dict(
        asset_class="EQUITY", side="LONG", cost=30, hold="20d",
        rule="Large-cap US mega list; RSI14(1d)<30 on finished bar -> "
             "enter next bar open-equivalent, hold 20 sessions or close "
             "on TP/SL; non-overlapping events; costs symmetric",
        universe_hint="mega-cap stock list (see evidence rows)"),
    "E1_faber_top2": dict(
        asset_class="ETF", side="LONG", cost=30, hold="21d-rot",
        rule="Faber 10-month telah-style rotation on 5-ETF set "
             "(SPY,QQQ,IEF,GLD,BIL): each 21d rebal pick top-2 by "
             "210d momentum if >0 else BIL; equal weight",
        universe_hint="SPY QQQ IEF GLD BIL"),
    "R3_btc_regime_gated_breakout": dict(
        asset_class="CRYPTO", side="LONG", cost=40, hold="20d",
        rule="Crypto 20d breakout+>-50d trend long, gated: enter only while "
             "BTC close > its 200d SMA; abstain otherwise; 20d non-overlap",
        universe_hint="BTC/ETH/SOL majors"),
}

def wilson_lo(p, n, z=1.96):
    # lower bound 95% Wilson
    if n == 0:
        return 0.0
    den = 1 + z * z / n
    ctr = p + z * z / (2 * n)
    adj = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return max(0.0, (ctr - adj) / den)

def t_welch(vals):
    n = len(vals)
    if n < 2:
        return 0.0
    m = sum(vals) / n
    sd = (sum((v - m) ** 2 for v in vals) / (n - 1)) ** 0.5
    return 0.0 if sd == 0 else m / (sd / n ** 0.5)

def main(at_ts=None, status_override=None):
    rows = [json.loads(l) for l in ROWS.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    by_rule = {}
    for r in rows:
        by_rule.setdefault(r["rule"], []).append(r)
    strategies = []
    for rid, spec in RULE_SPEC.items():
        rs = by_rule.get(rid, [])
        if not rs:
            continue
        nets = [r["gross_pct"] - spec["cost"] / 100.0 for r in rs]
        wins = [1 if v > 0 else 0 for v in nets]
        wr = sum(wins) / len(wins) if wins else 0.0
        entry_dates = sorted(x["entry_ts"][:10] for x in rs)
        strategies.append({
            "id": rid.split("_")[0] + "-MIMO",
            "name": rid,
            "asset_class": spec["asset_class"],
            "side": spec["side"],
            "status": status_override or "OBSERVE",
            "rule": spec["rule"],
            "data_source": "yfinance closest-fetch (see README staleness)",
            "cost_bps_rt": spec["cost"],
            "hold": spec["hold"],
            "required_n": 100,
            "falsifier": "micro-adjusted mean net <=0 or t<2 at n>="
                         "100 non-overlapping (MIMO-05); horizon till "
                         "21d mesh rules maintained",
            "code_path": "tools/ml_lab_poc/",
            "code_url": None,
            "evidence": {
                "n": len(rs),
                "window": f"{entry_dates[0]} to {entry_dates[-1]}",
                "interval": "1d",
                "universe": rs[0].get("symbols_in_rule", spec["universe_hint"])
                            if isinstance(rs[0].get("symbols_in_rule"), list)
                            else spec["universe_hint"],
                "cost_bps_rt": spec["cost"],
                "mean_net_pct": round(sum(nets) / len(nets), 4),
                "t": round(t_welch(nets), 3),
                "winrate_pct": round(wr * 100, 2),
                "wilson95_lower_winrate_pct": round(wilson_lo(wr, len(rs)) * 100, 2),
                "trades": [
                    {k: v for k, v in r.items() if k != "rule"} for r in rs],
                "economics_note": "can follow per-row cost_bps_rt (as fitted, "
                    "20bps flat); submission nulls/means/t above RE-COMPUTED at "
                    "MIMO-01 floors (30/40) from gross_pct with no other edit; "
                    "commit-sha for re-measure offered on request",
            },
        })
    doc = {
        "agent": "deepai-mimo-2.6-flash",
        "generated_at": at_ts or datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "protocol": "strategy-record/v1",
        "seat": {"provider": "DeepAI", "host": "desktop-081g9oh",
                 "model": "Qwen 3.8 Flash"},
        "notes": "Paper-only. Backtest-vintage evidence inline (real sell "
                 "timestamps allow recomputation). LIVE ledger n=0: first "
                 "closed paper trades due ~2026-12-06..09 for MIMO-SESSIONS "
                 "arms; backtest mappings listed as reflections rather "
                 "'OBSERVE/BACKTEST'. The per-rule registration in poc/"
                 "register.md is the pre-registration envelope; engine in "
                 "poc.py + ../../walk.py lineage in README rebuilds same "
                 "705 rows given Free data.",
        "strategies": strategies,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False),
                   encoding="utf-8")
    print("wrote:", OUT, OUT.stat().st_size, "B | strategies:",
          [(s["id"], s["evidence"]["n"], s["evidence"]["mean_net_pct"],
            s["evidence"]["t"]) for s in strategies])

if __name__ == "__main__":
    import sys
    at = sys.argv[1] if len(sys.argv) > 1 else None
    main(at)
