#!/usr/bin/env python3
"""Panel freshness gate: a regen may never move a row's latest exit backwards.

Why this exists
---------------
The 2026-12-08T01:00Z exploration regen (hub commit 55c23c2d0) moved six rows'
latest exit date BACKWARDS while FX advanced a day:

    BD-06, BD-07 (TLT)   latest exit 2026-12-07 -> 2026-12-04
    EQ-08,  ET-03 (SPY)  2026-12-07 -> 2026-12-04
    ET-05       (SPY)    2026-12-07 -> 2026-11-30 (a whole trade lost)
    ET-12       (SPY/GLD) 2026-12-07 -> 2026-12-04 (a GLD trade lost)

Nothing failed, the run looked green, and the *older* history was committed as
the new board. That is a silent history rewrite, not a refresh: the rows that
"held" (NG=F, GC=F, SI=F, CL=F, FU-*) and the rows that "advanced" (FX) prove
the pipeline itself was healthy - only the US equity/bond ETF panels went back.

Two invariants, both cheap enough to run on every regen:

1. MONOTONIC MAX EXIT.  For every row - and for every symbol inside a row - the
   latest `exit_ts` may never decrease between two regens. Violations are named
   by row AND symbol, and the run must exit non-zero.

2. PANEL MAX DATE TABLE.  A per-symbol census of the price panel at every regen
   (rows, first/last bar, column convention, sessions behind the panel's own
   newest bar, which file the resolver picks). A stopped ETF feed is then
   visible BEFORE it re-dates history, and a writer with a different convention
   (close-only vs OHLC, 5y vs full history) is visible in the header census.

Both are reported into `docs/strategy_hub/panel_freshness.json`, which the
exploration workflow commits with the hub, and printed to the run log
(`updates/strategy_exploration_<date>.md`).

Usage
-----
    python3 tools/panel_freshness_gate.py                     # HEAD vs working hub
    python3 tools/panel_freshness_gate.py --previous none     # table only
    python3 tools/panel_freshness_gate.py --previous git:6c1ab587d --current /tmp/hub.json
    python3 tools/panel_freshness_gate.py --allow 'ET-05:SPY=rule re-specified 2026-12-08'

Exit codes: 0 = pass, 1 = a latest exit moved backwards, 2 = cannot evaluate
(missing/unreadable hub, or an allowance without a written reason).
PAPER ONLY. No orders, no capital.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB_REL = "docs/strategy_hub/strategies_hub.json"
HUB_PATH = os.path.join(ROOT, *HUB_REL.split("/"))
PANEL_DIR = os.path.join(ROOT, "data", "cache", "hub_scan")
TABLE_PATH = os.path.join(ROOT, "docs", "strategy_hub", "panel_freshness.json")
PROTOCOL = "panel-freshness/v1"

_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
#: How many tail dates per panel file feed the "sessions behind" count. A symbol
#: more than 120 sessions behind is not a freshness question, it is a dead feed.
_TAIL_SESSIONS = 120


# --------------------------------------------------------------------- helpers
def as_date(value):
    """The calendar day of a hub timestamp, or None.

    Hub ledgers mix `YYYY-MM-DD`, `YYYY-MM-DDTHH:MM:SS`,
    `YYYY-MM-DD HH:MM:SS+00:00`, 32-char stamps and None. Every comparison here
    is day-level, so the literal date part is authoritative: a trade stamped
    `2026-12-07T23:00-05:00` closed on 2026-12-07, and normalising it to UTC
    would move the exit a day forward for no measurement reason.
    """
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    m = _DATE_RE.match(str(value).strip())
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _iso(d):
    return d.isoformat() if d else None


def _rel(path):
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:  # different drive on Windows
        return path


def load_hub(path):
    """Parse a hub JSON. Raises ValueError with the path on any problem."""
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except OSError as exc:
        raise ValueError("cannot read hub %s: %s" % (path, exc)) from exc
    except ValueError as exc:
        raise ValueError("hub %s is not valid JSON: %s" % (path, exc)) from exc
    if not isinstance(doc, dict) or "strategies" not in doc:
        raise ValueError("hub %s has no 'strategies' list (wrong file?)" % path)
    return doc


def hub_from_git(rev, rel=HUB_REL):
    """The hub as committed at `rev`, or None when it is not in that tree."""
    try:
        r = subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (rev, rel)],
                           capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("git show %s:%s failed: %s" % (rev, rel, exc)) from exc
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError as exc:
        raise ValueError("hub at %s:%s is not valid JSON: %s" % (rev, rel, exc)) from exc


# ------------------------------------------------------------------ row stats
def row_stats(hub):
    """{row id: {n, n_dated, max_exit, symbols:{sym:{n,max_exit}}, status}}."""
    out = {}
    for row in hub.get("strategies") or []:
        rid = str(row.get("id") or "").strip()
        if not rid:
            continue
        trades = (row.get("evidence") or {}).get("trades") or []
        exits, per = [], defaultdict(list)
        for t in trades:
            d = as_date(t.get("exit_ts"))
            if d is None:
                continue
            exits.append(d)
            sym = t.get("symbol")
            if sym:
                per[str(sym)].append(d)
        out[rid] = {
            "n": len(trades),
            "n_dated": len(exits),
            "max_exit": _iso(max(exits)) if exits else None,
            "symbols": {s: {"n": len(v), "max_exit": _iso(max(v))} for s, v in sorted(per.items())},
            "status": row.get("status"),
        }
    return out


def find_regressions(prev, cur):
    """Every latest-exit that moved backwards between two row_stats() maps.

    One entry per affected row: the symbol-level violation when one exists
    (that is the actionable form - it names the feed), otherwise a row-level
    one (a symbol dropped out of the row, or a row disappeared entirely).
    """
    out = []
    for rid in sorted(prev):
        p = prev[rid]
        if rid not in cur:
            out.append({"row": rid, "symbol": None, "kind": "row_missing",
                        "previous": p["max_exit"], "current": None,
                        "n_previous": p["n"], "n_current": 0,
                        "message": "row disappeared from the hub between regens"})
            continue
        c = cur[rid]
        if p["max_exit"] and not c["max_exit"]:
            out.append({"row": rid, "symbol": None, "kind": "row_emptied",
                        "previous": p["max_exit"], "current": None,
                        "n_previous": p["n"], "n_current": c["n"],
                        "message": "row kept no dated exits at all"})
            continue
        symbols = []
        for sym in sorted(p["symbols"]):
            ps, cs = p["symbols"][sym], c["symbols"].get(sym)
            if not cs or not ps["max_exit"] or not cs["max_exit"]:
                continue
            if cs["max_exit"] < ps["max_exit"]:
                symbols.append({"row": rid, "symbol": sym, "kind": "symbol",
                                "previous": ps["max_exit"], "current": cs["max_exit"],
                                "n_previous": ps["n"], "n_current": cs["n"]})
        if symbols:
            out.extend(symbols)
            continue
        if p["max_exit"] and c["max_exit"] and c["max_exit"] < p["max_exit"]:
            out.append({"row": rid, "symbol": None, "kind": "row",
                        "previous": p["max_exit"], "current": c["max_exit"],
                        "n_previous": p["n"], "n_current": c["n"],
                        "message": "row latest exit moved backwards"})
    return out


def parse_allowances(specs):
    """`ROW[:SYMBOL]=reason` -> {(row, symbol or None): reason}.

    A bare `ROW` with no reason is refused: accepting a monotonicity violation
    silently is exactly the failure this gate exists to stop, so the reason is
    mandatory and is copied into the committed JSON.
    """
    allowed = {}
    for spec in specs or []:
        raw = str(spec)
        reason = ""
        if "=" in raw:
            raw, reason = raw.split("=", 1)
        row, _, symbol = raw.partition(":")
        row, symbol = row.strip(), (symbol.strip() or None)
        reason = reason.strip()
        if not row or not reason:
            raise ValueError("--allow %r needs ROW[:SYMBOL]=reason (a written reason is "
                             "required to accept a backwards latest-exit)" % spec)
        allowed[(row, symbol)] = reason
    return allowed


def apply_allowances(regressions, allowed):
    kept, waived = [], []
    for reg in regressions:
        reason = (allowed.get((reg["row"], reg["symbol"]))
                  or allowed.get((reg["row"], None)))
        if reason:
            waived.append(dict(reg, reason=reason))
        else:
            kept.append(reg)
    return kept, waived


# ------------------------------------------------------------- trade incident
def _trade_index(hub):
    """Per row: counter of trade keys + the trades grouped by (symbol, entry_ts)."""
    idx = {}
    for row in hub.get("strategies") or []:
        rid = str(row.get("id") or "").strip()
        if not rid:
            continue
        keys, by_entry = Counter(), defaultdict(list)
        for t in (row.get("evidence") or {}).get("trades") or []:
            sym = t.get("symbol")
            sym = str(sym) if sym else None
            entry, exit_ = as_date(t.get("entry_ts")), as_date(t.get("exit_ts"))
            reason = t.get("exit_reason")
            keys[(sym, _iso(entry), _iso(exit_), reason)] += 1
            by_entry[(sym, _iso(entry))].append({"entry_ts": _iso(entry),
                                                 "exit_ts": _iso(exit_),
                                                 "exit_reason": reason,
                                                 "net_pct": t.get("net_pct")})
        idx[rid] = {"keys": keys, "by_entry": by_entry}
    return idx


def trade_incident(prev_hub, cur_hub, limit=25):
    """Closed trades LOST, and closed trades whose dates were MOVED backwards.

    A re-dating is not a lost trade: four of the six regressed rows kept their
    trade count and only changed the closing date (EQ-08 2026-12-07 -> 2026-12-04
    for the same 2026-11-27 entry). Counting those as drops, or the drops as an
    "off-by-one", is exactly the mis-diagnosis this section exists to prevent.
    Trades whose exit moved LATER (FX advanced a day) are counted separately:
    that is the panel moving forward, not history being rewritten.
    """
    a, b = _trade_index(prev_hub), _trade_index(cur_hub)
    lost, earlier, later = [], [], []
    for rid in sorted(a):
        prev_row, cur_row = a[rid], b.get(rid)
        if cur_row is None:
            for (sym, entry, exit_, reason), n in prev_row["keys"].items():
                lost.append({"row": rid, "symbol": sym, "entry_ts": entry,
                             "exit_ts": exit_, "exit_reason": reason, "count": n})
            continue
        removed = prev_row["keys"] - cur_row["keys"]
        added = cur_row["keys"] - prev_row["keys"]
        # Same trade count, same number of removed/added keys: the row re-dated
        # its trades (entry and/or exit moved) rather than losing any.
        retimed = (sum(prev_row["keys"].values()) == sum(cur_row["keys"].values())
                   and removed and sum(removed.values()) == sum(added.values()))
        if retimed:
            rem = sorted(removed, key=str)
            add = sorted(added, key=str)
            for (sym, entry, exit_, reason), (sym2, entry2, exit2, reason2) in zip(rem, add):
                before, after = as_date(exit_), as_date(exit2)
                item = {"row": rid, "symbol": sym or sym2,
                        "previous": {"entry_ts": entry, "exit_ts": exit_, "exit_reason": reason},
                        "current": {"entry_ts": entry2, "exit_ts": exit2, "exit_reason": reason2}}
                if before and after and after < before:
                    earlier.append(item)
                elif before and after and after > before:
                    later.append(item)
                else:
                    lost.append({"row": rid, "symbol": sym, "entry_ts": entry,
                                 "exit_ts": exit_, "exit_reason": reason, "count": 1})
            continue
        for (sym, entry, exit_, reason), n in removed.items():
            if (sym, entry) in cur_row["by_entry"]:
                after = sorted({x["exit_ts"] for x in cur_row["by_entry"][(sym, entry)]}, key=str)
                before = sorted({x["exit_ts"] for x in prev_row["by_entry"][(sym, entry)]}, key=str)
                item = {"row": rid, "symbol": sym,
                        "previous": {"entry_ts": entry, "exit_ts": exit_, "exit_reason": reason},
                        "current": {"entry_ts": entry, "exit_ts": after[0] if after else None,
                                    "exit_reason": reason}}
                moved = as_date(after[0]) if after else None
                if moved and as_date(exit_) and moved > as_date(exit_):
                    later.append(item)
                else:
                    earlier.append(item)
            else:
                lost.append({"row": rid, "symbol": sym, "entry_ts": entry,
                             "exit_ts": exit_, "exit_reason": reason, "count": n})
    key = lambda x: (x["row"], str(x.get("symbol")), str((x.get("previous") or {}).get("entry_ts")
                                                         or x.get("entry_ts")))
    for seq in (lost, earlier, later):
        seq.sort(key=key)

    def counts(seq):
        out = Counter(x["row"] for x in seq)
        return {k: out[k] for k in sorted(out)}

    def cap(seq, per_row=5):
        """Keep the list readable: 5 examples per row, `limit` in total.

        Without the per-row cap a single 105-trade row (BD-02) filled the whole
        list, and the two trades this card is about (ET-05, ET-12) never appeared
        in the committed report even though the totals counted them.
        """
        out, seen = [], Counter()
        for x in seq:
            if seen[x["row"]] >= per_row:
                continue
            seen[x["row"]] += 1
            out.append(x)
            if len(out) >= limit:
                break
        return out

    return {
        "closed_trades_lost": sum(x["count"] for x in lost),
        "closed_trades_redated": len(earlier),
        "closed_trades_redated_later": len(later),
        "rows_affected": sorted({x["row"] for x in lost + earlier}),
        "lost_by_row": counts(lost),
        "redated_by_row": counts(earlier),
        "lost": cap(lost),
        "redated": cap(earlier),
        "redated_later": cap(later),
        "truncated": len(lost) > limit or len(earlier) > limit or len(later) > limit,
    }


# ------------------------------------------------------------ panel max dates
_NULL_TOKENS = {"", "nan", "none", "null", "na", "n/a"}


def _is_null_cell(value):
    """A price cell the reader cannot use: empty or a NaN spelling.

    pandas writes NaN as an empty field, but a hand-edited or re-serialised file
    can carry the literal spellings too, and `astype(float).dropna()` drops all
    of them alike.
    """
    return str(value).strip().lower() in _NULL_TOKENS


def _scan_panel_file(path):
    """Header + first/last bar + row count + null-close census of one panel CSV (no pandas)."""
    try:
        size = os.path.getsize(path)
        mtime = dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc)
    except OSError:
        return None
    header, first, last, n, tail = [], None, None, 0, []
    null_close, null_close_last, last_close_null = 0, None, False
    try:
        with open(path, newline="", encoding="utf-8", errors="replace") as fh:
            rd = csv.reader(fh)
            header = [h.strip() for h in next(rd, [])]
            ci = next((k for k, h in enumerate(header) if h.lower() == "close"), None)
            for row in rd:
                if not row:
                    continue
                n += 1
                d = as_date(row[0])
                if d is None:
                    continue
                if first is None:
                    first = d
                last = d
                tail.append(d)
                last_close_null = bool(ci is not None and ci < len(row)
                                       and _is_null_cell(row[ci]))
                if last_close_null:
                    null_close += 1
                    null_close_last = d
    except OSError:
        return None
    conv = _convention(header)
    return {"file": os.path.basename(path), "rows": n,
            "first_date": _iso(first), "last_date": _iso(last),
            "columns": header, "convention": conv,
            "bytes": size, "mtime_utc": mtime.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "null_close_rows": null_close,
            "null_close_last_date": _iso(null_close_last),
            "last_row_close_null": last_close_null,
            "tail_dates": tail[-_TAIL_SESSIONS:]}


def _convention(header):
    low = {h.lower() for h in header}
    if {"open", "high", "low", "close"} <= low:
        return "ohlc"
    if "close" in low:
        return "close_only"
    return "unrecognised"


def _panel_paths():
    """Import the repo resolver once; None when it is unavailable."""
    try:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import panel_paths  # noqa: WPS433
        return panel_paths
    except Exception:
        return None


def _candidate_files(symbol, panel_dir):
    """Every existing panel filename that could hold `symbol` (resolver order)."""
    mod = _panel_paths()
    if mod is None:
        return [os.path.join(panel_dir, "%s_1d.csv" % symbol)]
    try:
        names = mod.candidates(symbol, panel_dir)
    except Exception:
        names = [os.path.join(panel_dir, "%s_1d.csv" % symbol)]
    return [p for p in names if os.path.isfile(p)]


def _sym_of(filename):
    return filename[:-len("_1d.csv")] if filename.endswith("_1d.csv") else filename[:-4]


def panel_table(panel_dir, hub=None, resolve=True):
    """Per-symbol max-date census of the price panel + resolver diagnostics."""
    entries, tails = {}, []
    if os.path.isdir(panel_dir):
        for name in sorted(os.listdir(panel_dir)):
            if not name.endswith(".csv"):
                continue
            info = _scan_panel_file(os.path.join(panel_dir, name))
            if not info:
                continue
            sym = _sym_of(name)
            info["symbol"] = sym
            entries[sym] = info
            tails.append(info.pop("tail_dates"))
    else:
        tails = []

    # Symbols the hub actually reads belong in the table even when the file is
    # absent - a missing feed is the most extreme freshness failure.
    hub_symbols = set()
    for row in (hub or {}).get("strategies") or []:
        for t in (row.get("evidence") or {}).get("trades") or []:
            if t.get("symbol"):
                hub_symbols.add(str(t["symbol"]))
    for sym in sorted(hub_symbols - set(entries)):
        entries[sym] = {"symbol": sym, "file": None, "rows": 0, "first_date": None,
                        "last_date": None, "columns": [], "convention": "missing",
                        "bytes": 0, "mtime_utc": None}

    calendar = sorted({d for tail in tails for d in tail})
    dated = [as_date(v["last_date"]) for v in entries.values() if v["last_date"]]
    panel_max = max(dated) if dated else None

    warnings, resolution = [], {}
    for sym in sorted(entries):
        info = entries[sym]
        last = as_date(info["last_date"])
        info["sessions_behind"] = (sum(1 for d in calendar if last and d > last)
                                   if last else None)
        info["stale"] = bool(last and panel_max and last < panel_max)
        if info["convention"] == "close_only":
            warnings.append("%s: %s is close-only (%s) - OHLC rules cannot read it"
                            % (sym, info["file"], ",".join(info["columns"])))
        # A bar with no close is not a bar: the reader drops it, so the row's last
        # usable date is EARLIER than last_date and already-closed trades get
        # re-dated backwards (issue #2846: EURUSD=X's 12-25 bar had OHLC and a
        # null close, and every FX row that closed on 12-25 moved back a bar).
        if info.get("null_close_rows"):
            warnings.append(
                "%s: %s has %d row(s) with a null close%s - the reader drops "
                "them, so its last USABLE bar is earlier than %s"
                % (sym, info["file"], info["null_close_rows"],
                   " (the last row, %s)" % info["null_close_last_date"]
                   if info.get("last_row_close_null") else "",
                   info["last_date"]))

    if resolve:
        mod = _panel_paths()
        for sym in sorted(set(hub_symbols) | set(entries)):
            cands = _candidate_files(sym, panel_dir)
            if not cands:
                continue
            scanned = []
            for path in cands:
                got = _scan_panel_file(path)
                if got:
                    scanned.append(dict(got, path=path))
            if not scanned:
                continue
            freshest = max(scanned, key=lambda x: (x["last_date"] or "", x["rows"]))
            chosen = None
            if mod is not None:
                try:
                    chosen = mod.panel_file(sym, panel_dir)
                except Exception:
                    chosen = None
            chosen = chosen or scanned[0]["path"]
            pick = next((x for x in scanned
                         if os.path.basename(x["path"]) == os.path.basename(chosen)), scanned[0])
            resolution[sym] = {"chosen": pick["file"], "chosen_last_date": pick["last_date"],
                               "freshest": freshest["file"], "freshest_last_date": freshest["last_date"]}
            if pick["file"] != freshest["file"] and (pick["last_date"] or "") < (freshest["last_date"] or ""):
                warnings.append(
                    "%s: panel_file() resolves %s (%d rows, ends %s) over %s "
                    "(%d rows, ends %s) - the row-count tiebreak is picking the staler series"
                    % (sym, pick["file"], pick["rows"], pick["last_date"],
                       freshest["file"], freshest["rows"], freshest["last_date"]))
                key = _sym_of(pick["file"])
                if key in entries:
                    entries[key]["fresher_candidate"] = {"file": freshest["file"],
                                                         "last_date": freshest["last_date"],
                                                         "rows": freshest["rows"]}

    stale = [{"symbol": s, "last_date": entries[s]["last_date"],
              "sessions_behind": entries[s]["sessions_behind"]}
             for s in sorted(entries) if entries[s]["stale"]]
    return {"panel_dir": _rel(panel_dir),
            "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "panel_max": _iso(panel_max),
            "files": len([e for e in entries.values() if e["file"]]),
            "symbols": entries,
            "resolution": resolution,
            "stale": stale,
            "warnings": warnings,
            "table_markdown": render_panel_markdown(entries, panel_max)}


def render_panel_markdown(entries, panel_max):
    """Markdown census of the panel files, stale symbols first.

    Symbols the hub trades but the panel has no file for are summarised in one
    line instead of 250 `(no panel file)` rows: the point of the table is to show
    what a feed actually served, and the full roster stays in the JSON.
    """
    have = [e for e in entries.values() if e["file"]]
    missing = sorted(s for s, e in entries.items() if not e["file"])
    have.sort(key=lambda e: (
        -(e["sessions_behind"] or 0), e["symbol"]))
    lines = ["| symbol | rows | first | last | sessions behind | convention | file |",
             "|---|---:|---|---|---:|---|---|"]
    for e in have:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            e["symbol"], e["rows"], e["first_date"] or "-", e["last_date"] or "-",
            "-" if e["sessions_behind"] is None else e["sessions_behind"],
            e["convention"], e["file"]))
    lines.append("")
    lines.append("panel newest bar: %s" % (_iso(panel_max) or "unknown"))
    if missing:
        lines.append("no panel file (%d symbol(s) the hub trades): %s%s"
                     % (len(missing), ", ".join(missing[:12]),
                        " ..." if len(missing) > 12 else ""))
    return "\n".join(lines)


# ---------------------------------------------------------------------- output
def _fmt_regression(reg, panel=None):
    head = "REGRESSION row=%s symbol=%s kind=%s latest_exit %s -> %s (n %s -> %s)" % (
        reg["row"], reg["symbol"] or "(row)", reg["kind"],
        reg["previous"], reg["current"], reg.get("n_previous"), reg.get("n_current"))
    if reg.get("message"):
        head += "  # " + reg["message"]
    # Name the panel's own last bar: when it stops short of the previous exit the
    # upstream feed stopped serving data, and that is the cause rather than a bug
    # in the strategy (EURUSD=X serves a 12-25 row with a null close, 2026-12-27).
    sym = reg.get("symbol")
    last = (((panel or {}).get("symbols") or {}).get(sym) or {}).get("last_date") if sym else None
    if last:
        head += "  [panel %s ends %s" % (sym, last)
        prev = as_date(reg.get("previous"))
        if prev and as_date(last) and as_date(last) < prev:
            head += " - before the previous exit, so the source stopped serving bars"
        head += "]"
    return head


def build_payload(prev_src, prev_hub, cur_path, cur_hub, regressions, waived,
                  incident, panel, allowed, cur_stats=None):
    return {
        "protocol": PROTOCOL,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "invariant": "max(exit_ts) per row and per (row, symbol) must never decrease between regens",
        "previous": {"source": prev_src,
                     "generated_at": (prev_hub or {}).get("generated_at"),
                     "rows": len(prev_hub.get("strategies") or []) if prev_hub else 0},
        "current": {"path": _rel(cur_path),
                    "generated_at": cur_hub.get("generated_at"),
                    "rows": len(cur_hub.get("strategies") or [])},
        "verdict": "REGRESSION" if regressions else "PASS",
        "regressions": regressions,
        "allowed": waived,
        "allowances": [{"row": r, "symbol": s, "reason": why}
                       for (r, s), why in sorted(allowed.items(), key=str)],
        "incident": incident,
        "row_max_exit": cur_stats if cur_stats is not None else row_stats(cur_hub),
        "panel": panel,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Fail a regen that moves any row's latest exit backwards, and publish "
                    "a per-symbol panel max-date table.")
    ap.add_argument("--current", default=HUB_PATH, help="hub to check (default: docs/strategy_hub/strategies_hub.json)")
    ap.add_argument("--previous", default="git:HEAD",
                    help="previous hub: a path, `git:REV`, or `none` (default: git:HEAD)")
    ap.add_argument("--panel-dir", default=PANEL_DIR, help="price panel directory")
    ap.add_argument("--table-out", default=TABLE_PATH,
                    help="where to write the panel table + verdict JSON (default: docs/strategy_hub/panel_freshness.json)")
    ap.add_argument("--allow", action="append", default=[], metavar="ROW[:SYMBOL]=REASON",
                    help="explicitly accept one backwards latest-exit, with a written reason")
    ap.add_argument("--no-table", action="store_true", help="skip the panel census")
    a = ap.parse_args(argv)

    try:
        allowed = parse_allowances(a.allow)
    except ValueError as exc:
        print("panel-freshness: %s" % exc, file=sys.stderr)
        return 2

    try:
        cur = load_hub(a.current)
    except ValueError as exc:
        print("panel-freshness: %s" % exc, file=sys.stderr)
        return 2

    prev, prev_src = None, "none"
    if a.previous and a.previous.lower() != "none":
        prev_src = a.previous
        if a.previous.lower().startswith("git:"):
            rev = a.previous.split(":", 1)[1] or "HEAD"
            try:
                prev = hub_from_git(rev)
            except ValueError as exc:
                print("panel-freshness: %s" % exc, file=sys.stderr)
                return 2
            if prev is None:
                print("panel-freshness: no %s at %s - nothing to compare against, "
                      "checking the panel table only" % (HUB_REL, rev))
                prev_src = "none (no %s at %s)" % (HUB_REL, rev)
        else:
            try:
                prev = load_hub(a.previous)
            except ValueError as exc:
                print("panel-freshness: %s" % exc, file=sys.stderr)
                return 2

    cur_stats = row_stats(cur)
    regressions = []
    if prev is not None:
        regressions = find_regressions(row_stats(prev), cur_stats)
    fatal, waived = apply_allowances(regressions, allowed)

    incident = trade_incident(prev, cur) if prev is not None else {
        "closed_trades_lost": 0, "closed_trades_redated": 0,
        "closed_trades_redated_later": 0, "rows_affected": [],
        "lost": [], "redated": [], "redated_later": [], "truncated": False}
    panel = ({"panel_dir": _rel(a.panel_dir), "symbols": {}, "stale": [], "warnings": [],
              "table_markdown": "panel census skipped (--no-table)"}
             if a.no_table else panel_table(a.panel_dir, cur))

    print("panel-freshness: previous=%s (%s) current=%s (%s rows), %d row(s) compared"
          % (prev_src, (prev or {}).get("generated_at", "n/a"),
             _rel(a.current), len(cur.get("strategies") or []),
             len(prev.get("strategies") or []) if prev else 0))
    for reg in fatal:
        print(_fmt_regression(reg, panel))
    for reg in waived:
        print("ALLOWED   " + _fmt_regression(reg, panel) + "  # " + reg["reason"])
    if prev is not None:
        print("data incident: %d closed trade(s) lost, %d re-dated backwards, "
              "%d re-dated forwards (panel advanced), rows %s"
              % (incident["closed_trades_lost"], incident["closed_trades_redated"],
                 incident["closed_trades_redated_later"],
                 ",".join(incident["rows_affected"]) or "-"))
        for x in incident["lost"][:10]:
            print("  lost     %s %s %s..%s %s x%s" % (x["row"], x["symbol"] or "-",
                                                      x["entry_ts"], x["exit_ts"],
                                                      x["exit_reason"], x["count"]))
        for x in incident["redated"][:10]:
            print("  re-dated %s %s entry %s -> %s, exit %s -> %s" % (
                x["row"], x["symbol"] or "-",
                x["previous"]["entry_ts"], x["current"]["entry_ts"],
                x["previous"]["exit_ts"], x["current"]["exit_ts"]))
    for rid, n in (incident.get("lost_by_row") or {}).items():
        print("  lost by row: %s x%d" % (rid, n))
    for rid, n in (incident.get("redated_by_row") or {}).items():
        print("  re-dated by row: %s x%d" % (rid, n))
    print(panel["table_markdown"])
    for w in panel.get("warnings", []):
        print("panel warning: %s" % w)

    payload = build_payload(prev_src, prev, a.current, cur, fatal, waived, incident,
                            panel, allowed, cur_stats)
    if a.table_out:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(a.table_out)), exist_ok=True)
            with open(a.table_out, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=1, sort_keys=False)
                fh.write("\n")
            print("wrote %s" % _rel(a.table_out))
        except OSError as exc:
            print("panel-freshness: cannot write %s: %s" % (a.table_out, exc), file=sys.stderr)
            return 2

    if fatal:
        rows = sorted({r["row"] for r in fatal})
        print("FAIL: %d latest-exit regression(s) across %d row(s) [%s] - a regen may "
              "not publish a shorter history (see %s)"
              % (len(fatal), len(rows), ", ".join(rows), _rel(a.table_out)))
        return 1
    print("PASS: every row's latest exit is >= the previous regen's")
    return 0


if __name__ == "__main__":
    sys.exit(main())
