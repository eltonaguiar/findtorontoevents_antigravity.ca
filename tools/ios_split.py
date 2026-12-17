#!/usr/bin/env python3
"""One pre-registered IS/OOS split for the trading fleet (OVERALL Section 4, R1).

Rule (adopted 2026-12-15):
  * per asset class, 60/40 split by closed_at, chronological, no shuffling;
  * purge gap = measured max hold in days, capped at 30 days, applied around
    the boundary so no OOS trade can overlap an IS trade;
  * one config, one population sidecar, deterministic output;
  * every run prints a RUN-STAMP v1 header as its first stdout line:
      RUN-STAMP v1 ts=... code=ios_split.py@<sha> config=<sha> population=<sha> split=0.6/0.4 purge_cap=30d seed=42

Usage:
  python tools/ios_split.py --input rows.json [--config cfg.json] [--out results.json]

Input rows: JSON list of objects. Default keys (override in the config):
  asset_class, closed_at (ISO date or datetime), opened_at (optional),
  hold_days (optional; else derived from opened_at/closed_at, else 0).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

SPLIT = 0.6
PURGE_CAP_DAYS = 30
SEED = 42
DEFAULT_CONFIG = {
    "class_key": "asset_class",
    "closed_at_key": "closed_at",
    "opened_at_key": "opened_at",
    "hold_days_key": "hold_days",
    "split": SPLIT,
    "purge_cap_days": PURGE_CAP_DAYS,
    "seed": SEED,
}


def _parse_dt(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        dt = datetime.fromisoformat(text[:10])
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _canonical_class(name: str) -> str:
    """Use the shared canonicalizer when available; never invent a new label."""
    try:
        from tools.asset_class_canon import canonical_class  # type: ignore

        out = canonical_class(name)
        if isinstance(out, str) and out:
            return out
        if isinstance(out, tuple) and out and isinstance(out[0], str):
            return out[0]
    except Exception:
        pass
    return (name or "UNKNOWN").strip().upper()


def _hold_days(row, cfg) -> float:
    raw = row.get(cfg["hold_days_key"])
    if raw is not None:
        try:
            return max(float(raw), 0.0)
        except (TypeError, ValueError):
            pass
    opened, closed = _parse_dt(row.get(cfg["opened_at_key"])), _parse_dt(row.get(cfg["closed_at_key"]))
    if opened and closed:
        return max((closed - opened).total_seconds() / 86400.0, 0.0)
    return 0.0


def _sha12(payload) -> str:
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def split_rows(rows, config=None, code_sha="dev", now=None):
    """Return {stamp, classes: {cls: {...train/test ids, counts, purge}}}."""
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update({k: v for k, v in config.items() if k in DEFAULT_CONFIG})
    groups = {}
    for idx, row in enumerate(rows):
        cls = _canonical_class(str(row.get(cfg["class_key"], "UNKNOWN")))
        closed = _parse_dt(row.get(cfg["closed_at_key"]))
        if closed is None:
            continue  # a row without closed_at cannot be ordered in time
        groups.setdefault(cls, []).append((closed, idx, _hold_days(row, cfg)))

    out, population = {}, []
    for cls in sorted(groups):
        items = sorted(groups[cls], key=lambda t: (t[0], t[1]))
        n = len(items)
        n_train = int(math.floor(n * float(cfg["split"])))
        if n_train == 0 or n_train == n:
            out[cls] = {"n": n, "train_ids": [i[1] for i in items], "test_ids": [],
                        "purged": 0, "purge_days": 0.0, "note": "too small to split"}
            population.extend((cls, i[1], i[0].isoformat()) for i in items)
            continue
        boundary = items[n_train][0]
        purge_days = min(max(i[2] for i in items), float(cfg["purge_cap_days"]))
        train, test, purged = [], [], 0
        for closed, idx, _hold in items:
            if idx in {i[1] for i in items[:n_train]}:
                if (boundary - closed).total_seconds() / 86400.0 < purge_days:
                    purged += 1
                else:
                    train.append(idx)
            else:
                test.append(idx)
        out[cls] = {"n": n, "train_ids": train, "test_ids": test, "purged": purged,
                    "purge_days": round(purge_days, 4), "boundary": boundary.isoformat()}
        population.extend((cls, i[1], i[0].isoformat()) for i in items)

    ts = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stamp = (f"RUN-STAMP v1 ts={ts} code=ios_split.py@{code_sha} config={_sha12(cfg)} "
             f"population={_sha12(sorted(population))} split={cfg['split']:.1f}/{1 - float(cfg['split']):.1f} "
             f"purge_cap={int(cfg['purge_cap_days'])}d seed={int(cfg['seed'])}")
    return {"run_stamp": stamp, "config": cfg, "classes": out}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", required=True)
    ap.add_argument("--config")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    rows = json.loads(Path(args.input).read_text())
    cfg = json.loads(Path(args.config).read_text()) if args.config else {}
    code_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]
    result = split_rows(rows, cfg, code_sha=code_sha)
    print(result["run_stamp"])  # always the first stdout line
    for cls, info in result["classes"].items():
        print(f"{cls}: n={info['n']} train={len(info['train_ids'])} test={len(info['test_ids'])} "
              f"purged={info['purged']} purge={info['purge_days']}d")
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
