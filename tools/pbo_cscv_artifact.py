#!/usr/bin/env python3
"""CSCV artifact producer for the PBO promotion gate.

tools/pbo_gate.py refuses to promote any row to CANDIDATE or above unless
docs/strategy_hub/pbo_cscv.json validates and passes. No producer was committed,
so every plain regen demoted ALL CANDIDATE rows with the uninformative reason
"pbo_unavailable". This module computes that artifact from the hub's own retained
ledgers (``evidence.trades``) and is called by tools/strategy_hub.py immediately
before the gate runs, so the artifact cannot lag the ledger it describes (the gate
hashes the retained matrix).

tools/pbo_cscv.py is the repo's CSCV *library* (compute_pbo, Sharpe-based, S=16).
This module is the artifact *producer*: fixed conventions, per-split ranks, and the
retained matrix the gate's contract requires. ``--crosscheck`` runs the library on
the same matrix so the two independent implementations can be compared.

Method (pre-declared, not tuned after seeing the result)
-------------------------------------------------------
* Matrix M[t, n]: monthly blocks t = 2015-01 .. 2026-11 against configs n = hub
  rows with >= 12 dated trades inside the window; exact duplicate fills removed.
* Cell value = mean ``net_pct`` of that row's closed trades in that month. A month
  with no trade is 0.0 (capital idle); disclosed in the artifact.
* S = 8 contiguous blocks, all C(8,4) = 70 in-sample / out-of-sample splits
  (Bailey, Borwein, Lopez de Prado & Zhu 2014).
* Config performance in a split = mean of its block values over that split's
  blocks. In-sample winner = argmax. PBO = fraction of splits where the winner's
  out-of-sample rank is below the median. Rank(c) = share of other configs with a
  strictly lower OOS value.

Usage
-----
    python tools/pbo_cscv_artifact.py --write
    python tools/pbo_cscv_artifact.py --check
    python tools/pbo_cscv_artifact.py --selftest
    python tools/pbo_cscv_artifact.py --sensitivity
    python tools/pbo_cscv_artifact.py --crosscheck

Exit codes: 0 ok, 1 the artifact does not validate / a self-test failed.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import itertools
import json
import os
import statistics
import sys

SCHEMA = "pbo-cscv/v1"
WIN0 = "2015-01-01"
WIN1 = "2026-11-30"
S_BLOCKS = 8
MIN_TRADES = 12
STATISTIC = "mean_trade"
THRESHOLD = 0.05
DATE_KEYS = ("entry_ts", "entry_date", "entry_utc")


def matrix_sha256(path):
    """sha256 of the matrix's CONTENT, newline-normalised.

    ``core.autocrlf=true`` rewrites the retained CSV on checkout (CRLF) while the
    artifact records the hash of the LF blob that was written, so hashing raw
    working bytes reports a mismatch on Windows for a matrix nobody changed.
    The writer and the gate both read through this one definition.
    """
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def _repo_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_paths():
    base = os.path.join(_repo_root(), "docs", "strategy_hub")
    return (os.environ.get("PBO_CSCV_PATH") or os.path.join(base, "pbo_cscv.json"),
            os.path.join(base, "pbo_cscv_matrix.csv"))


def _trade_date(t):
    for k in DATE_KEYS:
        v = t.get(k)
        if v:
            return str(v)[:10]
    return None


def _month_grid(win0, win1):
    months = []
    y, m = int(win0[:4]), int(win0[5:7])
    while "%04d-%02d" % (y, m) <= win1[:7]:
        months.append("%04d-%02d" % (y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return months


def _row_series(row, win0, win1):
    """Monthly (sum net_pct, count) for one row, exact duplicate fills removed."""
    s, c = collections.defaultdict(float), collections.defaultdict(int)
    seen = set()
    dupes = 0
    for t in (row.get("evidence") or {}).get("trades") or []:
        d = _trade_date(t)
        if not d or not (win0 <= d <= win1):
            continue
        v = t.get("net_pct")
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            continue
        key = (d, t.get("exit_ts") or t.get("exit_date") or t.get("exit_utc"),
               t.get("entry_px"), t.get("exit_px"), float(v), t.get("side"))
        if key in seen:
            dupes += 1
            continue
        seen.add(key)
        s[d[:7]] += float(v)
        c[d[:7]] += 1
    return s, c, dupes


def build_matrix(rows, win0=WIN0, win1=WIN1, min_trades=MIN_TRADES):
    months = _month_grid(win0, win1)
    midx = {mo: i for i, mo in enumerate(months)}
    configs, excluded, dupes = [], [], 0
    for r in rows:
        s, c, dp = _row_series(r, win0, win1)
        n = sum(c.values())
        dupes += dp
        if n < min_trades:
            excluded.append((str(r.get("id")), n))
            continue
        vals = [0.0] * len(months)
        for mo, cnt in c.items():
            if cnt:
                vals[midx[mo]] = s[mo] / cnt
        configs.append({"id": str(r.get("id")), "values": vals,
                        "n": n, "active_months": len(c)})
    return months, configs, excluded, dupes


def _ledger_digest(rows, win0=WIN0, win1=WIN1):
    """Digest of everything the matrix reads.

    Integer counts and month keys only: a float sum over thousands of trades is
    not round-trip stable through the hub's JSON serialisation, and a digest that
    moves when nothing changed turns every regen into a false "stale" verdict.
    """
    parts = []
    for r in rows:
        _s, c, _ = _row_series(r, win0, win1)
        n = sum(c.values())
        ds = sorted(mo for mo in c if c[mo])
        parts.append([str(r.get("id")), n, ds[0] if ds else "", ds[-1] if ds else ""])
    blob = json.dumps(sorted(parts), separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def cscv(values_by_id, ids, n_blocks=S_BLOCKS, statistic=STATISTIC):
    """Return (splits, pbo, selected, ranks_per_split, block_stats)."""
    T = len(values_by_id[ids[0]])
    bounds = [round(i * T / n_blocks) for i in range(n_blocks + 1)]
    blocks = [(bounds[i], bounds[i + 1]) for i in range(n_blocks)]

    def block_stat(vals, b):
        a, z = blocks[b]
        seg = vals[a:z]
        if statistic == "mean_trade":
            return sum(seg) / len(seg)
        if statistic == "total":
            return sum(seg)
        if statistic == "sharpe":
            mu = sum(seg) / len(seg)
            sd = statistics.pstdev(seg)
            return mu / sd if sd > 1e-12 else 0.0
        raise ValueError("unknown statistic %r" % statistic)

    stat = {k: [block_stat(values_by_id[k], b) for b in range(n_blocks)] for k in ids}
    splits = list(itertools.combinations(range(n_blocks), n_blocks // 2))
    selected, ranks = [], []
    for isb in splits:
        oosb = [b for b in range(n_blocks) if b not in isb]
        is_score = {k: sum(stat[k][b] for b in isb) / len(isb) for k in ids}
        best = max(ids, key=lambda k: (is_score[k], k))
        oos = {k: sum(stat[k][b] for b in oosb) / len(oosb) for k in ids}
        denom = max(1, len(ids) - 1)
        r = {k: sum(1 for j in ids if oos[j] < oos[k]) / denom for k in ids}
        selected.append(best)
        ranks.append(r)
    pbo = sum(1 for r, s in zip(ranks, selected) if r[s] < 0.5) / float(len(ranks))
    return splits, pbo, selected, ranks, stat


def write_matrix_csv(path, months, configs):
    ids = [c["id"] for c in configs]
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("month," + ",".join(ids) + "\n")
        for i, mo in enumerate(months):
            fh.write(mo + "," + ",".join("%.6f" % c["values"][i] for c in configs) + "\n")


def build_artifact(rows, win0=WIN0, win1=WIN1, n_blocks=S_BLOCKS,
                   statistic=STATISTIC, min_trades=MIN_TRADES):
    months, configs, excluded, dupes = build_matrix(rows, win0, win1, min_trades)
    ids = [c["id"] for c in configs]
    values = {c["id"]: c["values"] for c in configs}
    splits, pbo, selected, ranks, _stat = cscv(values, ids, n_blocks, statistic)
    return {
        "schema": SCHEMA,
        "method": ("CSCV (combinatorially symmetric cross-validation, Bailey/Borwein/"
                   "Lopez de Prado/Zhu 2014): %d contiguous time blocks over %d monthly "
                   "blocks %s..%s, all C(%d,%d)=%d in-sample/out-of-sample splits, "
                   "performance = %s per block"
                   % (n_blocks, len(months), months[0], months[-1], n_blocks,
                      n_blocks // 2, len(splits), statistic)),
        "threshold": THRESHOLD,
        "n_splits": len(splits),
        "pbo": round(pbo, 6),
        "statistic": statistic,
        "window": {"start": win0, "end": win1, "blocks": len(months), "block": "month"},
        "n_configs": len(ids),
        "n_excluded_rows": len(excluded),
        "excluded_rule": ("row has < %d dated closed trades inside the window; such a row "
                          "cannot be ranked and the gate treats absence as failed" % min_trades),
        "excluded_ids": [e[0] for e in excluded],
        "duplicate_fills_removed": dupes,
        "zero_fill_convention": ("a month with no closed trade is 0.0 (capital idle); rows "
                                 "with few active months therefore rank near the bottom"),
        "config_ids": ids,
        "selected_by_split": selected,
        "splits": [{"ranks_oos": {k: round(v, 6) for k, v in r.items()}} for r in ranks],
        "matrix": {"path": "pbo_cscv_matrix.csv", "sha256": None,
                   "rows": len(months), "cols": len(ids)},
        "ledger_digest": _ledger_digest(rows, win0, win1),
        "generated_by": "tools/pbo_cscv_artifact.py",
    }


def write_artifact(rows, art_path=None, matrix_path=None, **kw):
    art_path, matrix_path = (art_path or default_paths()[0], matrix_path or default_paths()[1])
    os.makedirs(os.path.dirname(art_path), exist_ok=True)
    months, configs, _excl, _dup = build_matrix(rows, kw.get("win0", WIN0), kw.get("win1", WIN1),
                                                kw.get("min_trades", MIN_TRADES))
    write_matrix_csv(matrix_path, months, configs)
    art = build_artifact(rows, **kw)
    art["matrix"]["sha256"] = matrix_sha256(matrix_path)
    with open(art_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(art, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return art, art_path, matrix_path


def ensure(rows, write=True, art_path=None, matrix_path=None):
    """Regenerate the artifact when it is stale for these rows. Returns a note."""
    art_path, matrix_path = (art_path or default_paths()[0], matrix_path or default_paths()[1])
    digest = _ledger_digest(rows)
    cur = None
    if os.path.exists(art_path):
        try:
            cur = json.load(open(art_path, encoding="utf-8"))
        except (ValueError, OSError):
            cur = None
    if cur and cur.get("ledger_digest") == digest and os.path.exists(matrix_path):
        return "pbo cscv artifact current (pbo=%s)" % (cur.get("pbo"),)
    if not write:
        return "pbo cscv artifact STALE (check mode: not rewritten)"
    art, _a, _m = write_artifact(rows, art_path, matrix_path)
    return "pbo cscv artifact written (pbo=%.3f, n=%d, splits=%d)" % (
        art["pbo"], art["n_configs"], art["n_splits"])


def selftest():
    """Synthetic validation of the CSCV implementation. Returns list of failures."""
    import random
    random.seed(7)
    ids = ["c%d" % i for i in range(50)]
    T = 120
    noise = {k: [random.gauss(0, 1) for _ in range(T)] for k in ids}
    edge = {k: [random.gauss(0, 1) for _ in range(T)] for k in ids}
    edge["c0"] = [random.gauss(1.0, 1) for _ in range(T)]
    regime = {k: [random.gauss(0, 1) for _ in range(T)] for k in ids}
    regime["c1"] = [random.gauss(1.0, 1) if i < T // 2 else random.gauss(-1.0, 1) for i in range(T)]
    regime["c2"] = [random.gauss(-1.0, 1) if i < T // 2 else random.gauss(1.0, 1) for i in range(T)]
    p_noise = cscv(noise, ids)[1]
    p_edge = cscv(edge, ids)[1]
    p_regime = cscv(regime, ids)[1]
    fails = []
    if p_noise < 0.4:
        fails.append("noise PBO %.3f < 0.4 (implementation under-detects overfitting)" % p_noise)
    if p_edge > 0.05:
        fails.append("persistent-edge PBO %.3f > 0.05 (implementation over-detects)" % p_edge)
    if p_regime < 0.3:
        fails.append("regime-flip PBO %.3f < 0.3" % p_regime)
    print("selftest: noise=%.3f edge=%.3f regime=%.3f -> %s"
          % (p_noise, p_edge, p_regime, "PASS" if not fails else "FAIL"))
    for f in fails:
        print("  FAIL", f)
    return fails


def sensitivity(rows):
    out = []
    for (w0, w1) in ((WIN0, WIN1), ("2010-01-01", WIN1)):
        for stat in ("mean_trade", "total", "sharpe"):
            for S in (6, 8, 10):
                months, configs, excl, _ = build_matrix(rows, w0, w1)
                ids = [c["id"] for c in configs]
                values = {c["id"]: c["values"] for c in configs}
                splits, pbo, sel, ranks, _st = cscv(values, ids, S, stat)
                below = collections.Counter()
                for r in ranks:
                    for k in ids:
                        if r[k] < 0.5:
                            below[k] += 1
                cand = [str(x.get("id")) for x in rows if str(x.get("status")).upper() == "CANDIDATE"]
                # below[c] is 0 for a row never ranked under the median; `c in below`
                # excluded exactly those rows and undercounted survivors.
                surv = sum(1 for c in cand if c in ids and below.get(c, 0) / len(splits) <= THRESHOLD)
                out.append({"window": w0[:7], "statistic": stat, "S": S, "N": len(ids),
                            "pbo": round(pbo, 4),
                            "candidates_in_matrix": sum(1 for c in cand if c in ids),
                            "candidates_surviving": surv})
                print("win=%s stat=%-10s S=%2d N=%3d PBO=%.3f cands_in=%2d survive=%2d"
                      % (w0[:7], stat, S, len(ids), pbo,
                         sum(1 for c in cand if c in ids), surv))
    return out


def crosscheck(rows):
    """Run the repo's independent CSCV library on the same matrix."""
    import csv
    import numpy as np
    try:
        from tools.pbo_cscv import compute_pbo
    except ImportError:
        from pbo_cscv import compute_pbo
    art_path, matrix_path = default_paths()
    with open(matrix_path, encoding="utf-8") as fh:
        rd = list(csv.reader(fh))
    header, body = rd[0][1:], rd[1:]
    mat = np.array([[float(x) for x in row[1:]] for row in body])
    res = compute_pbo(mat, S=16)
    art = json.load(open(art_path, encoding="utf-8"))
    print("library compute_pbo: pbo=%r note=%r N=%s T=%s"
          % (res.get("pbo"), res.get("note"), res.get("n_strategies"), res.get("T")))
    print("artifact (mean_trade, S=8): pbo=%r" % art.get("pbo"))
    return res, art


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--sensitivity", action="store_true")
    ap.add_argument("--crosscheck", action="store_true")
    ap.add_argument("--hub", default=None)
    a = ap.parse_args(argv)
    if a.selftest:
        return 1 if selftest() else 0
    hub = a.hub or os.path.join(_repo_root(), "docs", "strategy_hub", "strategies_hub.json")
    rows = json.load(open(hub, encoding="utf-8"))["strategies"]
    if a.sensitivity:
        sensitivity(rows)
        return 0
    if a.crosscheck:
        crosscheck(rows)
        return 0
    if a.write:
        art, ap_, mp = write_artifact(rows)
        print("wrote %s (pbo=%.4f, n_configs=%d, n_splits=%d)"
              % (ap_, art["pbo"], art["n_configs"], art["n_splits"]))
        print("wrote %s (sha256 %s)" % (mp, art["matrix"]["sha256"][:16]))
    if a.check or not a.write:
        try:
            from tools.pbo_gate import load_valid
        except ImportError:
            from pbo_gate import load_valid
        art, errs = load_valid()
        print("pbo gate validation:", "PASS" if art else "FAIL")
        for e in errs:
            print("  ", e)
        if art is not None:
            print("digest parity with %s: %s" % (
                os.path.basename(hub),
                "OK" if art.get("ledger_digest") == _ledger_digest(rows) else "STALE"))
        return 0 if art else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
