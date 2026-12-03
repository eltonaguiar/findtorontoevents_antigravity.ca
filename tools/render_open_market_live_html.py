#!/usr/bin/env python3
"""Render combined open-market paper book HTML vs live yfinance marks.

Reads fleet_paper_book.json (or merged_picks.json) from a scan directory,
marks each leg live, writes:
  - <scan>/live_vs_market.json
  - <scan>/index.html
  - artifacts/open_market_scan/latest/{live_vs_market.json,index.html,symlink}
  - updates/open-market-live-book.html (copy for serve_local / FTP)
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]


def mark_pick(p: dict) -> dict:
    hist = yf.Ticker(p["symbol"]).history(period="1d", interval="1m", auto_adjust=False)
    closes = hist.Close.dropna()
    if closes.empty:
        raise ValueError(f"no live marks for {p['symbol']}")
    px = float(closes.iloc[-1])
    quote_at = closes.index[-1].to_pydatetime()
    if quote_at.tzinfo is None:
        quote_at = quote_at.replace(tzinfo=timezone.utc)
    entry = float(p["entry"])
    side = int(p["side"])
    notional = float(p["notional"])
    cost = float(p["cost_bps_rt"]) * notional / 10000.0
    gross = side * (px / entry - 1.0) * notional
    long_gross = (px / entry - 1.0) * notional
    return {
        **p,
        "mark": px,
        "mark_at": quote_at.isoformat(),
        "gross_pnl": gross,
        "cost": cost,
        "net_pnl": gross - cost,
        "matched_long_net": long_gross - cost,
        "excess_vs_long": gross - long_gross,
        "ret_bps": (px / entry - 1.0) * 10000.0 * side,
        "unrealized": True,
    }


def render_html(payload: dict) -> str:
    rows = []
    for m in payload["marks"]:
        cls = m.get("class", "")
        side = "LONG" if m["side"] > 0 else "SHORT"
        color = "#3fb950" if m["net_pnl"] >= 0 else "#f85149"
        rows.append(
            f"<tr><td>{m['symbol']}</td><td>{cls}</td><td>{side}</td>"
            f"<td>{m['entry']:.4g}</td><td>{m['mark']:.4g}</td>"
            f"<td style='color:{color}'>{m['net_pnl']:+.2f}</td>"
            f"<td>{m['ret_bps']:+.1f}</td>"
            f"<td>{m.get('confluence',{}).get('agreement','')}</td></tr>"
        )
    table = "\n".join(rows) or "<tr><td colspan='8'>No picks</td></tr>"
    by = payload.get("by_class") or {}
    by_html = "".join(
        f"<li><b>{k}</b>: picks={v.get('n',0)} net={v.get('net_pnl',0):+.2f}</li>"
        for k, v in by.items()
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Open-market paper book vs live marks</title>
<style>
body{{font-family:ui-sans-serif,system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:24px}}
h1{{font-size:1.4rem;margin:0 0 8px}}
.meta,.warn{{color:#8b949e;font-size:.9rem;margin-bottom:12px}}
.warn{{border-left:3px solid #d29922;padding:8px 12px;background:#161b22}}
table{{border-collapse:collapse;width:100%;max-width:1100px;background:#161b22}}
th,td{{border:1px solid #30363d;padding:8px 10px;text-align:left;font-size:.9rem}}
th{{background:#21262d}}
a{{color:#58a6ff}}
ul{{line-height:1.5}}
</style></head><body>
<h1>Open-market multi-theory paper book vs live markets</h1>
<p class="meta">Generated {payload['generated_at']} · scan {payload.get('scan_id','')} · PAPER ONLY · NOT MONEY-READY</p>
<p class="warn">Research snapshot. Quotes from yfinance are not executable fills. Distinct from <code>/audit/picks-now.html</code> (professional screener) and the killed hourly lab.</p>
<p>Net unrealized (after assumed RT costs): <b>{payload['net_pnl_sum']:+.2f}</b> ·
wins {payload['wins']}/{payload['n']} · gross {payload['gross_pnl_sum']:+.2f} · costs {payload['cost_sum']:.2f}</p>
<ul>{by_html}</ul>
<table>
<thead><tr><th>Symbol</th><th>Class</th><th>Side</th><th>Entry</th><th>Live</th><th>Net $</th><th>bps</th><th>Agree</th></tr></thead>
<tbody>
{table}
</tbody></table>
<p class="meta">Related live pages:
<a href="/audit/picks-now.html">/audit/picks-now.html</a> ·
<a href="/updates/ml-live-picks.html">/updates/ml-live-picks.html</a> ·
<a href="/audit2/">/audit2/</a> ·
<a href="/audit3/">/audit3/</a></p>
</body></html>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-dir", required=True, help="Directory with fleet_paper_book.json")
    ap.add_argument("--publish-updates", action="store_true",
                    help="Also write updates/open-market-live-book.html")
    args = ap.parse_args()
    scan = Path(args.scan_dir)
    fleet_path = scan / "fleet_paper_book.json"
    if not fleet_path.exists():
        # fallback: treat picks.json as book
        picks = json.loads((scan / "picks.json").read_text())
        fleet = {"as_of": datetime.now(timezone.utc).isoformat(), "fleet_book": picks}
    else:
        fleet = json.loads(fleet_path.read_text())

    marks = []
    errors = []
    for p in fleet.get("fleet_book") or fleet.get("picks") or []:
        try:
            marks.append(mark_pick(p))
        except Exception as exc:
            errors.append({"symbol": p.get("symbol"), "error": f"{type(exc).__name__}: {exc}"})

    by_class: dict = {}
    for m in marks:
        c = m.get("class") or "?"
        bucket = by_class.setdefault(c, {"n": 0, "net_pnl": 0.0})
        bucket["n"] += 1
        bucket["net_pnl"] += m["net_pnl"]

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scan_id": scan.name,
        "entry_as_of": fleet.get("as_of"),
        "n": len(marks),
        "wins": sum(1 for m in marks if m["net_pnl"] > 0),
        "net_pnl_sum": sum(m["net_pnl"] for m in marks),
        "gross_pnl_sum": sum(m["gross_pnl"] for m in marks),
        "cost_sum": sum(m["cost"] for m in marks),
        "by_class": by_class,
        "marks": marks,
        "errors": errors,
        "money": "PAPER_ONLY_NOT_MONEY_READY",
        "related_pages": {
            "audit_picks_now": "https://findtorontoevents.ca/audit/picks-now.html",
            "ml_live_picks": "https://findtorontoevents.ca/updates/ml-live-picks.html",
            "audit2": "https://findtorontoevents.ca/audit2/",
            "audit3": "https://findtorontoevents.ca/audit3/",
        },
    }
    (scan / "live_vs_market.json").write_text(json.dumps(payload, indent=2) + "\n")
    html = render_html(payload)
    (scan / "index.html").write_text(html)

    latest = ROOT / "artifacts" / "open_market_scan" / "latest"
    latest.mkdir(parents=True, exist_ok=True)
    (latest / "live_vs_market.json").write_text(json.dumps(payload, indent=2) + "\n")
    (latest / "index.html").write_text(html)
    (latest / "SOURCE.txt").write_text(str(scan) + "\n")

    if args.publish_updates:
        dest = ROOT / "updates" / "open-market-live-book.html"
        dest.write_text(html)
        print("wrote", dest)

    print(json.dumps({k: payload[k] for k in ("generated_at", "n", "wins", "net_pnl_sum")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
