#!/usr/bin/env python3
"""Pre-registered forward runner for the variation-lab shortlist.

The variation lab is in-sample by construction: it shortlists variants over the very
bars they were scored on, so its best t is inflated by selection. The only honest way
to test a shortlist is to fix the rule and the gate in
docs/strategy_hub/kyt_preregistrations.json BEFORE the forward bars exist, and then let
this runner append closed trades on every hourly pass.

So this runner counts only entries strictly after each test's forward_start, and it
refuses to run a test whose forward_start precedes its registered_at - a registration
that post-dates the data is not pre-registration, it is the shortlist again.

<<<<<<< HEAD
=======
One number, two derivations. The Bonferroni denominator for a family is DECLARED in
docs/strategy_hub/kyt_preregistrations.json -> multiple_testing.family_trials, and it is
COMPUTED here as the family's live test rows plus its multiple_testing.retired_trials_counted
entries. Both are kept -- the computation is the documented design, the declaration is what
people and gates read -- so the two are asserted equal per family on every load. A retired
trial that disappears from the map while family_trials still counts it moves bonferroni_t
from 2.58 to 2.50 and loosens every z_fade bar by 0.08 with nothing red; that can no longer
happen silently, and the run refuses to write a bar it could not reconcile.

>>>>>>> origin/main
Run:
  python3 tools/hub_prereg_forward.py                    # write prereg_forward.json
  python3 tools/hub_prereg_forward.py --publish-db       # also upsert the trades
  python3 tools/hub_prereg_forward.py --check            # validate the registry only
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

# Per-class round-trip cost (bps) — matches T4.4 spec (T4.4 flagged forex 4->0.2, options ~0.1->15)
# Sources: registry_measure.py, strategy_hub.py, hub_variation_lab.py cross-validated
COST = {"EQUITY": 10, "ETF": 8, "FOREX": 0.2, "OPTIONS": 15, "CRYPTO": 20}

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import ta_candle_sweep as sweep  # noqa: E402
from hub_variation_lab import COST, bonferroni_t, fetch, metrics, z_fade  # noqa: E402
<<<<<<< HEAD
<<<<<<< HEAD
import trade_unit  # noqa: E402  TD-1: the ONE place a trade is counted
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
import hermes_z_fade_vix25 as vixfade  # noqa: E402  the exact generator behind HEN-Z_FADE_200_09_VIX25
=======
import hermes_z_fade_vix25 as vixfade  # noqa: E402  the exact generator behind HEN-Z_FADE_200_09_VIX25
import prereg_bar as pb  # noqa: E402  the one place a published bar is computed
import trade_unit as tu  # noqa: E402  the one place a trade is counted (TD-1)
>>>>>>> origin/main

#: Families this runner can measure. An unknown family is REFUSED rather than skipped:
#: a pre-registered test nobody measures reads on the page as "no trades yet", which
#: is indistinguishable from a rule that is simply waiting for its condition.
IMPLEMENTED_FAMILIES = {"z_fade", "kyt_breakout"}

<<<<<<< HEAD
=======
#: The marker published anywhere a Bonferroni denominator cannot be derived. Never a
#: number: a family whose declared trial count is missing has no bar, and printing the
#: last one the page carried (or the live row count) is how a bar loosens silently.
UNKNOWN = "UNKNOWN"

>>>>>>> origin/main
DEFS = os.path.join(ROOT, "docs", "strategy_hub", "kyt_preregistrations.json")
OUT = os.path.join(ROOT, "docs", "strategy_hub", "prereg_forward.json")
CACHE = "/tmp/hub_prereg_cache"


def load_defs(path=DEFS):
    """Load and validate the registry; refuse a registration that trails its data."""
    with open(path) as fh:
        d = json.load(fh)
<<<<<<< HEAD
<<<<<<< HEAD
    # The gate fixes thresholds; TD-1 fixes what one trade is. Measuring under an
    # undeclared unit is the defect this guard closes: the same rule text produced 56
    # and 224 trades under two readings, which flipped min_closed_trades.
    unit_errors = trade_unit.validate_registry(d)
    if unit_errors:
        raise SystemExit("registry is not TD-1 conformant:\n  - "
                         + "\n  - ".join(unit_errors))
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
    tests = d.get("tests") or []
    if not tests:
        raise SystemExit("no registered tests in %s" % path)
=======
    tests = d.get("tests") or []
    if not tests:
        raise SystemExit("no registered tests in %s" % path)
    # TD-1: without a declared trade_definition there is no unit, so every n on the page
    # is a different measurement. Refuse rather than measure into a moving threshold.
    if not d.get("trade_definition"):
        raise SystemExit("registry %s has no trade_definition (TD-1): the gate's n has no unit" % path)
>>>>>>> origin/main
    seen = set()
    for t in tests:
        for k in ("id", "family", "params", "universe", "forward_start",
                  "registered_at", "gate"):
            if not t.get(k):
                raise SystemExit("test %s missing %s" % (t.get("id"), k))
        if t["id"] in seen:
            raise SystemExit("duplicate test id %s" % t["id"])
        seen.add(t["id"])
        if t["family"] not in IMPLEMENTED_FAMILIES:
            raise SystemExit("test %s: family %s is not implemented here"
                             % (t["id"], t["family"]))
        if t["family"] == "kyt_breakout":
            _check_kyt(t)
        _check_entry_filter(t)
        start = pd.Timestamp(str(t["forward_start"])[:10])
        reg = pd.Timestamp(str(t["registered_at"])[:10])
        if start < reg:
            raise SystemExit(
                "test %s: forward_start %s precedes registered_at %s - the clock must "
                "not start before the rule is filed"
                % (t["id"], start.date(), reg.date()))
        # Gate names: this file was filed with min_closed_trades/min_t/min_pf and the
        # runner used to read those, while the progress page and the audit read
        # min_n/t_min/pf_min. One dialect in memory, both accepted on the way in.
        g = normalize_gate(t.get("gate"))
        t["gate"] = g
        for k in ("min_n", "t_min", "pf_min"):
            if g.get(k) is None:
                raise SystemExit("test %s gate missing %s" % (t["id"], k))
<<<<<<< HEAD
=======
    # Registry integrity: the declared denominator and the computed one must be the same
    # number, family by family. This runs on --check too, so an edit that drops a retired
    # trial (or edits family_trials on its own) is caught at the file, before any run can
    # publish a bar derived from it.
    assert_family_trials(d, tests, where=path)
>>>>>>> origin/main
    return d


def normalize_gate(gate):
    """Accept both gate dialects: min_closed_trades/min_t/min_pf and min_n/t_min/pf_min.

    Rows in the wild were filed in both spellings, so the loader rewrote them into one
    dialect on the way in. That rewrite lived only in the loader, which meant a row
    passed straight to measure() -- as tests/test_prereg_forward_closes.py does, and as
    any caller holding an already-loaded dict does -- hit `KeyError: 't_min'`. Main went
    red on 2026-12-07 for exactly that. Every reader now normalises here instead of
    indexing g['t_min'] and hoping the caller came through the loader.
    """
    g = dict(gate or {})
    if g.get("min_n") is None:
        g["min_n"] = g.get("min_closed_trades")
    if g.get("t_min") is None:
        g["t_min"] = g.get("min_t")
    if g.get("pf_min") is None:
        g["pf_min"] = g.get("min_pf")
    if g.get("min_net_pct") is None:
        g["min_net_pct"] = 0.0
    return g


<<<<<<< HEAD
=======
def _declared_family_trials(registry):
    """multiple_testing.family_trials, or {} when the block is absent.

    Never invented from the live rows: an empty mapping is what makes a family's bar
    UNKNOWN, and a denominator read off the payload is the defect this module exists
    to refuse.
    """
    mt = (registry or {}).get("multiple_testing") or {}
    ft = mt.get("family_trials") or {}
    return ft if isinstance(ft, dict) else {}


def _retired_by_family(registry, live_ids):
    """multiple_testing.retired_trials_counted grouped by family, skipping ids still live.

    A retired trial was a filed hypothesis, so it stays in its family's denominator. A
    map entry whose id is still a registered test is already counted as a live row and
    must not be added twice.
    """
    out = {}
    retired = ((registry or {}).get("multiple_testing") or {}).get("retired_trials_counted") or {}
    for rid, fam in retired.items():
        if rid in live_ids:
            continue
        out.setdefault(fam, []).append(rid)
    return out


def family_trials_table(registry, tests=None):
    """Per-family declared vs computed trial counts, before any bar is derived.

    declared  = multiple_testing.family_trials[family]   (what people and gates read)
    computed  = active test rows for the family + retired_trials_counted entries not
                still registered                                (what the runner measures)

    Each record also carries the family's filed max gate.t_min and, once the two counts
    are known to agree, bonferroni_t(declared) and the published bar
    max(bonferroni, filed max). A family whose declared count is absent stays status
    UNKNOWN with a reason and NO bar -- never a bar computed from the computed count,
    which would silently substitute one derivation for the other.
    """
    tests = list(tests if tests is not None else (registry or {}).get("tests") or [])
    live_ids = {t.get("id") for t in tests}
    active, filed = {}, {}
    for t in tests:
        fam = t.get("family")
        if not fam:
            continue
        active[fam] = active.get(fam, 0) + 1
        tm = normalize_gate(t.get("gate")).get("t_min")
        if tm is not None:
            filed[fam] = tm if fam not in filed else max(filed[fam], float(tm))
    retired = _retired_by_family(registry, live_ids)
    declared = _declared_family_trials(registry)
    has_mt = bool((registry or {}).get("multiple_testing"))
    out = {}
    for fam in sorted(set(active) | set(declared) | set(retired)):
        rec = {"family": fam,
               "active_tests": active.get(fam, 0),
               "retired_trials": sorted(retired.get(fam) or []),
               "retired_count": len(retired.get(fam) or []),
               "declared_trials": None,
               "computed_trials": active.get(fam, 0) + len(retired.get(fam) or []),
               "bonferroni": None, "filed_max": filed.get(fam), "bar": None,
               "status": UNKNOWN, "reason": None}
        n = declared.get(fam)
        if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            rec["reason"] = ("multiple_testing block absent from registry" if not has_mt
                             else "multiple_testing.family_trials.%s absent from registry" % fam)
        else:
            rec["declared_trials"] = int(n)
        out[fam] = rec
    return out


def assert_family_trials(registry, tests=None, where="registry"):
    """Assert declared == computed per family, and fill in each family's bar.

    Fails the caller -- SystemExit, naming the family, both counts and the three inputs
    -- the moment the two derivations disagree. This is deliberately not a warning: a
    denominator that can disagree with its own declaration is the defect, and a warning
    still publishes the number.

    Returns the family_trials_table() mapping. Families whose declaration is absent are
    left status UNKNOWN (the caller publishes the marker and exits non-zero); they are
    not a disagreement, because there is nothing to compare against.
    """
    table = family_trials_table(registry, tests)
    disagreements = []
    for fam, rec in table.items():
        if rec["declared_trials"] is None:
            continue
        if rec["declared_trials"] != rec["computed_trials"]:
            disagreements.append(rec)
            continue
        rec["bonferroni"] = bonferroni_t(rec["declared_trials"])
        floors = [v for v in (rec["bonferroni"], rec["filed_max"]) if v is not None]
        if not floors:
            rec["reason"] = "no bonferroni denominator and no filed t_min"
            continue
        rec["bar"] = round(max(floors), 2)
        rec["status"] = "OK"
    if disagreements:
        lines = []
        for rec in disagreements:
            lines.append(
                "  family %s: multiple_testing.family_trials.%s declares %d trial(s) but the "
                "registry computes %d = %d active test row(s) + %d retired_trials_counted "
                "entr(ies)%s"
                % (rec["family"], rec["family"], rec["declared_trials"],
                   rec["computed_trials"], rec["active_tests"], rec["retired_count"],
                   (" [%s]" % ", ".join(rec["retired_trials"])) if rec["retired_trials"] else ""))
        raise SystemExit(
            "prereg denominators DISAGREE in %s:\n%s\n"
            "The declared Bonferroni denominator and the one this runner computes must be the "
            "same number. Both are kept on purpose: family_trials is what people and gates "
            "read, active rows + retired_trials_counted is what the runner measures. Fix the "
            "registry (name the retired trial in multiple_testing.retired_trials_counted, or "
            "correct multiple_testing.family_trials) -- no bar is published from disagreeing "
            "inputs." % (where, "\n".join(lines)))
    return table


def _cell(value, form="%s"):
    return form % value if value is not None else "-"


def family_bar_text(fam, rec):
    """One family's published bar for a caveat: the bar AND its denominator."""
    if rec.get("status") != "OK":
        return "%s %s - %s" % (fam, UNKNOWN, rec.get("reason"))
    text = ("%s %.2f at %d declared trials (computed %d = %d active + %d retired), "
            "bonferroni_t(%d) %.2f"
            % (fam, rec["bar"], rec["declared_trials"], rec["computed_trials"],
               rec["active_tests"], rec["retired_count"], rec["declared_trials"],
               rec["bonferroni"]))
    if rec.get("filed_max") is not None and rec["filed_max"] > rec["bonferroni"]:
        text += ", and the %.2f filed by the family's own rows dominates" % rec["filed_max"]
    return text


FAMILY_REPORT_HEADER = ("%-14s %9s %9s %11s %9s %6s  %s"
                        % ("family", "declared", "computed", "bonferroni", "filed max",
                           "bar", "status"))


def family_report_lines(table):
    """The prereg report's per-family block: declared and computed side by side.

    A reader gets both derivations, the Bonferroni hurdle, the family's own filed max
    and the published bar without opening the JSON -- and an UNKNOWN family names the
    missing field instead of printing a bar it could not derive.
    """
    lines = [FAMILY_REPORT_HEADER]
    for fam, rec in sorted(table.items()):
        lines.append("%-14s %9s %9s %11s %9s %6s  %s"
                     % (fam, _cell(rec["declared_trials"]), rec["computed_trials"],
                        _cell(rec["bonferroni"], "%.2f"), _cell(rec["filed_max"], "%.2f"),
                        _cell(rec["bar"], "%.2f"),
                        rec["status"] if rec["status"] == "OK"
                        else "%s - %s" % (UNKNOWN, rec.get("reason"))))
    return lines


def print_family_report(table, stream=None):
    """Print the per-family table the report and --check both show."""
    stream = stream or sys.stdout
    print("Bonferroni denominators: declared = multiple_testing.family_trials, "
          "computed = active test rows + retired_trials_counted", file=stream)
    for line in family_report_lines(table):
        print(line, file=stream)


>>>>>>> origin/main
def _kyt_specs():
    return {s[0]: s for s in sweep.rule_specs()}


def _check_kyt(test):
    """The registered params must be the rule that was measured, not a lookalike."""
    rule = str((test["params"] or {}).get("rule") or "")
    specs = _kyt_specs()
    spec = specs.get(rule)
    if spec is None:
        raise SystemExit("test %s: unknown kyt rule %r (have: %s)"
                         % (test["id"], rule, ", ".join(sorted(specs))))
    _, _, direction, hold, stop = spec
    if int(direction) != 1:
        raise SystemExit("test %s: only the long side of %s is registered"
                         % (test["id"], rule))
    if int(test["params"].get("hold", -1)) != int(hold):
        raise SystemExit("test %s: hold %s != the measured rule's %s"
                         % (test["id"], test["params"].get("hold"), hold))
    if abs(float(test["params"].get("stop_atr", -1)) - float(stop)) > 1e-9:
        raise SystemExit("test %s: stop_atr %s != the measured rule's %s"
                         % (test["id"], test["params"].get("stop_atr"), stop))


#: Entry filters the z_fade family can apply. An unknown filter key is REFUSED: a
#: registration naming a filter nobody implements would measure the unfiltered rule
#: and publish it under the filtered row's name.
IMPLEMENTED_FILTERS = {"vix_below"}


def _check_entry_filter(test):
    """A filter named in params.entry_filter must be one this runner can evaluate."""
    ef = (test.get("params") or {}).get("entry_filter")
    if ef is None:
        return
    if not isinstance(ef, dict) or not ef:
        raise SystemExit("test %s: entry_filter must be a non-empty object" % test["id"])
    unknown = [k for k in ef if k not in IMPLEMENTED_FILTERS]
    if unknown:
        raise SystemExit("test %s: entry_filter keys %s are not implemented (have: %s)"
                         % (test["id"], ", ".join(sorted(unknown)),
                            ", ".join(sorted(IMPLEMENTED_FILTERS))))
    if float(ef["vix_below"]) <= 0:
        raise SystemExit("test %s: entry_filter.vix_below must be > 0" % test["id"])
    if test["family"] != "z_fade":
        # The VIX gate is implemented only on the z_fade path (hermes_z_fade_vix25).
        # Silently ignoring it on another family is the lookalike this guard exists to
        # refuse, so a filter filed against an unimplementing family is an error.
        raise SystemExit("test %s: entry_filter is implemented for z_fade only (family=%s)"
                         % (test["id"], test["family"]))


<<<<<<< HEAD
<<<<<<< HEAD
def trade_unit_fields(unit):
    """The TD-1 block every forward row carries.

    n_round_trips is the count the gate reads; n_legs is printed beside it so a
    multi-leg rule is never compared to a single-leg rule on one n line; the open
    count says how many episodes were censored rather than silently dropped.
    """
    return {"trade_definition": unit["trade_definition"],
            "n_round_trips": unit["n_round_trips"],
            "n_legs": unit["n_legs"],
            "n_open_censored": unit["n_open_censored"],
            "legs_per_trip": unit["legs_per_trip"],
            "trade_unit_violations": unit["violations"],
            "n_trade_unit_violations": unit.get("n_violations", len(unit["violations"]))}


=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
def _verdict(n, mean, t, pf, gate, trials):
    """Read the gate that was filed before the data. This never invents a threshold."""
    gate = normalize_gate(gate)
    t_min = max(float(gate["t_min"]), bonferroni_t(trials))
    if n == 0:
<<<<<<< HEAD
        return ("INSUFFICIENT_N (0/%d closed forward round trips, %s)"
                % (gate["min_n"], trade_unit.TRADE_DEFINITION_ID))
    if n < gate["min_n"]:
        return ("INSUFFICIENT_N (%d/%d closed forward round trips, %s)"
                % (n, gate["min_n"], trade_unit.TRADE_DEFINITION_ID))
=======
        return "INSUFFICIENT_N (0/%d closed forward trades)" % gate["min_n"]
    if n < gate["min_n"]:
        return "INSUFFICIENT_N (%d/%d closed forward trades)" % (n, gate["min_n"])
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
def _verdict(n, mean, t, pf, gate, trials, unknown_reason=None):
    """Read the gate that was filed before the data. This never invents a threshold.

    `trials` is the family's DECLARED denominator, or None when the registry cannot
    supply one. None has no bar, so the row says so instead of grading itself against
    a hurdle nobody declared.
    """
    gate = normalize_gate(gate)
    if trials is None:
        return ("UNKNOWN_BAR: no Bonferroni denominator for this family (%s)"
                % (unknown_reason or "multiple_testing.family_trials absent"))
    t_min = max(float(gate["t_min"]), bonferroni_t(trials))
    if n == 0:
        return "INSUFFICIENT_N (0/%d closed forward trades)" % gate["min_n"]
    if n < gate["min_n"]:
        return "INSUFFICIENT_N (%d/%d closed forward trades)" % (n, gate["min_n"])
>>>>>>> origin/main
    fails = []
    if (mean or 0) <= float(gate.get("min_net_pct", 0)):
        fails.append("net %+.3f%% is not above cost" % (mean or 0))
    if (t or 0) < t_min:
        fails.append("t %s < %.2f" % (t, t_min))
    if (pf or 0) < float(gate["pf_min"]):
        fails.append("PF %s < %.2f" % (pf, gate["pf_min"]))
    return ("FORWARD_FAILED: " + "; ".join(fails) if fails else
            "FORWARD_GATE_PASSED (paper only - a human must review before capital)")


def _kyt_tf(df):
    """Normalise a fetched frame to the column names ta_candle_sweep.indicators wants."""
    d = df.rename(columns=lambda c: str(c).strip().lower())
    missing = [c for c in ("open", "high", "low", "close") if c not in d.columns]
    if missing:
        raise ValueError("missing OHLC columns: %s" % missing)
    if "volume" not in d.columns:
        raise ValueError("no volume column - vol_break cannot be evaluated honestly")
    return d.sort_index()


def kyt_open_positions(d, x, sig, direction, hold, stop_atr, start_i):
    """The leg a live book would hold right now ([] if flat).

    Mirrors ta_candle_sweep.backtest's loop, including busy_until and the intrabar
    stop, so it can never report a leg the simulator would not have taken. This is
    reported only - open legs are never counted as closed trades.
    """
    cal, atr = d.index, x["atr"].values
    s = sig(d, x).fillna(False).values
    o, lo, hi = d["open"].values, d["low"].values, d["high"].values
    busy_until, leg = -1, None
    for i in range(len(cal) - 1):
        if i < start_i or not s[i]:
            continue
        j = i + 1
        if j <= busy_until:
            continue
        a = atr[i]
        if not np.isfinite(a) or a <= 0 or o[j] <= 0:
            continue
        stop = o[j] - direction * stop_atr * a
        exited_i, stopped = j + hold, False
        for k in range(j, min(j + hold, len(cal))):
            if (direction > 0 and lo[k] <= stop) or (direction < 0 and hi[k] >= stop):
                exited_i, stopped = k, True
                break
        busy_until = min(exited_i, len(cal) - 1)
        if stopped or j + hold < len(cal):
            leg = None
        else:
            mark = float(d["close"].values[-1])
            sign = 1.0 if direction > 0 else -1.0
            leg = {"side": "LONG" if direction > 0 else "SHORT",
                   "signal_ts": str(cal[i].date()), "entry_ts": str(cal[j].date()),
                   "entry_px": round(float(o[j]), 6),
                   "stop_px": round(float(stop), 6),
                   "bars_held": int(len(cal) - 1 - j),
                   "mark": round(mark, 6),
                   "mark_date": str(cal[-1].date()),
                   "unrealized_pct": round((mark / float(o[j]) - 1.0) * 100.0 * sign, 4)}
    return [leg] if leg else []


def forward_state(df, lookback, thresh, after):
    """The position this variant would hold now, counting only entries after `after`.

    Same simulation as hub_variation_lab.z_state, but the book starts flat at the
    registration date: a leg opened before the rule was filed is not forward evidence.
    """
    close = df["Close"].astype(float)
    z = (close - close.rolling(lookback).mean()) / close.rolling(lookback).std()
    pos, entry_i = 0, None
    for i in range(lookback, len(df)):
        if df.index[i] <= after:
            continue
        zi = z.iloc[i]
        if pd.isna(zi):
            continue
        if pos == 0:
            if zi <= -thresh:
                pos, entry_i = 1, i
            elif zi >= thresh:
                pos, entry_i = -1, i
        elif (pos == 1 and zi >= 0) or (pos == -1 and zi <= 0):
            pos = 0
    if pos:
        mark = float(close.iloc[-1])
        entry_px = float(close.iloc[entry_i])
        return {"side": "LONG" if pos > 0 else "SHORT",
                "entry_ts": str(df.index[entry_i].date()),
                "entry_px": round(entry_px, 6),
                "z_last": round(float(z.iloc[-1]), 2),
                "mark": round(mark, 6),
                "mark_date": str(df.index[-1].date()),
                "unrealized_pct": round((mark / entry_px - 1.0) * 100.0 * pos, 4)}
    return None


def forward_state_vix(df, vix, lookback, thresh, after, vix_cap):
    """forward_state with the VIX entry gate that hermes_z_fade_vix25.z_fade_vix applies.

    Entries are refused when the VIX print is missing or >= vix_cap; exits are
    unaffected, so the leg reported here is one the filtered rule would really hold.
    """
    close = df["Close"].astype(float)
    z = (close - close.rolling(lookback).mean()) / close.rolling(lookback).std()
    v = vix.reindex(df.index).ffill()
    pos, entry_i = 0, None
    for i in range(lookback, len(df)):
        if df.index[i] <= after:
            continue
        zi = z.iloc[i]
        if pd.isna(zi):
            continue
        if pos == 0:
            vi = v.iloc[i]
            if pd.isna(vi) or float(vi) >= vix_cap:
                continue
            if zi <= -thresh:
                pos, entry_i = 1, i
            elif zi >= thresh:
                pos, entry_i = -1, i
        elif (pos == 1 and zi >= 0) or (pos == -1 and zi <= 0):
            pos = 0
    if pos:
        mark = float(close.iloc[-1])
        entry_px = float(close.iloc[entry_i])
        return {"side": "LONG" if pos > 0 else "SHORT",
                "entry_ts": str(df.index[entry_i].date()),
                "entry_px": round(entry_px, 6),
                "z_last": round(float(z.iloc[-1]), 2),
                "vix_last": round(float(v.iloc[-1]), 2) if pd.notna(v.iloc[-1]) else None,
                "mark": round(mark, 6),
                "mark_date": str(df.index[-1].date()),
                "unrealized_pct": round((mark / entry_px - 1.0) * 100.0 * pos, 4)}
    return None


def _scoped_cache(cache, fetch_start):
    """One cache namespace per requested window: fetch() reuses any file over 2 KB without
    checking that it reaches back to `start`, so sharing one directory across tests with
    different windows silently shortens the history of the older test."""
    d = os.path.join(str(cache), str(fetch_start).replace("-", ""))
    os.makedirs(d, exist_ok=True)
    return d


def _cost_bps(test, default):
    """Round-trip cost for a test: explicit registry cost wins, else the per-class
    table, else the family default. Fixes the gaps found in T4.4 (FOREX z_fade
    defaulted to 3.0, no OPTIONS key): a FOREX test now prices at 0.2 bps, an
    OPTIONS one at 15, unless it declares its own cost."""
    for k in ('cost_bps_rt', 'cost_bps'):
        x = test.get(k)
        if x is not None:
            return float(x)
    cm = test.get('cost_model') or {}
    if cm.get('bps_rt') is not None:
        return float(cm['bps_rt'])
    cls = (test.get("asset_class") or "").upper()
    if cls in COST:
        return float(COST[cls])
    return float(default)


<<<<<<< HEAD
def measure(test, cache, trials):
    if test["family"] == "kyt_breakout":
        return measure_kyt(test, cache, trials)
=======
def measure(test, cache, trials, unknown_reason=None):
    if test["family"] == "kyt_breakout":
        return measure_kyt(test, cache, trials, unknown_reason)
>>>>>>> origin/main
    lb = int(test["params"]["lookback"])
    th = float(test["params"]["threshold"])
    cost = _cost_bps(test, 3.0)
    start = pd.Timestamp(str(test["forward_start"])[:10])
    ef = test["params"].get("entry_filter") or {}
    vix_cap = float(ef["vix_below"]) if "vix_below" in ef else None
    # z needs lookback bars to exist before the first forward bar is eligible.
    fetch_start = (start - pd.Timedelta(days=int(lb * 1.6) + 30)).strftime("%Y-%m-%d")
    # Cache files record no requested window, so a file written for a later start would be
    # reused and silently truncate history (observed: a 2026-12-08-window cache cut a
    # 2019-start recompute from 144 trades to 2). Namespace by fetch_start instead.
    cache = _scoped_cache(cache, fetch_start)
    trades, opens, errors = [], [], []
    vix = None
    if vix_cap is not None:
        try:
            # The SAME fetch and the SAME filter function the row's ledger came from
            # (tools/hermes_z_fade_vix25.py), so a forward test of a VIX-filtered row
            # cannot drift into a lookalike of it.
            vix = vixfade.fetch("^VIX", fetch_start, cache)["Close"].astype(float)
            if vix is None or len(vix) < 30:
                raise ValueError("only %d VIX bars" % (0 if vix is None else len(vix)))
        except Exception as e:
            # A filter that cannot be evaluated must NOT silently pass: with no VIX
            # series every entry would be ungated by accident, so record it and take none.
            vix = None
            errors.append("^VIX: %s (entry filter unevaluable - no entries counted)" % e)
    for sym in test["universe"]:
        try:
            df = fetch(sym, fetch_start, cache)
        except Exception as e:  # a missing symbol must not silently shrink the test
            errors.append("%s: %s" % (sym, e))
            continue
        # An unresolvable symbol comes back as an EMPTY frame (yfinance returns no rows and
        # writes no cache), not as an exception - so it has to be caught here or the test
        # reads as "waiting for a signal" when it is really "never fetched a bar".
        if df is None or len(df) < lb + 2:
            errors.append("%s: %d bars for a %d-bar lookback - symbol did not resolve"
                          % (sym, 0 if df is None else len(df), lb))
            continue
        if vix_cap is not None:
            if vix is None:
                continue
            for x in vixfade.z_fade_vix(df, vix, lb, th, cost, vix_cap, after=start):
<<<<<<< HEAD
<<<<<<< HEAD
                # A generator that names its own instrument keeps it: overwriting the
                # symbol would merge the legs of a multi-leg rule into one instrument and
                # silently turn its round trips into a compound of unrelated legs.
                trades.append(dict(x, symbol=x.get("symbol") or sym, cost_bps_rt=cost))
            st = forward_state_vix(df, vix, lb, th, start, vix_cap)
        else:
            for x in z_fade(df, lb, th, cost, after=start):
                trades.append(dict(x, symbol=x.get("symbol") or sym, cost_bps_rt=cost))
=======
=======
>>>>>>> origin/main
                trades.append(dict(x, symbol=sym, cost_bps_rt=cost))
            st = forward_state_vix(df, vix, lb, th, start, vix_cap)
        else:
            for x in z_fade(df, lb, th, cost, after=start):
                trades.append(dict(x, symbol=sym, cost_bps_rt=cost))
<<<<<<< HEAD
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
            st = forward_state(df, lb, th, start)
        if st:
            opens.append(dict(st, symbol=sym))
    # Path-dependent stats (max drawdown) must follow the calendar, not the order the
    # symbols happened to be fetched in: the same trade set reported -51.3% drawdown in
    # the row's ledger (entry-date sorted) and -26.6% in symbol order. Compounded return
    # is order-invariant; drawdown is not.
    trades.sort(key=lambda t: (t.get("entry_ts") or "", t.get("symbol") or ""))
<<<<<<< HEAD
<<<<<<< HEAD
    unit = trade_unit.summarize(trades)
    # The gate reads ROUND TRIPS (TD-1), not legs: a 4-leg rebalance is one trade.
    m = metrics(unit["metric_rows"])
    g = normalize_gate(test['gate'])
    t_min = max(float(g['t_min']), bonferroni_t(trials))
    n = unit["n_round_trips"]
=======
    m = metrics(trades)
    g = normalize_gate(test['gate'])
    t_min = max(float(g['t_min']), bonferroni_t(trials))
    n = m.get('n') or 0
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
    mean, t, pf = m.get('mean_net_pct'), m.get('t'), m.get('pf')
    verdict = _verdict(n, mean, t, pf, g, trials)
=======
    # TD-1: the gate compares ROUND TRIPS to min_closed_trades. A generator that emits
    # four legs per decision published 44 where the rule made 11; counting here means a
    # second implementation cannot quietly change what "n" measures. Statistics are read
    # off the SAME trips, so a multi-leg row cannot report 4x the observations of one rule.
    unit = tu.summarize(trades)
    m = metrics(unit["metric_rows"]) if unit["metric_rows"] else metrics(trades)
    g = normalize_gate(test['gate'])
    t_min = None if trials is None else max(float(g['t_min']), bonferroni_t(trials))
    n = unit["n_round_trips"]
    mean, t, pf = m.get('mean_net_pct'), m.get('t'), m.get('pf')
    verdict = _verdict(n, mean, t, pf, g, trials, unknown_reason)
>>>>>>> origin/main
    return {'id': test['id'], 'family': test['family'], 'params': test['params'],
            'asset_class': test.get('asset_class'),
            'universe': test['universe'], 'rule': test.get('rule'),
            'registered_at': test['registered_at'],
            'forward_start': test['forward_start'], 'cost_bps_rt': cost,
            'in_sample': test.get('in_sample'),
            'entry_filter': ef or None,
<<<<<<< HEAD
            'gate': dict(g, t_min=t_min, trials=trials),
            "n": n, "mean_net_pct": mean, "t": t, "pf": pf,
            "win_pct": m.get("win_pct"), "max_dd_pct": m.get("max_dd_pct"),
            "compounded_pct": m.get("compounded_pct"),
            "first": m.get("first"), "last": m.get("last"),
<<<<<<< HEAD
            **trade_unit_fields(unit),
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
            'gate': dict(g, t_min=t_min, trials=trials,
                         t_min_text=("%.2f" % t_min) if t_min is not None else UNKNOWN,
                         bar_status="OK" if trials is not None else UNKNOWN,
                         bar_reason=unknown_reason),
            "n": n, "mean_net_pct": mean, "t": t, "pf": pf,
            "trade_definition": unit["trade_definition"],
            "n_round_trips": unit["n_round_trips"], "n_legs": unit["n_legs"],
            "n_open_censored": unit["n_open_censored"],
            "trade_unit_violations": unit["violations"],
            "win_pct": m.get("win_pct"), "max_dd_pct": m.get("max_dd_pct"),
            "compounded_pct": m.get("compounded_pct"),
            "first": m.get("first"), "last": m.get("last"),
>>>>>>> origin/main
            "open_positions": opens, "verdict": verdict, "errors": errors,
            "trades": trades}


<<<<<<< HEAD
def measure_kyt(test, cache, trials):
=======
def measure_kyt(test, cache, trials, unknown_reason=None):
>>>>>>> origin/main
    """Forward read of a KYT breakout rule: the SAME indicator and entry/stop code as
    ta_candle_sweep, restricted to signal bars strictly after forward_start."""
    p = test["params"]
    rule, hold, stop_atr = str(p["rule"]), int(p["hold"]), float(p["stop_atr"])
    cost = _cost_bps(test, 20.0)
    start = pd.Timestamp(str(test["forward_start"])[:10])
    # 520 days of warm-up covers ATR14 / BB20 / DC55 / volume20 with room to spare.
    fetch_start = (start - pd.Timedelta(days=520)).strftime("%Y-%m-%d")
    cache = _scoped_cache(cache, fetch_start)
    _, sig, direction, _, _ = _kyt_specs()[rule]
    trades, opens, errors = [], [], []
    for sym in test["universe"]:
        try:
            d = _kyt_tf(fetch(sym, fetch_start, cache, volume=True))
            if len(d) < 260:
                raise ValueError("only %d bars - not enough warm-up" % len(d))
            x = sweep.indicators(d)
            after = d.index[d.index > start]
            start_i = int(d.index.get_indexer([after[0]])[0]) if len(after) else len(d)
            for t in sweep.backtest(d, x, sig, direction, hold, stop_atr, cost, sym,
                                    start=start_i):
                # Normalise to the hub's closed-trade shape (side / exit_reason / tier):
                # sweep speaks direction/exit, and a DB row built from those blanks out.
                trades.append(dict(t, cost_bps_rt=cost,
                                   side="LONG" if direction > 0 else "SHORT",
                                   exit_reason="STOP" if t.get("exit") == "stop" else "TIME",
                                   tier="PAPER_FORWARD"))
            for o in kyt_open_positions(d, x, sig, direction, hold, stop_atr, start_i):
                opens.append(dict(o, symbol=sym))
        except Exception as e:  # a missing symbol must not silently shrink the test
            errors.append("%s: %s" % (sym, e))
    trades.sort(key=lambda t: (t.get("entry_ts") or "", t.get("symbol") or ""))
<<<<<<< HEAD
<<<<<<< HEAD
    unit = trade_unit.summarize(trades)
    m = metrics(unit["metric_rows"])
    g = normalize_gate(test["gate"])
    n = unit["n_round_trips"]
=======
    m = metrics(trades)
    g = normalize_gate(test["gate"])
    n = m.get("n") or 0
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    unit = tu.summarize(trades)          # TD-1: round trips, same rule as measure()
    m = metrics(unit["metric_rows"]) if unit["metric_rows"] else metrics(trades)
    g = normalize_gate(test["gate"])
    n = unit["n_round_trips"]
>>>>>>> origin/main
    mean, t, pf = m.get("mean_net_pct"), m.get("t"), m.get("pf")
    return {"id": test["id"], "family": test["family"], "params": p,
            "asset_class": test.get("asset_class"), "universe": test["universe"],
            "rule": test.get("rule"), "registered_at": test["registered_at"],
            "forward_start": test["forward_start"], "cost_bps_rt": cost,
            "in_sample": test.get("in_sample"),
<<<<<<< HEAD
            'gate': dict(g, t_min=max(float(g['t_min']), bonferroni_t(trials)),
                         trials=trials),
            "n": n, "mean_net_pct": mean, "t": t, "pf": pf,
            "win_pct": m.get("win_pct"), "max_dd_pct": m.get("max_dd_pct"),
            "compounded_pct": m.get("compounded_pct"),
            "first": m.get("first"), "last": m.get("last"),
<<<<<<< HEAD
            **trade_unit_fields(unit),
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
            "open_positions": opens, "verdict": _verdict(n, mean, t, pf, g, trials),
=======
            'gate': dict(g, trials=trials,
                         t_min=(None if trials is None
                                else max(float(g['t_min']), bonferroni_t(trials))),
                         t_min_text=("UNKNOWN" if trials is None else
                                     "%.2f" % max(float(g['t_min']), bonferroni_t(trials))),
                         bar_status="OK" if trials is not None else UNKNOWN,
                         bar_reason=unknown_reason),
            "n": n, "mean_net_pct": mean, "t": t, "pf": pf,
            "trade_definition": unit["trade_definition"],
            "n_round_trips": unit["n_round_trips"], "n_legs": unit["n_legs"],
            "n_open_censored": unit["n_open_censored"],
            "trade_unit_violations": unit["violations"],
            "win_pct": m.get("win_pct"), "max_dd_pct": m.get("max_dd_pct"),
            "compounded_pct": m.get("compounded_pct"),
            "first": m.get("first"), "last": m.get("last"),
            "open_positions": opens,
            "verdict": _verdict(n, mean, t, pf, g, trials, unknown_reason),
>>>>>>> origin/main
            "errors": errors, "trades": trades}


def _label(test):
    p = test["params"] or {}
    if test["family"] == "z_fade":
        ef = p.get("entry_filter") or {}
        tag = " vix<%g" % float(ef["vix_below"]) if "vix_below" in ef else ""
        return "prereg z_fade %s/%s%s" % (p.get("lookback"), p.get("threshold"), tag)
    return "prereg %s %s" % (test["family"], p.get("rule") or "?")


def publish(entries):
    """Upsert the closed forward trades into MySQL under agent `prereg`."""
    import strategy_hub as hub
    recs = []
    for test, x, i in entries:
        s = {"agent": "prereg", "id": test["id"], "name": _label(test)}
        recs.append(hub._trade_row(s, x, i))
    return hub.publish_db(recs, [])


<<<<<<< HEAD
<<<<<<< HEAD
def check_family_trials(trials_by_family, declared):
    """Bind the COMPUTED Bonferroni denominator to the DECLARED one.

    `multiple_testing.family_trials` is published in the registry but nothing else in
    the tree reads it, so the two derivations of one quantity could diverge silently -
    the renderer would keep publishing a bar the registry does not claim. Compare them
    per family and refuse to render on any disagreement.

    Raises SystemExit naming every family that disagrees, with both numbers.
    """
    problems = []
    declared = declared or {}
    for fam in sorted(set(trials_by_family) | set(declared)):
        computed = trials_by_family.get(fam, 0)
        want = declared.get(fam)
        if want is None:
            problems.append("%s: computed %d, but the registry declares no family_trials "
                            "entry" % (fam, computed))
        elif int(want) != computed:
            problems.append("%s: family_trials=%s but active_tests_per_family + "
                            "retired_trials_counted = %d" % (fam, want, computed))
    if problems:
        raise SystemExit(
            "multiple_testing.family_trials disagrees with the computed denominator "
            "(fix the registry, or the retired map, before publishing):\n  "
            + "\n  ".join(problems))


=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--defs", default=DEFS)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--cache", default=CACHE)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--publish-db", action="store_true")
    args = ap.parse_args()

    d = load_defs(args.defs)
    tests = d["tests"]
<<<<<<< HEAD
    if args.check:
        print("prereg OK: %d test(s) - %s"
              % (len(tests), ", ".join(t["id"] for t in tests)))
        return

    # Bonferroni is per FAMILY: a FOREX z-fade test and a crypto breakout test are not
    # competing variants of one idea, and pooling them would silently raise the gate on
    # a test that is already running.
    trials_by_family = {}
    for t in tests:
        trials_by_family[t["family"]] = trials_by_family.get(t["family"], 0) + 1
<<<<<<< HEAD
    # A RETIRED test was still a filed hypothesis, so it stays in its family's Bonferroni
    # denominator even though it is no longer measured. Retiring KYT-05R took z_fade from 5
    # filed trials to 4, which moved bonferroni_t from 2.58 to 2.50 for the tests that filed a
    # 2.24 bar - i.e. a smaller denominator would have lowered the significance bar for the
    # survivors of the very trial it replaced. The registry declares the retired entries in
    # multiple_testing.retired_trials_counted; count them back in.
    retired = (d.get("multiple_testing") or {}).get("retired_trials_counted") or {}
    for rid, fam in retired.items():
        if rid in {t["id"] for t in tests}:
            continue          # still live: already counted above
        trials_by_family[fam] = trials_by_family.get(fam, 0) + 1
    # Two derivations of one number is a defect waiting to happen: this file computes
    # the denominator, the registry declares it, and nothing else reads the declaration.
    # Refuse to render when they disagree.
    check_family_trials(trials_by_family,
                        (d.get("multiple_testing") or {}).get("family_trials"))
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======

    # Bonferroni is per FAMILY: a FOREX z-fade test and a crypto breakout test are not
    # competing variants of one idea, and pooling them would silently raise the gate on
    # a test that is already running. A RETIRED test was still a filed hypothesis, so it
    # stays in its family's denominator even though it is no longer measured: retiring
    # KYT-05R took z_fade from 5 filed trials to 4, which would move bonferroni_t from
    # 2.58 to 2.50 and loosen the bar for the survivors of the trial it replaced.
    #
    # Both derivations are kept and asserted equal (load_defs already did that for the
    # registry; this is the same table the report prints). The declared count is what
    # the bar is derived from; the computed count is what the runner measures. A family
    # whose declaration is absent is UNKNOWN -- its bar is not published at all.
    table = assert_family_trials(d, tests, where=args.defs)
    # The published bar is prereg_bar's arithmetic, not a second copy of it: one
    # implementation answers "what is the hurdle" for the runner, the page and the
    # review mirror, so the three cannot drift by 0.08 again.
    bars = pb.family_bars(d)
    unknown = [(fam, rec["reason"]) for fam, rec in sorted(table.items())
               if rec["status"] != "OK"]
    print_family_report(table)

    if args.check:
        for fam, why in unknown:
            print("UNKNOWN: %s bar not published - %s" % (fam, why), file=sys.stderr)
        print("prereg %s: %d test(s) - %s"
              % ("OK" if not unknown else "INCOMPLETE", len(tests),
                 ", ".join(t["id"] for t in tests)))
        return 1 if unknown else 0

    def trials_of(fam):
        rec = table.get(fam) or {}
        return rec.get("declared_trials") if rec.get("status") == "OK" else None

    def why_of(fam):
        rec = table.get(fam) or {}
        return None if rec.get("status") == "OK" else rec.get("reason")
>>>>>>> origin/main
    out = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "schema": "strategy-hub-prereg-forward/v1",
           "registered_at": d.get("registered_at"),
           "data": {"source": "yfinance daily bars (via hub_variation_lab.fetch)",
                    "cache": args.cache,
                    "note": "only entries strictly after each test's forward_start are counted"},
           "tests": [], "caveats": []}
<<<<<<< HEAD
    entries = []
    for t in tests:
        r = measure(t, args.cache, trials_by_family[t["family"]])
=======
    out["multiple_testing"] = {
        "source": "docs/strategy_hub/kyt_preregistrations.json -> multiple_testing",
        "basis": ("declared family_trials is the published denominator; computed = the "
                  "family's active test rows + its retired_trials_counted entries. The two "
                  "are asserted equal on every load (tools/hub_prereg_forward.py:"
                  "assert_family_trials), and a disagreement fails the run before this file "
                  "is written."),
        "families": {fam: {k: rec[k] for k in ("declared_trials", "computed_trials",
                                               "active_tests", "retired_count",
                                               "retired_trials", "bonferroni", "filed_max",
                                               "bar", "status", "reason")}
                     for fam, rec in sorted(table.items())},
        "unknown": [{"family": fam, "reason": why} for fam, why in unknown],
    }
    entries = []
    for t in tests:
        r = measure(t, args.cache, trials_of(t["family"]), why_of(t["family"]))
>>>>>>> origin/main
        trades = r.pop("trades")
        for i, x in enumerate(trades):
            entries.append((r, x, i))
        out["tests"].append(r)
<<<<<<< HEAD
<<<<<<< HEAD
        print("%s %s: n_round_trips=%d n_legs=%d censored=%d open=%d mean=%s t=%s "
              "PF=%s -> %s"
              % (r["id"], r["family"], r["n_round_trips"], r["n_legs"],
                 r["n_open_censored"], len(r["open_positions"]),
                 r["mean_net_pct"], r["t"], r["pf"], r["verdict"]))
        for v in r["trade_unit_violations"]:
            print("   TD-1 VIOLATION overlapping episodes on %s: %s exits %s, %s enters %s"
                  % (v["symbol"], v["first"], v["first_exit"], v["second"],
                     v["second_entry"]))
=======
        print("%s %s: n=%d open=%d mean=%s t=%s PF=%s -> %s"
              % (r["id"], r["family"], r["n"], len(r["open_positions"]),
                 r["mean_net_pct"], r["t"], r["pf"], r["verdict"]))
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        print("%s %s: n=%d open=%d mean=%s t=%s PF=%s -> %s"
              % (r["id"], r["family"], r["n"], len(r["open_positions"]),
                 r["mean_net_pct"], r["t"], r["pf"], r["verdict"]))
>>>>>>> origin/main
        for e in r["errors"]:
            print("   FETCH FAILED", e)
    fams = sorted({t["family"] for t in tests})
    min_n = max(int(t['gate']['min_n']) for t in tests)
    costs = sorted({float(_cost_bps(t, 3.0)) for t in tests})
<<<<<<< HEAD
    fam_bar = sorted((f, max(max(float(normalize_gate(t['gate'])['t_min']) for t in tests
                                if t['family'] == f),
                             bonferroni_t(trials_by_family[f]))) for f in fams)
    out["caveats"] = [
<<<<<<< HEAD
        "The trade unit is %s (registry trade_definition): one trade = one round trip "
        "(entry to exit, no overlap; a signal while in a position is ignored), a timeout "
        "exit is a closed trade, an episode still open at the sample end is censored and "
        "counts in no statistic, and a multi-leg rule counts ONE round trip with its legs "
        "reported as n_legs. min_closed_trades is compared to n_round_trips, so a 4-leg "
        "rebalance is never compared to a single-leg rule on the same n line."
        % d.get("trade_definition", {}).get("id", "TD-1"),
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
        "This is the only out-of-sample read on the page: the rule, the universe and the gate were filed before the first forward bar.",
        "An empty row is not a negative result. Up to %d closed forward trades are needed before a gate can say anything; a position that is open now contributes nothing to any number." % min_n,
        "The t gate is Bonferroni-corrected within each family (%s), not across the page: a FOREX z-fade test and a crypto breakout test are not competing variants of one idea." % ", ".join("%s %.2f" % kv for kv in fam_bar),
=======
    # Same wording as the page's prereg panel (prereg_bar.bar_text), not a third format.
    out["family_bars"] = bars
    fam_bar = sorted(pb.bar_text(fam, rec) for fam, rec in bars.items())
    out["caveats"] = [
        "This is the only out-of-sample read on the page: the rule, the universe and the gate were filed before the first forward bar.",
        "An empty row is not a negative result. Up to %d closed forward trades are needed before a gate can say anything; a position that is open now contributes nothing to any number." % min_n,
        "The t gate is Bonferroni-corrected within each family (%s), not across the page: a FOREX z-fade test and a crypto breakout test are not competing variants of one idea. Each family's declared denominator is printed beside the count this runner computes from the registry's live rows plus its retired_trials_counted entries; the two are asserted equal on every load." % "; ".join(fam_bar),
>>>>>>> origin/main
        "Families: %s. Round-trip cost per test: %s bps. An unfiltered z_fade runs the lab's own z_fade; an entry-filtered z_fade runs the row's own generator (tools/hermes_z_fade_vix25.z_fade_vix) with the filed vix_cap; kyt_breakout runs the same indicator and entry/stop code (ta_candle_sweep) that produced its evidence." % (", ".join(fams), ", ".join("%g" % c for c in costs)),
        "Only closed trades are counted, and they are re-derived from bars on every pass, so a vendor bar revision can rewrite a forward trade.",
        "Open positions are marked to market at the last fetched close: each leg carries mark, mark_date and unrealized_pct (gross of exit cost). An open leg contributes nothing to the closed-trade numbers.",
    ]
    filtered = sorted(t["id"] for t in tests if (t["params"] or {}).get("entry_filter"))
    if filtered:
        out["caveats"].append(
            "Entry-filtered tests (%s) are executed by the row's own generator: the run calls "
            "tools/hermes_z_fade_vix25.z_fade_vix with the filed vix_cap, so the forward test is "
            "the published rule rather than a re-implementation. A VIX series that cannot be "
            "fetched counts NO entries and is reported in errors, never silently ungated."
            % ", ".join(filtered))
    out["entry_filtered_tests"] = filtered
    tmp = args.out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, args.out)
    print("wrote", args.out)

    if args.publish_db:
        n_tr, n_pk = publish(entries)
        print("published %d closed forward trade(s) under agent 'prereg'" % n_tr)

<<<<<<< HEAD

if __name__ == "__main__":
    main()
=======
    # An uncomputable denominator is published as the marker, never as a number, and the
    # run exits non-zero so the gate sees it. The artifact carries the UNKNOWN block the
    # next reader (page, review mirror) needs to print "need UNKNOWN" instead of a bar.
    for fam, why in unknown:
        print("UNKNOWN: %s bar not published - %s" % (fam, why), file=sys.stderr)
    return 1 if unknown else 0


if __name__ == "__main__":
    sys.exit(main())
>>>>>>> origin/main
