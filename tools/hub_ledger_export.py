#!/usr/bin/env python3
"""hub_ledger_export.py — can EVERY hub row's published statistics be re-derived
from the hub's own durable trade log? Row by row, for the whole population.

Why this exists: the Strategy Hub publishes n / mean net % / t / PF per row, and
docs/strategy_hub/trade_log.csv holds the per-trade records those numbers are
supposed to come from. Nobody had checked that claim for the whole board — only
spot checks. This tool closes that loop for every row at once, read-only:

  * it replays each row's complete closed-trade log and re-derives n, mean net %,
<<<<<<< HEAD
    profit factor, trade-level (iid) t, entry-date-clustered t, the
    overlap-adjusted t over n_overlap non-overlapping vintages, n_clusters,
    design effect and the first/last entry date;
=======
    profit factor, trade-level t, entry-date-clustered t, n_clusters, design
    effect and the first/last entry date;
>>>>>>> origin/main
  * it compares those against what strategies_hub.json DECLARES in its evidence
    block, with an explicit tolerance, and files each row under exactly one
    verdict: MATCH / DRIFT / NO_LEDGER / SUBSET / NO_CLAIM;
  * it records, per row, the auditability flags that decide whether a stranger
    could reproduce the backtest at all (resolvable code path, declared
    data_source / window / universe / cost / required_n / falsifier, ledger
    present, ledger stamp quality);
  * it can emit the complete per-row trade log as CSV sidecars
    (docs/strategy_hub/ledgers/<row_id>.csv + manifest.json), which is what the
    drilldown should fetch instead of embedding 5 sample trades per row.

The statistics are NOT reimplemented here. They are imported from the generator
<<<<<<< HEAD
(tools/strategy_hub.py:clustered_stats() and overlap_stats()), on purpose: a
re-check that invented its own clustering rule would report disagreements that
were its own arithmetic rather than the hub's. tools/hub_pick_audit.py makes the
same choice for the ladder (see its LADDER_OF import); this tool copies that
pattern. If the import fails, the derivation is declared unavailable instead of
guessed at.
=======
(tools/strategy_hub.py:clustered_stats()), on purpose: a re-check that invented
its own clustering rule would report disagreements that were its own arithmetic
rather than the hub's. tools/hub_pick_audit.py makes the same choice for the
ladder (see its LADDER_OF import); this tool copies that pattern. If the import
fails, the derivation is declared unavailable instead of guessed at.
>>>>>>> origin/main

What a MATCH proves, and what it does not: it proves the hub's published
arithmetic agrees with the hub's own exported ledger. It does NOT prove the
ledger's numbers came from a correct backtest — that requires re-running the
row's code_path against its declared data_source, which nothing here does.

The hub regenerates every few minutes while other agents work, so the tool
copies nothing and pins everything: the sha256[:16] of both inputs plus the
payload's generated_at are recorded in the report, and every number in it
belongs to that snapshot.

  python3 tools/hub_ledger_export.py                # report + sidecars
  python3 tools/hub_ledger_export.py --top 25       # wider offender table
  python3 tools/hub_ledger_export.py --no-sidecars  # cheap: report only
  python3 tools/hub_ledger_export.py --check        # canary: exit 2 on DRIFT
                                                    # or NO_LEDGER with n>0

PAPER ONLY. No verdict here promotes a row or places a trade. Stdlib only.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(ROOT, "docs", "strategy_hub")
CSV_PATH = os.path.join(HUB, "trade_log.csv")
HUB_JSON = os.path.join(HUB, "strategies_hub.json")
OUT_DIR = os.path.join(ROOT, "reports", "hub_ledger_reconcile")
SIDE_DIR = os.path.join(HUB, "ledgers")

# Tolerances. n is exact (a one-trade difference is a different sample, not a
# rounding artefact). Every published float is compared with ABS_TOL first so
# 2-decimal display rounding is not reported as drift, then REL_TOL so a large
# statistic is not failed over its third significant digit.
ABS_TOL = 0.005
REL_TOL = 1e-3
# Float slack so a published 0.245 against a re-derived 0.24 is not "drift"
# purely because 0.245 - 0.24 evaluates to 0.005000000000000004.
EPS = 1e-9

# Same rule as code_link_audit() in tools/strategy_hub.py / hub_pick_audit.py:
# a code_path only counts when a real source file sits at it in this repo.
CODE_EXT = (".py", ".pine", ".sh", ".ipynb")

VERDICTS = ("MATCH", "DRIFT", "NO_LEDGER", "SUBSET", "NO_CLAIM")

<<<<<<< HEAD
# clustered_stats() and overlap_stats() are imported, never copied. See the
# module docstring.
=======
# clustered_stats() is imported, never copied. See the module docstring.
>>>>>>> origin/main
try:
    if os.path.join(ROOT, "tools") not in sys.path:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
    import strategy_hub as _hub                                   # noqa: E402
    CLUSTERED_STATS = _hub.clustered_stats
    CLUSTERED_STATS_SRC = "tools/strategy_hub.py:clustered_stats()"
<<<<<<< HEAD
    OVERLAP_STATS = _hub.overlap_stats
    OVERLAP_STATS_SRC = "tools/strategy_hub.py:overlap_stats()"
=======
>>>>>>> origin/main
    CLUSTERED_STATS_IMPORT_ERROR = None
except Exception as _exc:                                         # noqa: BLE001
    CLUSTERED_STATS = None
    CLUSTERED_STATS_SRC = None
<<<<<<< HEAD
    OVERLAP_STATS = None
    OVERLAP_STATS_SRC = None
=======
>>>>>>> origin/main
    CLUSTERED_STATS_IMPORT_ERROR = "%s: %s" % (type(_exc).__name__, _exc)


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def _f(x):
    """Float or None; never NaN/inf, so a corrupt cell degrades to 'missing'."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def agrees(pub, der, rel=REL_TOL, absol=ABS_TOL):
    """True when a published float and a re-derived one are the same number."""
    if pub is None or der is None:
        return pub is der
    if not isinstance(pub, (int, float)) or not isinstance(der, (int, float)):
        return False
    d = abs(pub - der)
    return d <= absol + EPS or d <= rel * max(abs(pub), abs(der))


def _r3(x):
    return None if x is None else round(x, 3)


<<<<<<< HEAD
def _r2(x):
    """2 dp, the precision the hub mints t_overlap at."""
    return None if x is None else round(x, 2)


=======
>>>>>>> origin/main
def safe_name(row_id):
    """row_id -> a filename that cannot escape the sidecar directory."""
    s = re.sub(r"[^A-Za-z0-9._-]", "_", str(row_id or ""))
    s = re.sub(r"\.+", "_", s).strip("._-")
    return (s[:120] or "_")


def sha256_16(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def stamp_quality(trades):
    """How precisely this ledger's trades are stamped, from their own values.

    intraday  : entry_utc carries a clock time -> the trade is reproducible to
                the bar it was entered on
    date_only : a day but no time -> entry bar cannot be reproduced
    unknown   : no usable date at all -> clustered statistics cannot be
                reproduced from this ledger at all
    A ledger that mixes kinds is reported as the combination, never collapsed to
    its best component.
    """
    if not trades:
        return "none"
    kinds = set()
    for t in trades:
        eu = str(t.get("entry_utc") or "").strip()
        if not eu:
            eu = str(t.get("exit_utc") or "").strip()
        if not eu:
            kinds.add("unknown")
        elif ":" in eu:
            kinds.add("intraday")
        else:
            kinds.add("date_only")
    return "+".join(k for k in ("intraday", "date_only", "unknown") if k in kinds)


def stamp_declared(trades):
    """The stamp_kind column as the hub wrote it (kept to cross-check the above)."""
    c = collections.Counter(str(t.get("stamp_kind") or "").strip() or "blank"
                            for t in trades)
    return dict(c)


# --------------------------------------------------------------------------
# loading, pinned
# --------------------------------------------------------------------------
def load_ledger(path):
    """row_id -> every trade record for it, verbatim (single streaming pass).

    The full column set is kept because the sidecar export writes these rows
    back out byte-for-byte as the artifact a reader is meant to download.
    """
    by_row = collections.defaultdict(list)
    header = []
    total = 0
    with open(path, newline="") as fh:
        rd = csv.DictReader(fh)
        header = list(rd.fieldnames or [])
        for r in rd:
            total += 1
            by_row[str(r.get("row_id") or "")].append(r)
    return by_row, header, total


def load_hub(path):
    with open(path) as fh:
        doc = json.load(fh)
    for key in ("strategies", "rows"):
        if isinstance(doc.get(key), list):
            return doc[key], doc
    raise SystemExit("no strategies/rows list in strategies_hub.json")


def snapshot_of(csv_path, hub_path, header, csv_rows, payload):
    return {
        "note": "every number in this report belongs to this snapshot; the hub "
                "regenerates every ~3 minutes, so re-running gives a new one",
        "generated_at": payload.get("generated_at"),
        "hub_json": {"path": hub_path, "sha256_16": sha256_16(hub_path),
                     "bytes": os.path.getsize(hub_path)},
        "trade_log": {"path": csv_path, "sha256_16": sha256_16(csv_path),
                      "bytes": os.path.getsize(csv_path),
                      "rows": csv_rows, "header": header},
        "stats_source": CLUSTERED_STATS_SRC,
<<<<<<< HEAD
        "overlap_stats_source": OVERLAP_STATS_SRC,
=======
>>>>>>> origin/main
        "stats_import_error": CLUSTERED_STATS_IMPORT_ERROR,
        "tolerances": {"abs": ABS_TOL, "rel": REL_TOL, "n": "exact"},
    }


# --------------------------------------------------------------------------
# re-derivation
# --------------------------------------------------------------------------
<<<<<<< HEAD
def overlap_block(recs):
    """The hub's own overlap-adjusted estimate for this ledger: (block, reason).

    Imported from the generator for the same reason clustered_stats() is: a
    second implementation would report its own arithmetic. Returns (None,
    reason) when the ledger is not shaped like a daily-re-entering rule that
    holds through its own re-entries - which is the honest answer for a row that
    claims that basis over a ledger that cannot support it.
    """
    if OVERLAP_STATS is None:
        return None, "overlap_stats import failed: %s" % CLUSTERED_STATS_IMPORT_ERROR
    try:
        ov = OVERLAP_STATS(recs)
    except Exception as exc:                                      # noqa: BLE001
        return None, "%s: %s" % (type(exc).__name__, exc)
    if not ov or ov.get("t") is None:
        return None, ("ledger is not an overlapping daily-re-entry shape, so no "
                      "non-overlapping effective sample exists")
    return ov, None


=======
>>>>>>> origin/main
def derive(trades):
    """Re-derive a row's published statistics from its trade records.

    n / n_clusters / t_iid / t_clustered / design_effect come straight from the
<<<<<<< HEAD
    hub's own clustered_stats(); t_overlap / n_overlap / overlap_factor /
    hold_days come from the hub's own overlap_stats() over the same records.
    Mean, PF, win rate and the date span are the definitions the hub itself
    applies to the same list (see stats() in tools/hub_pick_audit.py, which reads
    the same ledger).
=======
    hub's own clustered_stats(); mean, PF, win rate and the date span are the
    definitions the hub itself applies to the same list (see stats() in
    tools/hub_pick_audit.py, which reads the same ledger).
>>>>>>> origin/main
    """
    if CLUSTERED_STATS is None:
        return {"error": "clustered_stats import failed: %s"
                        % CLUSTERED_STATS_IMPORT_ERROR}
    recs = []
    for t in trades:
        net = _f(t.get("net_pct"))
        if net is None:
            continue
        recs.append({"net_pct": net,
                     "entry_utc": str(t.get("entry_utc") or "").strip(),
                     "exit_utc": str(t.get("exit_utc") or "").strip()})
    if not recs:
        return {"n": 0, "csv_rows": len(trades), "mean_net_pct": None,
                "pf": None, "win_rate_pct": None, "t_iid": None,
                "t_clustered": None, "n_clusters": 0, "design_effect": None,
<<<<<<< HEAD
                "first_entry": None, "last_entry": None, "net_missing": len(trades),
                "t_overlap": None, "n_overlap": None, "overlap_factor": None,
                "hold_days": None, "overlap_reason": "no trades with a net return",
                "overlap_source": OVERLAP_STATS_SRC}
    st = CLUSTERED_STATS(recs)
    ov, ov_reason = overlap_block(recs)
=======
                "first_entry": None, "last_entry": None, "net_missing": len(trades)}
    st = CLUSTERED_STATS(recs)
>>>>>>> origin/main
    nets = [r["net_pct"] for r in recs]
    wins = [x for x in nets if x > 0]
    loss = -sum(x for x in nets if x <= 0)
    days = sorted({(r["entry_utc"] or r["exit_utc"])[:10] for r in recs
                   if (r["entry_utc"] or r["exit_utc"])})
    return {
        "n": st.get("n", 0),
        "csv_rows": len(trades),
        "net_missing": len(trades) - len(nets),
        "mean_net_pct": round(sum(nets) / len(nets), 4),
        "pf": round(sum(wins) / loss, 3) if loss > 0 else None,
        "win_rate_pct": round(100.0 * len(wins) / len(nets), 3),
        "t_iid": _r3(st.get("t_iid")),
        "t_clustered": _r3(st.get("t_clustered")),
        "n_clusters": st.get("n_clusters"),
        "design_effect": st.get("design_effect"),
        "day_source": st.get("day_source"),
<<<<<<< HEAD
        "t_overlap": _r2(ov.get("t")) if ov else None,
        "n_overlap": ov.get("n") if ov else None,
        "overlap_factor": ov.get("factor") if ov else None,
        "hold_days": ov.get("hold_days") if ov else None,
        "overlap_reason": ov_reason,
        "overlap_source": OVERLAP_STATS_SRC,
=======
>>>>>>> origin/main
        "first_entry": days[0] if days else None,
        "last_entry": days[-1] if days else None,
    }


def published_of(ev):
<<<<<<< HEAD
    """The statistics the hub actually printed for this row, by name.

    Only the fields the mint writes are read. `t_stat` is a submission-era alias
    strategy_hub never writes: TLT_OVERSOLD_BOUNCE carried t=None beside a
    legacy t_stat=0.0 on a one-trade book, and falling back to the alias
    published "measured, no effect" from a single observation. The canonical win
    rate is `winrate_pct`, derived from the row's own ledger; a surviving legacy
    alias is carried separately so a disagreement is reported as an alias, never
    mistaken for the published rate.
    """
    win = None
    for k in ("winrate_pct", "win_rate", "wr", "win_rate_pct", "win_pct"):
        if isinstance(ev.get(k), (int, float)):
            win = ev[k]
            break
    aliases = {k: ev[k] for k in ("win_rate", "win_pct", "win_rate_pct", "wr")
               if isinstance(ev.get(k), (int, float))}
=======
    """The statistics the hub actually printed for this row, by name."""
    win = None
    for k in ("win_rate", "winrate_pct", "wr"):
        if isinstance(ev.get(k), (int, float)):
            win = ev[k]
            break
>>>>>>> origin/main
    return {
        "n": ev.get("n") or 0,
        "mean_net_pct": ev.get("mean_net_pct")
        if ev.get("mean_net_pct") is not None else ev.get("mean_pct"),
<<<<<<< HEAD
        "t": _f(ev.get("t")),
=======
        "t": ev.get("t") if ev.get("t") is not None else ev.get("t_stat"),
>>>>>>> origin/main
        "t_iid": ev.get("t_iid"),
        "pf": ev.get("pf") if ev.get("pf") is not None else ev.get("PF"),
        "n_clusters": ev.get("n_clusters") if ev.get("n_clusters") is not None
        else ev.get("clusters"),
        "design_effect": ev.get("design_effect"),
        "win_rate_pct": win,
<<<<<<< HEAD
        "win_rate_aliases": aliases,
        "win_rate_claim_pct": _f(ev.get("winrate_claim_pct")),
        "t_source": ev.get("t_source"),
        # The overlap block the hub minted alongside that t (see
        # strategy_hub.cluster_t_block): the basis is only reconcilable when the
        # number it published is on the record too.
        "t_overlap": ev.get("t_overlap"),
        "n_overlap": ev.get("n_overlap"),
=======
        "t_source": ev.get("t_source"),
>>>>>>> origin/main
        "trades_embedded": len(ev.get("trades") or []),
    }


<<<<<<< HEAD
def claimed_t_basis(pub):
    """The t estimator a row's own t_source says it published, if it names one."""
    label = str(pub.get("t_source") or "").lower()
    if "overlap" in label:
        return "overlap"
    if "trade-level" in label:
        return "iid"
    if "cluster" in label:
        return "clustered"
    return None


def bases_of(t_basis):
    """Expand a t_basis label into the set of bases that reproduced the number.

    "both" is the historical label for clustered+iid; anything else is either one
    base or a "b1+b2" join.
    """
    if t_basis is None:
        return set()
    if t_basis == "both":
        return {"clustered", "iid"}
    return set(str(t_basis).split("+"))


def _basis_label(hits):
    """One stable name for the set of bases that reproduced the published t."""
    if not hits:
        return None
    if len(hits) == 1:
        return hits[0]
    if set(hits) == {"clustered", "iid"}:
        return "both"                    # the label this report has always used
    return "+".join(sorted(hits))


def compare(pub, der):
    """Per-statistic gaps plus which t basis the hub published on.

    t is checked against every basis the ledger supports: entry-date clustered,
    trade-level iid, and - only for a row whose t_source claims it - the
    overlap-adjusted t over non-overlapping vintages. Overlap is added on the
    row's claim rather than for everyone because overlap_stats() is the
    generator's shape test: on a ledger that re-enters daily it fires, on others
    it returns None, and a matching published number is not evidence that the
    row was ever computed that way. Gating on the claim keeps the other 265 rows'
    candidate sets exactly as they were.

    The hub also labels rows inconsistently (some rows whose t_source says
    "entry-date clustered" carry the iid number), so the tool records every basis
    that reproduces the published t (t_basis) and only calls it drift when none
    does. The label disagreement itself is reported separately.
=======
def compare(pub, der):
    """Per-statistic gaps plus which t basis the hub published on.

    t is checked against BOTH bases the ledger supports (entry-date clustered
    and trade-level iid), because the hub labels rows inconsistently: some rows
    whose t_source says "entry-date clustered" carry the iid number. Flagging
    that as drift would bury the real findings, so the tool records which basis
    the published t matches (t_basis) and only calls it drift when it matches
    neither. The label disagreement itself is reported separately.
>>>>>>> origin/main
    """
    gaps = []

    def chk(stat, pv, dv, exact=False):
        if pv is None:
            return
        ok = (pv == dv) if exact else agrees(pv, dv)
        if not ok:
            gaps.append({"stat": stat, "published": pv, "rederived": dv})

    chk("mean_net_pct", pub["mean_net_pct"], der.get("mean_net_pct"))
    chk("pf", pub["pf"], der.get("pf"))
    chk("n_clusters", pub["n_clusters"], der.get("n_clusters"), exact=True)
    chk("design_effect", pub["design_effect"], der.get("design_effect"))

    # win rate is published in percent by some agents and as a fraction by
    # others; accept either before calling it a gap.
    wr_p, wr_d = pub["win_rate_pct"], der.get("win_rate_pct")
    if wr_p is not None and wr_d is not None:
        if not (agrees(wr_p, wr_d) or agrees(wr_p, round(wr_d / 100.0, 3))):
            gaps.append({"stat": "win_rate", "published": wr_p,
                         "rederived": wr_d})

<<<<<<< HEAD
    # One win rate per row: any legacy alias that survives beside the canonical
    # rate must be the same number in its own unit (percent, or the 0-1 fraction
    # some agents submit). A percent-scaled alias that still publishes a claim
    # is a gap, whether or not the claim also sits in winrate_claim_pct.
    _wr_canon = pub.get("win_rate_pct")
    if _wr_canon is not None:
        for _a, _av in (pub.get("win_rate_aliases") or {}).items():
            _a_pct = _av * 100.0 if (_av <= 1.0 and _wr_canon >= 5.0) else _av
            if not agrees(_a_pct, _wr_canon):
                gaps.append({"stat": "win_rate_alias", "alias": _a,
                             "published": _av, "published_pct": _a_pct,
                             "rederived": _wr_canon})

    cands = {"clustered": der.get("t_clustered"), "iid": der.get("t_iid")}
    claimed = claimed_t_basis(pub)
    if claimed == "overlap":
        # The row says it published the overlap-adjusted t, so that is the
        # estimator it must be held to - re-derived from its own ledger, not
        # read back from its own claim. Without this, 31 rows that agree exactly
        # with the hub's own t_overlap read as DRIFT forever.
        cands["overlap"] = der.get("t_overlap")
    t_basis = None
    if pub["t"] is not None:
        # A t needs two observations. A one-trade ledger has no dispersion to
        # measure, so a published t at n<2 is a claim the ledger cannot support;
        # report that instead of hunting for the basis it might have come from.
        if (pub["n"] or 0) < 2:
            gaps.append({"stat": "t_at_n_lt_2", "published": pub["t"],
                         "published_n": pub["n"], "rederived": None})
        else:
            hits = [k for k, v in cands.items() if v is not None and agrees(pub["t"], v)]
            t_basis = _basis_label(hits)
            if not hits:
                # Report the comparison the row actually claimed, so a mismatch
                # shows the overlap numbers side by side instead of a clustered
                # number the row never claimed.
                primary = claimed if claimed in cands else "clustered"
                gaps.append({"stat": "t", "published": pub["t"],
                             "rederived": cands.get(primary),
                             "claimed_basis": primary,
                             "candidates": cands})
=======
    cands = {"clustered": der.get("t_clustered"), "iid": der.get("t_iid")}
    t_basis = None
    if pub["t"] is not None:
        hits = [k for k, v in cands.items() if v is not None and agrees(pub["t"], v)]
        t_basis = hits[0] if len(hits) == 1 else ("both" if hits else None)
        if not hits:
            gaps.append({"stat": "t", "published": pub["t"],
                         "rederived": cands["clustered"],
                         "candidates": cands})
>>>>>>> origin/main
    return gaps, t_basis, cands


def label_disagrees(pub, t_basis):
<<<<<<< HEAD
    """True when the row's t_source label contradicts the basis that reproduced it.

    The label agrees when the basis it names is among the bases that reproduced
    the number, and disagrees when the number came out on a basis the label does
    not name at all: an "entry-date clustered" row whose t is only the iid one,
    or an "overlap-adjusted" row whose t is only the clustered one.
    """
    if t_basis is None:
        return False
    label = str(pub.get("t_source") or "").lower()
    if "single cluster" in label:
        return False                     # a definition, not a claim about a basis
    claimed = claimed_t_basis(pub)
    if claimed is None:
        return False
    return claimed not in bases_of(t_basis)
=======
    """True when the row's t_source label contradicts the basis that reproduced it."""
    if t_basis is None:
        return False
    label = str(pub.get("t_source") or "").lower()
    if "cluster" in label and "single cluster" not in label:
        return t_basis == "iid"
    if "trade-level" in label and "single cluster" not in label:
        return t_basis == "clustered"
    return False
>>>>>>> origin/main


def audit_flags(row, ledger_n, root=ROOT, stamp="none"):
    """Can a stranger reproduce this backtest? Per-row auditability answers."""
    ev = row.get("evidence") or {}
    cp = str(row.get("code_path") or "").strip()
    resolves = bool(cp) and os.path.isfile(os.path.join(root, cp)) \
        and cp.endswith(CODE_EXT)
    return {
        "has_code_path": bool(cp),
        "code_resolves": resolves,
        "code_path": cp or None,
        "has_data_source": bool(row.get("data_source") or row.get("data_source_rec")),
        "has_window": bool(ev.get("window") or row.get("window")
                           or row.get("sample_window")),
        "has_universe": bool(row.get("universe") or ev.get("universe")
                             or row.get("symbols")),
        "has_cost": row.get("cost_bps_rt") is not None
        or ev.get("cost_bps_rt") is not None,
        "has_required_n": row.get("required_n") is not None,
        "has_falsifier": bool(str(row.get("falsifier") or "").strip()),
        "has_ledger": ledger_n > 0,
        "stamp_quality": stamp,
    }


def verdict_of(pub, der, flags):
    """Exactly one verdict per row.

    Conservative ordering: a row with a published claim but no ledger row is
    NO_LEDGER (nothing to check at all); a ledger whose size disagrees with the
    claim is SUBSET (the log covers a different sample, so comparing the
    statistics would compare different populations); only a same-sized sample
    may be called MATCH or DRIFT.
    """
    n_pub, n_der = pub["n"], der.get("n", 0)
    if n_pub == 0:
        return "NO_CLAIM", None
    if n_der == 0:
        return "NO_LEDGER", None
    if n_pub != n_der:
        return "SUBSET", None
    return "MATCH", None


# --------------------------------------------------------------------------
# the reconciliation
# --------------------------------------------------------------------------
def reconcile(csv_path=None, hub_path=None, ledger=None):
    csv_path = csv_path or CSV_PATH
    hub_path = hub_path or HUB_JSON
    # ledger may be handed in so main() pays for a single streaming pass over the
    # 13 MB log, reused by both the reconciliation and the sidecar export.
    by_row, header, csv_rows = ledger if ledger is not None \
        else load_ledger(csv_path)
    hub_rows, payload = load_hub(hub_path)

    out_rows = []
    for row in hub_rows:
        rid = str(row.get("id") or row.get("name") or "?")
        ev = row.get("evidence") or {}
        trs = by_row.get(rid, [])
        pub = published_of(ev)
        der = derive(trs)
        stamp = stamp_quality(trs)
        flags = audit_flags(row, len(trs), ROOT, stamp)
        verdict, _ = verdict_of(pub, der, flags)
        gaps, t_basis, t_cands = ([], None, {}) if verdict in ("NO_CLAIM", "NO_LEDGER") \
            else compare(pub, der)
<<<<<<< HEAD
        claimed_basis = claimed_t_basis(pub)
=======
>>>>>>> origin/main
        drift_kind = None
        if verdict == "MATCH" and gaps:
            verdict = "DRIFT"
            if der.get("n_clusters") == 1 and str(stamp).startswith("unknown"):
                # The ledger lost its entry dates, so the clustered statistics
                # the hub published cannot be reproduced from it at all. That is
                # not a rounding argument: it is a missing-input finding.
                drift_kind = "ledger_lost_dates"
<<<<<<< HEAD
            elif claimed_basis == "overlap" and any(g["stat"] == "t" for g in gaps):
                # The row claimed the overlap basis. If the ledger cannot even
                # produce that estimator the claim was never measurable; if it
                # can and the numbers differ, the row is genuinely wrong. Both
                # stay DRIFT - that is the honest failure path, not a free pass
                # for anything that mentions overlap.
                drift_kind = ("overlap_t_unreproducible"
                              if der.get("t_overlap") is None else "overlap_t_mismatch")
=======
>>>>>>> origin/main
        out_rows.append({
            "row_id": rid,
            "name": row.get("name"),
            "agent": row.get("agent"),
            "status": row.get("status"),
            "asset_class": row.get("asset_class"),
            "verdict": verdict,
            "drift_kind": drift_kind,
            "published": pub,
            "derived": der,
            "gaps": gaps,
            "worst_gap": max((abs(g["published"] - g["rederived"])
                              for g in gaps
                              if isinstance(g.get("rederived"), (int, float))),
                             default=0.0),
            "t_basis": t_basis,
<<<<<<< HEAD
            "t_claimed_basis": claimed_basis,
=======
>>>>>>> origin/main
            "t_candidates": t_cands,
            "t_label_disagrees": label_disagrees(pub, t_basis),
            "flags": flags,
            "stamp_declared": stamp_declared(trs),
        })

    census = collections.Counter(r["verdict"] for r in out_rows)
    # Every flag key is reported, including the ones that are zero for the whole
    # board: a census that silently omits a key cannot answer "how many rows
    # have X?" with a number instead of an absence.
    # Only boolean flags are counted; stamp_quality is a label, and its census is
    # the stamp_* family below, so seeding every key would report a meaningless
    # "stamp_quality 0".
    flag_census = {k: 0 for k, v in (out_rows[0]["flags"].items() if out_rows else ())
                   if isinstance(v, bool)}
    for k in ("stamp_intraday", "stamp_date_only", "stamp_unknown", "stamp_none",
              "stamp_mixed"):
        flag_census[k] = 0
    for r in out_rows:
        for k, v in r["flags"].items():
            if v is True:
                flag_census[k] += 1
        kinds = str(r["flags"]["stamp_quality"]).split("+")
        if len(kinds) > 1:
            # A mixed ledger counts once, as mixed -- crediting each constituent
            # would double-count the row and make stamp_mixed read too large.
            flag_census["stamp_mixed"] += 1
        else:
            flag_census["stamp_" + kinds[0]] += 1
    total = len(out_rows)
    res = {
        "snapshot": snapshot_of(csv_path, hub_path, header, csv_rows, payload),
        "totals": {"rows": total, "ledger_row_ids": len(by_row),
                   "ledger_trades": csv_rows,
                   "orphan_ledger_row_ids": sorted(
                       set(by_row) - {r["row_id"] for r in out_rows})},
        "census": {v: census.get(v, 0) for v in VERDICTS},
        "census_pct": {v: round(100.0 * census.get(v, 0) / total, 1) if total else 0.0
                       for v in VERDICTS},
        "flag_census": dict(sorted(flag_census.items())),
        "rows": out_rows,
    }
    res["canary_fail"] = res["census"]["DRIFT"] + res["census"]["NO_LEDGER"]
    return res


def worst_offenders(res, top=10):
    """DRIFT rows by gap size first, then NO_LEDGER rows by the size of the
    claim that has no ledger behind it, then SUBSET rows by n disagreement."""
    drift = [r for r in res["rows"] if r["verdict"] == "DRIFT"]
    drift.sort(key=lambda r: (-r["worst_gap"], r["row_id"]))
    noledger = [r for r in res["rows"] if r["verdict"] == "NO_LEDGER"]
    noledger.sort(key=lambda r: (-(r["published"]["n"] or 0), r["row_id"]))
    subset = [r for r in res["rows"] if r["verdict"] == "SUBSET"]
    subset.sort(key=lambda r: (-(abs((r["published"]["n"] or 0)
                                     - r["derived"].get("n", 0))), r["row_id"]))
    return (drift + noledger + subset)[:top]


def summary_table(res, top=10):
    lines = []
    snap = res["snapshot"]
    lines.append("PINNED SNAPSHOT  generated_at=%s" % snap["generated_at"])
    lines.append("  strategies_hub.json  sha256[:16]=%s  %s bytes"
                 % (snap["hub_json"]["sha256_16"], snap["hub_json"]["bytes"]))
    lines.append("  trade_log.csv        sha256[:16]=%s  %s bytes  %s rows"
                 % (snap["trade_log"]["sha256_16"], snap["trade_log"]["bytes"],
                    format(snap["trade_log"]["rows"], ",")))
    lines.append("  csv header: %s" % ",".join(snap["trade_log"]["header"]))
<<<<<<< HEAD
    lines.append("  re-derived with: %s + %s%s"
                 % (snap["stats_source"], snap.get("overlap_stats_source"),
=======
    lines.append("  re-derived with: %s%s"
                 % (snap["stats_source"],
>>>>>>> origin/main
                    "" if not snap["stats_import_error"]
                    else "  [IMPORT FAILED: %s]" % snap["stats_import_error"]))
    lines.append("  tolerances: n exact, abs %g, rel %g" % (ABS_TOL, REL_TOL))
    lines.append("")
    n = res["totals"]["rows"]
    lines.append("VERDICT CENSUS (%d hub rows, %d ledger row_ids, %s ledger trades)"
                 % (n, res["totals"]["ledger_row_ids"],
                    format(res["totals"]["ledger_trades"], ",")))
    for v in VERDICTS:
        lines.append("  %-9s %4d  %5.1f%%" % (v, res["census"][v], res["census_pct"][v]))
    if res["totals"]["orphan_ledger_row_ids"]:
        lines.append("  ledger row_ids not present in the hub payload: %s"
                     % ", ".join(res["totals"]["orphan_ledger_row_ids"]))
    lines.append("")
    lines.append("AUDITABILITY FLAG CENSUS")
    for k, v in sorted(res["flag_census"].items()):
        lines.append("  %-22s %4d  %5.1f%%" % (k, v, 100.0 * v / n if n else 0.0))
    lines.append("")
    lines.append("WORST OFFENDERS (top %d: DRIFT by gap, then NO_LEDGER by claim size,"
                 " then SUBSET by n gap)" % top)
    lines.append("  %-26s %-9s %8s %8s %9s %9s %8s %8s  %s"
                 % ("row_id", "verdict", "n_pub", "n_der", "mean_pub", "mean_der",
                    "t_pub", "pf_pub", "gap / kind"))
    for r in worst_offenders(res, top):
        pub, der = r["published"], r["derived"]
        detail = " | ".join("%s %s!=%s" % (g["stat"], g["published"], g["rederived"])
                            for g in r["gaps"][:3]) or \
                 ("published n=%s with %d ledger trades"
                  % (pub["n"], der.get("n", 0)))
        lines.append("  %-26s %-9s %8s %8s %9s %9s %8s %8s  %s"
                     % (r["row_id"][:26], r["verdict"], pub["n"], der.get("n", 0),
                        pub["mean_net_pct"], der.get("mean_net_pct"), pub["t"],
                        pub["pf"], detail))
    lines.append("")
    lines.append("t basis of the published t: %s" % json.dumps(dict(collections.Counter(
        str(r["t_basis"]) for r in res["rows"]))))
<<<<<<< HEAD
    ov = [r for r in res["rows"] if r.get("t_claimed_basis") == "overlap"]
    lines.append("rows that claim an overlap-adjusted t: %d (reproduced on that "
                 "basis: %d, still DRIFT: %d, ledger cannot produce it: %d)"
                 % (len(ov),
                    sum(1 for r in ov if "overlap" in bases_of(r["t_basis"])),
                    sum(1 for r in ov if r["verdict"] == "DRIFT"),
                    sum(1 for r in ov if r["drift_kind"] == "overlap_t_unreproducible")))
    lines.append("rows whose t_candidates carry the overlap basis: %d"
                 % sum(1 for r in res["rows"] if "overlap" in (r["t_candidates"] or {})))
=======
>>>>>>> origin/main
    lines.append("rows whose t_source label disagrees with the basis that "
                 "reproduced it: %d" % sum(1 for r in res["rows"]
                                           if r["t_label_disagrees"]))
    lines.append("DRIFT rows whose clustered stats are unreproducible because the "
                 "ledger has no dates: %d" % sum(1 for r in res["rows"]
                                                 if r["drift_kind"] == "ledger_lost_dates"))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# per-row sidecars
# --------------------------------------------------------------------------
def write_sidecars(by_row, res, side_dir=None):
    """Every closed trade per row as its own CSV, plus a hashed manifest.

    This is the artifact the drilldown should fetch instead of the 5 sample
    trades the hub embeds per row today.

    side_dir is read from the module global at CALL time, not bound as a default
    argument: an import-time default would keep pointing at the repo even when a
    caller (or a test) has redirected SIDE_DIR, and would write synthetic rows
    into the real docs/strategy_hub/ledgers.
    """
    side_dir = side_dir or SIDE_DIR
    os.makedirs(side_dir, exist_ok=True)
    used = {}
    man = {"generated_at": res["snapshot"]["generated_at"],
           "snapshot": {"hub_json_sha256_16": res["snapshot"]["hub_json"]["sha256_16"],
                        "trade_log_sha256_16": res["snapshot"]["trade_log"]["sha256_16"]},
           "verdict_by_row_id": {r["row_id"]: r["verdict"] for r in res["rows"]},
           "row_id": {}}
    for rid, trs in sorted(by_row.items()):
        name = safe_name(rid)
        if name in used and used[name] != rid:
            name = "%s_%s" % (name, hashlib.sha256(rid.encode()).hexdigest()[:8])
        used[name] = rid
        path = os.path.join(side_dir, name + ".csv")
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=res["snapshot"]["trade_log"]["header"],
                               extrasaction="ignore")
            w.writeheader()
            for t in trs:
                w.writerow(t)
        man["row_id"][rid] = {"file": name + ".csv", "n": len(trs),
                              "sha256_16": sha256_16(path)}
    with open(os.path.join(side_dir, "manifest.json"), "w") as fh:
        json.dump(man, fh, indent=2, sort_keys=True)
    return len(man["row_id"]), {v["file"] for v in man["row_id"].values()}


# --------------------------------------------------------------------------
# cli
# --------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Reconcile every Strategy Hub row against the hub's own "
                    "durable trade log (read-only, stdlib only).")
    ap.add_argument("--top", type=int, default=10,
                    help="how many offenders to print (default 10)")
    ap.add_argument("--no-sidecars", action="store_true",
                    help="skip the per-row CSV sidecars (cheaper run)")
    ap.add_argument("--refresh-sidecars", action="store_true",
                    help="overwrite the per-row CSV sidecars even when the "
                         "directory already exists (the ledgers are this tool's "
                         "own output; without this flag a non-empty directory is "
                         "left untouched so a stale set is never half-replaced)")
<<<<<<< HEAD
=======
    ap.add_argument("--refresh-manifest", action="store_true",
                    help="rewrite ONLY manifest.json's generated_at + snapshot "
                         "hashes from the files this run read; the per-row CSVs "
                         "are left untouched")
>>>>>>> origin/main
    ap.add_argument("--check", action="store_true",
                    help="canary: exit 2 if any row is DRIFT or publishes a "
                         "claim with no ledger behind it")
    ap.add_argument("--csv", default=CSV_PATH,
                    help="pinned copy of trade_log.csv to analyse (default the "
                         "live hub file)")
    ap.add_argument("--hub", default=HUB_JSON,
                    help="pinned copy of strategies_hub.json to analyse")
    a = ap.parse_args(argv)

    ledger = load_ledger(a.csv)
    res = reconcile(csv_path=a.csv, hub_path=a.hub, ledger=ledger)
    print(summary_table(res, top=a.top))

<<<<<<< HEAD
=======
    # 2026-12-09: refresh the manifest's snapshot hashes in the same run that reads
    # the artifacts. write_sidecars() writes manifest.json only as a side effect of
    # regenerating every per-row CSV, and the regen step calls this tool with
    # --no-sidecars, so the published hashes never moved with the files: measured
    # 2026-12-09, trade_log.csv sha256 462c9973... carried manifest hash 8c353ea4,
    # and strategies_hub.json d7c3fa90... carried 823bd2aa. A sha that no longer
    # matches cannot be told apart from a tampered file, so refresh it or do not
    # publish it. The row_id block keeps its existing per-file hashes: those files
    # are not rewritten here, so their hashes are still correct.
    if a.refresh_manifest:
        _mpath = os.path.join(SIDE_DIR, "manifest.json")
        try:
            with open(_mpath) as _fh:
                _man = json.load(_fh)
        except Exception as _e:
            print("cannot refresh manifest %s: %s" % (_mpath, _e))
            return 1
        _man["generated_at"] = res["snapshot"]["generated_at"]
        _man["snapshot"] = {
            "hub_json_sha256_16": res["snapshot"]["hub_json"]["sha256_16"],
            "trade_log_sha256_16": res["snapshot"]["trade_log"]["sha256_16"]}
        _tmp = _mpath + ".tmp"
        with open(_tmp, "w") as _fh:
            json.dump(_man, _fh, indent=2, sort_keys=True)
        os.replace(_tmp, _mpath)
        print("refreshed manifest snapshot: hub_json %s, trade_log %s"
              % (_man["snapshot"]["hub_json_sha256_16"],
                 _man["snapshot"]["trade_log_sha256_16"]))

>>>>>>> origin/main
    if a.check:
        if res["canary_fail"]:
            print("\nCANARY FAILED: %d DRIFT + %d NO_LEDGER rows do not reconcile "
                  "with the hub's own ledger"
                  % (res["census"]["DRIFT"], res["census"]["NO_LEDGER"]))
            return 2
        print("\ncanary ok: every row that publishes a claim reconciles with its "
              "ledger (%d rows matched)" % res["census"]["MATCH"])
        return 0

    date = str(res["snapshot"]["generated_at"] or "")[:10] or "unknown"
    os.makedirs(OUT_DIR, exist_ok=True)
    dated = os.path.join(OUT_DIR, "reconcile_%s.json" % date)
    alias = os.path.join(OUT_DIR, "latest.json")
    for path in (dated, alias):
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(res, fh, indent=2, sort_keys=True)
        os.replace(tmp, path)
    print("\nwrote %s and %s" % (dated, alias))

    if not a.no_sidecars:
        if (os.path.isdir(SIDE_DIR) and os.listdir(SIDE_DIR)
                and not a.refresh_sidecars):
            print("sidecars NOT written: %s already exists and is not empty "
                  "(pass --refresh-sidecars to overwrite)" % SIDE_DIR)
        else:
            k, written = write_sidecars(ledger[0], res)
            print("wrote %d per-row ledgers + manifest.json under %s" % (k, SIDE_DIR))
            stale = sorted(f for f in os.listdir(SIDE_DIR)
                           if f.endswith(".csv") and f not in written)
            if stale:
                print("stale sidecars left in place (their row_id is no longer "
                      "in the log; delete by hand): %s%s"
                      % (", ".join(stale[:10]),
                         "" if len(stale) <= 10 else " ... (%d total)" % len(stale)))
    else:
        print("--no-sidecars: per-row CSV sidecars skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
