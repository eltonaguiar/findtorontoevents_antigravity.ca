#!/usr/bin/env python3
"""pod_a_forward_trust_gate.py - Pod A `forward_trust_gate` (READ-ONLY).

Pre-registered in ``updates/2026-12-03-extensive-scan-synthesis.md``. This
script reads resolved picks from ``ejaguiar1_stocks.trading_picks``, splits
them chronologically, and evaluates the trust tier (``trust_score``) on the
SECOND half only - a true forward test.

Non-negotiables
---------------
* SELECT only. ``_assert_select_only`` refuses anything else before the
  statement is sent.
* Credentials come from the runtime loader / env file. Nothing here prints,
  logs or writes a password.
* connect_timeout=10, read_timeout=60, and a hard ``LIMIT`` on the query so
  it cannot hang.
* ``--selftest`` runs on an embedded synthetic fixture - no DB, no market
  data.

Usage
-----
    python3 trading_scan/pod_a_forward_trust_gate.py --selftest
    python3 trading_scan/pod_a_forward_trust_gate.py
    python3 trading_scan/pod_a_forward_trust_gate.py --json
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

# Invoked directly (python3 trading_scan/pod_a_forward_trust_gate.py) the
# script has no parent package, so make the repo root importable.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Resolved statuses actually present in trading_picks (there is no 'CLOSED').
RESOLVED_STATUSES = ("TIME_EXIT", "TP_HIT", "LOST", "SL_HIT", "EXPIRED")
MAX_ROWS = 200_000
CONNECT_TIMEOUT = 10
READ_TIMEOUT = 60
BOOT_RESAMPLES = 2000
BOOT_SEED = 42
Z95 = 1.959963984540054

SQL = (
    "SELECT id, symbol, strategy, direction, category, trust_score, "
    "elite_score, pnl_pct, created_at, closed_at, status "
    "FROM trading_picks "
    "WHERE status IN ('TIME_EXIT','TP_HIT','LOST','SL_HIT','EXPIRED') "
    "AND pnl_pct IS NOT NULL AND trust_score IS NOT NULL "
    "AND closed_at IS NOT NULL "
    "ORDER BY closed_at, id LIMIT {limit}"
)

_FORBIDDEN = ("insert", "update", "delete", "drop", "alter", "create",
              "truncate", "replace", "grant", "revoke", "lock", "call")


# --------------------------------------------------------------------------
# statistics (pure Python)
# --------------------------------------------------------------------------
def wilson_lower(wins: int, n: int, z: float = Z95) -> float:
    """Wilson score lower bound for a binomial proportion."""
    if n <= 0:
        return 0.0
    p = wins / n
    denom = 1.0 + z * z / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centre - margin) / denom)


def profit_factor(pnls):
    """Gross wins / gross losses. None when there is no loss denominator."""
    gross_win = sum(v for v in pnls if v > 0)
    gross_loss = -sum(v for v in pnls if v < 0)
    if gross_loss <= 0:
        return None
    return gross_win / gross_loss


def payoff(pnls):
    """avg win / |avg loss|. None when either side is empty."""
    wins = [v for v in pnls if v > 0]
    losses = [v for v in pnls if v < 0]
    if not wins or not losses:
        return None
    return (sum(wins) / len(wins)) / abs(sum(losses) / len(losses))


def bootstrap_mean_ci(values, resamples: int = BOOT_RESAMPLES,
                      seed: int = BOOT_SEED, alpha: float = 0.05):
    """Percentile bootstrap CI on the mean. Deterministic for a fixed seed."""
    if not values:
        return None
    rng = random.Random(seed)
    n = len(values)
    means = []
    for _ in range(resamples):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo = means[int((alpha / 2) * (resamples - 1))]
    hi = means[int((1 - alpha / 2) * (resamples - 1))]
    return (lo, hi)


def _ranks(values):
    """Average ranks (1-based), ties share their mean rank."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(xs, ys):
    """Spearman rank correlation with average ranks for ties."""
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx <= 0 or vy <= 0:
        return None
    return cov / math.sqrt(vx * vy)


def spearman_p_approx(rho, n):
    """Two-sided p via Fisher z / normal approximation (approximate)."""
    if rho is None or n < 4:
        return None
    rho = max(min(rho, 0.999999), -0.999999)
    z = math.atanh(rho) * math.sqrt(n - 3)
    return math.erfc(abs(z) / math.sqrt(2))


# --------------------------------------------------------------------------
# row handling
# --------------------------------------------------------------------------
def _key(row):
    closed = row.get("closed_at")
    if isinstance(closed, str):
        closed = datetime.fromisoformat(closed)
    return (closed, str(row.get("id") or ""))


def split_forward(rows):
    """Sort by resolved timestamp and split 50/50: (train, forward)."""
    ordered = sorted(rows, key=_key)
    mid = len(ordered) // 2
    return ordered[:mid], ordered[mid:]


def thirds(rows):
    """Split chronologically into 3 equal parts; return their mean PnLs."""
    ordered = sorted(rows, key=_key)
    n = len(ordered)
    out = []
    for k in range(3):
        lo = (k * n) // 3
        hi = ((k + 1) * n) // 3
        chunk = [float(r["pnl_pct"]) for r in ordered[lo:hi]]
        out.append(sum(chunk) / len(chunk) if chunk else None)
    return out


def thirds_positive(rows):
    means = thirds(rows)
    return sum(1 for m in means if m is not None and m > 0), means


def summarize(rows):
    """n / WR / PF / avg / median / payoff / Wilson / bootstrap / thirds."""
    pnls = [float(r["pnl_pct"]) for r in rows]
    n = len(pnls)
    wins = sum(1 for v in pnls if v > 0)
    losses = sum(1 for v in pnls if v < 0)
    scratches = n - wins - losses
    boot = bootstrap_mean_ci(pnls) if n else None
    k_pos, means = thirds_positive(rows)
    return {
        "n": n,
        "wins": wins,
        "losses": losses,
        "scratches": scratches,
        "wr": (wins / n) if n else None,
        "wilson_lo": wilson_lower(wins, n) if n else None,
        "pf": profit_factor(pnls) if n else None,
        "avg": (sum(pnls) / n) if n else None,
        "median": statistics.median(pnls) if n else None,
        "payoff": payoff(pnls) if n else None,
        "boot_lo": boot[0] if boot else None,
        "boot_hi": boot[1] if boot else None,
        "thirds_pos": k_pos,
        "thirds_means": means,
    }


def top_by(rows, field):
    counts = {}
    for r in rows:
        counts[r.get(field)] = counts.get(r.get(field), 0) + 1
    if not counts:
        return None, 0
    key = max(counts, key=lambda k: counts[k])
    return key, counts[key]


def gates(arm, n_min: int = 100):
    """Evaluate every gate separately. Returns {gate: PASS|FAIL}."""
    out = {}
    out["G1_n>=%d" % n_min] = "PASS" if arm["n"] >= n_min else "FAIL"
    out["G2_wilson_lo>0.50"] = ("PASS" if arm["wilson_lo"] is not None
                               and arm["wilson_lo"] > 0.50 else "FAIL")
    out["G3_boot_CI_excludes_0"] = ("PASS" if arm["boot_lo"] is not None
                                   and arm["boot_lo"] > 0 else "FAIL")
    out["G4_thirds>=2/3"] = "PASS" if arm["thirds_pos"] >= 2 else "FAIL"
    return out


def verdict(gate_map):
    if all(v == "PASS" for v in gate_map.values()):
        return "PASS"
    if not gate_map.get("G1_n>=100", "FAIL") == "PASS":
        return "INSUFFICIENT_N"
    return "FAIL"


# --------------------------------------------------------------------------
# DB access (read-only)
# --------------------------------------------------------------------------
def _assert_select_only(sql: str) -> None:
    """Refuse anything that is not a single SELECT statement.

    Tokenises on non-alphanumerics, so column names such as ``created_at``
    (token ``created``) do not trip the ``create`` rule, while a stacked
    ``; DROP TABLE`` still does.
    """
    s = sql.strip().lower()
    if not s.startswith("select"):
        raise ValueError("refusing non-SELECT statement")
    if ";" in s.rstrip(";"):
        raise ValueError("refusing stacked statements")
    tokens = set(re.findall(r"[a-z0-9]+", s))
    for word in _FORBIDDEN:
        if word in tokens:
            raise ValueError("refusing statement containing %r" % word)


def _creds():
    """Resolve stocks-DB credentials at runtime; never print them."""
    try:
        from trading_scan.db_passes_loader import load_creds
        c = load_creds().get("ejaguiar1_stocks") or {}
    except Exception:
        c = {}
    if not c.get("password"):
        from tools.db_env import get_stocks_creds
        c = get_stocks_creds()
    return c


def fetch_rows(limit: int = MAX_ROWS):
    import pymysql

    sql = SQL.format(limit=int(limit))
    _assert_select_only(sql)
    c = _creds()
    conn = pymysql.connect(
        host=c.get("host") or "mysql.50webs.com",
        user=c.get("user") or "ejaguiar1_stocks",
        password=c["password"],
        database=c.get("database") or "ejaguiar1_stocks",
        port=int(c.get("port") or 3306),
        connect_timeout=CONNECT_TIMEOUT,
        read_timeout=READ_TIMEOUT,
        charset="utf8mb4",
    )
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql)
            return cur.fetchall()
    finally:
        conn.close()


# --------------------------------------------------------------------------
# analysis
# --------------------------------------------------------------------------
def _fmt(x, nd=3):
    if x is None:
        return "n/a"
    if isinstance(x, float):
        return f"{x:+.{nd}f}" if abs(x) < 1e9 else f"{x:.{nd}g}"
    return str(x)


def analyze(rows, title="all"):
    train, fwd = split_forward(rows)
    print(f"\n### {title}: rows={len(rows)}  split 50/50 by closed_at "
          f"-> train={len(train)} forward={len(fwd)}")
    if fwd:
        print(f"forward window: {_key(fwd[0])[0]} .. {_key(fwd[-1])[0]}")

    def arm(pred):
        return [r for r in fwd if pred(r)]

    t5 = arm(lambda r: (r.get("trust_score") or 0) >= 5)
    t5_lt = arm(lambda r: (r.get("trust_score") or 0) < 5)
    t3 = arm(lambda r: (r.get("trust_score") or 0) >= 3)
    t3_lt = arm(lambda r: (r.get("trust_score") or 0) < 3)
    e50 = arm(lambda r: (r.get("elite_score") is not None
                         and r.get("elite_score") >= 50))
    e50_lt = arm(lambda r: (r.get("elite_score") is not None
                            and r.get("elite_score") < 50))

    results = {}
    for label, rs in (("trust>=5", t5), ("trust<5", t5_lt),
                      ("trust>=3", t3), ("trust<3", t3_lt),
                      ("elite_score>=50", e50), ("elite_score<50", e50_lt)):
        s = summarize(rs)
        results[label] = s
        print(f"  {label:16s} n={s['n']:6d} WR={_fmt(s['wr'], 3)} "
              f"wilson={_fmt(s['wilson_lo'], 3)} PF={_fmt(s['pf'], 3)} "
              f"avg={_fmt(s['avg'], 3)} med={_fmt(s['median'], 3)} "
              f"payoff={_fmt(s['payoff'], 3)} "
              f"boot=[{_fmt(s['boot_lo'], 3)},{_fmt(s['boot_hi'], 3)}] "
              f"thirds={s['thirds_pos']}/3 {[_fmt(m, 2) for m in s['thirds_means']]} "
              f"scratch={s['scratches']}")

    g = gates(results["trust>=5"])
    for k, v in g.items():
        print(f"  gate {k:26s} {v}")
    print(f"  verdict (before robustness): {verdict(g)}")

    # concentration + ex-slices on the trust>=5 arm
    strat, ns = top_by(t5, "strategy")
    sym, ny = top_by(t5, "symbol")
    print(f"  top strategy in trust>=5: {strat!r} ({ns} picks); "
          f"top symbol: {sym!r} ({ny} picks)")
    for field, value in (("strategy", strat), ("symbol", sym)):
        ex = [r for r in t5 if r.get(field) != value]
        s = summarize(ex)
        print(f"  ex-top-{field} n={s['n']} WR={_fmt(s['wr'], 3)} "
              f"wilson={_fmt(s['wilson_lo'], 3)} PF={_fmt(s['pf'], 3)} "
              f"avg={_fmt(s['avg'], 3)} "
              f"boot=[{_fmt(s['boot_lo'], 3)},{_fmt(s['boot_hi'], 3)}] "
              f"thirds={s['thirds_pos']}/3")
        results[f"trust>=5 ex-top-{field}"] = s

    # per asset class
    classes = {}
    for cat in sorted({(r.get("category") or "") for r in fwd}):
        cell5 = [r for r in t5 if (r.get("category") or "") == cat]
        cell_lt = [r for r in t5_lt if (r.get("category") or "") == cat]
        if not cell5 and not cell_lt:
            continue
        s5, sl = summarize(cell5), summarize(cell_lt)
        ok = s5["n"] >= 30 and sl["n"] >= 30
        classes[cat] = {"trust>=5": s5, "trust<5": sl, "sufficient": ok}
        print(f"  [{cat or '(blank)'}] trust>=5 n={s5['n']} WR={_fmt(s5['wr'], 3)} "
              f"wilson={_fmt(s5['wilson_lo'], 3)} PF={_fmt(s5['pf'], 3)} "
              f"avg={_fmt(s5['avg'], 3)} boot=[{_fmt(s5['boot_lo'], 3)},"
              f"{_fmt(s5['boot_hi'], 3)}] | trust<5 n={sl['n']} WR={_fmt(sl['wr'], 3)} "
              f"avg={_fmt(sl['avg'], 3)} -> {'OK' if ok else 'INSUFFICIENT_N'}")

    # trust vs PnL rank correlation on the forward half
    pairs = [(float(r["trust_score"]), float(r["pnl_pct"])) for r in fwd
             if r.get("trust_score") is not None and r.get("pnl_pct") is not None]
    rho = spearman([p[0] for p in pairs], [p[1] for p in pairs])
    p = spearman_p_approx(rho, len(pairs))
    print(f"  Spearman(trust, pnl) forward half: rho={_fmt(rho, 4)} "
          f"n={len(pairs)} p~{_fmt(p, 4)}")
    results["spearman"] = {"rho": rho, "n": len(pairs), "p_approx": p}

    return results, classes, g


def selftest() -> int:
    """Embedded synthetic fixture - no DB, no market data."""
    def row(i, trust, pnl, day, strat="s", sym="X", cat="CRYPTO", elite=60):
        return {"id": f"id{i:03d}", "trust_score": trust, "pnl_pct": pnl,
                "closed_at": datetime(2026, 1, 1 + day), "strategy": strat,
                "symbol": sym, "category": cat, "elite_score": elite}

    rows = [row(i, 2 + (i % 7), 1.0 if i % 3 else -1.5, i) for i in range(12)]

    # wilson
    assert abs(wilson_lower(60, 100) - 0.502) < 0.01, wilson_lower(60, 100)
    assert wilson_lower(0, 0) == 0.0

    # PF / payoff
    assert abs(profit_factor([2.0, 4.0, -3.0]) - 2.0) < 1e-9
    assert profit_factor([1.0, 2.0]) is None          # no loss denominator
    assert abs(payoff([2.0, 4.0, -3.0]) - 1.0) < 1e-9

    # bootstrap determinism
    vals = [1.0, -2.0, 0.5, 3.0, -0.5, 2.0, -1.0, 0.25]
    assert bootstrap_mean_ci(vals) == bootstrap_mean_ci(vals)
    lo, hi = bootstrap_mean_ci(vals)
    assert lo <= sum(vals) / len(vals) <= hi

    # spearman: monotone, reversed, ties
    assert abs(spearman([1, 2, 3, 4], [10, 20, 30, 40]) - 1.0) < 1e-9
    assert abs(spearman([1, 2, 3, 4], [40, 30, 20, 10]) + 1.0) < 1e-9
    assert abs(spearman([1, 1, 2], [1, 2, 3]) - 0.8660254) < 1e-4

    # chronological split: 12 rows -> 6/6, forward half is the later 6
    train, fwd = split_forward(rows)
    assert len(train) == 6 and len(fwd) == 6
    assert _key(fwd[0])[0] >= _key(train[-1])[0]

    # thirds: 9 rows, means [1,1,-1] -> 2/3 positive
    nine = [row(i, 3, [1, 1, 1, 1, 1, 1, -1, -1, -1][i], i) for i in range(9)]
    k, means = thirds_positive(nine)
    assert k == 2 and means[0] == 1.0 and means[2] == -1.0, (k, means)

    # summarize on the fixture
    s = summarize(rows)
    assert s["n"] == 12 and s["wins"] + s["losses"] + s["scratches"] == 12

    # gates: n gate fails on a small arm -> INSUFFICIENT_N
    small = summarize(rows[:5])
    g = gates(small)
    assert g["G1_n>=100"] == "FAIL" and verdict(g) == "INSUFFICIENT_N", (g, verdict(g))

    # template guard: only SELECT passes
    _assert_select_only("SELECT 1")
    for bad in ("DELETE FROM t", "UPDATE t SET x=1", "SELECT 1; DROP TABLE t"):
        try:
            _assert_select_only(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"guard accepted {bad!r}")

    print("SELFTEST PASSED")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=MAX_ROWS)
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    rows = fetch_rows(args.limit)
    print(f"rows fetched: {len(rows)} (resolved status, pnl+trust+closed_at "
          f"non-null, LIMIT {args.limit})")
    if not rows:
        print("no rows")
        return 1
    results, classes, g = analyze(rows)
    if args.json:
        print(json.dumps({"all": results, "classes": classes, "gates": g},
                         default=str, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
