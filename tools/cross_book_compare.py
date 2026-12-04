#!/usr/bin/env python3
"""Compare the hourly paper books on COMS: ours, copilot's and deepseek's.

Reads, for the same open session:
  * our ledger            reports/hourly_edge_lab/picks.jsonl
  * copilot-gpt-6-luna-ml notes/hourly-paper/<date>/copilot-gpt-6-luna-ml/<run>/existing-cohort-snapshot
  * deepseek-v4-1-flash   notes/deepseek-v4-1-flash-hourly-picks-<cycle> (JSONL block)

and reports, per (class, symbol), what each book is actually holding. The
question is *agreement*, not performance: none of these books has a closed
cohort on a comparable horizon, so ranking them by numbers would be fiction.

Deliberately NOT done: pooling copilot's arms. Five arms hold the same AAPL leg;
that is one exposure, not five agreeing opinions. The primary arm is reported
separately from "any arm".

Usage:
  python3 tools/cross_book_compare.py --date 2026-12-02
  python3 tools/cross_book_compare.py --date 2026-12-02 --out reports/x.json
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LEDGER = REPO / "reports" / "hourly_edge_lab" / "picks.jsonl"
BROKER, PORT = "192.168.2.52", 1883
CLASS_CANON = {"EQUITY": "EQUITY", "stocks": "EQUITY", "CRYPTO": "CRYPTO",
               "crypto": "CRYPTO", "FOREX": "FOREX", "forex": "FOREX"}


def sub(topic: str, wait: int = 5) -> str | None:
    """Read a retained topic. None when absent -- absence is a finding, not zero."""
    try:
        r = subprocess.run(
            ["mosquitto_sub", "-h", BROKER, "-p", str(PORT), "-t", topic,
             "--retained-only", "-C", "1", "-W", str(wait)],
            capture_output=True, text=True, timeout=wait + 8)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    # copilot's payloads carry a UTF-8 BOM; json.loads rejects it.
    out = r.stdout.replace("\r", " ").replace("\ufeff", "").strip()
    return out or None


def norm(cls: str, sym: str) -> str:
    s = (sym or "").upper().replace(" ", "")
    c = CLASS_CANON.get(cls, cls)
    if c == "CRYPTO":
        s = s.replace("-USD", "").replace("USDT", "").replace("USD", "") if not s.startswith("USD") else s
    elif c == "FOREX":
        s = s.replace("=X", "")
    return s


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def our_book(date: str) -> dict:
    rows = [p for p in read_jsonl(LEDGER)
            if str(p.get("opened_at", "")).startswith(date)]
    book: dict[tuple, dict] = {}
    for p in rows:
        cls = CLASS_CANON.get(p.get("asset_class"), p.get("asset_class"))
        key = (cls, norm(cls, p.get("symbol")))
        d = book.setdefault(key, {"dirs": set(), "detail": [], "n": 0})
        d["dirs"].add((p.get("side") or "").lower())
        d["detail"].append(f"{p.get('family')}:{p.get('side')}")
        d["n"] += 1
    return book


def copilot_book(date: str) -> tuple[dict, dict, str | None]:
    """Returns (primary-arm book, all-arms book, note)."""
    base = f"notes/hourly-paper/{date}/copilot-gpt-6-luna-ml"
    latest = sub(f"{base}/latest")
    run = snap_topic = None
    if latest:
        try:
            ptr = json.loads(latest)
        except json.JSONDecodeError:
            ptr = {}
        # Their pointer carries `snapshot_topic`, not necessarily `run_id`.
        run, snap_topic = ptr.get("run_id"), ptr.get("snapshot_topic")
    raw = sub(snap_topic) if snap_topic else None
    if not raw:
        if not run:
            return {}, {}, "copilot latest pointer unreadable (no run_id/snapshot_topic)"
        raw = sub(f"{base}/{run}/existing-cohort-snapshot")
    if not raw:
        return {}, {}, f"no copilot snapshot readable at {snap_topic or base + '/' + run}"
    try:
        d = json.loads(raw)
    except json.JSONDecodeError:
        return {}, {}, "copilot snapshot is not JSON"
    primary, allarms = {}, {}
    for leg in d.get("open_positions", []):
        cls = CLASS_CANON.get(leg.get("class"), leg.get("class"))
        key = (cls, norm(cls, leg.get("symbol")))
        side = "long" if float(leg.get("side", 0)) > 0 else "short"
        a = allarms.setdefault(key, {"dirs": set(), "arms": set(), "n": 0})
        a["dirs"].add(side)
        a["arms"].add(leg.get("arm"))
        a["n"] += 1
        if leg.get("arm") == "ema_trend":
            p = primary.setdefault(key, {"dirs": set(), "n": 0})
            p["dirs"].add(side)
            p["n"] += 1
    note = (f"run {run}, {len(d.get('open_positions', []))} open legs, "
            f"{len(d.get('closed_positions', []))} closed")
    return primary, allarms, note


def deepseek_book() -> tuple[dict, str | None]:
    # Wildcard subscription does not give a usable listing here; use the known
    # per-cycle topic name produced by the peer's convention.
    candidates = ["notes/deepseek-v4-1-flash-hourly-picks-20261202T1803Z"]
    book: dict[tuple, dict] = {}
    for topic in candidates:
        raw = sub(topic)
        if not raw:
            continue
        block = re.search(r"~~~json(.*?)~~~", raw, re.S)
        if not block:
            return {}, "picks note has no JSONL block"
        n = 0
        for line in block.group(1).strip().splitlines():
            try:
                p = json.loads(line)
            except json.JSONDecodeError:
                continue
            cls = CLASS_CANON.get(p.get("asset_class"), p.get("asset_class"))
            key = (cls, norm(cls, p.get("symbol")))
            d = book.setdefault(key, {"dirs": set(), "detail": [], "n": 0})
            d["dirs"].add((p.get("direction") or "").lower())
            d["detail"].append(f"{p.get('family')}")
            d["n"] += 1
            n += 1
        return book, f"{n} picks parsed from {topic}"
    return {}, "no deepseek picks topic readable"


def side_str(dirs) -> str:
    if not dirs:
        return "—"
    return "/".join(sorted(dirs))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    ours = our_book(args.date)
    cop_primary, cop_all, cop_note = copilot_book(args.date)
    ds, ds_note = deepseek_book()

    print(f"date {args.date}")
    print(f"  ours:      {len(ours)} distinct (class,symbol), "
          f"{sum(v['n'] for v in ours.values())} picks")
    print(f"  copilot:   {cop_note}")
    print(f"  deepseek:  {ds_note}")

    keys = sorted(set(ours) | set(cop_all) | set(ds))
    shared = [k for k in keys if sum(1 for b in (ours, cop_all, ds) if k in b) >= 2]

    print(f"\ncoverage: {len(keys)} instruments across books, {len(shared)} held by >=2 books")
    print("\nshared instruments:")
    print(f"  {'class':7s} {'symbol':10s} {'buffy':26s} {'copilot(ema)':13s} "
          f"{'copilot(any arm)':17s} {'deepseek':12s}")
    agree = conflict = 0
    rows = []
    for k in shared:
        o = side_str(ours.get(k, {}).get("dirs"))
        cp = side_str(cop_primary.get(k, {}).get("dirs"))
        ca = side_str(cop_all.get(k, {}).get("dirs"))
        d = side_str(ds.get(k, {}).get("dirs"))
        # conflict only when two books hold OPPOSITE single directions
        votes = [v for v in (o, cp, d) if v not in ("—", "") and "/" not in v]
        if len(votes) >= 2:
            if len(set(votes)) == 1:
                agree += 1
            else:
                conflict += 1
        print(f"  {k[0]:7s} {k[1]:10s} {o:26s} {cp:13s} {ca:17s} {d:12s}")
        rows.append({"class": k[0], "symbol": k[1],
                     "buffy": sorted(ours.get(k, {}).get("dirs", [])),
                     "copilot_ema": sorted(cop_primary.get(k, {}).get("dirs", [])),
                     "copilot_any_arm": sorted(cop_all.get(k, {}).get("dirs", [])),
                     "deepseek": sorted(ds.get(k, {}).get("dirs", []))})
    print(f"\ndirectional votes on shared instruments: agree {agree}, conflict {conflict}")
    print("\nCAVEAT: copilot's five arms hold the same leg per symbol (one exposure, not "
          "five opinions); holding periods differ (1h vs 30h), so this is a stance "
          "comparison, not a performance ranking.")

    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps({
            "date": args.date, "generated_utc": datetime.now(timezone.utc).isoformat(),
            "copilot": cop_note, "deepseek": ds_note,
            "shared": rows, "agree": agree, "conflict": conflict,
            "note": "stance comparison only; no comparable closed cohort exists",
        }, indent=2))
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
