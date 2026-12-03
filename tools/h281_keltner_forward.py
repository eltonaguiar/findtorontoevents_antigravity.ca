#!/usr/bin/env python3
"""H-281 forward scorer — crypto_keltner_compression_expansion_v1.

Reads the frozen criteria from reports/hypothesis_registry.json (H-281) and scores
ONLY trades that resolved on/after the registered forward_window_starts date.

Why this exists: the in-sample result (t=+3.73, n=72) is not evidence, because 3
correlated siblings in the same family score t=1.52-2.01 and the strategy was found
by scanning 163 hypotheses. The forward window is the only sample that can confirm
or kill it, and it only counts if nothing is re-tuned after 2026-12-02.

Exit status: 0 = still accumulating (UNTESTED), 1 = PASS, 2 = FAIL.
Run: python3 tools/h281_keltner_forward.py [--registry PATH] [--rows PATH]
"""
from __future__ import annotations

import argparse
import json
import math
import statistics as st
import sys
from datetime import date, datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HID = "H-281"
STRATEGY = "crypto_keltner_compression_expansion_v1"  # frozen: exact name, no prefix matching


def parse_closed(raw):
    """closed_at appears as epoch seconds, epoch ms, or an ISO string depending on writer."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        v = float(raw)
        if v > 1e11:  # milliseconds
            v /= 1000.0
        return datetime.fromtimestamp(v, tz=timezone.utc)
    s = str(raw).strip()
    if not s:
        return None
    try:
        return parse_closed(float(s))
    except ValueError:
        pass
    s = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def find_hypothesis(reg):
    def walk(o):
        if isinstance(o, dict):
            if o.get("id") == HID:
                return o
            for v in o.values():
                hit = walk(v)
                if hit:
                    return hit
        elif isinstance(o, list):
            for v in o:
                hit = walk(v)
                if hit:
                    return hit
        return None

    return walk(reg)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=str(REPO / "reports" / "hypothesis_registry.json"))
    ap.add_argument("--rows", default=str(REPO / "audit_dashboard" / "data" / "resolved_closed_picks_net.json"))
    args = ap.parse_args()

    reg = json.loads(Path(args.registry).read_text())
    hyp = find_hypothesis(reg)
    if not hyp:
        print(f"FATAL: {HID} not found in {args.registry} — the trial is not pre-registered, so no score is valid.")
        print("H-281 was committed to origin/main on 2026-12-02. A stale local copy will not have it:")
        print("  git show origin/main:reports/hypothesis_registry.json > /tmp/reg_main.json")
        print("  python3 tools/h281_keltner_forward.py --registry /tmp/reg_main.json")
        return 2

    criteria = hyp["acceptance_criteria"]
    t_floor = float(criteria["t_floor"])
    n_min = int(criteria["min_forward_trades"])
    lock = hyp["data_sample_lock"]["forward_window_starts"]
    start = datetime.fromisoformat(lock).replace(tzinfo=timezone.utc)

    payload = json.loads(Path(args.rows).read_text())
    rows = payload["rows"] if isinstance(payload, dict) else payload

    fwd, in_sample, undated = [], 0, 0
    for r in rows:
        if (r.get("strategy") or "") != STRATEGY:
            continue
        v = r.get("pnl_net_pct")
        if v is None:
            continue
        when = parse_closed(r.get("closed_at"))
        if when is None:
            undated += 1
            continue
        if when >= start:
            fwd.append(float(v))
        else:
            in_sample += 1

    n = len(fwd)
    print(f"{HID}  {STRATEGY}")
    print(f"  frozen at          {hyp['registered_at']}  (forward window opens {lock})")
    print(f"  bar                |t| > {t_floor}  over >= {n_min} forward trades")
    print(f"  rows closed before window (not counted): {in_sample}")
    print(f"  rows without a parseable closed_at:      {undated}")
    print(f"  FORWARD TRADES: {n}")

    if n == 0:
        print("\n  VERDICT: UNTESTED — window just opened, zero forward trades yet.")
        print("  This is the correct answer today. Do not substitute in-sample numbers.")
        return 0

    if n < n_min:
        mean = st.mean(fwd)
        wr = sum(1 for x in fwd if x > 0) / n
        print(f"\n  interim: mean {mean:+.3f}%/trade  WR {wr * 100:.1f}%  ({n_min - n} more needed)")
        print("  VERDICT: UNTESTED — below the pre-registered minimum sample. No decision.")
        return 0

    mean = st.mean(fwd)
    sd = st.stdev(fwd) if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd else 0.0
    wr = sum(1 for x in fwd if x > 0) / n
    wins = [x for x in fwd if x > 0]
    losses = [x for x in fwd if x <= 0]
    pf = (sum(wins) / abs(sum(losses))) if losses and sum(losses) != 0 else float("inf")
    print(f"\n  mean {mean:+.3f}%/trade  sd {sd:.3f}%  t={t:+.2f}  WR {wr * 100:.1f}%  PF {pf:.2f}")

    ok = t >= t_floor and mean > 0
    print(f"\n  VERDICT: {'PASS — promote to paper book at small size' if ok else 'FAIL — move to archived_failures'}")
    print("  (fail is a legitimate, expected outcome: the family's siblings scored t=1.5-2.0)")
    return 1 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
