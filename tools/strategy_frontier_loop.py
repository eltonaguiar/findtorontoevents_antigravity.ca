#!/usr/bin/env python3
"""Continual strategy frontier: enumerate, test, and record new rules forever.

Why this exists
---------------
The hub's 156 rows are a fixed menu. A better strategy will not appear because
someone re-ran the same sweeps; it appears because thousands of well-specified
candidates are tested the same way and the ones that survive are recorded. This
loop does that on a schedule, and it is deliberately hostile to its own results:

  * every spec is enumerated BEFORE it is tested (id = hash of the spec), so a
    spec cannot be quietly rewritten after a bad result;
  * fills are next-bar-open with the repo's cost model (registry_measure.COST);
  * IS <= 2018-12-31 / OOS >= 2019-01-01, fixed forever in this file;
  * the pass bar is corrected for how many specs have been tested so far - a
    Bonferroni gate over the running count. Without it, testing 400 specs at
    t>=2 guarantees ~20 "discoveries" made of noise;
  * the t-stat is clustered by ENTRY MONTH, not counted per trade. A family that
    holds across overlapping entries (xs_momentum enters monthly and holds 21-63
    bars, so 2-3 positions are open at once) is not n independent observations;
    dividing by sqrt(n) over those trades inflates t by roughly sqrt(overlap).
    Any family added to FAMILIES inherits this automatically through evaluate():
    BOTH the raw OOS t and the entry-month clustered OOS t (>= 6 clusters) must
    clear the same Bonferroni bar, and the bootstrap CI resamples whole entry
    months rather than trades. Do not add a family that bypasses evaluate() -
    that is the only path where the clustered rule is not enforced;
  * a survivor is a SEARCH_SURVIVOR, never an edge. It has to be forward-tested
    under the formal hypothesis protocol (M-107) before it can be claimed.

State lives in reports/frontier/:
    queue.json      specs not yet tested (rebuilt lazily from the families)
    tested.jsonl    one line per spec attempt, append-only. A spec whose run
                    raised is recorded with "failed": true and retried up to
                    MAX_ATTEMPTS times; every attempt counts toward the gate's
                    Bonferroni denominator, because looking and discarding is
                    still a look at the data.
    survivors.json  specs that cleared the corrected gate
    LATEST.md       human-readable digest of the last run

    python3 tools/strategy_frontier_loop.py --batch 6
    python3 tools/strategy_frontier_loop.py --report
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import random
import statistics
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.registry_measure import COST, frame, ind, mk, scan, stats  # noqa: E402

OUT = os.path.join(ROOT, "reports", "frontier")
QUEUE = os.path.join(OUT, "queue.json")
TESTED = os.path.join(OUT, "tested.jsonl")
SURVIVORS = os.path.join(OUT, "survivors.json")
DIGEST = os.path.join(OUT, "LATEST.md")
LAST_RUN = os.path.join(OUT, "last_run.json")

IS_END = "2018-12-31"
OOS_START = "2019-01-01"

EQUITIES = ["AAPL", "MSFT", "NVDA"]
ETFS = ["SPY", "QQQ", "IWM", "GLD", "TLT"]
CRYPTO = ["BTC-USD", "ETH-USD"]
FUTURES = ["CL=F", "GC=F", "HG=F", "NG=F"]
UNIVERSES = {
    "etf_core": ETFS, "equity_us": EQUITIES, "crypto_majors": CRYPTO,
    "futures_cmdty": FUTURES, "mixed": ["SPY", "QQQ", "GLD", "TLT"],
    # Single-name universes: a rule that works on a basket and dies on each of its
    # parts was a basket artefact, and the reverse is a per-symbol effect.
    "single_spy": ["SPY"], "single_qqq": ["QQQ"], "single_gld": ["GLD"],
    "single_tlt": ["TLT"], "single_btc": ["BTC-USD"], "single_eth": ["ETH-USD"],
    "single_cl": ["CL=F"], "single_gc": ["GC=F"],
}


def sym_cost(sym):
    """Round-trip bps for one symbol, so single-name universes are priced right."""
    if sym.endswith("-USD"):
        return COST["CRYPTO"]
    if sym.endswith("=F"):
        return COST["COMMODITY"]
    if sym in ("AAPL", "MSFT", "NVDA"):
        return COST["EQUITY"]
    return COST["ETF"]


# ------------------------------------------------------------------ families
# Each builder returns a list of specs. A spec is a dict; its id is a hash of the
# spec body, so identical specs can never be tested twice under two names.
def fam_ts_momentum():
    out = []
    for u in ("etf_core", "equity_us", "crypto_majors", "futures_cmdty"):
        for n in (50, 100, 200):
            for hold_bars in (5, 21):
                out.append({"family": "ts_momentum", "universe": u, "sma": n,
                            "max_bars": hold_bars, "side": "LONG"})
    return out


def fam_rsi_reversion():
    out = []
    for u in ("etf_core", "equity_us", "crypto_majors"):
        for k in (5, 10, 15):
            for trend in (0, 200):
                for hold_bars in (3, 10):
                    out.append({"family": "rsi_reversion", "universe": u, "rsi2_below": k,
                                "above_sma": trend, "max_bars": hold_bars, "side": "LONG"})
    return out


def fam_breakout():
    out = []
    for u in ("etf_core", "equity_us", "crypto_majors", "futures_cmdty"):
        for n in (20, 55, 100):
            for hold_bars in (10, 21):
                out.append({"family": "breakout", "universe": u, "prior_high": n,
                            "max_bars": hold_bars, "side": "LONG"})
    return out


def fam_vol_regime():
    out = []
    for u in ("etf_core", "equity_us", "crypto_majors"):
        for pct in (40, 60, 80):
            for hold_bars in (10, 21):
                out.append({"family": "vol_regime", "universe": u, "vol_pctile_below": pct,
                            "max_bars": hold_bars, "side": "LONG"})
    return out


def fam_gap_fade():
    out = []
    for u in ("etf_core", "equity_us", "futures_cmdty"):
        for mult in (1.0, 1.5, 2.0):
            for hold_bars in (1, 3):
                out.append({"family": "gap_fade", "universe": u, "atr_mult": mult,
                            "max_bars": hold_bars, "side": "FADE"})
    return out


def fam_zscore_fade():
    out = []
    for u in ("etf_core", "equity_us", "crypto_majors", "futures_cmdty"):
        for z in (1.5, 2.0, 2.5):
            for hold_bars in (3, 10):
                out.append({"family": "zscore_fade", "universe": u, "z": z,
                            "max_bars": hold_bars, "side": "FADE"})
    return out


def fam_dual_ma():
    out = []
    for u in ("etf_core", "equity_us", "crypto_majors", "futures_cmdty", "single_spy"):
        for fast in (10, 20, 50):
            for slow in (100, 200):
                if fast >= slow:
                    continue
                for side in ("LONG", "SHORT"):
                    for hold_bars in (10, 21):
                        out.append({"family": "dual_ma", "universe": u, "fast": fast,
                                    "slow": slow, "side": side, "max_bars": hold_bars})
    return out


def fam_drawdown_recovery():
    out = []
    for u in ("etf_core", "equity_us", "crypto_majors", "single_spy", "single_qqq"):
        for dd in (5, 10, 20):
            for hold_bars in (10, 21):
                out.append({"family": "drawdown_recovery", "universe": u, "dd_pct": dd,
                            "max_bars": hold_bars, "side": "LONG"})
    return out


def fam_turn_of_month():
    out = []
    for u in ("etf_core", "single_spy", "single_qqq", "crypto_majors"):
        for hold_bars in (2, 4, 6):
            out.append({"family": "turn_of_month", "universe": u,
                        "max_bars": hold_bars, "side": "LONG"})
    return out


def fam_xs_momentum():
    """Cross-sectional: long the strongest lookback name, hold H bars."""
    out = []
    for u in ("etf_core", "equity_us"):
        for look in (21, 63, 126):
            for top in (1, 2):
                for hold_bars in (21, 63):
                    out.append({"family": "xs_momentum", "universe": u, "lookback": look,
                                "top_k": top, "max_bars": hold_bars, "side": "LONG"})
    return out


FAMILIES = {
    "ts_momentum": fam_ts_momentum, "rsi_reversion": fam_rsi_reversion,
    "breakout": fam_breakout, "vol_regime": fam_vol_regime,
    "gap_fade": fam_gap_fade, "zscore_fade": fam_zscore_fade,
    "xs_momentum": fam_xs_momentum, "dual_ma": fam_dual_ma,
    "drawdown_recovery": fam_drawdown_recovery, "turn_of_month": fam_turn_of_month,
}


def spec_id(spec: dict) -> str:
    body = json.dumps(spec, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(body.encode()).hexdigest()[:12]


# ------------------------------------------------------------------ runners
def _split(trades):
    return ([t for t in trades if t["entry_ts"] <= IS_END],
            [t for t in trades if t["entry_ts"] >= OOS_START])


def _bootstrap_ci(vals, n=800, seed=11):
    if len(vals) < 5:
        return (None, None)
    rnd = random.Random(seed)
    means = sorted(sum(rnd.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return (round(means[int(0.025 * n)], 4), round(means[int(0.975 * n) - 1], 4))


def _cluster_means(trades):
    groups = {}
    for t in trades:
        groups.setdefault(str(t["entry_ts"])[:7], []).append(t["net_pct"])
    return [sum(v) / len(v) for v in groups.values()]


def _clustered_t(trades):
    """t-stat over independent entry-month clusters, not raw trade count.

    `xs_momentum` enters monthly and holds up to 63 bars, so three months of
    positions are open at once. Counting those as three independent trades
    understates the variance by roughly sqrt(overlap) and inflated the launch
    gate's best survivors (a t=6.65 with 3x overlap is ~3.8, under the 4.06 bar).
    Collapsing each entry month to one mean removes that double count.
    """
    means = _cluster_means(trades)
    k = len(means)
    if k < 6:
        return None, k
    m = sum(means) / k
    var = sum((x - m) ** 2 for x in means) / (k - 1)
    if var <= 0:
        return None, k
    return round(m / ((var / k) ** 0.5), 2), k


def _clustered_bootstrap_ci(trades, n=800, seed=11):
    """Bootstrap CI resampling entry months, not trades.

    Resampling trades while positions overlap reintroduces exactly the
    dependence the clustered t removes, so the CI comes out too narrow and a
    lower bound above zero is easier to claim than it should be. Resampling
    whole months keeps the unit of evidence the same as the t-stat.
    """
    means = _cluster_means(trades)
    if len(means) < 6:
        return (None, None)
    rnd = random.Random(seed)
    k = len(means)
    boot = sorted(sum(rnd.choice(means) for _ in range(k)) / k for _ in range(n))
    return (round(boot[int(0.025 * n)], 4), round(boot[int(0.975 * n) - 1], 4))


def run_spec(spec):
    """Return trades for a spec. Every family obeys: signal on bar i, fill i+1 open."""
    syms = UNIVERSES[spec["universe"]]

    if spec["family"] == "xs_momentum":
        return _xs(spec, syms, max(sym_cost(x) for x in syms))

    out = []
    for s in syms:
        df = frame(s)
        if df is None or len(df) < 260:
            continue
        d = ind(df)
        cls_cost = sym_cost(s)  # single-name universes must not be priced as ETFs
        warm = 210
        if spec["family"] == "ts_momentum":
            # rolling() not ind[...]: the indicator cache only holds sma20/50/200.
            sig = df["close"] > df["close"].rolling(spec["sma"]).mean()
            # Only fire on the flip, so one hold is one trade rather than a re-entry
            # every bar; `scan` then holds up to max_bars.
            fire = sig & ~sig.shift(1).fillna(False).astype(bool)
            out += scan(df, s, fire, None, cls_cost, max_bars=spec["max_bars"], warmup=warm)
        elif spec["family"] == "rsi_reversion":
            sig = d["rsi2"] < spec["rsi2_below"]
            if spec["above_sma"]:
                sig = sig & (df["close"] > d["sma%d" % spec["above_sma"]])
            out += scan(df, s, sig, None, cls_cost, max_bars=spec["max_bars"], warmup=warm)
        elif spec["family"] == "breakout":
            n = spec["prior_high"]
            sig = df["close"] > df["close"].rolling(n).max().shift(1)
            out += scan(df, s, sig, None, cls_cost, max_bars=spec["max_bars"], warmup=max(warm, n + 5))
        elif spec["family"] == "vol_regime":
            rv = df["close"].pct_change().rolling(20).std()
            calm = rv <= rv.rolling(252).quantile(spec["vol_pctile_below"] / 100.0)
            fire = calm.fillna(False) & ~calm.shift(1).fillna(True).astype(bool)
            out += scan(df, s, fire, None, cls_cost, max_bars=spec["max_bars"], warmup=260)
        elif spec["family"] == "gap_fade":
            gap = df["open"] / df["close"].shift(1) - 1.0
            atr_frac = d["atr"] / df["close"]
            m = spec["atr_mult"] * atr_frac
            long_sig = gap < -m
            short_sig = gap > m
            out += scan(df, s, long_sig, short_sig, cls_cost, max_bars=spec["max_bars"], warmup=20)
        elif spec["family"] == "zscore_fade":
            z = (df["close"] - d["sma20"]) / (d["atr"].replace(0, np.nan))
            out += scan(df, s, z < -spec["z"], z > spec["z"], cls_cost,
                        max_bars=spec["max_bars"], warmup=60)
        elif spec["family"] == "dual_ma":
            fast = df["close"].rolling(spec["fast"]).mean()
            slow = df["close"].rolling(spec["slow"]).mean()
            up, dn = fast > slow, fast < slow
            up_fire = up & ~up.shift(1).fillna(False).astype(bool)
            dn_fire = dn & ~dn.shift(1).fillna(False).astype(bool)
            if spec["side"] == "LONG":
                out += scan(df, s, up_fire, None, cls_cost,
                            max_bars=spec["max_bars"], warmup=spec["slow"] + 5)
            else:
                out += scan(df, s, None, dn_fire, cls_cost,
                            max_bars=spec["max_bars"], warmup=spec["slow"] + 5)
        elif spec["family"] == "drawdown_recovery":
            hi = df["close"].rolling(20).max()
            sig = (df["close"] <= hi * (1 - spec["dd_pct"] / 100.0)) & (df["close"] > d["sma200"])
            out += scan(df, s, sig, None, cls_cost, max_bars=spec["max_bars"], warmup=210)
        elif spec["family"] == "turn_of_month":
            per = pd.Series(df.index.to_period("M"), index=df.index)
            fwd = per.groupby(per).cumcount()
            bwd = per.groupby(per).cumcount(ascending=False)
            tom = (fwd <= 1) | (bwd <= 1)
            fire = tom & ~tom.shift(1).fillna(False).astype(bool)
            out += scan(df, s, fire, None, cls_cost, max_bars=spec["max_bars"], warmup=15)
        else:
            raise ValueError(spec["family"])
    return out


def _xs(spec, syms, cost):
    """Cross-sectional momentum: monthly, long the top_k lookback performers."""
    dfs = {s: frame(s) for s in syms}
    dfs = {k: v for k, v in dfs.items() if v is not None and len(v) > 300}
    if len(dfs) < 3:
        return []
    cal = max(dfs.values(), key=len)
    ends = list(cal.groupby(cal.index.to_period("M")).tail(1).index)
    out = []
    for m in ends:
        scored = []
        for s, df in dfs.items():
            pos = df.index.get_indexer([m], method="ffill")[0]
            if pos < spec["lookback"] or pos + 2 >= len(df):
                continue
            ret = float(df["close"].iloc[pos] / df["close"].iloc[pos - spec["lookback"]] - 1.0)
            scored.append((ret, s, pos, df))
        if len(scored) < 3:
            continue
        scored.sort(reverse=True)
        for _, s, pos, df in scored[: spec["top_k"]]:
            i = pos + 1
            j = min(i + spec["max_bars"], len(df) - 1)
            if i >= len(df) - 1:
                continue
            out.append(mk(s, "LONG", i, float(df["open"].iloc[i]), j,
                          float(df["close"].iloc[j]), "TIME", df, cost))
    return out


# ------------------------------------------------------------------ gate
def gate_threshold(tests_done):
    """Bonferroni over the running test count, via a normal approximation.

    Two-sided alpha 0.05 spread over every spec ever tested. With 1 test that is
    t=1.96; with 400 it is t=3.02; with 5,000 it is t=3.9. The bar rises as the
    search widens, which is the only honest way to keep claiming discoveries.
    """
    m = max(1, tests_done)
    p = 0.05 / (2.0 * m)
    # inverse normal CDF by bisection (stdlib-only, deterministic)
    lo, hi = 0.5, 8.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if statistics.NormalDist().cdf(mid) < 1 - p:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2, 3)


def evaluate(spec, trades, tests_done):
    is_, oos = _split(trades)
    si, so, sa = stats(is_), stats(oos), stats(trades)
    # Evidence has to come from the OOS window. A CI over all trades is mostly
    # in-sample and cannot falsify a forward claim.
    ci = _bootstrap_ci([t["net_pct"] for t in oos])
    ci_cl = _clustered_bootstrap_ci(oos)
    t_cl, n_clusters = _clustered_t(oos)
    thr = gate_threshold(tests_done)
    mean_oos, t_oos = so.get("mean_net_pct"), so.get("t")
    passed = bool(
        sa["n"] >= 30 and si["n"] >= 15 and so["n"] >= 15
        and (si.get("mean_net_pct") or -1) > 0 and (mean_oos or -1) > 0
        and t_oos is not None and t_oos >= thr
        and t_cl is not None and t_cl >= thr
        and ci_cl[0] is not None and ci_cl[0] > 0
    )
    return {"id": spec_id(spec), "spec": spec, "n": sa["n"],
            "is": si, "oos": so, "all": sa, "ci95": ci, "ci95_clustered": ci_cl,
            "oos_t_clustered": t_cl, "oos_clusters": n_clusters,
            "t_threshold": thr, "passed": passed,
            "tested_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


# ------------------------------------------------------------------ state
MAX_ATTEMPTS = 3


def _tested_line_count():
    """Every recorded attempt, completed or failed - the honest search width."""
    if not os.path.exists(TESTED):
        return 0
    with open(TESTED) as fh:
        return sum(1 for line in fh if line.strip())


def load_tested_state():
    """Return (finished_ids, failure_counts) from tested.jsonl.

    A spec that raised used to be `continue`d without being recorded, which had
    two costs: it stayed in the queue at the head of its family and was retried
    forever, and it never entered the Bonferroni denominator, so the gate stayed
    wider than the search it was meant to correct for.
    """
    done, fails = set(), {}
    if os.path.exists(TESTED):
        with open(TESTED) as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                i = rec.get("id")
                if not i:
                    continue
                if rec.get("failed"):
                    fails[i] = fails.get(i, 0) + 1
                else:
                    done.add(i)
    return done, fails


def load_tested_ids():
    return load_tested_state()[0]


def _base_specs():
    specs = []
    for fn in FAMILIES.values():
        specs += fn()
    return specs


_BASE_SPECS = _base_specs()


def build_queue():
    specs = list(_BASE_SPECS)
    for i in range(1, current_wave() + 1):
        specs += add_wave(i)
    seen, uniq = set(), []
    for s in specs:
        i = spec_id(s)
        if i in seen:
            continue
        seen.add(i)
        uniq.append(s)
    return uniq


def next_batch(n, rng_seed=0):
    """Deterministically take the next n untested specs, walking families in turn
    so one family cannot monopolise the search."""
    tested, fails = load_tested_state()
    pool = [s for s in build_queue()
            if spec_id(s) not in tested and fails.get(spec_id(s), 0) < MAX_ATTEMPTS]
    by_fam = {}
    for s in pool:
        by_fam.setdefault(s["family"], []).append(s)
    batch, fams = [], sorted(by_fam)
    while len(batch) < n and any(by_fam.get(f) for f in fams):
        for f in fams:
            if by_fam.get(f) and len(batch) < n:
                batch.append(by_fam[f].pop(0))
    return batch


WAVE_FILE = os.path.join(OUT, "wave.json")


def add_wave(wave):
    """Generate the next deterministic wave of specs so the queue never runs dry.

    Waves are seeded by their index, so a wave is reproducible: anyone can
    regenerate wave 7 byte-for-byte. Waves are exploratory by construction - the
    engine never claims an edge from them; every survivor still has to be
    forward-tested under M-107, and the corrected gate keeps rising as the tested
    count grows, so a later wave must clear a strictly higher bar.
    """
    rnd = random.Random(9000 + wave)
    specs = []
    for u in UNIVERSES:
        for _ in range(4):
            specs.append({"family": "ts_momentum", "universe": u, "side": "LONG",
                          "sma": rnd.choice([30, 40, 60, 80, 120, 150, 180, 220, 250]),
                          "max_bars": rnd.choice([3, 7, 14, 30, 45])})
            specs.append({"family": "breakout", "universe": u, "side": "LONG",
                          "prior_high": rnd.choice([10, 15, 30, 40, 65, 80, 120, 150]),
                          "max_bars": rnd.choice([5, 14, 25, 40])})
            specs.append({"family": "zscore_fade", "universe": u, "side": "FADE",
                          "z": round(rnd.uniform(1.0, 3.0), 2),
                          "max_bars": rnd.choice([2, 5, 7, 14])})
            specs.append({"family": "rsi_reversion", "universe": u, "side": "LONG",
                          "rsi2_below": rnd.choice([3, 5, 8, 12, 18]),
                          "above_sma": rnd.choice([0, 200]),
                          "max_bars": rnd.choice([2, 5, 8, 15])})
            specs.append({"family": "vol_regime", "universe": u, "side": "LONG",
                          "vol_pctile_below": rnd.choice([30, 50, 70, 85]),
                          "max_bars": rnd.choice([5, 14, 25])})
            specs.append({"family": "drawdown_recovery", "universe": u, "side": "LONG",
                          "dd_pct": rnd.choice([3, 7, 12, 18, 25]),
                          "max_bars": rnd.choice([5, 14, 25])})
    return specs


def current_wave():
    if os.path.exists(WAVE_FILE):
        try:
            return int(json.load(open(WAVE_FILE)).get("wave", 0))
        except Exception:
            return 0
    return 0


def _registered_specs():
    """Map surviving spec id -> hypothesis id from the M-107 registry.

    A survivor is a search artefact until it is pre-registered, and the digest is
    where a reader looks to see which ones still are not. Missing/unreadable
    registry returns {} so the digest says "none registered" rather than guessing.
    """
    path = os.path.join(ROOT, "reports", "hypothesis_registry.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path) as fh:
            doc = json.load(fh)
    except Exception:
        return {}
    out = {}
    for e in doc.get("hypotheses") or []:
        sid = e.get("surviving_spec_id")
        if sid:
            out[sid] = e.get("id")
    return out


def _verdict(row):
    """Never print a failure as a pass. A row with no OOS evidence is 'n/a'."""
    if row.get("passed"):
        return "SURVIVOR"
    if (row.get("oos") or {}).get("t") is None:
        return "n/a (no OOS)"
    return "fail"


def _row_summary(r):
    return {k: r.get(k) for k in
            ("spec", "n", "is", "oos", "ci95", "ci95_clustered", "oos_t_clustered",
             "oos_clusters", "t_threshold", "passed", "tested_at")}


def write_digest(rows):
    os.makedirs(OUT, exist_ok=True)
    tested = _tested_line_count()
    _, fails = load_tested_state()
    sur = json.load(open(SURVIVORS)) if os.path.exists(SURVIVORS) else []
    thr_now = gate_threshold(tested)
    for s in sur:  # a survivor found at a lower bar is not a survivor now
        t = (s.get("oos") or {}).get("t")
        tc = s.get("oos_t_clustered")
        cc = (s.get("ci95_clustered") or [None])[0]
        s["stale"] = bool(t is None or t < thr_now or tc is None or tc < thr_now
                          or cc is None or cc <= 0)
    lines = ["# Strategy frontier — latest run", "",
             "Run at %s UTC · %d spec attempts all-time (incl. failed runs) · "
             "gate t>=%.2f"
             % (dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), tested,
                thr_now), ""]
    if not rows and not fails and not os.path.exists(LAST_RUN) and os.path.exists(DIGEST):
        # No snapshot yet (first report after the last_run.json upgrade): keeping
        # the existing digest is better than replacing real evidence with
        # "queue is empty", which would be false for a scheduled report.
        print(open(DIGEST).read())
        return
    table_rows, note = rows, None
    if not rows and os.path.exists(LAST_RUN):
        # `--report` used to overwrite the last batch with "queue is empty", which
        # was both false and destroyed the only per-run evidence on the page.
        try:
            prev = json.load(open(LAST_RUN))
            table_rows = prev.get("rows", [])
            if table_rows:
                note = ("_No new specs in this report pass; the table is the last "
                        "tested batch (%s)." % prev.get("run_at", "unknown"))
        except Exception:
            table_rows = rows
    if table_rows:
        lines += ["## This run", ""]
        if note:
            lines += [note, ""]
        lines += ["| spec | n | IS mean | OOS mean | OOS t | OOS t (clustered) | gate | verdict |",
                  "|---|---|---|---|---|---|---|---|"]
        for r in table_rows:
            lines.append("| %s | %d | %s | %s | %s | %s | %.2f | %s |" % (
                r["spec"]["family"] + "/" + r["spec"]["universe"],
                r["n"], (r.get("is") or {}).get("mean_net_pct"),
                (r.get("oos") or {}).get("mean_net_pct"),
                (r.get("oos") or {}).get("t"), r.get("oos_t_clustered"),
                r.get("t_threshold") or thr_now, _verdict(r)))
    else:
        lines.append("_Queue is empty: every enumerated spec has been tested._")
    if fails:
        dead = sorted(i for i, n in fails.items() if n >= MAX_ATTEMPTS)
        lines += ["", "## Specs that failed to run", "",
                  "%d spec(s) raised on %d attempt(s) in total; every attempt is in the "
                  "gate denominator." % (len(fails), sum(fails.values()))]
        if dead:
            lines += ["", "%d gave up after %d attempts (retrying them forever was the "
                      "old behaviour):" % (len(dead), MAX_ATTEMPTS), ""]
            lines += ["- `%s`" % i for i in dead[:20]]
            if len(dead) > 20:
                lines.append("_showing 20 of %d._" % len(dead))

    if sur:
        live = [s for s in sur if not s.get("stale")]
        lines += ["", "## Survivors (forward-test required, NOT edges)", "",
                  "%d of %d survivors still clear the CURRENT gate t>=%.2f (raw and "
                  "entry-month clustered t, plus a month-bootstrap CI lower bound > 0); "
                  "the rest are recorded as stale, kept for the "
                  "audit trail, and not claimed."
                  % (len(live), len(sur), thr_now), ""]
        shown = live[-25:]
        if len(live) > len(shown):
            lines.append("_showing %d of %d._" % (len(shown), len(live)))
            lines.append("")
        for s in shown:
            lines.append("- `%s` %s n=%s OOS mean=%s t=%s t_cl=%s"
                         % (s["id"], s["spec"]["family"], s.get("n"),
                            (s.get("oos") or {}).get("mean_net_pct"),
                            (s.get("oos") or {}).get("t"), s.get("oos_t_clustered")))
        # Registration status: a survivor that is not in the M-107 registry cannot
        # start a forward clock and must not be treated as a candidate.
        reg = _registered_specs()
        filed = [s for s in live if s["id"] in reg]
        unfiled = [s for s in live if s["id"] not in reg]
        lines += ["", "## Registration (M-107)", "",
                  "%d of %d live survivors are pre-registered for a forward test%s"
                  % (len(filed), len(live),
                     (": " + ", ".join(sorted(reg[s["id"]] for s in filed))) if filed else ""),
                  ""]
        if unfiled:
            lines.append("%d still unfiled (search artefacts only): %s"
                         % (len(unfiled), ", ".join("`%s`" % s["id"] for s in unfiled[:10])))
            if len(unfiled) > 10:
                lines.append("_showing 10 of %d._" % len(unfiled))
    with open(DIGEST, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    if sur:
        # The digest says stale survivors are "recorded as stale"; before this
        # the flag only existed in memory, so survivors.json could not tell a
        # reader which rows still clear the gate.
        with open(SURVIVORS, "w") as fh:
            json.dump(sur, fh, indent=1)
    if rows:
        with open(LAST_RUN, "w") as fh:
            json.dump({"run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                       "rows": [_row_summary(r) for r in rows]}, fh, indent=1)


def reaudit():
    """Re-score recorded survivors under the clustered gate.

    Survivors were admitted before the overlap correction existed, and
    `tested.jsonl` stores stats rather than trades. Every spec is deterministic,
    so re-running it reproduces the trades and lets us recompute the honest t
    without touching the historical record.
    """
    sur = json.load(open(SURVIVORS)) if os.path.exists(SURVIVORS) else []
    if not sur:
        print("no survivors to re-audit")
        return 0
    tested = _tested_line_count()
    thr = gate_threshold(tested)
    lines = ["# Survivor re-audit under the entry-month clustered gate", "",
             "Gate at %d tested specs: t>=%.2f (raw OOS and clustered OOS)." % (tested, thr), "",
             "| id | family/universe | OOS n | OOS t | OOS t (clustered) | clusters "
             "| clustered CI95 | clears |",
             "|---|---|---|---|---|---|---|---|"]
    keep = 0
    for s in sur:
        try:
            trades = _split(run_spec(s["spec"]))[1]
        except Exception as e:
            print("re-audit %s failed: %s: %s" % (s["id"], type(e).__name__, e))
            s["reaudit"] = {"error": "%s: %s" % (type(e).__name__, e), "still_clears": False}
            continue
        so = stats(trades)
        t_cl, k = _clustered_t(trades)
        ci_cl = _clustered_bootstrap_ci(trades)
        clears = bool((so.get("mean_net_pct") or -1) > 0 and so.get("t") is not None
                      and so["t"] >= thr and t_cl is not None and t_cl >= thr
                      and ci_cl[0] is not None and ci_cl[0] > 0)
        keep += clears
        s["oos"] = so
        s["ci95_clustered"] = ci_cl
        s["oos_t_clustered"] = t_cl
        s["oos_clusters"] = k
        s["reaudit"] = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                        "gate": thr, "still_clears": clears}
        lines.append("| `%s` | %s/%s | %d | %s | %s | %s | %s | %s |" % (
            s["id"], s["spec"]["family"], s["spec"]["universe"], so.get("n"),
            so.get("t"), t_cl, k, "[%s, %s]" % ci_cl, "YES" if clears else "no"))
    lines += ["", "%d of %d recorded survivors clear the clustered gate." % (keep, len(sur)),
              "", "A 'no' row is not deleted: it stays in survivors.json for the audit "
              "trail with `reaudit.still_clears=false` and is excluded from the digest."]
    with open(SURVIVORS, "w") as fh:
        json.dump(sur, fh, indent=1)
    path = os.path.join(OUT, "survivor_reaudit.md")
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("\nwrote %s" % path)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=6)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--reaudit", action="store_true")
    ap.add_argument("--list-families", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    if a.reaudit:
        return reaudit()

    if a.list_families:
        total = len(build_queue())
        for f, fn in sorted(FAMILIES.items()):
            print(f"  {f:<15} {len(fn()):>4} specs")
        print(f"  {'TOTAL':<15} {total:>4} unique specs")
        return 0

    if a.report:
        write_digest([])
        print(open(DIGEST).read())
        return 0

    batch = next_batch(a.batch)
    if len(batch) < a.batch:
        # Queue drained: open the next reproducible wave instead of idling.
        wave = current_wave() + 1
        os.makedirs(OUT, exist_ok=True)
        with open(WAVE_FILE, "w") as fh:
            json.dump({"wave": wave,
                       "opened_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}, fh)
        print("queue drained: opened wave %d (%d new specs)" % (wave, len(add_wave(wave))))
        batch = next_batch(a.batch)  # build_queue() now includes the new wave
    if not batch:
        print("no spec to test this tick")
        write_digest([])
        return 0

    tested_before = _tested_line_count()
    rows = []
    for spec in batch:
        try:
            trades = run_spec(spec)
        except Exception as e:
            err = "%s: %s" % (type(e).__name__, e)
            print("spec %s failed (%s)" % (spec_id(spec), err))
            # Record the attempt so it enters the denominator and so a
            # deterministically broken spec is not retried forever.
            with open(TESTED, "a") as fh:
                fh.write(json.dumps({"id": spec_id(spec), "spec": spec, "failed": True,
                                     "error": err,
                                     "tested_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}) + "\n")
            continue
        r = evaluate(spec, trades, tested_before + len(rows) + 1)
        rows.append(r)
        with open(TESTED, "a") as fh:
            fh.write(json.dumps({k: r[k] for k in
                                 ("id", "spec", "n", "is", "oos", "all", "ci95",
                                  "ci95_clustered", "oos_t_clustered", "oos_clusters",
                                  "t_threshold", "passed", "tested_at")}) + "\n")
        print("%-34s n=%-4d OOS mean=%8s t=%6s gate=%.2f %s" % (
            spec["family"] + "/" + spec["universe"], r["n"],
            r["oos"].get("mean_net_pct"), r["oos"].get("t"), r["t_threshold"],
            "SURVIVOR" if r["passed"] else ""))

    survivors = json.load(open(SURVIVORS)) if os.path.exists(SURVIVORS) else []
    survivors += [r for r in rows if r["passed"]]
    with open(SURVIVORS, "w") as fh:
        json.dump(survivors, fh, indent=1)

    write_digest(rows)
    npass = sum(1 for r in rows if r["passed"])
    print("\ntested %d, survivors %d, queue remaining %d"
          % (len(rows), npass, len(next_batch(1_000_000))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
