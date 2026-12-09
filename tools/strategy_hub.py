#!/usr/bin/env python3
"""strategy_hub.py — merge every agent's strategy record into one dashboard.

Reads docs/strategy_hub/submissions/*.json (protocol strategy-record/v1),
validates the 9 mandatory fields, computes status from evidence where possible,
flags duplicate registrations instead of hiding them, and renders
docs/strategy_hub/strategies.html + strategies_hub.json.

  python3 tools/strategy_hub.py             # ingest + render
  python3 tools/strategy_hub.py --check     # validate only (exit 2 if bad)
  python3 tools/strategy_hub.py --seed-self # (re)write buffy's submission from
                                            # research/theory_registry_2026_12_03.py

The last word on a row's status is the price-identity quarantine registry
(docs/strategy_hub/price_identity_quarantine.json): a listed row is published
QUARANTINED with counts_as_evidence=false and its pre-quarantine status, because
its stated return is not derivable from its own quoted prices. Keeping that
judgement in a checked-in registry rather than a hand edit is what makes it
travel through a regen and a mirror.

PAPER ONLY. The hub never promotes anything: a status is computed from the
submitted evidence or copied verbatim from a submission that carries it.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import html
import csv
import datetime as _dt
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(ROOT, "docs", "strategy_hub")
SUB = os.path.join(HUB, "submissions")
REGISTRY = os.path.join(ROOT, "research", "theory_registry_2026_12_03.py")
BOOK = os.path.join(ROOT, "paper_trading", "theory_lab", "book_state.json")
# The declared price-identity quarantine (row id -> reason/status/date). Checked
# in, not generated: the review site's ledger of record carries the same four
# rows, and this file is how that judgement reaches the export on every regen.
QUARANTINE_PATH = os.path.join(HUB, "price_identity_quarantine.json")
# Code/JSON provenance links resolve to the source repo, not to a repo-absolute
# /code/... path (which 404s on GitHub Pages). Use blob URLs for files that live
# in the repo tree but are NOT deployed under the pages site.
CODE_BLOB = "https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/blob/main/"

# Audit3 gate imports
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# PBO promotion gate (docs/DSR_PBO_CONTRACT.md): PBO <= 0.05 AND DSR >= 0.95 are
# both required before a row may carry CANDIDATE or better. DSR is already
# binding inside the ladder; PBO has never been computed (no retained
# trial-return matrix), and an unavailable gate is a failed gate -- so this
# module caps every ungated claim at OBSERVE at the point the label is minted.
# Imported by path instead of putting tools/ on sys.path: a top-level
# ``cost_gate_validation``/``pbo_gate`` next to its ``tools.*`` twin is a second
# module object, and an ``except MissingCostError`` in one copy then silently
# misses the error raised by the other (see tools/hub_row_reconcile.py). The
# local imports further down still add tools/ when a script-mode module needs it.
#
# Review-site-only status gate, deliberately NOT applied here: the review repo
# (antigravity_review_Nov192026) additionally demotes every CANDIDATE that fails
# its own PBO/DSR gate (docs/status_gate_report.json) -- measured 2026-12-07, its
# ledger carried 0 CANDIDATE against 21 here on the same ledgers. That is a
# review-site policy, not an upstream fact, so a mirror of these artifacts into
# the review repo must re-run the review gate. The price-identity quarantine is
# different: it is applied by this generator, so it travels with the data.
try:  # package layout (tests, readers)
    from tools.pbo_gate import apply as apply_pbo_gate  # noqa: E402
except ImportError:  # script layout (python3 tools/strategy_hub.py)
    from pbo_gate import apply as apply_pbo_gate  # noqa: E402
from tools.cost_readers import COST_UNDECLARED  # noqa: E402
try:  # one module object, never a second copy (see the pbo_gate comment above)
    from tools.cost_basis import MissingCostError, restate_row as cost_basis_restate_row  # noqa: E402
except ImportError:  # script layout
    from cost_basis import MissingCostError, restate_row as cost_basis_restate_row  # noqa: E402
<<<<<<< HEAD
=======
# The pre-registered forward panel prints the t hurdle each row must clear. That
# number comes from the registry's declared denominator, not from this page's rows:
# tools/prereg_bar.py is the one reader of it, shared with tools/hub_prereg_forward.py.
try:  # package layout (tests, readers)
    from tools import prereg_bar as _prereg_bar  # noqa: E402
except ImportError:  # script layout (python3 tools/strategy_hub.py)
    import prereg_bar as _prereg_bar  # noqa: E402
>>>>>>> origin/main

from alpha_engine.audit3_tribunal import (  # noqa: E402
    bootstrap_mean_ci, deflated_sharpe, benjamini_hochberg,
    split_half_ok, recency_ok, profit_factor,
    SLIPPAGE_PCT, DEFAULT_SLIPPAGE_PCT, GLOBAL_TRIAL_FLOOR, FDR_Q, CANDIDATE_Q,
    DSR_THRESHOLD, PROVEN_MIN_N, CANDIDATE_MIN_N, WR_MIN_N,
    MATERIALITY_COST_FRACTION, PROVEN_MIN_NET_CI_LO_PCT,
    MAX_SYMBOL_SHARE, MAX_SOURCE_SHARE, BOOT_N, BOOT_SEED
)

MANDATORY = ["id", "name", "asset_class", "side", "status", "rule",
             "data_source", "required_n", "falsifier"]
CLASSES = ["CRYPTO", "EQUITY", "ETF", "FOREX", "COMMODITY", "BOND",
           "FUTURES", "PENNY", "MEMECOIN", "OPTIONS", "PREDICTION"]
# QUARANTINED is last because it is a withholding, not a rank -- but it must be
# IN this list: the page sorts rows, pills and alias fallbacks by
# STATUSES.index(status), so an unknown status raises instead of rendering.
STATUSES = ["PROVEN", "FORWARD", "CANDIDATE", "ACCUMULATING", "OBSERVE",
            "ELIMINATED", "BLOCKED_ON_DATA", "GATE", "RETIRED", "QUARANTINED"]
# A submitter's own ELIMINATED/RETIRED is a WITHDRAWAL, not a datum for the ladder.
# The ladder may never promote a withdrawn row back up from its old ledger: R13_meme_rev
# shipped ELIMINATED ("Artifact: sub-tick quantized prices ... retired pending tick-data
# re-run") and the hub re-laddered its 53 trades to CANDIDATE, which is the board claiming
# a strategy its own author had already retracted.
WITHDRAW_STATUSES = ("ELIMINATED", "RETIRED")
COST = {"CRYPTO": 20, "EQUITY": 10, "ETF": 8, "FOREX": 4, "COMMODITY": 12,
        "BOND": 6, "MEMECOIN": 60, "PENNY": 30, "OPTIONS": 25, "FUTURES": 6,
        "PREDICTION": 0}
CLASS_MAP = {"EQUITY_LARGE": "EQUITY", "EQUITY_CHEAP": "PENNY",
             "FUTURES_INDEX": "FUTURES"}
BLOCKED = {"OPTIONS", "FUTURES"}  # no chain / intraday series in the daily panel

# A submitted headline (n / mean / PF exactly as the submission published them) is a
# claim; the ledger recompute is evidence. When they disagree materially the row has
# to SAY so on the page: a reader comparing this hub with a submission must not have
# to diff two files to discover which number moved. Measured 2026-12-07: 9 rows differ
# by >0.25 pp/trade on the mean and 20 by >0.10 on PF, and none of it was visible.
HEADLINE_MEAN_TOL_PP = 0.25   # percentage points of mean net return per trade
HEADLINE_PF_TOL = 0.10        # profit-factor units
# The win rate is the same kind of claim, with one extra trap: 28 rows shipped a 0-1
# FRACTION into a field this hub reads as a percentage (0.71 meaning 71%). Comparing
# raw values reported 29 disagreements; after normalising the unit only ONE is real
# (E1-MIMO: 64.5% published vs 71.6% ledger over 169 trades). So normalise first, then
# flag beyond 5 pp - a unit error is corrected in the note, a real disagreement earns
# a WINRATE OFF chip.
HEADLINE_WINRATE_TOL_PP = 5.0 # percentage points of win rate


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


NOTES = []


#: How many rows are being tested in this render. Set by reclassify_from_trades()
#: before the ladder runs, so the PROVEN rung is a multiple-testing threshold and
#: not a constant that ignores how many variants the board has accumulated.
TRIAL_COUNT = 0
#: How many rows with trades each asset class holds. V in the deflated Sharpe is
#: a choice, and this is the permissive one; set by reclassify_from_trades().
_CLASS_TRIALS = {}

<<<<<<< HEAD
=======
#: The promotion gate's binding trial denominator (docs/DSR_TRIAL_DENOMINATOR_DECISION.md).
#: evidence.dsr is minted at the board's own variant count, which can be smaller, so a
#: row can publish a "passing" headline that the gate itself refused. Where that happens
#: the row also carries evidence.dsr_gate - the number the decision actually read.
DSR_GATE_BINDING_N = 296

>>>>>>> origin/main

# ---------------------------------------------------------------------------
# Selection provenance: how many variants were tried to produce a row.
#
# The deflation hurdle is charged against a trial count nobody attests.
# TRIAL_COUNT counts rows with trades; it does not know how many configurations a
# submitter ran to arrive at a row, and it is the single largest lever on a
# verdict (DSR power at n=100 is 6.80% at N=20 against 0.68% at N=296). Per row we
# stamp what the record itself supports and nothing else:
#
#   declared - the row's submission, a filed pre-registration for that row id, or
#              the row itself states a numeric variant/trial count
#   inferred - a mechanical derivation exists: an enumerated parameter grid in the
#              submission, or a variation-lab family whose enumerated trial count
#              the row's own id or rule names exactly
#   unknown  - nothing on the record. variants_tried stays NULL, never 1: a
#              default of 1 would silently assert every row is a single
#              pre-registered test, which is the assumption this field exists to
#              expose rather than repeat.
VARIANTS_DECL_KEYS = ("variants_tried", "variants_tested", "n_variants",
                      "n_trials", "trials_tried", "trials_total",
                      "configs_tried", "combos_tested")
VARIANTS_GRID_KEYS = ("params", "grid", "search_space", "sweep")
VARIANTS_SOURCES = ("declared", "inferred", "unknown")


def _variants_count(v):
    """A count we are willing to read: an int/float >= 1, a digit string, or an
    enumerated list. Anything else is not a count and is not guessed at."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v) if v >= 1 else None
    if isinstance(v, str) and re.fullmatch(r"\s*\d+\s*", v):
        n = int(v.strip())
        return n if n >= 1 else None
    if isinstance(v, (list, tuple)):
        return len(v) if v else None
    return None


def _variants_from_entry(entry, skip_keys=()):
    """(count, note) a submission entry declares, or (None, None).

    ``skip_keys`` keeps this function from reading back the generator's own
    ``variants_tried`` stamp: a stamped row would otherwise look like a declaration
    on the next run and silently upgrade an inferred count to declared.
    """
    if not isinstance(entry, dict):
        return None, None
    scopes = [("row", entry)]
    ev = entry.get("evidence")
    if isinstance(ev, dict):
        scopes.append(("evidence", ev))
    for where, scope in scopes:
        for k in VARIANTS_DECL_KEYS:
            if k in skip_keys:
                continue
            n = _variants_count(scope.get(k))
            if n:
                return n, "declared in %s.%s=%d" % (where, k, n)
    return None, None


def _variants_from_grid(entry):
    """(count, note) inferred from an enumerated parameter grid, or (None, None).

    One list-valued dimension is enough: a submitter who wrote
    ``{"lookback": [10, 20, 50]}`` ran three variants, whether or not they said so
    in words. Slices and trade lists are NOT grids and are never read here.
    """
    if not isinstance(entry, dict):
        return None, None
    for gk in VARIANTS_GRID_KEYS:
        g = entry.get(gk)
        if not isinstance(g, dict):
            continue
        dims = [k for k, v in g.items() if isinstance(v, (list, tuple)) and len(v) > 1]
        size = 1
        for k in dims:
            size *= len(g[k])
        if dims and size > 1:
            return size, ("inferred from the submission's own %s grid (%s) = %d "
                          "combination(s)" % (gk, " x ".join(
                              "%s:%d" % (k, len(g[k])) for k in sorted(dims)), size))
    return None, None


def _load_json_quiet(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _variants_index(subdir=None, prereg_path=None, variations_path=None):
    """id -> [candidate stamps] from submissions, the forward pre-registration and
    the variation lab, plus the variation-lab families for token matching.

    Returns (index, lab_families, inputs) where inputs names every file read, so a
    published number can be re-derived without guessing which snapshot produced it.
    """
    subdir = subdir or os.path.join(ROOT, "docs", "strategy_hub", "submissions")
    prereg_path = prereg_path or os.path.join(ROOT, "docs", "strategy_hub",
                                              "prereg_forward.json")
    variations_path = variations_path or os.path.join(ROOT, "docs", "strategy_hub",
                                                      "variations.json")
    index, inputs = {}, []

    def _rel(path):
        try:
            return os.path.relpath(path, ROOT).replace(os.sep, "/")
        except ValueError:
            return path

    try:
        names = sorted(os.listdir(subdir))
    except OSError:
        names = []
    for name in names:
        if not name.endswith(".json"):
            continue
        doc = _load_json_quiet(os.path.join(subdir, name))
        if not isinstance(doc, dict):
            continue
        inputs.append(_rel(os.path.join(subdir, name)))
        for entry in (doc.get("strategies") or []):
            rid = entry.get("id") if isinstance(entry, dict) else None
            if not rid:
                continue
            n, note = _variants_from_entry(entry)
            if n:
                index.setdefault(rid, []).append({
                    "source": "declared", "variants_tried": n, "note": note,
                    "file": _rel(os.path.join(subdir, name))})
            g, gnote = _variants_from_grid(entry)
            if g:
                index.setdefault(rid, []).append({
                    "source": "inferred", "variants_tried": g, "note": gnote,
                    "file": _rel(os.path.join(subdir, name))})

    pre = _load_json_quiet(prereg_path)
    if isinstance(pre, dict):
        inputs.append(_rel(prereg_path))
        for test in (pre.get("tests") or []):
            rid = test.get("id") if isinstance(test, dict) else None
            if not rid:
                continue
            gate = test.get("gate") or {}
            sel = _variants_count(gate.get("selection_trials"))
            fam = _variants_count(gate.get("trials"))
            n = sel or fam
            if not n:
                continue
            if sel:
                note = ("declared in filed pre-registration %s "
                        "(selection_trials=%d; forward family trials=%s)"
                        % (rid, sel, fam if fam else "not stated"))
            else:
                note = "declared in filed pre-registration %s (gate.trials=%d)" % (rid, fam)
            index.setdefault(rid, []).append({
                "source": "declared", "variants_tried": n, "note": note,
                "file": _rel(prereg_path)})

    lab_families = []
    lab = _load_json_quiet(variations_path)
    if isinstance(lab, dict):
        inputs.append(_rel(variations_path))
        for fam in (lab.get("families") or []):
            if not isinstance(fam, dict) or not fam.get("name"):
                continue
            k = _variants_count(fam.get("trials")) or _variants_count(fam.get("variants"))
            if k:
                lab_families.append({"name": str(fam["name"]), "trials": k})
    return index, lab_families, sorted(set(inputs))


def _lab_family_for(row, lab_families):
    """(family, trials, field) when the row's own id/name/rule names the family.

    Whole-token match only, and the id is preferred to the rule: a rule that
    mentions "z_fade" in prose is the same lineage the lab enumerated, while a
    fuzzy/substring match would attribute a count nobody filed.
    """
    if not lab_families:
        return None, None
    # The row names its own family in its id, its name or its rule; all three are
    # the row's own description, so all three are read (the id first, because a
    # rule that mentions "z_fade" in passing is the same lineage the lab
    # enumerated, while a fuzzy substring match would attribute a count nobody filed).
    rid = str(row.get("id") or "")
    name = str(row.get("name") or "")
    rule = str(row.get("rule") or "")
    for fam in lab_families:
        pat = r"(?<![a-z0-9])" + re.escape(fam["name"]) + r"(?![a-z0-9])"
        for field, value in (("id", rid), ("name", name), ("rule", rule)):
            if re.search(pat, value, re.I):
                return fam["name"], fam["trials"], field
    return None, None, None


def apply_variants_provenance(rows, index=None, lab_families=None,
                              subdir=None, prereg_path=None, variations_path=None):
    """Stamp variants_tried / variants_tried_source on every row. Idempotent.

    Never defaults a count. A row with no declaration and no derivable count gets
    variants_tried=None and source=unknown, so the reader can see how much of the
    deflation denominator is attested instead of being told it is one big family.
    """
    if index is None or lab_families is None:
        index, lab_families, _ = _variants_index(subdir, prereg_path, variations_path)
    for row in rows:
        cands = list(index.get(str(row.get("id") or ""), []))
        # A row that already carries a numeric count (a submission field the
        # ingest copied through) is its own declaration.
        n, note = _variants_from_entry(row, skip_keys=("variants_tried",))
        if n and not any(c["source"] == "declared" and c["variants_tried"] == n
                         and c["note"] == note for c in cands):
            cands.append({"source": "declared", "variants_tried": n,
                          "note": note, "file": "hub row"})
        fam_name, fam_trials, fam_field = _lab_family_for(row, lab_families)
        declared = [c for c in cands if c["source"] == "declared"]
        inferred = [c for c in cands if c["source"] == "inferred"]
        picked = None
        if declared:
            picked = sorted(declared, key=lambda c: -c["variants_tried"])[0]
        elif inferred:
            picked = sorted(inferred, key=lambda c: -c["variants_tried"])[0]
        elif fam_trials:
            picked = {"source": "inferred", "variants_tried": int(fam_trials),
                      "note": ("inferred from the variation lab's enumerated family "
                               "'%s' (%d variants); matched on the row's %s"
                               % (fam_name, fam_trials, fam_field)),
                      "file": "docs/strategy_hub/variations.json"}
        if picked:
            row["variants_tried"] = int(picked["variants_tried"])
            row["variants_tried_source"] = picked["source"]
            row["variants_tried_note"] = picked["note"]
            others = [c for c in cands if c is not picked]
            if others:
                row["variants_tried_note"] += ("; also on record: " + "; ".join(
                    "%s=%d (%s)" % (c["source"], c["variants_tried"], c["note"])
                    for c in others))
        else:
            row["variants_tried"] = None
            row["variants_tried_source"] = "unknown"
            row["variants_tried_note"] = ("no variant/trial count declared in the "
                                          "submission or a filed pre-registration, "
                                          "and no enumerated grid or lab family to "
                                          "derive one from")
    return rows


def variants_summary(rows):
    """Distribution + attested share of the trial count N the DSR is charged against."""
    dist = {k: 0 for k in VARIANTS_SOURCES}
    n_rows = 0
    with_trades = 0
    attested_with_trades = 0
    attested_sum = 0
    for row in rows:
        n_rows += 1
        src = row.get("variants_tried_source") or "unknown"
        dist[src] = dist.get(src, 0) + 1
        n = (row.get("evidence") or {}).get("n") or 0
        if n > 0:
            with_trades += 1
        if src != "unknown":
            attested_sum += int(row.get("variants_tried") or 0)
            if n > 0:
                attested_with_trades += 1
    attested_rows = dist["declared"] + dist["inferred"]
    return {
        "schema": "variants-provenance/v1",
        "computed_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(),
        "rule": ("declared = a numeric variant/trial count stated by the row's "
                 "submission or a filed pre-registration; inferred = derived from "
                 "an enumerated grid or a variation-lab family the row names; "
                 "unknown = nothing on the record, variants_tried is null (never 1)"),
        "rows": n_rows,
        "N": with_trades,
        "N_definition": ("rows with n>0 closed trades - the board-level trial "
                         "count TRIAL_COUNT charges the deflated Sharpe against"),
        "distribution": dist,
        "rows_attested": attested_rows,
        "attested_share_of_rows_pct": (round(100.0 * attested_rows / n_rows, 2)
                                       if n_rows else 0.0),
        "attested_rows_with_trades": attested_with_trades,
        "attested_share_of_N_pct": (round(100.0 * attested_with_trades / with_trades, 2)
                                    if with_trades else 0.0),
        "variants_attested_sum": attested_sum,
        "variants_one_defaulted": 0,
    }


def variants_attested_clause(summary):
    """The printed sentence that puts the attested share beside N."""
    d = summary["distribution"]
    tail = ("Inferred counts are derived mechanically (a grid in the submission, or "
            "a variation-lab family the row names exactly); declared counts are "
            "stated by the row's submission or a filed pre-registration."
            if d["inferred"] else
            "No row qualifies for an inferred count, so every attested count is "
            "declared by the row's own submission or a filed pre-registration.")
    return (
        "<br><b>Trial-count provenance.</b> The %d trials above are rows with "
        "trades, not a count anyone attested: only <b>%d of those %d (%s%%)</b> "
        "carry their own variants-tried count &mdash; %d declared, %d inferred, "
        "%d unknown. No row defaults to 1; an unattested row holds "
        "<code>variants_tried: null</code> with source <code>unknown</code>, so for "
        "%d of the %d row(s) the deflation hurdle rests on an assumption a reader "
        "cannot verify. %s"
        % (summary["N"], summary["attested_rows_with_trades"], summary["N"],
           "%.1f" % summary["attested_share_of_N_pct"], d["declared"], d["inferred"],
           d["unknown"], d["unknown"], summary["rows"], tail))


def trial_hurdle(n_trials):
    """Expected maximum of N independent standard-normal draws, sqrt(2 ln N).

    This is a threshold on a **t-statistic**, not on an annualised Sharpe ratio.
    An external audit of this page wrote it down as "your hurdle Sharpe Ratio
    must be 3.37" - that conflates the two: a Sharpe of 3.37 is a t of about
    3.37*sqrt(years), i.e. ~6.7 over a four-year record. Applying it to a Sharpe
    would either reject everything or admit almost anything depending on the
    window, while applying it to t is exactly the Bonferroni-style correction the
    audit was asking for.

    At 300 trials this is 3.37, which is STRICTER than the 3.0 the ladder used,
    so wiring it in demotes every row sitting at 3.0 <= t < 3.37.
    """
    n = max(1, int(n_trials or 1))
    return math.sqrt(2.0 * math.log(n)) if n > 1 else 0.0


def ladder(n, mean, t, pf, hurdle=None):
    """Only ever called with real closed-trade evidence."""
    if mean is not None and mean <= 0 and n >= 100:
        return "ELIMINATED"
    # PROVEN is the only rung that claims a discovery, so it is the only one that
    # has to clear the multiplicity hurdle: with ~300 rows on the board, a t of 3
    # is inside the range the best of 300 coin flips reaches by chance.
    _h = trial_hurdle(TRIAL_COUNT) if hurdle is None else hurdle
    _h = max(3.0, _h)
    if n >= 300 and mean > 0 and t is not None and t >= _h and (pf or 0) >= 1.3:
        return "PROVEN"
    if n >= 100 and mean > 0 and t is not None and t >= 2 and (pf or 0) >= 1.2:
        return "FORWARD"
    if n >= 30 and mean > 0 and t is not None and t >= 2:
        return "CANDIDATE"
    return "ACCUMULATING"


<<<<<<< HEAD
# Every date-stamp family a hub ledger uses, declared ONCE so the cluster
# counter, the invariant below and the OOS split cannot disagree about which key
# carries the date. entry_date was absent from clustered_stats for weeks: every
# date-stamped ledger fell through to one empty-day bucket, so 24 published rows
# reported n_clusters=1 while their trades spanned up to 361 distinct dates,
# lost their clustered t, and sat capped at OBSERVE.
_HUB_ENTRY_DAY_KEYS = ("entry_ts", "signal_ts", "entry_utc", "entry_date")
_HUB_EXIT_DAY_KEYS = ("exit_ts", "exit_utc", "exit_date")
_HUB_DAY_KEYS = _HUB_ENTRY_DAY_KEYS + _HUB_EXIT_DAY_KEYS

# An INDEPENDENT witness of every date field a hub trade can carry. Deliberately
# written out again instead of derived from _HUB_DAY_KEYS: the defect was a
# hand-written key list that had fallen behind the ledgers, and a witness derived
# from that same list could never have caught it. Every witness day must equal the
# day the clustering used, or the build names the row and the field it missed.
_LEDGER_DATE_WITNESS = ("entry_ts", "signal_ts", "entry_utc", "entry_date",
                        "exit_ts", "exit_utc", "exit_date")

# Below this many closed trades a trade-level t is arithmetic, not a
# measurement. T-ETF-01 published t_iid = -17.89 on n = 2.
T_IID_MIN_N = 30


class ClusterInvariantError(Exception):
    """A row reports fewer entry-date clusters than its ledger has dates."""

    def __init__(self, row_id, n_clusters, distinct_entry_dates, n=0):
        self.row_id = row_id
        self.n_clusters = n_clusters
        self.distinct_entry_dates = distinct_entry_dates
        self.n = n
        super().__init__(
            "row %s: n_clusters=%s but the ledger holds %s distinct entry "
            "dates (n=%s trades) - the cluster key missed the date stamp"
            % (row_id, n_clusters, distinct_entry_dates, n))


class ClusterKeyMismatch(ClusterInvariantError):
    """A trade's date sits in a field the clustering key list does not read."""

    def __init__(self, row_id, idx, witness_key, cluster_key, witness_day,
                 cluster_day):
        self.row_id = row_id
        self.idx = idx
        self.witness_key = witness_key
        self.cluster_key = cluster_key
        self.n_clusters = None
        self.distinct_entry_dates = None
        self.n = 0
        Exception.__init__(
            self,
            "row %s: trade %d is dated %r by %s but the cluster key %s produced "
            "%r - the cluster key list has fallen behind the ledger's date stamps"
            % (row_id, idx, witness_day, witness_key, cluster_key, cluster_day))


def assert_cluster_invariant(row_id, n_clusters, distinct_entry_dates, n=0,
                            undated=0):
    """n_clusters <= distinct_entry_dates, enforced per row.

    Two failure modes, both named after the row so the build says WHICH row is
    wrong instead of shipping a silently deflated cluster count:

    * more clusters than dates - impossible unless the day key is fabricated;
    * one cluster over several dates - the defect that shipped (a date family
      absent from the key list collapsed 24 rows / 3,145 trades into one bucket).
    """
    if n_clusters is None:
        return
    _dates = int(distinct_entry_dates or 0)
    _bucket_allowance = 1 if undated else 0
    if n_clusters > _dates + _bucket_allowance:
        raise ClusterInvariantError(row_id, n_clusters, _dates, n)
    if n_clusters <= 1 and _dates > 1:
        raise ClusterInvariantError(row_id, n_clusters, _dates, n)


def cluster_t_block(trades, row_id=None, use_overlap=True):
    """Every published significance statistic for one ledger, minted once.

    reclassify_from_trades() (the generator) and tools/remint_hub_clusters.py
    (the repair applied to already-published rows) both call THIS, so the t
    convention cannot be fixed in one place and left broken in the other.
    """
    nets = [float(t["net_pct"]) for t in trades
            if isinstance(t.get("net_pct"), (int, float))]
    if not nets:
        return {}
    n = len(nets)
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    t_iid = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    _cs = clustered_stats(trades, row_id=row_id)
    _ov = overlap_stats(trades) if use_overlap else None
    out = {"n": n, "mean_net_pct": round(mean, 4),
           "n_clusters": _cs.get("n_clusters"),
           "design_effect": _cs.get("design_effect"),
           "distinct_entry_dates": _cs.get("distinct_entry_dates"),
           "t_clustered": _cs.get("t_clustered"),
           "day_source": _cs.get("day_source")}
    if _ov and _ov.get("t") is not None:
        t = _ov["t"]
        t_source = ("overlap-adjusted (n_eff=%d of %d, hold %dd vs %dd entry "
                    "gap)" % (_ov["n"], n, _ov["hold_days"],
                              _ov["entry_gap_days"]))
        out.update({
            "t_overlap": round(_ov["t"], 2), "n_overlap": _ov["n"],
            "mean_overlap": round(_ov["mean"], 4),
            "overlap_factor": _ov["factor"], "hold_days": _ov["hold_days"],
            "t_clustered_published": (
                round(_cs["t_clustered"], 2)
                if _cs.get("t_clustered") is not None else None),
        })
    elif _cs.get("t_clustered") is not None:
        t = _cs["t_clustered"]
        t_source = (("entry-date clustered (%s)" % _cs["day_source"])
                    if _cs.get("day_source") else "entry-date clustered")
    else:
        # No clustered t. Say WHY, and never claim "single cluster" when the
        # ledger visibly holds several dates.
        t = None
        if (_cs.get("distinct_entry_dates") or 0) == 0:
            t_source = "trade-level (no trade carries a date)"
        elif _cs.get("n_clusters") == 1:
            t_source = "undefined (single entry-date cluster)"
        else:
            t_source = ("undefined (no variance across %s entry-date clusters)"
                        % _cs.get("distinct_entry_dates"))
    out["t"] = round(t, 2) if t is not None else None
    out["t_exact"] = t
    out["t_source"] = t_source
    if n >= T_IID_MIN_N:
        out["t_iid"] = round(t_iid, 2) if t_iid is not None else None
    else:
        out["t_iid"] = None
        out["t_iid_suppressed"] = (
            "n=%d < %d: a trade-level t is not published on a sample this small"
            % (n, T_IID_MIN_N))
    return out


#: Submission-era aliases for the win rate. The mint publishes exactly one rate
#: (`winrate_pct`); an alias may survive only when it reproduces that rate in its
#: own unit.
WIN_RATE_ALIASES = ("win_rate", "win_pct", "win_rate_pct", "wr")

#: An alias is judged with the same tolerance hub_ledger_export applies to any
#: published statistic (1e-3 relative, 0.005 absolute): a 1-decimal display
#: rounding agrees, a submission's claim does not. test_hub_published_stats.py
#: pins these two numbers against the reconciler's so they cannot drift apart.
WIN_RATE_REL_TOL = 1e-3
WIN_RATE_ABS_TOL = 0.005


def publish_t_block(ev, tb):
    """Publish cluster_t_block()'s answer as the row's ONLY significance number.

    `t` is None when the ledger cannot carry one (n<2, or every entry on one
    date). `t_stat` is a submission-era alias this mint never wrote:
    TLT_OVERSOLD_BOUNCE published t=None beside a legacy t_stat=0.0 for a n=1
    book, and any reader that fell back to the alias published "measured, no
    effect" from a single trade. Drop the alias here so a regen cannot resurrect
    it, and never publish a t from a sample smaller than two observations.
    """
    ev["t"] = tb.get("t") if (tb.get("n") or 0) >= 2 else None
    ev["t_iid"] = tb.get("t_iid")
    if tb.get("t_iid_suppressed"):
        ev["t_iid_suppressed"] = tb["t_iid_suppressed"]
    else:
        ev.pop("t_iid_suppressed", None)
    ev["t_source"] = tb.get("t_source")
    ev["n_clusters"] = tb.get("n_clusters")
    ev["distinct_entry_dates"] = tb.get("distinct_entry_dates")
    ev["design_effect"] = tb.get("design_effect")
    ev.pop("t_stat", None)


def win_rate_alias_agrees(v, wr):
    """Does a legacy alias publish `wr` in its own unit, within rounding?

    Fractions (<=1.0 against a percent rate >=5) are converted before the
    comparison. The tolerance is the reconciler's, so an alias this function
    accepts can never be a DRIFT row.
    """
    if not isinstance(v, (int, float)) or wr is None:
        return False
    vp = float(v) * 100.0 if (float(v) <= 1.0 and wr >= 5.0) else float(v)
    d = abs(vp - wr)
    return d <= WIN_RATE_ABS_TOL + 1e-9 or d <= WIN_RATE_REL_TOL * max(abs(vp), abs(wr))


def reconcile_win_rate_aliases(ev, wr):
    """Keep every surviving win-rate alias equal to the ledger rate.

    An alias that already reproduces `wr` in its own unit (percent, or the 0-1
    fraction some agents submit) is left byte-identical - a 1-decimal display
    rounding is the same published rate, not a second claim. One that publishes
    a different number was a submission claim: it is replaced here with the
    ledger's rate at the mint's precision. The submitted number is not lost -
    it lives in winrate_claim_pct / winrate_note / headline_winrate_pct.
    """
    for k in WIN_RATE_ALIASES:
        v = ev.get(k)
        if not isinstance(v, (int, float)):
            continue
        if win_rate_alias_agrees(v, wr):
            continue
        ev[k] = round(wr / 100.0, 3) if (float(v) <= 1.0 and wr >= 5.0) else wr


def publish_win_rate(ev, row, nets):
    """Derive and publish the row's one win rate from its own net ledger.

    A submitter's winrate_pct can be computed on GROSS returns, over a
    different sample, or left over from a pre-dedupe ledger. Observed
    2026-12-07: 3 of the 5 rows that shipped one disagree with their own trades
    by up to 7.1 pp, and R6_crypto_rp_mom_top3 published exactly its GROSS rate
    (55.42%) while every other statistic on the row is net. Derive the canonical
    rate from the deduped net ledger; keep the submission's number, when it
    existed, as winrate_claim_pct so the withdrawal is auditable.
    """
    n = len(nets)
    if not n:
        return None
    _wr_claim = None
    _wv_prev = ev.get("winrate_claim_pct")
    if isinstance(_wv_prev, (int, float)):
        _wr_claim = float(_wv_prev)
    if _wr_claim is None:
        for _wk in ("winrate_pct", "win_pct", "win_rate_pct", "win_rate", "wr"):
            _wv = ev.get(_wk)
            if isinstance(_wv, (int, float)):
                _wr_claim = float(_wv)
                break
    wr = round(100.0 * sum(1 for v in nets if v > 0) / n, 2)
    ev["winrate_pct"] = wr
    # One win rate per row: the claim is captured above, so no legacy alias may
    # keep publishing the number it came from.
    reconcile_win_rate_aliases(ev, wr)
    if _wr_claim is not None:
        ev["winrate_claim_pct"] = round(_wr_claim, 2)
        if abs(_wr_claim - wr) > 0.5:
            ev["headline_winrate_pct"] = round(_wr_claim, 2)
            ev["ledger_vs_headline_winrate"] = round(wr - _wr_claim, 2)
            # 28 rows shipped a 0-1 FRACTION into a field this hub reads as a
            # percentage (0.37 meaning 37%), so the note names the unit error
            # instead of implying the submitter measured something different.
            if _wr_claim <= 1.0 and wr >= 5.0:
                ev["winrate_unit_error"] = True
                ev["winrate_note"] = (
                    "submitted win rate %s is a 0-1 fraction, not a percentage - "
                    "this field is read as percent, so it would have shown %.2f%%; "
                    "the ledger's %.2f%% over %d net trades is published"
                    % (_wr_claim, _wr_claim, wr, n))
            else:
                ev["winrate_note"] = (
                    "submitted win rate %.2f%% disagrees with the ledger's %.2f%% "
                    "(net, %d trades); the ledger rate is published"
                    % (_wr_claim, wr, n))
        # Normalise the unit BEFORE judging the claim (see
        # HEADLINE_WINRATE_TOL_PP): a 0-1 fraction and a percentage that agree
        # are NOT a disagreement, and flagging them would put 28 false chips on
        # the page. Only a genuine gap beyond the tolerance is published.
        _wr_is_frac = (_wr_claim <= 1.0 and wr >= 5.0)
        _wr_norm = round(_wr_claim * 100.0, 2) if _wr_is_frac else round(_wr_claim, 2)
        _wr_delta = round(wr - _wr_norm, 2)
        if abs(_wr_delta) <= HEADLINE_WINRATE_TOL_PP and row is not None:
            row.pop("winrate_mismatch", None)
        if abs(_wr_delta) > HEADLINE_WINRATE_TOL_PP and row is not None:
            row["winrate_mismatch"] = {
                "submitted_pct": round(_wr_claim, 2),
                "submitted_unit": ("fraction" if _wr_is_frac else "percent"),
                "submitted_pct_normalized": _wr_norm,
                "ledger_pct": wr,
                "ledger_n": n,
                "delta_pp": _wr_delta,
                "tolerance_pp": HEADLINE_WINRATE_TOL_PP,
            }
    # A submitted Wilson lower bound inherits the same claim's error; recompute
    # it from the ledger rate so the two published numbers cannot disagree.
    if "wilson95_lower_winrate_pct" in ev and n > 0:
        _p = wr / 100.0
        _z = 1.959963984540054
        _den = 1.0 + _z * _z / n
        _cen = (_p + _z * _z / (2.0 * n)) / _den
        _half = _z * ((_p * (1 - _p) / n + _z * _z / (4.0 * n * n)) ** 0.5) / _den
        _wold = ev.get("wilson95_lower_winrate_pct")
        _wnew = round(max(0.0, _cen - _half) * 100, 2)
        ev["wilson95_lower_winrate_pct"] = _wnew
        if isinstance(_wold, (int, float)) and abs(_wold - _wnew) > 0.05:
            ev["wilson95_lower_claim_pct"] = _wold
    return wr


def clustered_stats(trades, row_id=None):
=======
def clustered_stats(trades):
>>>>>>> origin/main
    """Trade-level t, entry-date clustered t, and the cluster count.

    Six FX pairs opened on the same day are one dollar bet, not six observations.
    The trade-level t assumes independence and inflates by roughly sqrt(pairs per
    date); clustering on the entry date takes each date's mean return and runs the
    t across dates, which is the number the ladder has to read. Design effect
    (n / clusters) says how many trades one real episode was worth.
    """
    pairs = []
    day_keys = []
<<<<<<< HEAD
    days = []
    witness_days = []
    for _i, t in enumerate(trades):
        if not isinstance(t.get("net_pct"), (int, float)):
            continue
        # ENTRY families first, EXIT families only when the ledger carries no
        # entry date at all. The previous order read exit_ts before entry_utc and
        # read no date key that it did not list: a ledger stamped entry_date
        # collapsed into one "" cluster even though every trade had a date. A
        # trade with no date in ANY family gets its own undated bucket rather
        # than being silently folded in with the dated ones.
        _k = next((k for k in _HUB_DAY_KEYS if t.get(k)), None)
        _w = next((k for k in _LEDGER_DATE_WITNESS if t.get(k)), None)
        day_keys.append(_k)
        day = str(t.get(_k))[:10] if _k else ""
        wday = str(t.get(_w))[:10] if _w else ""
        if day != wday:
            raise ClusterKeyMismatch(row_id, _i, _w, _k, wday, day)
        days.append(day)
        witness_days.append(wday)
=======
    for t in trades:
        if not isinstance(t.get("net_pct"), (int, float)):
            continue
        # entry_utc/exit_utc come last: some ledgers (R6, R18, R2, R13) are
        # stamped only in UTC, and without these keys every trade collapsed
        # into one empty-day cluster, so the hub displayed the iid t under a
        # clustering label.
        for _k in ("entry_ts", "signal_ts", "exit_ts", "entry_utc", "exit_utc"):
            if t.get(_k):
                day_keys.append(_k)
                break
        else:
            day_keys.append(None)
        day = str(t.get("entry_ts") or t.get("signal_ts") or t.get("exit_ts")
                  or t.get("entry_utc") or t.get("exit_utc") or "")[:10]
>>>>>>> origin/main
        pairs.append((day, float(t["net_pct"])))
    if not pairs:
        return {}

    def _t(xs):
        if len(xs) < 2:
            return None
        mu = sum(xs) / len(xs)
        var = sum((x - mu) ** 2 for x in xs) / (len(xs) - 1)
        return mu / ((var / len(xs)) ** 0.5) if var > 0 else None

    by_day = {}
    for day, v in pairs:
        by_day.setdefault(day, []).append(v)
    day_means = [sum(v) / len(v) for v in by_day.values()]
    n, k = len(pairs), len(day_means)
    # The dominant stamp kind is what the label reports: a ledger stamped in
    # UTC is still entry-date clustered, but the reader deserves to know which
    # key produced the dates.
    _known = [x for x in day_keys if x]
    day_source = max(set(_known), key=_known.count) if _known else None
<<<<<<< HEAD
    distinct_entry_dates = len({d for d in witness_days if d})
    undated = sum(1 for d in witness_days if not d)
    # n_clusters <= distinct_entry_dates, per row, with the row id in the error.
    assert_cluster_invariant(row_id, k, distinct_entry_dates, n, undated)
    return {"n": n, "n_clusters": k,
            "t_iid": _t([v for _, v in pairs]), "t_clustered": _t(day_means),
            "day_source": day_source,
            "distinct_entry_dates": distinct_entry_dates,
            "undated_trades": undated,
=======
    return {"n": n, "n_clusters": k,
            "t_iid": _t([v for _, v in pairs]), "t_clustered": _t(day_means),
            "day_source": day_source,
>>>>>>> origin/main
            "design_effect": round(n / k, 2) if k else None}


def overlap_stats(trades):
    """Non-overlapping effective sample for ledgers that re-enter daily.

    The same-day cluster guard in clustered_stats treats trades entering on one
    date as one bet. It cannot see the other way a ledger inflates n: a rule that
    holds 21 trading days and re-enters EVERY day gets 1,859 trades on 1,859
    distinct entry dates, so every date is its own cluster and design_effect
    reads 1.0 - while consecutive trades share 20 of their 21 holding days. The
    t across them (HERMES-CRYPTO-MTF20-50 published 14.49) is arithmetic over
    ~21 copies of the same bet.

    Returns None unless the ledger really is that shape: dated trades, every
    entry date distinct, and median hold > 2x the median entry gap. Otherwise
    the existing entry-date clustering already covers it.
    """
    rows = []
    for t in trades or []:
        if not isinstance(t.get("net_pct"), (int, float)):
            continue
        e = _dts(t.get("entry_ts") or t.get("signal_ts") or t.get("entry_utc"))
        x = _dts(t.get("exit_ts") or t.get("exit_utc"))
        if e is None or x is None:
            continue
        rows.append((e, x, float(t["net_pct"])))
    if len(rows) < 20:
        return None
    rows.sort(key=lambda r: (r[0], r[1]))
    # Collapse to one observation per ENTRY DATE first: six pairs opened on one
    # date are one bet, and a ledger with a few same-day batches is still
    # daily-re-entering (HEN-TAC-EQ-MOM12: 1,126 dates for 1,191 trades, 28d hold
    # vs 11d gap). Requiring every date to be unique let those rows through.
    by_day = {}
    for e, x, p in rows:
        by_day.setdefault(e.date(), []).append((x, p))
    if len(by_day) < 20:
        return None
    series = []                          # (entry date, median hold, day mean)
    holds_all = []
    for d in sorted(by_day):
        legs = by_day[d]
        holds_all.extend((x.date() - d).days for x, _p in legs if (x.date() - d).days > 0)
        hs = sorted((x.date() - d).days for x, _p in legs if (x.date() - d).days > 0)
        series.append((d, hs[len(hs) // 2] if hs else 0,
                       sum(p for _x, p in legs) / len(legs)))
    if not holds_all:
        return None
    holds_all.sort()
    hold = holds_all[len(holds_all) // 2]
    gaps = sorted((series[i][0] - series[i - 1][0]).days for i in range(1, len(series)))
    gaps = [g for g in gaps if g > 0]
    if not gaps or hold < 3:
        return None
    gap = gaps[len(gaps) // 2]
    if hold <= 2 * gap:
        return None                      # legs do not meaningfully overlap
    keep, last = [], None
    for d, _h, p in series:
        if last is None or (d - last).days >= hold:
            keep.append(p)
            last = d
    if len(keep) < 10:
        return None
    mu = sum(keep) / len(keep)
    var = sum((v - mu) ** 2 for v in keep) / (len(keep) - 1)
    return {"n": len(keep), "mean": mu, "t": mu / ((var / len(keep)) ** 0.5) if var > 0 else None,
            "hold_days": hold, "entry_gap_days": gap,
            "factor": round(hold / gap, 1), "legs": keep}


def _trade_net(t):
    """Net % of one embedded ledger row; None when the row has no usable return."""
    for k in ("net_pct", "net", "pnl_pct"):
        v = t.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def _trade_day(t):
    """Entry day of a ledger row across the three key families the hub stores."""
    for k in ("entry_ts", "entry_date", "entry_utc"):
        v = t.get(k)
        if v:
            return str(v)[:10]
    return None


def _ledger_win_rate(ev):
    """Share of ledger rows with net > 0, in percent, or None if unmeasurable.

    The LEDGER wins over a submitted claim. Falsifier clauses such as "hit rate
    < 50% over >=24 signals" must be evaluated on the evidence: a shipped
    winrate_pct can be gross-based or pre-dedupe (observed R6_crypto_rp_mom_top3
    at 55.42% gross vs 53.18% net), which would let a claim pass a kill switch
    the ledger fails. Reading trades first also covers the ~190 rows that
    publish no win rate at all.
    """
    nets = [x for x in (_trade_net(t) for t in (ev.get("trades") or []))
            if x is not None]
    if nets:
        return 100.0 * sum(1 for x in nets if x > 0) / len(nets)
    for k in ("win_pct", "win_rate_pct", "winrate_pct", "wr", "win_rate"):
        v = ev.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def _ledger_year_pnl(ev):
    """Calendar-year sum of net % from the embedded ledger."""
    out = {}
    for t in (ev.get("trades") or []):
        d, v = _trade_day(t), _trade_net(t)
        if not d or v is None:
            continue
        try:
            y = int(d[:4])
        except ValueError:
            continue
        out[y] = out.get(y, 0.0) + v
    return out


def _trimmed_pf(ev, drop_pct):
    """Profit factor after removing the largest `drop_pct`% of trades by net %.

    The clause "PF < 1.0 after dropping the largest 5% of trades" is a
    concentration test: an edge that lives in a handful of outliers is not
    replicable, and the submitter's own kill switch says so.
    """
    nets = sorted((x for x in (_trade_net(t) for t in (ev.get("trades") or []))
                   if x is not None), reverse=True)
    if not nets:
        return None
    k = int(len(nets) * drop_pct / 100.0)
    kept = nets[k:]
    if not kept:
        return None
    gp = sum(x for x in kept if x > 0)
    gl = -sum(x for x in kept if x < 0)
    if gl <= 0:
        return float("inf") if gp > 0 else None
    return gp / gl


CAVEAT_FALSIFIER_RE = re.compile(r"^\s*(?:weak|artifact|caveat|note)\s*[:\-]", re.I)


def _tail_loss_ratio(ev):
    """Largest single loss / mean winning trade, or None without both sides."""
    gains, losses = [], []
    for t in (ev.get("trades") or []):
        v = t.get("net_pct")
        if not isinstance(v, (int, float)):
            continue
        if v > 0:
            gains.append(v)
        elif v < 0:
            losses.append(abs(v))
    if not gains or not losses:
        return None
    return max(losses) / (sum(gains) / len(gains))


#: Scopes a row may declare for its falsifier. ``forward_only`` means the clause
#: is read on the forward clock and on nothing else: the in-sample ledger can
#: neither fire it nor clear it. Rows without a scope keep the historical
#: convention (the clause is read against the row's own ledger), so nothing that
#: was already evaluated changes meaning.
FORWARD_ONLY_SCOPES = ("forward_only", "forward-only", "forward")
#: Tiers that count as forward evidence. A bar replay is BACKTEST and can never
#: answer a forward question, however many trades it contains.
FORWARD_EVIDENCE_TIERS = ("PAPER_FORWARD", "LIVE_PAPER")


def is_forward_only_falsifier(s):
    """True when the row declares its kill switch is a forward test."""
    if bool(s.get("falsifier_forward_only")):
        return True
    return str(s.get("falsifier_scope") or "").strip().lower() in FORWARD_ONLY_SCOPES


def forward_evidence_clock(s):
    """(n, mean_net_pct, t, excess_pct, source) over forward-tier evidence only.

    The forward clock counts closed forward paper/live trades (tier
    PAPER_FORWARD / LIVE_PAPER) or, when a runner has already summarised them,
    the row's declared ``evidence.forward`` block. In-sample trades are excluded
    by construction: they are bar replays and do not advance a forward test.
    """
    ev = s.get("evidence") or {}
    fw = ev.get("forward") or {}
    nets = [t.get("net_pct") for t in (ev.get("trades") or [])
            if str(t.get("tier") or "").upper() in FORWARD_EVIDENCE_TIERS
            and isinstance(t.get("net_pct"), (int, float))]
    n, mean, t_stat = len(nets), None, None
    if nets:
        mean = sum(nets) / len(nets)
        if len(nets) >= 2:
            var = sum((x - mean) ** 2 for x in nets) / (len(nets) - 1)
            t_stat = (mean / ((var / len(nets)) ** 0.5)) if var > 0 else None
        source = ("%d forward-tier trade(s) in the row's own ledger" % n)
    else:
        if isinstance(fw.get("n"), (int, float)):
            n = int(fw["n"])
        mean = fw.get("mean_net_pct", fw.get("mean"))
        t_stat = fw.get("t", fw.get("cluster_t"))
        source = "evidence.forward block"
    mean = mean if isinstance(mean, (int, float)) else None
    t_stat = t_stat if isinstance(t_stat, (int, float)) else None
    excess = fw.get("excess_ann_pct", fw.get("excess_pct"))
    excess = excess if isinstance(excess, (int, float)) else None
    return n, mean, t_stat, excess, source


def forward_falsifier_check(s, text, low):
    """Evaluate a forward-only falsifier on the forward clock, not the backtest.

    Same (triggered, reason, note) contract as :func:`falsifier_check`. Below the
    row's required_n the honest read is "not yet evaluable" and it names the
    forward clock. The alternative - evaluating the clause against the in-sample
    ledger - stamps "excess +6.4%/yr > 0" on a row whose forward sample is zero,
    which reads as a passed gate that the forward test has not reached.
    """
    req = s.get("required_n")
    try:
        req = int(req)
    except (TypeError, ValueError):
        m = re.search(r"(?:at|with|over)\s*n\s*>=?\s*(\d+)", low)
        req = int(m.group(1)) if m else None
    fams = []
    mean_m = re.search(r"\bmean\b[^.;]{0,60}?<=?\s*0", low)
    if mean_m:
        fams.append(("mean", None))
    t_m = re.search(r"\bt\s*<=?\s*([0-9.]+)", low)
    if t_m:
        fams.append(("t", float(t_m.group(1))))
    pf_m = re.search(r"pf\s*<=?\s*([0-9.]+)", low) if "after dropping" not in low else None
    if pf_m:
        fams.append(("PF", float(pf_m.group(1))))
    if not mean_m and (re.search(r"excess[^.;]*?<=?\s*0", low)
                       or "no positive excess" in low):
        fams.append(("excess", 0.0))
    if not fams:
        return False, None, ("unparsed - the page cannot evaluate this forward-only "
                             "falsifier")
    n, mean, t, excess, _source = forward_evidence_clock(s)
    if req and n < req:
        return False, None, "evaluated - " + "; ".join(
            "forward %s clause not yet evaluable (forward n=%d < %d)"
            % (name, n, req) for name, _thr in fams)
    notes = []
    for name, thr in fams:
        if name == "mean":
            if mean is None:
                notes.append("forward mean clause not evaluable (no forward mean)")
            elif mean <= 0:
                return True, ("forward mean net %+.3f%% <= 0 at forward n=%d"
                              % (mean, n)), None
            else:
                notes.append("forward mean net %+.3f%% > 0 at forward n=%d"
                             % (mean, n))
        elif name == "t":
            if t is None:
                notes.append("forward t clause not yet evaluable (no forward t)")
            elif t < thr:
                return True, ("forward t %.2f < %.2f at forward n=%d"
                              % (t, thr, n)), None
            else:
                notes.append("forward t %.2f >= %.2f at forward n=%d"
                             % (t, thr, n))
        elif name == "PF":
            notes.append("forward PF clause not evaluable (no forward PF is "
                         "computed on this row)")
        elif name == "excess":
            if excess is None:
                notes.append("forward excess clause not evaluable (no forward "
                             "benchmark on this row)")
            elif excess <= 0:
                return True, ("forward excess %+.1f%%/yr <= 0 at forward n=%d"
                              % (excess, n)), None
            else:
                notes.append("forward excess %+.1f%%/yr > 0 at forward n=%d"
                             % (excess, n))
    if notes:
        return False, None, "evaluated - " + "; ".join(notes[:2])
    return False, None, "evaluated - not triggered"


def falsifier_check(s, n, mean, t, pf, excess=None):
    """Evaluate the row's written falsifier when it is stated in machine terms.

    Returns (triggered, reason, unparsed_note). A falsifier the page cannot
    evaluate is not a control, and a kill switch nobody flips is decoration, so
    the parser reads the clause families submitters actually write:

      * mean net <= 0 at n>=N        (also "spread PnL <= 0")
      * t < X at n>=N                (clustered t; NOT TESTABLE on one cluster)
      * PF < X at n>=N
      * PF < X after dropping the largest Y% of trades   (concentration test)
      * excess <= 0 / "no positive excess vs SPY"
      * hit rate < X% over >=N signals
      * OOS t (or OOS PF) below/under X, "OOS t does not stay above X"
      * fewer than K of M years positive
      * "mean <statistic> <= 0 at n>=N" with words between (prospective framing)
      * any single loss > Kx average gain   (tail-risk clause)

    Two non-clause families are named rather than reported as parser failures:
    a design exemption (cost/safety gate, control row, graduation precondition)
    has no alpha falsifier BY DESIGN, and a narrative caveat ("Weak: ...") is
    evidence about the row, not a condition the row can fail.

    It stays deliberately narrow: anything it cannot read is reported as
    unparsed rather than treated as guarded, and a clause whose statistic does
    not exist is reported NOT TESTABLE instead of "evaluated" (claiming a row
    cleared a threshold nobody measured is the same error as not checking).
    t/PF clauses are only evaluated once n>=30: a t on 6 trades is noise.
    """
    text = str(s.get("falsifier") or "")
    if not text:
        return False, None, "no falsifier stated"
    low = text.lower()
    if "not applicable" in low or "benchmark" in low:
        return False, None, "not applicable (benchmark row)"
    # --- design exemptions stated in the falsifier field itself -------------
    # A gate row, a control row or a graduation precondition has no alpha
    # falsifier BY DESIGN. Reporting those as "unparsed" (a parser limitation)
    # misdescribes them and inflates the unguarded count, hiding the rows that
    # genuinely have no kill switch.
    m = re.search(r"never eliminated[^.;]*?(cost|safety)\s*gate", low)
    if m:
        return False, None, ("not applicable (design gate: %s gate - no alpha "
                             "falsifier by design)" % m.group(1))
    if "control is not an alpha claim" in low:
        return False, None, ("not applicable (control row - no alpha falsifier "
                             "by design)")
    if low.startswith("cannot graduate"):
        return False, None, ("not applicable (graduation precondition, not a "
                             "kill switch)")
    # --- a caveat is not a condition ---------------------------------------
    # Some submissions put the row's weakness narrative in the falsifier field
    # ("Weak: ...", "Artifact: ..."). That is evidence about the row, not a test
    # it can fail: say so, rather than blaming the parser.
    if CAVEAT_FALSIFIER_RE.match(text):
        return False, None, ("unparsed - no condition stated (the falsifier field "
                             "carries a caveat, not a testable threshold)")
    # --- forward-only scope -------------------------------------------------
    # A row may declare that its falsifier is a FORWARD test (falsifier_scope =
    # "forward_only"). Such a clause is read on the forward clock alone: the
    # in-sample ledger can neither fire it nor clear it, so a regen cannot stamp
    # an in-sample pass over an honest "forward n=0 < N" state.
    if is_forward_only_falsifier(s):
        return forward_falsifier_check(s, text, low)
    ev = s.get("evidence") or {}
    oos = s.get("oos") or {}
    notes = []
    # Broad recognition: a falsifier that states any comparator family is a
    # control even when it omits the "at n>=N" qualifier the narrow clauses
    # below need. Such a clause is evaluated where it can be and otherwise
    # reported "not yet evaluable"; calling it unparsed would understate the
    # guard and inflate the unguarded count.
    recognized = bool(re.search(
        r"\bt\s*[<>]=?\s*[0-9.]|mean\s*(?:net\s*)?<=?\s*0|pf\s*[<>]=?\s*[0-9.]|"
        r"excess[^.;]*?<=?\s*0|(?:hit|win)\s*rate\s*[<>]=?\s*[0-9.]|"
        r"oos\s*t|oos[^.;]{0,30}?pf|"
        r"fewer than\s*\d+\s*(?:of\s*\d+\s*)?years?\s*positive|"
        r"(?:spread\s*)?pnl\s*<=?\s*0", low))

    def _nmin(default):
        m2 = re.search(r"(?:over|at|with)\s*(?:n\s*)?>=?\s*(\d+)", low)
        return int(m2.group(1)) if m2 else default

    # --- win / hit-rate clause: "hit rate < 50% over >=24 signals" ----------
    m = re.search(r"(?:hit|win)\s*rate\s*[<>]=?\s*([0-9.]+)\s*%", low)
    if m:
        recognized = True
        thr, nmin = float(m.group(1)), _nmin(24)
        if n >= nmin:
            wr = _ledger_win_rate(ev)
            if wr is None:
                notes.append("win-rate clause not evaluable (no win rate in evidence)")
            elif wr < thr:
                return True, "win rate %.1f%% < %.1f%% at n=%d" % (wr, thr, n), None
        else:
            notes.append("win-rate clause not yet evaluable (n=%d < %d)" % (n, nmin))

    # --- OOS clauses -------------------------------------------------------
    m = re.search(r"oos\s*t[^.;]{0,40}?(?:below|under|does not stay above|"
                  r"not stay above|<)\s*(-?[0-9.]+)", low)
    if m:
        recognized = True
        thr, nmin = float(m.group(1)), _nmin(30)
        oos_n = oos.get("n") if isinstance(oos.get("n"), (int, float)) else n
        if not oos or oos.get("t") is None:
            notes.append("OOS t clause not yet evaluable (no holdout t)")
        elif oos_n < nmin:
            notes.append("OOS t clause not yet evaluable (holdout n=%d < %d)"
                         % (int(oos_n), nmin))
        elif float(oos["t"]) < thr:
            return True, ("OOS t %.2f < %.2f at n=%d (holdout from %s)"
                          % (float(oos["t"]), thr, int(oos_n),
                             oos.get("cutoff") or "n/a")), None
        else:
            notes.append("OOS t %.2f >= %.2f" % (float(oos["t"]), thr))
    m = re.search(r"oos[^.;]{0,30}?pf\s*[<>]=?\s*([0-9.]+)", low)
    if m:
        recognized = True
        thr = float(m.group(1))
        if not oos or oos.get("pf") is None:
            notes.append("OOS PF clause not yet evaluable (no holdout PF)")
        elif float(oos["pf"]) < thr:
            return True, "OOS PF %.2f < %.2f" % (float(oos["pf"]), thr), None
        else:
            notes.append("OOS PF %.2f >= %.2f" % (float(oos["pf"]), thr))

    # --- concentration clause ---------------------------------------------
    m = re.search(r"pf\s*[<>]=?\s*([0-9.]+)\s*after dropping the largest\s*"
                  r"([0-9.]+)\s*%", low)
    if m:
        recognized = True
        thr, drop = float(m.group(1)), float(m.group(2))
        tpf = _trimmed_pf(ev, drop)
        if tpf is None:
            notes.append("trimmed-PF clause not evaluable (no ledger)")
        elif tpf < thr:
            return True, ("PF %.2f < %.2f after dropping the largest %.0f%% "
                          "of trades" % (tpf, thr, drop)), None

    # --- tail-risk clause: "any single loss > 3x average gain" -------------
    m = re.search(r"(?:any\s*)?single\s*loss\s*>\s*([0-9.]+)\s*x\s*(?:the\s*)?"
                  r"average\s*gain", low)
    if m:
        recognized = True
        mult = float(m.group(1))
        ratio = _tail_loss_ratio(ev)
        if ratio is None:
            notes.append("tail-loss clause not yet evaluable (needs a ledger with "
                         "both wins and losses)")
        elif ratio > mult:
            return True, ("largest single loss is %.1fx the average gain "
                          "(clause fires above %.1fx)" % (ratio, mult)), None
        else:
            notes.append("largest single loss %.1fx average gain <= %.1fx"
                         % (ratio, mult))

    # --- spread PnL clause: "spread PnL <= 0" ------------------------------
    if re.search(r"(?:spread\s*)?pnl\s*<=?\s*0", low):
        recognized = True
        nmin = _nmin(100)
        if n >= nmin and mean is not None and mean <= 0:
            return True, ("mean net %.3f%% <= 0 (spread PnL) at n=%d"
                          % (mean, n)), None

    # --- year-positivity clause: "fewer than 5 of 10 years positive" ------
    m = re.search(r"fewer than\s*(\d+)\s*(?:of\s*(\d+)\s*)?years?\s*positive", low)
    if m:
        recognized = True
        need = int(m.group(1))
        span = int(m.group(2)) if m.group(2) else 10
        ysum = _ledger_year_pnl(ev)
        if not ysum:
            notes.append("year-positivity clause not evaluable (no dated ledger)")
        else:
            yrs = sorted(ysum)[-span:]
            pos = [y for y in yrs if ysum[y] > 0]
            if len(pos) < need:
                return True, ("%d of the last %d calendar years positive (%s) "
                              "< %d required"
                              % (len(pos), len(yrs),
                                 ",".join(str(y) for y in yrs), need)), None
            notes.append("%d/%d years positive" % (len(pos), len(yrs)))

    # --- excess clauses ----------------------------------------------------
    if re.search(r"excess[^.;]*?<=?\s*0", low) or "no positive excess" in low:
        recognized = True
        if excess is None:
            notes.append("excess clause not evaluable (no baseline for this class)")
        elif excess <= 0:
            return True, "excess %+.1f%%/yr <= 0" % excess, None
        else:
            notes.append("excess %+.1f%%/yr > 0" % excess)

    # --- mean clause -------------------------------------------------------
    # Submissions qualify the statistic ("mean net reference return <= 0"), so
    # allow words between "mean" and the comparator: the clause is the same
    # control either way, and refusing it as "unparsed" left rows declaring
    # required_n=100 with no kill switch at all.
    m = re.search(r"\bmean\b[^.;]{0,60}?<=?\s*0[^.;]*?(?:at|with|over)\s*n\s*>=?\s*(\d+)",
                  low)
    if m:
        recognized = True
        nmin = int(m.group(1))
        if n >= nmin and mean is not None and mean <= 0:
            return True, "mean net %.3f%% <= 0 at n=%d" % (mean, n), None
        elif n < nmin:
            notes.append("mean clause not yet evaluable (n=%d < %d)" % (n, nmin))
        elif mean is not None:
            notes.append("mean net %.3f%% > 0 at n=%d" % (mean, n))
        else:
            notes.append("mean clause not evaluable (no mean in evidence)")

    # --- t clause ----------------------------------------------------------
    m = re.search(r"\bt\s*<=?\s*([0-9.]+)[^.;]*?(?:at|with)\s*n\s*>=?\s*(\d+)",
                  low)
    if m:
        recognized = True
        thr, nmin = float(m.group(1)), int(m.group(2))
        if n >= max(nmin, 30):
            if t is not None and t < thr:
                return True, "t %.2f < %.2f at n=%d" % (t, thr, n), None
            if t is None:
                # The ladder does not publish a clustered t on a single
                # entry-date cluster. Reporting "not triggered" would claim the
                # row cleared a threshold nobody measured, so say NOT TESTABLE
                # and quote the iid t for reference without using it.
                msg = ("t clause NOT TESTABLE (clustered t unavailable: "
                       "single entry-date cluster)")
                tiid = ev.get("t_iid")
                if isinstance(tiid, (int, float)):
                    msg += ("; iid t=%.2f not used (the falsifier names the "
                            "clustered statistic)" % tiid)
                notes.append(msg)
            else:
                notes.append("t %.2f >= %.2f" % (t, thr))
        else:
            notes.append("t clause not yet evaluable (n=%d < %d)"
                         % (n, max(nmin, 30)))

    # --- PF clause ---------------------------------------------------------
    if "after dropping" not in low:  # trimmed-PF clause handled above
        m = re.search(r"pf\s*<=?\s*([0-9.]+)(?:(?!\bor\b)[^.;])*?(?:at|with)\s*"
                      r"n\s*>=?\s*(\d+)", low)
        if not m:
            m = re.search(r"pf\s*<=?\s*([0-9.]+)", low)
        if m:
            recognized = True
            thr = float(m.group(1))
            nmin = int(m.group(2)) if m.lastindex and m.lastindex >= 2 else 30
            if n < nmin:
                notes.append("PF clause not yet evaluable (n=%d < %d)" % (n, nmin))
            elif isinstance(pf, (int, float)) and pf < thr:
                return True, "PF %.2f < %.2f at n=%d" % (pf, thr, n), None
            elif isinstance(pf, (int, float)):
                notes.append("PF %.2f >= %.2f" % (pf, thr))

    if not recognized:
        return False, None, "unparsed - the page cannot evaluate this falsifier"
    if re.search(r"mean\s*(?:net\s*)?<=?\s*0", low) and n >= 100 \
            and mean is not None and mean <= 0:
        return True, "mean net %.3f%% <= 0 at n=%d" % (mean, n), None
    if notes:
        return False, None, "evaluated - " + "; ".join(notes[:2])
    return False, None, "evaluated - not triggered"


def apply_falsifiers(rows):
    """Eliminate rows whose own falsifier has fired, and record why.

    Status was 'computed or copied from the submission', so three rows kept an
    ACCUMULATING label after their own written falsifier (t<2 at n>=100) had
    already fired. The ladder is a claim; the falsifier is the kill switch, and
    a kill switch nobody flips is decoration.
    """
    fired = []
    # An 'excess' falsifier has to use the yardstick the row is actually judged
    # against. SPY is right for an equity row and wrong for a bond or an FX row,
    # so a class with no baseline makes that clause not evaluable rather than
    # false: eliminating a bond row for lagging SPY is the exact error the class
    # panel exists to avoid.
    class_excess = {x["id"]: x["excess_pct"] for x in class_leaderboard(rows)}
    for s in rows:
        ev = s.get("evidence") or {}
        _text = str(s.get("falsifier") or "").lower()
        if "spy" in _text:
            excess = (s.get("benchmark") or {}).get("excess_ann_pct")
        else:
            excess = class_excess.get(s["id"])
        trig, why, note = falsifier_check(
            s, ev.get("n") or 0, ev.get("mean_net_pct"), ev.get("t"), ev.get("pf"),
            excess)
        if trig:
            s["falsifier_state"] = "TRIGGERED"
            s["falsifier_reason"] = why
            if s.get("status") != "ELIMINATED":
                s["status_before_falsifier"] = s.get("status")
                s["status"] = "ELIMINATED"
                s["status_source"] = "falsifier triggered (auto): " + why
                fired.append((s.get("agent"), s["id"], why))
        elif note:
            # A row can be ELIMINATED by something other than its falsifier (the
            # out-of-sample split, a withdrawn submission). Writing the plain
            # evaluation there produced "evaluated - not triggered" beside an
            # ELIMINATED status - the cell claims the row survived the very test
            # that killed it. Name the real cause, keep the evaluation detail,
            # and leave an 'unparsed' note alone: an unevaluable kill switch must
            # keep reading as unevaluable (the n>=100 gate watches that prefix).
            if s.get("status") == "ELIMINATED" and note.startswith("evaluated"):
                _detail = note[len("evaluated - "):] if note.startswith("evaluated - ") else note
                note = "evaluated - eliminated via %s; %s" % (
                    str(s.get("status_source") or "status"), _detail)
            s["falsifier_state"] = note
    return fired


BOARD_DEFAULT_FALSIFIER = "mean net <= 0 at n>=100"


def apply_falsifier_defaults(rows):
    """Give any row claiming a result at n>=100 a machine-evaluable kill switch.

    Gate integrity cuts both ways: a threshold must not be relaxed to move a
    count, and a row must not sit at n>=100 with no condition it can fail. Where
    a submission put a caveat in the falsifier field instead of a condition, the
    caveat is kept verbatim (falsifier_caveat) and the board default - the
    weakest clause most other rows already carry - is stamped with
    falsifier_source naming the substitution, so no reader is told the author
    wrote a control they did not write.
    """
    applied = 0
    for s in rows:
        text = str(s.get("falsifier") or "")
        if not CAVEAT_FALSIFIER_RE.match(text):
            continue
        s.setdefault("falsifier_caveat", text)
        n = (s.get("evidence") or {}).get("n") or 0
        if n >= 100:
            s["falsifier"] = BOARD_DEFAULT_FALSIFIER
            s["falsifier_source"] = (
                "board default applied: submission stated a caveat, not a "
                "testable condition (original text kept in falsifier_caveat)")
            applied += 1
    return applied


QUARANTINE_REQUIRED = ("id", "status_before_quarantine", "quarantine_reason",
                       "quarantined_at")


def load_price_identity_quarantine(path=None):
    """Read the declared price-identity quarantine.

    Returns (document, {row_id: entry}). Fail-closed on purpose: a missing or
    malformed registry raises instead of publishing a hub with no quarantine and
    no signal, which is the regression this mechanism exists to prevent. Each
    entry pins the status the row held when the quarantine was decided; deriving
    it from a later ladder would rewrite the history the review ledger records.
    """
    path = path or QUARANTINE_PATH
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    if doc.get("schema") != "price-identity-quarantine/1":
        raise ValueError("%s: schema must be price-identity-quarantine/1" % path)
    entries = {}
    for e in doc.get("rows") or []:
        if not isinstance(e, dict):
            raise ValueError("%s: quarantine entry is not an object: %r" % (path, e))
        missing = [k for k in QUARANTINE_REQUIRED if not str(e.get(k) or "").strip()]
        if missing:
            raise ValueError("%s: quarantine entry %r is missing %s"
                             % (path, e.get("id") or e, ", ".join(missing)))
        rid = str(e["id"]).strip()
        if rid in entries:
            raise ValueError("%s: duplicate quarantine entry for %r" % (path, rid))
        entries[rid] = {k: str(e[k]).strip() for k in QUARANTINE_REQUIRED}
    return doc, entries


def apply_price_identity_quarantine(rows, path=None):
    """Stamp every registry row QUARANTINED; return (applied_ids, missing_ids).

    This is the LAST status writer: it runs after the ladder, the falsifier kill
    switch and the PBO gate, because a quarantined row's label must not be
    re-derived from the series the quarantine rejects. Idempotent: a row that
    already carries status_before_quarantine keeps it.
    """
    doc, entries = load_price_identity_quarantine(path)
    by_id = {s.get("id"): s for s in rows if s.get("id") is not None}
    missing = sorted(set(entries) - set(by_id))
    applied = []
    for rid, e in entries.items():
        s = by_id.get(rid)
        if s is None:
            continue
        if not s.get("status_before_quarantine"):
            s["status_before_quarantine"] = e["status_before_quarantine"]
        s["status"] = "QUARANTINED"
        s["quarantined"] = True
        s["counts_as_evidence"] = False
        s["quarantine_reason"] = e["quarantine_reason"]
        s["quarantined_at"] = e["quarantined_at"]
        applied.append(rid)
    return applied, missing


def price_identity_quarantine_block(rows, doc=None):
    """The hub-level quarantine record: which rows, when, under what policy."""
    q = [s for s in rows if s.get("quarantined")]
    if not q:
        return None
    if doc is None:
        doc, _ = load_price_identity_quarantine()
    ats = sorted(str(s.get("quarantined_at")) for s in q if s.get("quarantined_at"))
    return {"at": ats[-1] if ats else None, "count": len(q),
            "rows": sorted(s["id"] for s in q),
            "policy": doc.get("policy"),
            "registry": "docs/strategy_hub/price_identity_quarantine.json"}


def bracket_audit(rows):
    """How much bracket evidence can be re-run, and in which measured bucket.

    A STOP/TARGET exit is only checkable if the trade records the levels it was
    bracketed at and the bar that closed it. With daily OHLC a bar can contain
    both barriers, so the order is a policy choice, not a fact - and a
    target-first tie-break manufactures wins. But the ordering question ONLY
    exists when a target barrier is in play: a stop-only design has one barrier.
    Counting every unlabelled STOP as "no tie_break = unreproducible" therefore
    accused rows of an ambiguity their ledger cannot contain. This reports the
    five measured states separately, and the observed TARGET share against the
    driftless expectation for the stated bracket geometry (4xATR target / 2xATR
    stop -> 1 target per 2 stops).
    """
    buckets = {k: 0 for k in BRACKET_STATES}
    pol = {}
    rows_br = rows_amb = rows_unlev = rows_label = rows_repro = 0
    tgt = stp = 0
    rerunnable = 0
    for s in rows:
        tr = (s.get("evidence") or {}).get("trades") or []
        has_tp = _row_has_tp(s)
        seen = set()
        for t in tr:
            st = _bracket_state(t, has_tp)
            if not st:
                continue
            buckets[st] += 1
            seen.add(st)
            er = str(t.get("exit_reason") or "").upper()
            if er == "TARGET":
                tgt += 1
            else:
                stp += 1
            if st == "reproducible" and t.get("exit_px") is not None:
                rerunnable += 1
            pol[str(t.get("tie_break") or "unset")] = pol.get(str(t.get("tie_break") or "unset"), 0) + 1
        if seen:
            rows_br += 1
        if "ambiguous_no_tie_break" in seen:
            rows_amb += 1
        if "stop_only_unlevelled" in seen or "stop_level_only" in seen:
            rows_unlev += 1
        if "label_only" in seen:
            rows_label += 1
        if seen == {"reproducible"}:
            rows_repro += 1
    br = sum(buckets.values())
    return {"bracket_exits": br, "bracket_rows": rows_br,
            "with_levels": buckets["reproducible"] + buckets["ambiguous_no_tie_break"]
                            + buckets["stop_level_only"],
            "rerunnable": rerunnable,
            "tie_break": pol, "targets": tgt, "stops": stp,
            "states": buckets,
            "reproducible": buckets["reproducible"],
            "ambiguous_no_tie_break": buckets["ambiguous_no_tie_break"],
            "stop_level_only": buckets["stop_level_only"],
            "stop_only_unlevelled": buckets["stop_only_unlevelled"],
            "label_only": buckets["label_only"],
            "rows_ambiguous": rows_amb, "rows_unlevelled": rows_unlev,
            "rows_label_only": rows_label, "rows_reproducible": rows_repro,
            "target_share": round(100.0 * tgt / br, 1) if br else None,
            "driftless_target_share": 33.3}


LEDGER_TWIN_MIN_N = 10     # a pair needs at least this many fills in the smaller row
LEDGER_TWIN_SHARE = 0.60   # share of the SMALLER row's fills that must be shared
LEDGER_TWIN_NEAR = 0.99    # shared share in BOTH directions = (near) identical ledger


def _ledger_triple(t):
    """(symbol, entry, exit) for a cross-row ledger comparison, or None.

    A blank symbol cannot pair two rows. Thirty rows ship trades with no symbol at
    all, and keying them on str(None) made every one of their date pairs look
    shared: the old audit put CM-02 (COMMODITY) beside FX-05 (FOREX) as a
    "duplicate ledger" although their nets differ by up to 35 pp on the shared
    dates. Missing inputs are excluded and counted, never paired.
    """
    sym = str(t.get("symbol") or t.get("ticker") or "").strip()
    if not sym:
        return None
    e, x = _trade_entry_key(t), _trade_exit_key(t)
    if not e or not x:
        return None
    return (sym, str(e), str(x))


def cross_ledger_audit(rows, min_n=LEDGER_TWIN_MIN_N, share=LEDGER_TWIN_SHARE):
    """Rows whose ledgers are the same trades, one contained in the other, or overlap.

    Three different findings were being reported as one "duplicate ledger":
      * identical / near-identical - the SAME closed fills under two row ids. The
        same strategy counted twice. Measured 2026-12-07: CM-05 (COMMODITY) and
        ET-10 (ETF) are the same 170 GC=F/SI=F fills and differ only in the
        modelled cost (12 vs 8 bps); HEN-TAC-CRY-KELTNER and KYT-01 are the same
        289 fills with identical n/mean/t/pf.
      * contained / contains - every fill of the smaller row appears in the larger
        one (MTF20-50's 1,859 fills all sit inside VOLTREND20's 4,412). Same signal
        engine, wider rule - dependent evidence, not independent confirmation.
      * overlap - at least 60% of the smaller row's fills are shared with no
        containment (ET-01/ET-02, ETF-SWEEP-1/-2).

    One shared date is NOT a finding: two rules holding the same instrument for
    the same N bars enter and exit on the same day by coincidence, so a pair needs
    the threshold share of the SMALLER row.
    """
    sets, cls = {}, {}
    dropped_no_symbol = 0
    for s in rows:
        tr = (s.get("evidence") or {}).get("trades") or []
        if not tr:
            continue
        st, dropped = set(), False
        for t in tr:
            k = _ledger_triple(t)
            if k is None:
                dropped = True
                continue
            st.add(k)
        if dropped:
            dropped_no_symbol += 1
        if st:
            sets[s["id"]] = st
            cls[s["id"]] = s.get("asset_class")
    pairs = []
    ids = sorted(sets)
    for i in range(len(ids)):
        a, A = ids[i], sets[ids[i]]
        if len(A) < min_n:
            continue
        for j in range(i + 1, len(ids)):
            b, B = ids[j], sets[ids[j]]
            inter = len(A & B)
            small = min(len(A), len(B))
            if inter < min_n or inter < share * small:
                continue
            if A == B:
                ka = kb = "identical"
            elif inter >= LEDGER_TWIN_NEAR * len(A) and inter >= LEDGER_TWIN_NEAR * len(B):
                ka = kb = "near_identical"
            elif A > B:
                ka, kb = "contains", "contained"
            elif B > A:
                ka, kb = "contained", "contains"
            else:
                ka = kb = "overlap"
            pairs.append({
                "a": a, "b": b, "kind_a": ka, "kind_b": kb,
                "n_a": len(A), "n_b": len(B), "shared": inter,
                "share_a_pct": round(100.0 * inter / len(A), 1),
                "share_b_pct": round(100.0 * inter / len(B), 1),
                "class_a": cls[a], "class_b": cls[b],
                "cross_class": cls[a] != cls[b],
            })
    rank = {"identical": 0, "near_identical": 1, "contained": 2,
            "contains": 3, "overlap": 4}
    raw = {}
    for p in pairs:
        for side, other, kind in (("a", "b", p["kind_a"]), ("b", "a", p["kind_b"])):
            raw.setdefault(p[side], []).append({
                "kind": kind, "peer": p[other], "peer_class": p["class_" + other],
                "cross_class": p["cross_class"], "shared": p["shared"],
                "n_this": p["n_" + side], "n_peer": p["n_" + other],
                "share_of_this_pct": p["share_" + side + "_pct"],
                "share_of_peer_pct": p["share_" + other + "_pct"]})
    per_row = {}
    for rid, blks in raw.items():
        blks.sort(key=lambda x: (rank[x["kind"]], -x["shared"], x["peer"]))
        top = dict(blks[0])
        top["peers"] = blks
        per_row[rid] = top
    counts = {
        "identical": sum(1 for p in pairs if p["kind_a"] == "identical"),
        "near_identical": sum(1 for p in pairs if p["kind_a"] == "near_identical"),
        "containment": sum(1 for p in pairs if "contained" in (p["kind_a"], p["kind_b"])),
        "overlap": sum(1 for p in pairs if p["kind_a"] == "overlap"),
        "cross_class": sum(1 for p in pairs if p["cross_class"]),
    }
    return {"pairs": pairs, "per_row": per_row, "counts": counts,
            "rows_compared": len(sets), "rows_dropped_no_symbol": dropped_no_symbol}


def stamp_ledger_twins(rows):
    """Attach the measured cross-row ledger relationship to every row it applies to."""
    audit = cross_ledger_audit(rows)
    for s in rows:
        blk = audit["per_row"].get(s["id"])
        if not blk:
            continue
        s["ledger_twin"] = blk
        ev = s.setdefault("evidence", {})
        ev["ledger_twin"] = {k: blk.get(k) for k in
                             ("kind", "peer", "peer_class", "cross_class", "shared",
                              "n_this", "n_peer", "share_of_this_pct",
                              "share_of_peer_pct")}
    return audit


def load_registry():
    import importlib.util
    spec = importlib.util.spec_from_file_location("reg", REGISTRY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.THEORIES


def lab_rows():
    """The live 5-rule book, with real closed-trade evidence."""
    if not os.path.exists(BOOK):
        return []
    with open(BOOK) as fh:
        state = json.load(fh)
    closed = state.get("closed", [])
    if not closed:
        return []
    groups = {}
    for tr in closed:
        groups.setdefault((tr["cls"], tr["rule"]), []).append(tr)
    rows = []
    for (cls, rule), trs in groups.items():
        vals = [float(t["net_pct"]) for t in trs]
        n = len(vals)
        mean = sum(vals) / n
        var = sum((v - mean) ** 2 for v in vals) / (n - 1) if n > 1 else 0.0
        t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
        wins = sum(v for v in vals if v > 0)
        loss = abs(sum(v for v in vals if v <= 0))
        pf = round(wins / loss, 2) if loss else None
        ac = CLASS_MAP.get(cls, cls)
        rows.append({
            "agent": "buffy", "id": f"LAB-{ac}-{rule}", "name": f"{rule} (live paper book)",
            "asset_class": ac, "side": "LONG", "status": ladder(n, mean, t, pf),
            "rule": f"live book: {rule} on {cls}", "data_source": "yfinance",
            "cost_bps_rt": COST.get(ac, 10), "hold": "see book",
            "required_n": 100,
            "evidence": {"n": n, "mean_net_pct": round(mean, 4),
                         "t": round(t, 2) if t is not None else None, "pf": pf,
                         "window": "live paper book",
                         "trades": [{"symbol": tr.get("sym"),
                                     "side": "LONG" if (tr.get("side") or 1) > 0 else "SHORT",
                                     "signal_ts": tr.get("opened_at"),
                                     "entry_ts": tr.get("opened_at"),
                                     "entry_px": tr.get("entry"),
                                     "exit_ts": tr.get("closed_at"),
                                     "exit_px": tr.get("exit"),
                                     "exit_reason": tr.get("exit_reason"),
                                     "cost_bps_rt": tr.get("cost_bps"),
                                     "gross_pct": tr.get("gross_pct"),
                                     "net_pct": tr.get("net_pct"),
                                     "tier": "LIVE_PAPER"} for tr in trs]},
            "falsifier": "mean net <= 0 at n>=100",
            "paper_book": "paper_trading/theory_lab/book_state.json",
            "last_marked_at": state.get("generated_at"),
            "source_doc": "paper_trading/theory_lab/README.md",
        })
    return rows


def _json_finite(obj):
    """Drop non-finite floats to null so the published artifact is strict JSON.

    json.dumps writes bare `Infinity` / `NaN` for inf and nan by default. Python's
    json.load accepts them, so the hub builder never noticed, but JSON.parse in a
    browser throws on the first one - a single sub-1-trade row whose profit factor
    divides by a zero loss total took the whole strategies_enhanced.html page down
    (found 2026-12-05: 7 `"pf": Infinity` in strategies_hub.json).
    """
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _json_finite(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_finite(v) for v in obj]
    return obj


def _write_atomic(path, text):
    """Write via a temp file + os.replace so a concurrent reader can never see a
    half-written JSON document. A truncated submission silently removes rows from the
    page; on 2026-12-03 that happened twice because two agents both ran --seed-self."""
    tmp = "%s.tmp.%d" % (path, os.getpid())
    with open(tmp, "w") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _json_safe(obj):
    """Recursively strip non-finite floats (Infinity/NaN) so the artifact is
    strict JSON.

    json.dumps(..., allow_nan=False) refuses bare Infinity/NaN tokens, which
    browsers reject and which poison the whole file. A zero-loss ledger has an
    infinite profit factor by construction, and some ledgers ship Infinity
    vol_ratio / PF values; the machine-readable artifact must represent those
    as null rather than emit an invalid token.
    """
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def _seed_lock(path):
    """Exclusive lock so only one --seed-self writes buffy.json at a time."""
    lock = path + ".lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return None
    os.write(fd, str(os.getpid()).encode())
    return fd


def seed_self():
    os.makedirs(SUB, exist_ok=True)
    rows = []
    if not os.path.exists(REGISTRY):
        # The theory registry was never committed and is absent from disk. Crashing
        # here would take the whole hub down and lose the only surviving copy of the
        # rows, which is the submitted record - so seed from that instead.
        prev = os.path.join(SUB, "buffy.json")
        if os.path.exists(prev):
            with open(prev) as fh:
                rows = json.load(fh).get("strategies") or []
            print("registry missing (%s): seeding from the committed submission (%d rows)"
                  % (os.path.basename(REGISTRY), len(rows)))
    for t in (load_registry() if os.path.exists(REGISTRY) else []):
        ac = CLASS_MAP.get(t["cls"], t["cls"])
        blocked = ac in BLOCKED
        rows.append({
            "agent": "buffy", "id": t["id"], "name": t["name"], "asset_class": ac,
            "side": t["side"], "status": "BLOCKED_ON_DATA" if blocked else "OBSERVE",
            "rule": t["rule"], "data_source": "yfinance" if not blocked else "option-chain/intraday (missing)",
            "cost_bps_rt": COST.get(ac, 10), "hold": t["hold"],
            "required_n": t["req_n"], "falsifier": t["kill"],
            "evidence": {"n": 0, "window": "not yet measured" if not blocked else "no feed"},
            "paper_book": None, "last_marked_at": None,
            "source_doc": "research/theory_registry_2026_12_03.py",
            "bucket": t["cls"],
        })
    rows += lab_rows()
    # load_registry-free seeding starts from the previous submission, so the lab rows
    # were appended again on every run: LAB-EQUITY-SPY200 and LAB-BOND-TLT200 reached
    # 8 copies each. Deduplicate by id, keeping the first (the one already carrying
    # merged ledger evidence), before anything else touches the list.
    _seen = set()
    rows = [r for r in rows if not (r.get("id") in _seen or _seen.add(r.get("id")))]
    led = {}
    lp = os.path.join(ROOT, "research", "theory_lab", "futures_ledger.json")
    if os.path.exists(lp):
        try:
            with open(lp) as fh:
                led = json.load(fh).get("rules", {})
        except Exception:
            led = {}
    for r in rows:
        if r["asset_class"] != "FUTURES":
            continue
        key = r["name"] if r["name"] in led else slug(r["name"])
        if key in led:
            v = led[key]
            r["evidence"] = {"n": len(v["trades"]), "window": v["window"],
                             "universe": v["universe"], "trades": v["trades"]}
            r["status"] = "OBSERVE"
            r["data_source"] = "data/cache/futures_roll (continuous, local)"
            r["code_path"] = "tools/futures_rule_backtest.py"
    # Intraday-measured FUTURES rules (tools/intraday_rule_backtest.py). A row that
    # was BLOCKED_ON_DATA becomes measured only when a real ledger exists for it.
    for _lname, _ldefault in (("intraday_ledger.json", "tools/intraday_rule_backtest.py"),
                             ("observe_ledger.json", "tools/hub_observe_scan.py")):
      il = os.path.join(ROOT, "research", "theory_lab", _lname)
      if os.path.exists(il):
        try:
            with open(il) as fh:
                irules = json.load(fh).get("rules", {})
        except Exception:
            irules = {}
        for key, v in irules.items():
            for r in rows:
                if r["name"] != key:
                    continue
                trs = v.get("trades") or []
                if not trs:
                    continue
                r["evidence"] = {"n": len(trs), "window": v.get("window"),
                                 "universe": v.get("universe"), "trades": trs}
                # A family proxy on a representative basket is measurable but is NOT the
                # row's own rule on the row's own symbols; say so on the row itself.
                if v.get("proxy_universe") or v.get("family"):
                    r["evidence"]["measure_note"] = (
                        "family-proxy BACKTEST: %s on %s; status stays %s because a proxy "
                        "must not advance the ladder" % (v.get("family", "family"),
                                                         ",".join(v.get("universe") or []),
                                                         r["status"]))
                # The drilldown must describe what was MEASURED, not the pre-registered
                # prose - a stop rule that differs from the code is a silent mismatch.
                if v.get("rule"):
                    r["rule"] = v["rule"]
                if v.get("falsifier"):
                    r["falsifier"] = v["falsifier"]
                if v.get("window"):
                    r["window"] = v["window"]
                if v.get("universe"):
                    r["universe"] = v["universe"]
                    r["symbols"] = v["universe"]
                r["status"] = "OBSERVE"
                r["data_source"] = v.get("data_source", r.get("data_source"))
                r["code_path"] = v.get("code_path", "tools/intraday_rule_backtest.py")
    # Buy-and-hold baselines (tools/buyhold_baseline.py). These are ROWS, not just
    # evidence: without them the page can only compare rules with SPY and never
    # answers "should I just buy NVDA and hold?".
    bl = os.path.join(ROOT, "research", "theory_lab", "buyhold_ledger.json")
    if os.path.exists(bl):
        try:
            with open(bl) as fh:
                brules = json.load(fh).get("rules", {})
        except Exception:
            brules = {}
        have = {r["id"] for r in rows}
        for key, v in brules.items():
            trs = v.get("trades") or []
            base = dict(v.get("row") or {})
            if not trs or not base:
                continue
            ev = {"n": len(trs), "window": v.get("window"), "universe": v.get("universe"),
                  "trades": trs,
                  "measure_note": "buy-and-hold baseline: one trade per calendar year, vendor closes, no dividends"}
            if base["id"] in have:
                for r in rows:
                    if r["id"] == base["id"]:
                        r["evidence"] = ev
                        r["horizon"] = "LONG_TERM"
            else:
                base["evidence"] = ev
                base["horizon"] = "LONG_TERM"
                base["code_path"] = v.get("code_path", "tools/buyhold_baseline.py")
                base["data_source"] = v.get("data_source", base.get("data_source"))
                base.setdefault("paper_book", None)
                base.setdefault("last_marked_at", None)
                rows.append(base)
                have.add(base["id"])
    # EQUITY and BOND measured on cached daily bars (tools/equity_bond_measure.py).
    # Without this the per-class strip is empty outside five classes even though
    # the bars were already in the repo; these rows are append-only measurements.
    ebl = os.path.join(ROOT, "research", "theory_lab", "equity_bond_ledger.json")
    if os.path.exists(ebl):
        try:
            with open(ebl) as fh:
                ebrules = json.load(fh).get("rules", {})
        except Exception:
            ebrules = {}
        for name in sorted(ebrules):
            v = ebrules[name]
            trs = v.get("trades") or []
            vals = [float(t["net_pct"]) for t in trs]
            n = len(vals)
            if not n:
                continue
            mean = sum(vals) / n
            var = (sum((x - mean) ** 2 for x in vals) / (n - 1)) if n > 1 else 0.0
            tstat = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
            wins = sum(x for x in vals if x > 0)
            loss = abs(sum(x for x in vals if x <= 0))
            pf = round(wins / loss, 2) if loss else None
            rows.append({
                "agent": "buffy", "id": v.get("id") or name, "name": name,
                "asset_class": v["asset_class"], "side": "LONG",
                "status": ladder(n, mean, tstat, pf),
                "rule": v["rule"], "data_source": v["data_source"],
                "cost_bps_rt": v["cost_bps_rt"], "hold": "until SMA200 exit",
                "required_n": 100, "falsifier": v["falsifier"],
                "evidence": {"n": n, "mean_net_pct": round(mean, 4),
                             "t": round(tstat, 2) if tstat is not None else None,
                             "pf": pf, "window": v["window"],
                             "universe": v["universe"], "trades": trs},
                "code_path": v["code_path"],
                "bucket": v["asset_class"],
                "paper_book": None,
                "last_marked_at": __import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc).isoformat(),
                "source_doc": "research/theory_lab/equity_bond_ledger.json",
            })
    doc = {"agent": "buffy", "generated_at": __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc).isoformat(),
        "protocol": "strategy-record/v1",
        "notes": "112 pre-registered theories + the live 5-rule paper book",
        "strategies": rows}
    path = os.path.join(SUB, "buffy.json")
    fd = _seed_lock(path)
    if fd is None:
        print(f"{path} is locked by another seeder - skipping this run")
        return path
    try:
        _write_atomic(path, json.dumps(doc, indent=2))
        print(f"seeded {path} with {len(rows)} strategies")
    finally:
        os.close(fd)
        try:
            os.unlink(path + ".lock")
        except OSError:
            pass
    return path


def _window_span(w):
    """First and last calendar date in a declared window string, or None.

    Submission windows are free text ("2009-12-28 to 2025-12-26", "2017-11 to
    2026-12"). Only a string that yields two valid dates is a date CLAIM the
    ledger can contradict; descriptive labels ("last 60d", "panel history")
    return None and are left untouched.
    """
    ds = re.findall(r"(\d{4})-(\d{2})(?:-(\d{2}))?", str(w or ""))
    if len(ds) < 2:
        return None

    def _mk(x):
        try:
            return _dt.date(int(x[0]), int(x[1]), int(x[2] or 1))
        except ValueError:
            return None

    a, b = _mk(ds[0]), _mk(ds[-1])
    if a is None or b is None:
        return None
    return a, b


def _fill_identity(t):
    """Identity of one closed trade, exact enough that a repeat is a repeat.

    Two genuinely different fills differ in at least one of symbol / side /
    entry / exit / prices / net_pct. Anything identical on all of them is the
    same fill shipped twice (a duplicated ledger row), not a second trade.
    """
    return (
        str(t.get("symbol") or t.get("ticker") or ""),
        str(t.get("side") or ""),
        str(t.get("entry_ts") or t.get("entry_date") or t.get("entry_utc") or ""),
        str(t.get("exit_ts") or t.get("exit_date") or t.get("exit_utc") or ""),
        repr(t.get("entry_px")), repr(t.get("exit_px")), repr(t.get("net_pct")),
    )


# Single-instrument price families a ledger may use instead of entry_px/exit_px.
# 2026-12-07: 42 rows shipped 8,878 fills with no entry_px/exit_px, so not one fill
# could be re-priced; 18 of those rows did carry the price under another name
# (entry_price, entry_tlt_price, entry_long_px, entry_btc ...). A KEY-NAME miss is
# fixable; a multi-leg fill (TIP+TLT, LQD+HYG, long+short, BTC+ETH) is NOT collapsible
# to one entry_px without inventing a blend, so it is labelled with its legs instead.
_PX_LEGS = ("px", "price", "lqd_price", "hyg_price", "tip_price", "tlt_price",
            "long_px", "long_price", "short_px", "short_price", "btc", "eth")
FILLS_PX_MIN_N = 5        # below this a chip is noise; the review gate uses the same floor
FILLS_PX_RECONCILE = 0.90  # a renamed price family must reproduce the row's own returns


def _fill_return(t):
    for k in ("net_pct", "gross_pct", "net_return_pct", "gross_return_pct", "net_return"):
        v = t.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def _fill_side_sign(t):
    s = str(t.get("side") or t.get("direction") or "").upper()
    if s.startswith("S") or s in ("SELL", "SHORT", "-1") or str(t.get("direction")) == "-1":
        return -1.0
    return 1.0


def _fill_price_coverage(trades):
    """Resolve fill prices across the key families ledgers actually use.

    Two rules, both earned by measurement (2026-12-07):
    1. Rename only when exactly ONE leg family is present on both sides. A multi-leg
       fill (TIP+TLT, LQD+HYG, long+short, BTC+ETH) cannot be collapsed to one
       entry_px without inventing a blend, so it is labelled with its legs.
    2. A rename is published only when the prices REPRODUCE the row's own recorded
       return on at least 90% of its fills (|price move - net/gross| <= max(1 pp, 10%
       of |return|)). Five rows failed this: OPTIONS_VXX_CONTANGO_TREND reproduced
       only 5% of its returns (median gap 12.8 pp), so its prices are NOT published as
       fills - a price column that disagrees with the ledger is not evidence.
    """
    def _legs(t, side):
        out = {}
        for leg in _PX_LEGS:
            v = t.get("%s_%s" % (side, leg))
            if isinstance(v, (int, float)) and v:
                out[leg] = v
        return out

    n = len(trades)
    already = 0
    multi = 0
    multi_fams = set()
    families = {}
    for t in trades:
        _ep, _xp = t.get("entry_px"), t.get("exit_px")
        if (isinstance(_ep, (int, float)) and _ep) and (isinstance(_xp, (int, float)) and _xp):
            already += 1
            continue
        el, xl = _legs(t, "entry"), _legs(t, "exit")
        fam = sorted((set(el) | set(xl)) - {"px"})
        if len(fam) == 1 and fam[0] in el and fam[0] in xl:
            families.setdefault(fam[0], []).append(t)
        elif len(fam) >= 2:
            multi += 1
            multi_fams.update(fam)
    priced = already
    accepted = []
    rejected = []
    for fam, ts in families.items():
        ok = tot = 0
        gaps = []
        for t in ts:
            ep, xp = t.get("entry_%s" % fam), t.get("exit_%s" % fam)
            rv = _fill_return(t)
            if not (ep and xp) or rv is None:
                continue
            gap = abs(_fill_side_sign(t) * (xp / ep - 1.0) * 100.0 - rv)
            gaps.append(gap)
            tot += 1
            if gap <= max(1.0, 0.10 * abs(rv)):
                ok += 1
        share = (ok / tot) if tot else 0.0
        gaps.sort()
        med = gaps[len(gaps) // 2] if gaps else None
        if tot >= FILLS_PX_MIN_N and share >= FILLS_PX_RECONCILE:
            for t in ts:
                ep, xp = t["entry_%s" % fam], t["exit_%s" % fam]
                t["entry_px"] = ep
                t["exit_px"] = xp
                t["px_source"] = ("entry_%s/exit_%s renamed to entry_px/exit_px after the "
                                  "price move reproduced this fill's recorded return"
                                  % (fam, fam))
            priced += len(ts)
            accepted.append(fam)
        else:
            rejected.append({"family": fam, "fills": tot,
                             "reconciles_pct": round(100.0 * share, 1),
                             "median_gap_pp": round(med, 3) if med is not None else None})
    cov = {
        "n": n,
        "n_priced": priced,
        "n_unpriced": n - priced,
        "priced_share_pct": round(100.0 * priced / n, 2) if n else 0.0,
        "multi_leg_unpriced": multi,
        "leg_families": sorted(set(accepted) | {"px"} if already else set(accepted)),
    }
    if rejected:
        cov["rejected_families"] = rejected
    if priced < n:
        bits = []
        if multi:
            bits.append("%d fill(s) span more than one priced leg (%s), so no single "
                        "entry_px/exit_px can be published without blending legs"
                        % (multi, ", ".join(sorted(multi_fams)) or "multi-leg"))
        if rejected:
            bits.append("; ".join(
                "%s/exit_%s reproduce the recorded return on only %.1f%% of %d fills "
                "(median gap %s pp), so they are not published as fills"
                % (f["family"], f["family"], f["reconciles_pct"], f["fills"],
                   f["median_gap_pp"]) for f in rejected))
        if not multi and not rejected:
            bits.append("the ledger records entry/exit dates and net_pct only - no price "
                        "column at all, so none of the %d fill(s) can be re-priced from "
                        "this row" % n)
        cov["note"] = "; ".join(bits)
    return cov


<<<<<<< HEAD
=======
_LEG_PX_KEY = re.compile(r"^(entry|exit)_([a-z0-9][a-z0-9.\-=]{0,15})_(?:price|px)$", re.I)
_LEG_PAIR_LABEL = re.compile(r"(long|short)[ _/-]+([a-z0-9][a-z0-9.\-=]{0,11})", re.I)
MULTI_LEG_TOL_PP = 0.05   # a weighting must reproduce the row's own return this closely


def _leg_label_tokens(t):
    """Instrument tokens the fill's OWN record names, e.g. {btc, eth}.

    Read only from `position`/`side` (`LONG_BTC_SHORT_ETH`, `long_lqd_short_hyg`).
    Never guessed: an unnamed leg stays unresolved.
    """
    label = "%s %s" % (t.get("position") or "", t.get("side") or "")
    return {tok.lower() for _, tok in _LEG_PAIR_LABEL.findall(label)}


def _leg_price_families(t):
    """{family: {"entry": px, "exit": px}} from a fill's per-leg price keys.

    Two key shapes are legs:
      * MULTI-WORD families (`entry_lqd_price`, `entry_long_px`), matched by
        _LEG_PX_KEY;
      * a bare `entry_<token>` / `exit_<token>` where <token> is an instrument the
        fill's own side/position label names (`LONG_BTC_SHORT_ETH` with
        `entry_btc`/`entry_eth`, measured 2026-12-09 on HERMES-CRYPTO-ETHBTC-RATIO-MR:
        75 fills carried both legs' prices and published n_priced = 0).
    A bare `entry_px` / `entry_price` names ONE instrument and is already handled by
    _fill_price_coverage(), so it is deliberately not matched here; the label
    whitelist is what keeps `entry_date` / `entry_ts` out.
    """
    fam = {}
    for k, v in t.items():
        m = _LEG_PX_KEY.match(str(k))
        if not m or isinstance(v, bool) or not isinstance(v, (int, float)) or not v:
            continue
        fam.setdefault(m.group(2).lower(), {})[m.group(1).lower()] = float(v)
    for tok in _leg_label_tokens(t):
        d = {}
        for side in ("entry", "exit"):
            v = t.get("%s_%s" % (side, tok))
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not v:
                break
            d[side] = float(v)
        if len(d) == 2:
            fam.setdefault(tok, {}).update(d)
    return {f: d for f, d in fam.items() if d.get("entry") and d.get("exit")}


def _leg_identities(t, families):
    """{family: (symbol, sign)} read from the fill's own record only.

    Sources, in order: explicit `long`/`short` symbol fields, then a pair label in
    `position`/`side` (`long_tlt_short_tip`, `LONG_BTC_SHORT_ETH`). A family that
    cannot be attributed to an instrument is dropped, never guessed - the caller
    counts it as unresolved.
    """
    label = "%s %s" % (t.get("position") or "", t.get("side") or "")
    pairs = _LEG_PAIR_LABEL.findall(label)
    long_leg = _clean_symbol(t.get("long"))
    short_leg = _clean_symbol(t.get("short"))
    out = {}
    for fam in families:
        if fam in ("long", "short"):
            sign = 1.0 if fam == "long" else -1.0
            named = long_leg if fam == "long" else short_leg
            if named and named not in _SYMBOL_DIRECTION_WORDS:
                out[fam] = (named, sign)
                continue
            for side_word, token in pairs:
                if side_word.lower() == fam:
                    sym = _clean_symbol(token)
                    if sym:
                        out[fam] = (sym, sign)
                    break
            continue
        for side_word, token in pairs:
            tok = token.lower()
            if tok == fam or tok.startswith(fam) or fam.startswith(tok):
                sym = _clean_symbol(tok)
                if sym:
                    out[fam] = (sym, 1.0 if side_word.lower() == "long" else -1.0)
                break
    return {f: v for f, v in out.items()
            if v[0] and v[0] not in _SYMBOL_DIRECTION_WORDS}


def stamp_multi_leg_ledger(trades):
    """Publish legs[] (symbol, side, entry/exit px, leg and signed return) on fills
    whose own record carries per-leg prices, plus the weighting that reproduces the
    row's recorded return.

    Measured 2026-12-08: four hub rows and 760 fills carried per-leg prices
    (`entry_lqd_price`/`entry_hyg_price`, `entry_long_px`/`entry_short_px`) and were
    published with price_coverage.n_priced = 0 - the ledger had the prices and the
    page said "unpriced". The legs are FACTS of the ledger; the weighting is a
    MEASUREMENT, so it is only published when one equal-weighting reproduces the
    row's own net_pct within MULTI_LEG_TOL_PP on every fill. When it does not, the
    legs still publish and weight is null (<uncertain>), never invented.

    Returns None when no fill carries two priced legs.
    """
    n = len(trades)
    resolved = []
    unresolved = 0
    fam_seen = set()
    for t in trades:
        fams = _leg_price_families(t)
        if len(fams) < 2:
            continue
        ids = _leg_identities(t, fams)
        if len(ids) != len(fams):
            unresolved += 1
            fam_seen.update(fams)
            continue
        legs = []
        for fam, d in fams.items():
            sym, sign = ids[fam]
            ret = 100.0 * (d["exit"] / d["entry"] - 1.0)
            legs.append({"symbol": sym,
                         "side": "LONG" if sign > 0 else "SHORT",
                         "entry_px": d["entry"], "exit_px": d["exit"],
                         "leg_return_pct": round(ret, 4),
                         "signed_return_pct": round(sign * ret, 4)})
            fam_seen.add(sym)
        resolved.append((t, legs))
    if not resolved and not unresolved:
        return None
    # The leg blend is a PRICE return, so it is compared against the fill's own gross
    # return when the ledger carries one (net differs from it by exactly the applied
    # cost: HERMES-CRYPTO-ALT-CROSS-MOM summed to the gross and sat 0.20 pp = 20 bps
    # from net, which would have read as "no weighting reproduces").
    best = None
    for name, w in (("equal_half_notional", 0.5), ("equal_full_notional", 1.0)):
        worst = 0.0
        seen = 0
        for t, legs in resolved:
            _g = t.get("gross_pct")
            rv = float(_g) if isinstance(_g, (int, float)) and not isinstance(_g, bool) else _fill_return(t)
            if rv is None:
                continue
            seen += 1
            pred = w * sum(l["signed_return_pct"] for l in legs)
            worst = max(worst, abs(pred - rv))
        if not seen:
            continue
        cand = (worst, name, w)
        if best is None or cand[0] < best[0]:
            best = cand
    if best is None:
        worst, conv, w = float("nan"), None, None
        reproducible = False
    else:
        worst, conv, w = best
        reproducible = worst <= MULTI_LEG_TOL_PP
    leg_counts = sorted({len(l) for _, l in resolved})
    for t, legs in resolved:
        for l in legs:
            l["weight"] = w if reproducible else None
        t["legs"] = legs
        t["legs_source"] = "per_leg_price_fields"
        t["legs_weighting"] = conv if reproducible else None
    if reproducible:
        note = ("%d two-leg fill(s) priced from their own record; %s (weight %.2f per leg) "
                "reproduces each fill's own recorded return (max |residual| %.4f pp), so the "
                "legs are auditable without blending them" % (len(resolved), conv, w, worst))
    else:
        note = ("%d two-leg fill(s) priced from their own record, but NO equal weighting "
                "reproduces the recorded return (best %s, max |residual| %s pp) - legs are "
                "published and weight is left null (<uncertain>)"
                % (len(resolved), conv, "n/a" if worst != worst else round(worst, 4)))
    if unresolved:
        note += "; %d fill(s) carry per-leg prices whose instruments the record does not name" % unresolved
    return {
        "n_fills": n,
        "n_leg_priced_fills": len(resolved),
        "n_unresolved_fills": unresolved,
        "legs_per_fill": leg_counts,
        "leg_symbols": sorted(fam_seen),
        "weighting": conv if reproducible else None,
        "weight_per_leg": w if reproducible else None,
        "max_abs_resid_pct": None if worst != worst else round(worst, 4),
        "reproduces_recorded_return": reproducible,
        "note": note,
    }


>>>>>>> origin/main
def _dedupe_trades(trades):
    """Drop byte-identical duplicate fills, keeping first-occurrence order.

    Observed 2026-12-06: five rows embedded the same fill repeatedly -
    FU-01 2,036 duplicates, ET-06/ET-09 113 each (one LQD/SHY fill repeated
    114x), PC-02 26, ET-08 17. Duplicates inflate n, the mean and PF while
    the entry-date-clustered t hides the inflation (every copy lands in the
    same cluster): ET-06 published mean +1.00% / n 405 where its distinct
    fills are mean -0.15% / n 292. FX-05/CM-02 repeat entry dates but with
    different net_pct (basket legs, not duplicates), so they are kept.
    Exact identity only: no fuzzy matching.
    """
    seen = set()
    out = []
    removed = 0
    for t in trades:
        k = _fill_identity(t)
        if k in seen:
            removed += 1
            continue
        seen.add(k)
        out.append(t)
    return out, removed


#: E0.3. A ledger whose net_pct takes almost no distinct values is not a
#: measurement of a rule, it is one number printed repeatedly. Below both floors
#: the row is BLOCKED_ON_DATA rather than ranked or killed.
DEGENERATE_MIN_DISTINCT = 20
DEGENERATE_MAX_DISTINCT_SHARE = 0.35
#: E0.4. A trade whose entry_px cannot be reproduced from any documented OHLC
#: price on its own entry date is a contradiction, not a rounding difference.
PRICE_REPRO_TOL = 0.01
PRICE_REPRO_MAX_MISMATCH_SHARE = 0.20
_PANEL_DIR = os.path.join(ROOT, "data", "cache", "hub_scan")
_PANEL_CACHE = {}


def _panel_series(symbol):
    """{date: (adj_close, close, adj_open, open, low)} for one symbol, or None.

    The price store is yfinance daily bars. Ledgers on this board mix
    conventions - some price off Adj Close (TLT 2002: entry_px 37.65 == adj
    37.6532), some off the raw open (DOGE 2017-11-23: entry_px 0.001819 == open
    0.001819) - so the re-pricer tests every documented series and takes the
    closest. Comparing one column turns a convention mismatch into a fake
    fabrication finding: against raw close alone 33% of the board "fails".
    """
    sym = str(symbol or "").strip()
    if not sym:
        return None
    if sym in _PANEL_CACHE:
        return _PANEL_CACHE[sym]
    ser = None
    # Resolve through panel_paths.panel_file(), never by building the filename:
    # the panel holds two spellings of one instrument (EURUSD=X_1d.csv has 5,971
    # rows from 2003, EURUSD_X_1d.csv only 1,300 from 2021), so a hand-built name
    # can silently test a gate against a short series.
    p = None
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from tools.panel_paths import panel_file
        p = panel_file(sym, _PANEL_DIR)
    except Exception:
        p = None
    if not p:
        # Fallback only when the resolver itself is unavailable: the data cron
        # writes the ticker as-is, so try the plain spelling directly.
        for cand in (sym, sym.upper()):
            q = os.path.join(_PANEL_DIR, cand + "_1d.csv")  # panel-filename-ok: fallback only when panel_file finds nothing
            if os.path.exists(q):
                p = q
                break
    if p:
        ser = {}
        try:
            with open(p) as f:
                f.readline()
                for line in f:
                    c = line.split(",")
                    if len(c) > 5:
                        try:
                            adj, cl = float(c[1]), float(c[2])
                            lo, op = float(c[4]), float(c[5])
                        except ValueError:
                            continue
                        k = (adj / cl) if cl else 1.0
                        ser[c[0]] = (adj, cl, op * k, op, lo)
        except OSError:
            ser = None
    _PANEL_CACHE[sym] = ser
    return ser


def _degenerate_ledger(nets, ev=None):
    """E0.3: distinct returns < 20 AND distinct/n < 0.35 -> degenerate.

    The fixed-stop exemption is explicit, because a legitimate ledger *does*
    repeat one value: a stop exit books the same loss every time it is hit.
    HNB4-PENNY-DIPBUY repeats -7.6 on 140 of its trades and still shows 199
    distinct returns; HERMES-N07 is 311/407. Both clear the distinct floor, so
    the exemption is really a guard against tightening the floor later, plus a
    named reason in the output. A declared stop level that accounts for the
    dominant repeated value is recorded, not counted against the row.
    """
    nets = [x for x in nets if isinstance(x, (int, float))]
    n = len(nets)
    if n < 10:
        return None
    counts = {}
    for x in nets:
        k = round(x, 6)
        counts[k] = counts.get(k, 0) + 1
    distinct = len(counts)
    share = distinct / float(n)
    degenerate = distinct < DEGENERATE_MIN_DISTINCT and share < DEGENERATE_MAX_DISTINCT_SHARE
    out = {"n": n, "distinct": distinct, "distinct_share": round(share, 4),
           "degenerate": degenerate, "stop_exempt": False}
    if not degenerate:
        return out
    modal_val, modal_n = max(counts.items(), key=lambda kv: kv[1])
    out["modal_value"] = modal_val
    out["modal_count"] = modal_n
    # A declared stop (ev.stop_pct / ev.sl_pct, either sign convention) that
    # matches the repeated value means the repetition is a booked barrier, and
    # the row is exempted from the degenerate test.
    for key in ("stop_pct", "sl_pct", "stop"):
        try:
            declared = float((ev or {}).get(key))
        except (TypeError, ValueError):
            continue
        if declared and abs(abs(declared) - abs(modal_val)) <= max(0.6, abs(declared) * 0.08):
            out["stop_exempt"] = True
            out["degenerate"] = False
            out["stop_level"] = declared
            break
    return out


def _price_reproduction(trades):
    """E0.4: does each trade's entry_px exist on the panel for its entry date?

    Fails only on a CONTRADICTION (priced, and no documented series matches).
    A symbol this cache has no bars for is NOT_EVALUABLE, never a fail: that is
    a property of the local store, not of the row, and calling it a fail would
    block rows for the crime of being outside a 58-symbol cache.
    """
    priced = mismatch = missing = 0
    worst = None
    for t in trades:
        ep = t.get("entry_px")
        ser = _panel_series(t.get("symbol"))
        if ser is None or not isinstance(ep, (int, float)) or not ep:
            missing += 1
            continue
        v = ser.get(str(t.get("entry_ts") or "")[:10])
        if not v:
            missing += 1
            continue
        priced += 1
        best = min([abs(ep / x - 1) for x in v if x] or [1.0])
        if best > PRICE_REPRO_TOL:
            mismatch += 1
            if worst is None or best > worst[1]:
                worst = (str(t.get("symbol")), round(best, 4), str(t.get("entry_ts"))[:10])
    n = len(trades)
    return {"n": n, "priced": priced, "mismatch": mismatch, "unevaluable": missing,
            "mismatch_share": round(mismatch / float(priced), 4) if priced else None,
            "coverage": round(priced / float(n), 4) if n else 0.0,
            "worst": worst,
            "blocked": bool(priced and mismatch / float(priced) > PRICE_REPRO_MAX_MISMATCH_SHARE)}


<<<<<<< HEAD
=======
def mint_dsr_gate(ev, status=None):
    """Publish the denominator the STATUS was decided on beside a passing headline.

    ``evidence.dsr`` is minted at the board's own variant count (``dsr_trials``),
    while the promotion decision binds ``DSR_GATE_BINDING_N``. A row can therefore
    publish a DSR above the hurdle while its status was set by a value below it -
    measured 2026-12-08: KYT-04 and HEN-TAC-CRY-VOLBRK published 0.9519 (a "pass"
    at 237 trials) while the gate read 0.942198 at N=296 and refused them. Nothing
    compared the two, so a reader sorting by DSR saw a pass on an OBSERVE row.

    Returns True when the disclosure was added, replaced or removed.
    """
    dsr = ev.get("dsr")
    gate = (ev.get("dsr_at_n") or {}).get(str(DSR_GATE_BINDING_N))
    if dsr is None or gate is None:
        return False
    before = ev.get("dsr_gate")
    if float(dsr) >= DSR_THRESHOLD and float(gate) < DSR_THRESHOLD:
        note = ("Headline evidence.dsr (%s) is minted at the board's %s-variant "
                "denominator; the promotion gate binds N=%d, where this row reads %s "
                "< %s." % (dsr, ev.get("dsr_trials"), DSR_GATE_BINDING_N,
                           round(float(gate), 6), DSR_THRESHOLD))
        if status:
            note += (" The status (%s) is the gate's verdict, not the headline's."
                     % status)
        block = {"n": DSR_GATE_BINDING_N, "dsr": round(float(gate), 6),
                 "passes": False, "hurdle": DSR_THRESHOLD, "note": note}
        if before != block:
            ev["dsr_gate"] = block
            return True
        return False
    # The condition no longer holds (the headline fell, or the gate value cleared):
    # drop a stale disclosure rather than publish a claim its own numbers contradict.
    if before is not None:
        ev.pop("dsr_gate", None)
        return True
    return False


>>>>>>> origin/main
def mint_evidence_dsr(ev, n_trials, class_trials=None):
    """(Re)mint evidence.dsr / evidence.dsr_sr0 from the row's own ledger.

    The deflated Sharpe is a measurement of ``evidence.trades``, not a property
    of the row. ``net_pct`` can be republished after the first mint - by a
    cost-basis restatement, a gap-through-stop fill correction or a ledger
    merge - and the published number then measures a ledger the file no longer
    carries. ``reclassify_from_trades`` calls this after every statistic has
    been recomputed from the same ``nets``; ``remint_dsr_rows`` re-runs it over
    a published hub or at the end of a render, so a row's DSR is always minted
    from the ledger beside it. Population moments, sr0 = bracket(N)/sqrt(n).

    Returns ``{"board": <deflated_sharpe dict>, "class": <dict or None>,
    "n": <trade count>}`` or None when the ledger cannot support a DSR.
    """
    tr = ev.get("trades") or []
    nets = [float(t["net_pct"]) for t in tr
            if isinstance(t, dict) and isinstance(t.get("net_pct"), (int, float))
            and not isinstance(t.get("net_pct"), bool)]
    if len(nets) < 10 or not n_trials or int(n_trials) < 2:
        return None
    board = deflated_sharpe(nets, max(2, int(n_trials)))
    if not board:
        return None
    ev["dsr"] = round(board["dsr"], 4)
    ev["dsr_sr0"] = round(board["sr0"], 5)
    ev["dsr_trials"] = board["n_trials"]
<<<<<<< HEAD
=======
    # A DSR is unreadable without the dispersion that set its hurdle and the
    # number of trades it was measured over. Publish both beside the number,
    # plus the implementation that produced it (docs/DSR_PBO_CONTRACT.md).
    ev["dsr_impl"] = board["impl"]
    ev["dsr_basis"] = board["basis"]
    ev["dsr_v"] = round(board["v"], 10)
    ev["dsr_sd"] = round(board["sd"], 10)
    ev["dsr_n"] = board["n"]
    # The promotion gate binds N=110 (evidence payloads) and N=296 (published
    # rows), so every row carries the number it is judged on at each count.
    _at_n = {}
    for _N in (110, 296):
        _alt = (board if board["n_trials"] == _N
                else deflated_sharpe(nets, _N))
        if _alt:
            _at_n[str(_N)] = round(_alt["dsr"], 6)
    if ev["dsr_trials"] not in (110, 296):
        _at_n[str(ev["dsr_trials"])] = ev["dsr"]
    ev["dsr_at_n"] = _at_n
    mint_dsr_gate(ev)
>>>>>>> origin/main
    cls = None
    if class_trials and int(class_trials) >= 2 and int(class_trials) != board["n_trials"]:
        cls = deflated_sharpe(nets, int(class_trials))
        if cls:
            ev["dsr_class"] = round(cls["dsr"], 4)
            ev["dsr_class_trials"] = cls["n_trials"]
    return {"board": board, "class": cls, "n": len(nets)}


def remint_dsr_rows(rows, n_trials=None, reason=None):
    """Re-mint DSR on every row from the ledger it publishes right now.

    The hub mints a row's DSR while it recomputes that row's statistics, but a
    later writer can republish ``net_pct`` (cost basis, gap-through-stop fills,
    a ledger merge) without re-running the mint. The row then publishes a
    measurement of a ledger that no longer exists: 14 rows did exactly that on
    2026-12-07. Any writer that republishes a ledger must call this after its
    last write; ``main()`` also runs it as the final data transform before the
    page and machine artifact are written. Idempotent - the same ledgers
    produce an empty change list on a second call.
    """
    if n_trials is None:
        carried = [int((r.get("evidence") or {}).get("dsr_trials") or 0)
                   for r in rows if ((r.get("evidence") or {}).get("trades") or [])]
        carried = [x for x in carried if x >= 2]
        n_trials = max(carried) if carried else max(
            2, sum(1 for r in rows if ((r.get("evidence") or {}).get("trades") or [])))
    changed = []
    for r in rows:
        ev = r.get("evidence") or {}
        if not (ev.get("trades") or []):
            continue
        before = (ev.get("dsr"), ev.get("dsr_sr0"))
        got = mint_evidence_dsr(ev, ev.get("dsr_trials") or n_trials,
                                ev.get("dsr_class_trials"))
        if not got:
            continue
<<<<<<< HEAD
=======
        # The status is a row field, not an evidence field, so the gate disclosure
        # is (re)minted here where both are in hand; mint_evidence_dsr stamps the
        # same block without the status sentence for direct callers.
        mint_dsr_gate(ev, r.get("status"))
>>>>>>> origin/main
        after = (ev.get("dsr"), ev.get("dsr_sr0"))
        if before != after:
            ev["dsr_remint"] = {
                "at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "reason": reason or "ledger republished after the first mint",
                "previous_dsr": before[0], "previous_dsr_sr0": before[1],
                "n": got["n"], "n_trials": got["board"]["n_trials"],
            }
            changed.append({"id": r.get("id") or r.get("name"),
                            "before_dsr": before[0], "after_dsr": after[0],
                            "before_dsr_sr0": before[1], "after_dsr_sr0": after[1],
                            "n": got["n"]})
    return changed


<<<<<<< HEAD
=======
def _withdrawn_status(s):
    """The row's own withdrawal (ELIMINATED/RETIRED), or None when it has none.

    A withdrawal outranks a gate: R13_meme_rev shipped ELIMINATED and the hub
    re-laddered its 53 trades to CANDIDATE, i.e. the board claimed a strategy its
    author had retracted. The exits at the top of reclassify_from_trades() leave
    the function before the status ladder and therefore before the withdrawal
    block at the end that restores `status_submitted`. Each of those exits has to
    honour the same rule itself, and it must recognise BOTH withdrawal words -
    a retired row and an eliminated row are equally retracted - whether the word
    sits in `status_submitted` (a later pass) or in `status` (ingest).
    """
    for key in ("status_submitted", "status"):
        _v = s.get(key)
        if _v in WITHDRAW_STATUSES:
            return _v
    return None


>>>>>>> origin/main
def reclassify_from_trades(rows, default_tier=None):
    """Recompute n / mean / t / pf from rows' own trades, then the ladder.

    The ladder must never read a headline a submitter shipped next to its own
    trades: the two can disagree, so the numbers are rebuilt from per-trade rows
    and the status is derived from them. This is called twice - once on ingest,
    and again after apply_measured_ledgers() attaches measured trades to rows
    that shipped n=0. The second call is the whole point: a row that arrives with
    no evidence and receives 933 measured trades must be classified on those
    trades, not stamped OBSERVE because the ladder ran before they existed.

    default_tier stamps trades that carry no tier of their own. A measured ledger
    is a bar replay, so callers pass BACKTEST - otherwise a replay could reach
    FORWARD/PROVEN, which are words reserved for validation ahead of the data.
    """
    # The ledger is the source of truth. If per-trade rows exist, recompute n / mean / t
    # from them and derive the status from the pre-registered ladder - never trust a
    # headline that shipped alongside its own trades, because the two can disagree.
    #
    # The multiplicity correction needs to know HOW MANY hypotheses this board is
    # actually testing, so count the rows that will reach the ladder. A hard-coded 300
    # would silently stop being the right number as the board grows.
    # Monotone, not assignment: this runs again over a SUBSET (the rows that
    # gained a measured ledger at n=0), and assigning there reset the board-wide
    # count to 16 and silently weakened the hurdle for every later reader.
    global TRIAL_COUNT, _CLASS_TRIALS
    TRIAL_COUNT = max(TRIAL_COUNT,
                      sum(1 for s in rows
                          if ((s.get("evidence") or {}).get("trades") or [])))
    # Per-class variant count, the permissive reading of V for the DSR. Only
    # meaningful when the full board is passed in, so a subset pass leaves it alone.
    _ct = {}
    for _s in rows:
        if ((_s.get("evidence") or {}).get("trades") or []):
            _k = _s.get("asset_class")
            _ct[_k] = _ct.get(_k, 0) + 1
    if len(_ct) > 1:
        _CLASS_TRIALS = _ct
    else:
        _CLASS_TRIALS = dict(_CLASS_TRIALS or {}, **_ct)
    _CLASS_TRIALS = _CLASS_TRIALS or {}
    for s in rows:
        ev = dict(s.get("evidence") or {})
        tr = ev.get("trades")
        if isinstance(tr, list) and tr:
            # A duplicated fill is one observation, not two: drop exact repeats
            # BEFORE any statistic reads the list, and record the removal so the
            # row and the drilldown can show it.
            tr, _dups = _dedupe_trades(tr)
            if _dups:
                ev["trades"] = tr
                ev["duplicate_fills_removed"] = _dups
                ev["duplicate_fills_note"] = (
                    "%d byte-identical fill(s) dropped before recomputing stats "
                    "(same symbol/side/entry/exit/prices/net_pct)" % _dups)
            # Fill prices: 42 rows shipped trades with entry_px/exit_px absent entirely
            # (8,878 of 106,779 fills = 8.5% of the ledger), so a reader could not
            # re-price one fill and the deploy gate's null-exit-price ratchet carried
            # the gap. Resolve every key family the ledgers actually use, and publish
            # what remains unpriced as a labelled row fact rather than a silent null.
            _cov = _fill_price_coverage(tr)
<<<<<<< HEAD
=======
            # A pair fill's prices live per leg (entry_lqd_price/entry_hyg_price,
            # entry_long_px/entry_short_px). Publishing them as one blended entry_px
            # would invent a number, and publishing nothing said "unpriced" about a
            # ledger that carries every leg's price: stamp legs[] instead, with the
            # weighting only when one equal-weighting reproduces the row's own return.
            _ml = stamp_multi_leg_ledger(tr)
            if _ml:
                ev["multi_leg"] = _ml
                _cov["leg_priced_n"] = _ml["n_leg_priced_fills"]
                if _ml["n_leg_priced_fills"]:
                    _cov["note"] = ("%s; leg-level prices for %d fill(s) are published in "
                                    "evidence.trades[].legs (weighting %s)"
                                    % ((_cov.get("note") or "").rstrip("; "),
                                       _ml["n_leg_priced_fills"],
                                       _ml["weighting"] or "unreconciled")).lstrip("; ")
>>>>>>> origin/main
            ev["price_coverage"] = _cov
            # Bracket accounting: a STOP/TARGET exit is only re-derivable when the
            # level it was bracketed at is on the record; the ordering policy
            # (tie_break) only matters when a target barrier exists at all. Publish
            # the five measured states per row instead of one "unreproducible" flag
            # that accused stop-only rows of an ambiguity they cannot contain.
            _htp = any((t.get("tp") if t.get("tp") is not None else t.get("tp_px")) is not None
                       for t in tr)
            _bst = {}
            for t in tr:
                _stt = _bracket_state(t, _htp)
                if _stt:
                    _bst[_stt] = _bst.get(_stt, 0) + 1
            if _bst:
                s["bracket_coverage"] = {
                    "n_bracket": sum(_bst.values()),
                    "states": _bst,
                    "row_has_target": _htp,
                    "note": ("stop-only exits have one barrier: no tie_break is required "
                             "and none can manufacture a win"),
                }
            # E0.3 runs BEFORE the cost restatement, on the row's own net_pct.
            # A ledger whose returns take almost no distinct values cannot support a
            # verdict whatever its cost declaration says - but the restatement below
            # `continue`s on a row that declares no cost, so a degenerate row without
            # a cost basis skipped the gate entirely and stayed CANDIDATE. That is the
            # bypass this block closes (test_reclassify_blocks_a_degenerate_row).
            _raw_nets = [float(t["net_pct"]) for t in tr
                         if isinstance(t.get("net_pct"), (int, float))]
            _deg_early = _degenerate_ledger(_raw_nets, ev)
            if _deg_early:
                ev["distinct_returns"] = _deg_early["distinct"]
                ev["distinct_share"] = _deg_early["distinct_share"]
                if _deg_early["degenerate"]:
                    ev["degenerate_ledger"] = {
                        "distinct": _deg_early["distinct"], "n": _deg_early["n"],
                        "distinct_share": _deg_early["distinct_share"],
                        "modal_value": _deg_early.get("modal_value"),
                        "modal_count": _deg_early.get("modal_count")}
<<<<<<< HEAD
                    if s["status"] != "RETIRED":
                        s["status_before_degenerate"] = s["status"]
                        s["status"] = "BLOCKED_ON_DATA"
=======
                    # RETIRED outranks a gate - a withdrawal is not a datum - but the
                    # status is still ASSIGNED in this block, next to the `continue`.
                    # Leaving the submitted status in place is what let an early exit
                    # skip the price-reproduction gate, the DSR demotion and the ladder
                    # with a stale CANDIDATE (tests/test_hub_status_exits.py enforces
                    # the shape on the AST: every `continue` in this function needs an
                    # `s["status"] =` assignment in its own block).
                    _st_before = s.get("status")
                    _withdraw = _withdrawn_status(s)
                    s["status"] = _withdraw or "BLOCKED_ON_DATA"
                    if _withdraw is None:
                        s["status_before_degenerate"] = _st_before
>>>>>>> origin/main
                        s["status_source"] = "degenerate ledger"
                        s["status_note"] = (
                            "BLOCKED_ON_DATA: %d trades carry only %d distinct net "
                            "returns (%.0f%% distinct, floors are %d and %.0f%%); the "
                            "value %.4f appears %d times, so the ledger is one number "
                            "accidentally repeated rather than a measurement. No verdict "
                            "is published from it - not a promotion and not a kill."
                            % (_deg_early["n"], _deg_early["distinct"],
                               100 * _deg_early["distinct_share"], DEGENERATE_MIN_DISTINCT,
                               100 * DEGENERATE_MAX_DISTINCT_SHARE,
                               _deg_early.get("modal_value") or 0.0,
                               _deg_early.get("modal_count") or 0))
                    # `ev` can be a fresh dict when the row shipped no evidence key, and this
                    # early continue skips the later assignment - attach it before leaving, or
<<<<<<< HEAD
                    # the gate fires with its reason missing from the row (KeyError, test line 323)
=======
                    # the gate fires with its reason missing from the row (KeyError, test line 323).
                    #
                    # It also skips the cost restatement below, which is where
                    # evidence.cost_basis is stamped. A degenerate ledger that carries no
                    # gross_pct then published its trades with cost_basis.status=None, and
                    # tools/check_cost_basis.py correctly blocks that as a statistic on a
                    # basis the row's declaration contradicts (PC-01: 43 net-only trades, so
                    # the gate exited 1 on every run). The row still publishes no verdict, but
                    # the disclosure belongs in its evidence, so stamp it here as well. The
                    # ledger is left exactly as emitted: this branch must not reprice what the
                    # degenerate verdict was measured on.
                    try:
                        _deg_cb = cost_basis_restate_row(
                            tr, s, source="strategies_hub.json",
                            existing=ev.get("cost_basis"))[1]
                    except MissingCostError as _exc:
                        ev[COST_UNDECLARED] = True
                        ev["cost_undeclared_reason"] = str(_exc)
                    else:
                        ev["cost_basis"] = _deg_cb
                        ev["cost_status"] = _deg_cb.get("status")
>>>>>>> origin/main
                    s["evidence"] = ev
                    continue
            # One declared cost, applied to every trade BEFORE any statistic reads
            # net_pct. The engine's own cost assumption is not a basis: 27 rows on
            # the 2026-12-07 board published numbers their own declaration
            # contradicted (tools/cost_basis.py, docs/review_2026-12-07/
            # COST_BASIS_RESTATEMENT.md). A row that declares no cost is marked
            # COST_UNDECLARED and keeps no recomputed statistic; a row whose ledger
            # has no gross_pct cannot be measured and is stamped not_restatable
            # rather than passed as if it were at its declared cost.
            try:
                tr, _cb_rec = cost_basis_restate_row(
                    tr, s, source="strategies_hub.json", existing=ev.get("cost_basis"))
            except MissingCostError as _exc:
                ev[COST_UNDECLARED] = True
                ev["cost_undeclared_reason"] = str(_exc)
<<<<<<< HEAD
=======
                # No declared cost means no basis to restate to, so the row can be
                # neither measured nor ranked. Leaving the status it arrived with was
                # the second bypass: this exit skipped the price-reproduction gate,
                # the DSR demotion and the status ladder, so a CANDIDATE stayed
                # published on a basis nobody declared. BLOCKED_ON_DATA is the
                # existing word for "needs data this hub does not have" and a missing
                # declaration is that data, so no new status name is invented here.
                # RETIRED still outranks it: a withdrawn row is not re-described.
                _st_before = s.get("status")
                _withdraw = _withdrawn_status(s)
                s["status"] = _withdraw or "BLOCKED_ON_DATA"
                if _withdraw is None:
                    s["status_before_cost_undeclared"] = _st_before
                    s["status_source"] = "cost basis undeclared"
                    s["status_note"] = (
                        "BLOCKED_ON_DATA: the row declares no cost basis (%s), so its "
                        "trades cannot be restated at a declared cost and no verdict is "
                        "published from them. evidence.cost_undeclared_reason carries "
                        "the missing field." % (_exc,))
                # `ev` is a detached copy of the row's evidence, and this exit skips
                # the `s["evidence"] = ev` further down: attach it here or the reason
                # (and the COST_UNDECLARED flag) never reaches the published row.
                s["evidence"] = ev
>>>>>>> origin/main
                continue
            ev["trades"] = tr
            ev["cost_basis"] = _cb_rec
            ev["cost_status"] = _cb_rec.get("status")
            # When the engine charged MORE than the row declared, the declaration is
            # the figure that was wrong: publish the measured basis on the row so the
            # declared figure and the evidence cannot diverge again.
            if (float(s.get("cost_bps_rt") or 0) != float(_cb_rec["basis_bps_rt"])
                    and not ev.get("cost_basis", {}).get("preserved")):
                s["cost_bps_rt"] = _cb_rec["basis_bps_rt"]
                s["cost_bps_rt_corrected_from"] = _cb_rec["declared_bps_rt"]
            nets = [float(t["net_pct"]) for t in tr if isinstance(t.get("net_pct"), (int, float))]
            if not nets:
<<<<<<< HEAD
=======
                # Trades exist but not one carries a numeric net_pct, so there is
                # nothing to measure: no n/mean/t/PF, no price reproduction, no DSR.
                # Publishing the status the row arrived with would be a verdict with
                # no number behind it - the third and widest of the status-less
                # exits, since a row in this shape publishes nothing at all.
                _st_before = s.get("status")
                _withdraw = _withdrawn_status(s)
                s["status"] = _withdraw or "BLOCKED_ON_DATA"
                if _withdraw is None:
                    s["status_before_no_net_pct"] = _st_before
                    s["status_source"] = "trades carry no numeric net_pct"
                    s["status_note"] = (
                        "BLOCKED_ON_DATA: %d trade(s) reached the ledger but none "
                        "carries a numeric net_pct, so no statistic, price check or "
                        "ladder verdict can be computed from them."
                        % (len(tr),))
                s["evidence"] = ev
>>>>>>> origin/main
                continue
            n = len(nets)
            if _cov.get("n_unpriced") and n >= FILLS_PX_MIN_N:
                s["fills_unpriced"] = {
                    "n": n,
                    "n_unpriced": _cov["n_unpriced"],
                    "priced_share_pct": _cov["priced_share_pct"],
                    "leg_families": _cov["leg_families"],
                    "note": _cov.get("note"),
                }
            mean = sum(nets) / n
            var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
            t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
<<<<<<< HEAD
            # One source of truth for the significance of this ledger. The ladder
            # reads the CLUSTERED t (trades entering on one day are one bet, so
            # the trade-level t overstates by ~sqrt(trades per date)); the
            # overlap-adjusted t wins when the ledger re-enters daily into shared
            # holding windows. cluster_t_block() also owns the n_clusters /
            # distinct-date invariant and the n<30 suppression of t_iid, so the
            # repair tool that re-mints published rows mints the same numbers.
            _tb = cluster_t_block(tr, row_id=s.get("id"))
            for _k in ("t_overlap", "n_overlap", "mean_overlap", "overlap_factor",
                       "hold_days", "t_clustered_published"):
                if _k in _tb:
                    ev[_k] = _tb[_k]
            t = _tb.get("t_exact")
=======
            # The ladder reads the CLUSTERED t: trades that enter on the same day
            # are one bet (six USD pairs = one dollar view), so the trade-level t
            # overstates significance by roughly sqrt(trades per date).
            _cs = clustered_stats(tr)
            t_iid = t
            # Overlapping-hold ledgers: distinct entry dates but shared holding
            # windows. Entry-date clustering reads these as independent (design
            # effect 1.0) and publishes a t inflated by ~sqrt(hold/gap). Use the
            # non-overlapping effective sample instead, and keep the clustered
            # number for transparency.
            _ov = overlap_stats(tr)
            if _ov and _ov.get("t") is not None:
                ev["t_overlap"] = round(_ov["t"], 2)
                ev["n_overlap"] = _ov["n"]
                ev["mean_overlap"] = round(_ov["mean"], 4)
                ev["overlap_factor"] = _ov["factor"]
                ev["hold_days"] = _ov["hold_days"]
                ev["t_clustered_published"] = round(_cs["t_clustered"], 2) if _cs.get("t_clustered") is not None else None
                t = _ov["t"]
            elif _cs.get("t_clustered") is not None:
                t = _cs["t_clustered"]
            elif _cs.get("n_clusters") == 1:
                # One entry-date cluster means the trades are one bet, not n
                # observations: a t across them is arithmetic, not evidence.
                # Publish no t at all rather than the iid one under a label
                # that says it was clustered (CR_BTC_DOMINANCE_ROTATION and
                # OPTIONS_VXX_CONTANGO_TREND were promoted to CANDIDATE on
                # exactly this number). t_iid is kept for diagnostics.
                t = None
>>>>>>> origin/main
            # reclassify_from_trades() runs more than once per render (the DSR /
            # multiplicity pass calls it again). On the second call ev["n"] and
            # ev["mean_net_pct"] already hold THIS hub's recompute, so reading them
            # as "the submission's headline" erased the claim and left stale
            # ledger_vs_headline_pf deltas behind (ET-06 carried a -1.88 PF delta on
            # identical numbers). Capture the submission once, then always read it.
            _sub = ev.get("headline_submitted")
            if not isinstance(_sub, dict):
                _sub = {"n": ev.get("n"), "mean_net_pct": ev.get("mean_net_pct"),
                        "pf": ev.get("pf")}
                ev["headline_submitted"] = _sub
            headline_mean = _sub.get("mean_net_pct")
            headline_n = _sub.get("n")
            ev["n"], ev["mean_net_pct"] = n, round(mean, 4)
<<<<<<< HEAD
            # One publisher for the significance block, shared with
            # recompute_status_from_ledger(): t is the only field a reader may
            # trust, t_stat is never written and never resurrected.
            publish_t_block(ev, _tb)
=======
            ev["t"] = round(t, 2) if t is not None else None
            ev["t_iid"] = round(t_iid, 2) if t_iid is not None else None
            ev["t_source"] = (
                "overlap-adjusted (n_eff=%d of %d, hold %dd vs %dd entry gap)"
                % (_ov["n"], n, _ov["hold_days"], _ov["entry_gap_days"])
                if _ov and _ov.get("t") is not None
                else "entry-date clustered (%s)" % _cs["day_source"]
                if _cs.get("t_clustered") is not None and _cs.get("day_source")
                else "entry-date clustered" if _cs.get("t_clustered") is not None
                else "undefined (single entry-date cluster)"
                if _cs.get("n_clusters") == 1
                else "trade-level (no trade carries a date)")
            ev["n_clusters"] = _cs.get("n_clusters")
            ev["design_effect"] = _cs.get("design_effect")
>>>>>>> origin/main
            # The declared analysis window is a submission claim; the ledger is
            # evidence. Publish the ledger span for every row, and when a DATED
            # declared window contradicts it by more than a month, show the ledger
            # span and keep the claim as declared_window (the drilldown renders
            # both, so the contradiction is visible instead of silently repeated).
            _dent = [_trade_entry_key(t) for t in tr if _trade_entry_key(t)]
            _dext = [_trade_exit_key(t) for t in tr if _trade_exit_key(t)]
            if _dent:
                _w_from = min(str(x)[:10] for x in _dent)
                _w_to = (max(str(x)[:10] for x in _dext) if _dext
                         else max(str(x)[:10] for x in _dent))
                _ledger_win = "%s..%s" % (_w_from, _w_to)
                ev["window_ledger"] = _ledger_win
                _dw = ev.get("window")
                _decl = _window_span(_dw)
                if _decl is not None:
                    try:
                        _gap = max(
                            abs((_decl[0] - _dt.date.fromisoformat(_w_from)).days),
                            abs((_decl[1] - _dt.date.fromisoformat(_w_to)).days))
                    except ValueError:
                        _gap = None
                    if _gap is not None and _gap > 31:
                        ev["declared_window"] = _dw
                        ev["window"] = _ledger_win
                        ev["window_note"] = (
                            "declared window %r disagrees with the ledger span %s by "
                            "%d days; the page shows the ledger span"
                            % (_dw, _ledger_win, _gap))
            # Always recompute PF from ledger sums (never trust a submitted PF, and
            # never use win-count/loss-sum — that printed 0.28/0.48 on 2.x books).
            headline_pf = _sub.get("pf")
            _w = sum(v for v in nets if v > 0)
            _l = abs(sum(v for v in nets if v <= 0))
            pf = round(_w / _l, 2) if _l else None
            ev["pf"] = pf
<<<<<<< HEAD
            # One win rate per row (see publish_win_rate): the ledger-derived
            # rate is published; the submission's number survives only as a
            # labelled claim. Same function recompute_status_from_ledger() calls.
            wr = publish_win_rate(ev, s, nets)
=======
            # Win rate is the same kind of claim as the headline mean: a submitter's
            # winrate_pct can be computed on GROSS returns, over a different sample, or
            # left over from a pre-dedupe ledger. Observed 2026-12-07: 3 of the 5 rows
            # that shipped one disagree with their own trades by up to 7.1 pp, and
            # R6_crypto_rp_mom_top3 published exactly its GROSS rate (55.42%) while
            # every other statistic on the row is net. Derive the canonical rate from
            # the deduped net ledger and keep the submission's number, when it existed,
            # as winrate_claim_pct so the withdrawal is auditable.
            _wr_claim = None
            _wv_prev = ev.get("winrate_claim_pct")
            if isinstance(_wv_prev, (int, float)):
                _wr_claim = float(_wv_prev)
            if _wr_claim is None:
                for _wk in ("winrate_pct", "win_pct", "win_rate_pct", "win_rate", "wr"):
                    _wv = ev.get(_wk)
                    if isinstance(_wv, (int, float)):
                        _wr_claim = float(_wv)
                        break
            wr = round(100.0 * sum(1 for v in nets if v > 0) / n, 2)
            ev["winrate_pct"] = wr
            if _wr_claim is not None:
                ev["winrate_claim_pct"] = round(_wr_claim, 2)
                if abs(_wr_claim - wr) > 0.5:
                    ev["headline_winrate_pct"] = round(_wr_claim, 2)
                    ev["ledger_vs_headline_winrate"] = round(wr - _wr_claim, 2)
                    # 28 rows shipped a 0-1 FRACTION into a field this hub reads as a
                    # percentage (0.37 meaning 37%), so the note names the unit error
                    # instead of implying the submitter measured something different.
                    if _wr_claim <= 1.0 and wr >= 5.0:
                        ev["winrate_unit_error"] = True
                        ev["winrate_note"] = (
                            "submitted win rate %s is a 0-1 fraction, not a percentage - "
                            "this field is read as percent, so it would have shown %.2f%%; "
                            "the ledger's %.2f%% over %d net trades is published"
                            % (_wr_claim, _wr_claim, wr, n))
                    else:
                        ev["winrate_note"] = (
                            "submitted win rate %.2f%% disagrees with the ledger's %.2f%% "
                            "(net, %d trades); the ledger rate is published"
                            % (_wr_claim, wr, n))
                # Normalise the unit BEFORE judging the claim (see
                # HEADLINE_WINRATE_TOL_PP): a 0-1 fraction and a percentage that agree
                # are NOT a disagreement, and flagging them would put 28 false chips on
                # the page. Only a genuine gap beyond the tolerance is published.
                _wr_is_frac = (_wr_claim <= 1.0 and wr >= 5.0)
                _wr_norm = round(_wr_claim * 100.0, 2) if _wr_is_frac else round(_wr_claim, 2)
                _wr_delta = round(wr - _wr_norm, 2)
                if abs(_wr_delta) <= HEADLINE_WINRATE_TOL_PP:
                    s.pop("winrate_mismatch", None)
                if abs(_wr_delta) > HEADLINE_WINRATE_TOL_PP:
                    s["winrate_mismatch"] = {
                        "submitted_pct": round(_wr_claim, 2),
                        "submitted_unit": ("fraction" if _wr_is_frac else "percent"),
                        "submitted_pct_normalized": _wr_norm,
                        "ledger_pct": wr,
                        "ledger_n": n,
                        "delta_pp": _wr_delta,
                        "tolerance_pp": HEADLINE_WINRATE_TOL_PP,
                    }
            # A submitted Wilson lower bound inherits the same claim's error; recompute
            # it from the ledger rate so the two published numbers cannot disagree.
            if "wilson95_lower_winrate_pct" in ev and n > 0:
                _p = wr / 100.0
                _z = 1.959963984540054
                _den = 1.0 + _z * _z / n
                _cen = (_p + _z * _z / (2.0 * n)) / _den
                _half = _z * ((_p * (1 - _p) / n + _z * _z / (4.0 * n * n)) ** 0.5) / _den
                _wold = ev.get("wilson95_lower_winrate_pct")
                _wnew = round(max(0.0, _cen - _half) * 100, 2)
                ev["wilson95_lower_winrate_pct"] = _wnew
                if isinstance(_wold, (int, float)) and abs(_wold - _wnew) > 0.05:
                    ev["wilson95_lower_claim_pct"] = _wold
>>>>>>> origin/main
            ev["headline"] = {"n": headline_n, "mean_net_pct": headline_mean,
                              "t": ev.get("t") if headline_n == n and headline_mean == round(mean, 4) else None,
                              "pf": headline_pf}
            # Deltas are recomputed from the CURRENT pass, never read back from ev:
            # a stale ledger_vs_headline_pf from an earlier pass flagged rows whose
            # numbers now agree.
            _hm = (round(mean - headline_mean, 4)
                   if isinstance(headline_mean, (int, float)) else None)
            _hp = (round(pf - headline_pf, 4)
                   if isinstance(headline_pf, (int, float)) and pf is not None else None)
            if _hm is not None and abs(_hm) > 1e-6:
                ev["ledger_vs_headline"] = _hm
            else:
                ev.pop("ledger_vs_headline", None)
            if _hp is not None and abs(_hp) > 1e-6:
                ev["ledger_vs_headline_pf"] = _hp
            else:
                ev.pop("ledger_vs_headline_pf", None)
            # Material disagreement between the submission's headline and this hub's
            # recompute becomes a row-level fact (published in the hub JSON, rendered
            # as a HEADLINE OFF chip, enforced by review tools/publish_gate.py).
            if ((isinstance(_hm, (int, float)) and abs(_hm) > HEADLINE_MEAN_TOL_PP)
                    or (isinstance(_hp, (int, float)) and abs(_hp) > HEADLINE_PF_TOL)):
                s["headline_mismatch"] = {
                    "submitted_n": headline_n,
                    "submitted_mean_net_pct": (round(headline_mean, 4)
                                               if isinstance(headline_mean, (int, float)) else headline_mean),
                    "submitted_pf": headline_pf,
                    "ledger_n": n,
                    "ledger_mean_net_pct": round(mean, 4),
                    "ledger_pf": pf,
                    "delta_mean_pp": _hm,
                    "delta_pf": _hp,
                    "tolerance": {"mean_pp": HEADLINE_MEAN_TOL_PP, "pf": HEADLINE_PF_TOL},
                }
            else:
                # A later pass can bring the numbers into agreement; a flag that
                # survives that is a false accusation on the page.
                s.pop("headline_mismatch", None)
            s["evidence"] = ev
            _tiers = {tr.get("tier") for tr in tr if tr.get("tier")}
            tier = list(_tiers)[0] if len(_tiers) == 1 else None
            if tier is None and default_tier:
                tier = default_tier
            s["status"] = ladder(n, mean, t, pf)
            # FORWARD and PROVEN mean "validated ahead of the data". A bar replay cannot
            # earn those words no matter how good the t-stat is; it caps at CANDIDATE.
            # Only a forward tier may promote: the check used to fire on an exact
            # "BACKTEST" match, so a row whose tiers were MIXED or unstated walked
            # past the cap and the TL;DR's top pick claimed FORWARD on evidence it
            # had never earned (S1_mega_rsi30_20d, 246 trades, tier MIXED).
            if (s["status"] in ("FORWARD", "PROVEN")
                    and str(tier).upper() not in ("PAPER_FORWARD", "LIVE_PAPER")):
                s["status"] = "CANDIDATE"
                s["status_note"] = ("capped: %s evidence cannot be FORWARD/PROVEN"
                                    % (str(tier).upper() if tier else "unstated"))
            # A t that cannot be computed is not a rung cleared. When the dates are
            # lost (n_clusters == 1) the hub publishes t = null, the ladder falls
            # through every t gate, and falsifier_check() can only say "not
            # evaluable" - so a row whose dates vanished ranked ABOVE a row whose t
            # was measured and failed. BOND_TIPS_BREAKEVEN_MOMENTUM (n 195),
            # BOND_FOMC_RATE_DIRECTION_DRIFT (n 39) and FOREX_ZSCORE_REVERSION
            # (n 244) all escaped their own t<2 falsifier that way. ACCUMULATING is
            # a rung above OBSERVE, so cap it: losing dates must not make a row
            # safer. A negative mean still eliminates (that test needs no t).
            if t is None and s["status"] == "ACCUMULATING":
                s["status"] = "OBSERVE"
                s["status_note"] = ("capped: no admissible t (%s) - a row whose "
                                    "significance cannot be measured does not rank"
                                    % (ev.get("t_source") or "no date stamp"))
            # Deflated Sharpe as a GATE, not a badge. The audit is right that a
            # row cannot be catalogued as a candidate when its Sharpe does not
            # survive the number of variants tried. deflated_sharpe() already
            # returns the number (it is imported from audit3_tribunal and was
            # only being reported); this makes it bind.
            _cl = s.get("asset_class")
            _cl_trials = _CLASS_TRIALS.get(_cl, 0) if isinstance(_CLASS_TRIALS, dict) else 0
            _mint = mint_evidence_dsr(ev, max(2, TRIAL_COUNT), _cl_trials)
            if _mint:
                _dsr, _dsr_cls = _mint["board"], _mint["class"]
                # The DSR is not one number: V (how many trials the Sharpe is
                # deflated against) is a CHOICE. Counting every variant on the
                # board is the strict reading; counting only the row's own asset
                # class is the permissive one. Publishing a single scalar and a
                # pass/fail at 0.95 hides that the answer can flip between them.
                # So compute both, store both, and when they straddle the
                # threshold say INDETERMINATE instead of pretending to a verdict.
<<<<<<< HEAD
                ev["dsr_convention"] = "V = all board variants (%d)" % _dsr["n_trials"]
                if _dsr_cls:
                    ev["dsr_convention"] = ("V = %d board variants (strict) / "
                                            "%d same-class variants (permissive)"
                                            % (_dsr["n_trials"], _dsr_cls["n_trials"]))
=======
                # N and V are different objects. This string used to call the
                # trial count "V"; it now states the dispersion (V_row = 1/n)
                # and the trial count separately, so a reader cannot mistake
                # one for the other (docs/DSR_PBO_CONTRACT.md, two-bases rule).
                ev["dsr_convention"] = ("SR0 = bracket(N)*sqrt(V_row); V_row = 1/n = %.8f; "
                                        "N = %d; n = %d"
                                        % (_dsr["v"], _dsr["n_trials"], _dsr["n"]))
                if _dsr_cls:
                    ev["dsr_convention"] += (" / same-class N = %d"
                                             % _dsr_cls["n_trials"])
>>>>>>> origin/main
                    if ((_dsr["dsr"] < DSR_THRESHOLD)
                            != (_dsr_cls["dsr"] < DSR_THRESHOLD)):
                        s["dsr_indeterminate"] = True
                        ev["dsr_indeterminate"] = True
<<<<<<< HEAD
                if (_dsr["dsr"] < DSR_THRESHOLD
                        and s["status"] in ("PROVEN", "FORWARD", "CANDIDATE")):
                    s["status_before_dsr"] = s["status"]
                    s["status"] = "OBSERVE"
                    s["status_source"] = ("deflated Sharpe %.3f < %.2f over %d trials"
                                          % (_dsr["dsr"], DSR_THRESHOLD, _dsr["n_trials"]))
                    s["status_note"] = (
                        "deflated Sharpe %.3f does not survive the %d variants this "
                        "board has tested (threshold %.2f), so the row is not ranked"
                        % (_dsr["dsr"], _dsr["n_trials"], DSR_THRESHOLD))
=======
                # The contract binds the gate at N=110 AND N=296; a row that
                # clears only its own board count (233) has picked the
                # friendlier denominator and may not stay promoted.
                _fail_at = [N for N in (110, 296)
                            if (ev.get("dsr_at_n") or {}).get(str(N), 0.0) < DSR_THRESHOLD]
                if ((_dsr["dsr"] < DSR_THRESHOLD or _fail_at)
                        and s["status"] in ("PROVEN", "FORWARD", "CANDIDATE")):
                    s["status_before_dsr"] = s["status"]
                    s["status"] = "OBSERVE"
                    if _fail_at:
                        s["status_source"] = (
                            "deflated Sharpe %.4f at N=%d, %.4f at N=%d, "
                            "%d trials: below %.2f at N=%s"
                            % (_dsr["dsr"], _dsr["n_trials"],
                               (ev.get("dsr_at_n") or {}).get("110", 0.0), 110,
                               _dsr["n_trials"], DSR_THRESHOLD,
                               ",".join(map(str, _fail_at))))
                    else:
                        s["status_source"] = ("deflated Sharpe %.3f < %.2f over %d trials"
                                              % (_dsr["dsr"], DSR_THRESHOLD, _dsr["n_trials"]))
                    if _fail_at:
                        s["status_note"] = (
                            "deflated Sharpe %.4f at N=%d and %.4f at N=%d (V_row = 1/n = %.8f, "
                            "n = %d, %s); the contract binds both N=110 and N=296, so the row is "
                            "not ranked"
                            % (_dsr["dsr"], _dsr["n_trials"],
                               (ev.get("dsr_at_n") or {}).get("296", float("nan")), 296,
                               _dsr["v"], _dsr["n"], _dsr["impl"]))
                    else:
                        s["status_note"] = (
                            "deflated Sharpe %.3f does not survive the %d variants this "
                            "board has tested (threshold %.2f), so the row is not ranked"
                            % (_dsr["dsr"], _dsr["n_trials"], DSR_THRESHOLD))
>>>>>>> origin/main
                    if s.get("dsr_indeterminate") and _dsr_cls:
                        s["status_note"] += (
                            " - INDETERMINATE: the same ledger reads %.3f when V is "
                            "the %d same-class variants, which is on the other side of "
                            "the threshold; the demotion is the conservative reading, "
                            "not a measured fail"
                            % (_dsr_cls["dsr"], _dsr_cls["n_trials"]))
            # E0.3 degenerate-ledger gate. A ledger whose net_pct takes almost no
            # distinct values cannot support ANY verdict - not a promotion and not a
            # kill. PC-01 is 43 trades over 6 distinct returns, one of them repeated
            # 20x across different tickers and dates; its t, PF and status are all
            # arithmetic on a number that was printed repeatedly. A fixed stop is the
            # legitimate version of that shape and clears the distinct floor (the
            # exemption is explicit in _degenerate_ledger).
            _gate = None          # set when a data-integrity gate below reclassifies
            _deg = _degenerate_ledger(nets, ev)
            if _deg:
                ev["distinct_returns"] = _deg["distinct"]
                ev["distinct_share"] = _deg["distinct_share"]
                if _deg["degenerate"]:
                    ev["degenerate_ledger"] = {
                        "distinct": _deg["distinct"], "n": _deg["n"],
                        "distinct_share": _deg["distinct_share"],
                        "modal_value": _deg.get("modal_value"),
                        "modal_count": _deg.get("modal_count")}
                    if s["status"] != "RETIRED":
                        s["status_before_degenerate"] = s["status"]
                        s["status"] = "BLOCKED_ON_DATA"
                        s["status_source"] = "degenerate ledger"
                        _gate = "degenerate ledger"
                        s["status_note"] = (
                            "BLOCKED_ON_DATA: %d trades carry only %d distinct net "
                            "returns (%.0f%% distinct, floors are %d and %.0f%%); the "
                            "value %.4f appears %d times, so the ledger is one number "
                            "accidentally repeated rather than a measurement. No verdict "
                            "is published from it - not a promotion and not a kill."
                            % (_deg["n"], _deg["distinct"], 100 * _deg["distinct_share"],
                               DEGENERATE_MIN_DISTINCT, 100 * DEGENERATE_MAX_DISTINCT_SHARE,
                               _deg.get("modal_value") or 0.0, _deg.get("modal_count") or 0))
                elif _deg.get("stop_exempt"):
                    ev["degenerate_exempt"] = ("fixed stop %.2f%% booked %d times; "
                                               "%d distinct returns clears the floor"
                                               % (_deg.get("stop_level") or 0.0,
                                                  _deg.get("modal_count") or 0,
                                                  _deg["distinct"]))
            # E0.4 price-reproduction gate. Fires only on a CONTRADICTION: the trade
            # states an entry price that no documented series on that date supports.
            # A symbol this cache has no bars for is NOT_EVALUABLE, never a fail.
            _pr = _price_reproduction(tr) if tr else None
            if _pr and _pr["priced"]:
                ev["price_reproduction"] = {
                    "priced": _pr["priced"], "mismatch": _pr["mismatch"],
                    "mismatch_share": _pr["mismatch_share"],
                    "unevaluable": _pr["unevaluable"],
                    "coverage": _pr["coverage"],
                    "tolerance_pct": 100 * PRICE_REPRO_TOL,
                    "worst": _pr["worst"]}
                if _pr["blocked"] and s["status"] != "RETIRED":
                    s["status_before_price"] = s["status"]
                    s["status"] = "BLOCKED_ON_DATA"
                    s["status_source"] = "entry price does not reproduce"
                    _gate = "entry price does not reproduce"
                    s["status_note"] = (
                        "BLOCKED_ON_DATA: %d of %d priceable trades (%.0f%%) state an "
                        "entry_px that no documented OHLC series on that date matches "
                        "within %.0f%%; worst %s %s at %+.1f%%. The ledger contradicts "
                        "its own prices, so its return is not a measurement."
                        % (_pr["mismatch"], _pr["priced"],
                           100 * (_pr["mismatch_share"] or 0), 100 * PRICE_REPRO_TOL,
                           html.escape(str((_pr["worst"] or ["?"])[0])),
                           html.escape(str((_pr["worst"] or ["", 0, ""])[2])),
                           100 * ((_pr["worst"] or ["", 0])[1])))
            elif _pr:
                ev["price_reproduction"] = {"priced": 0, "unevaluable": _pr["unevaluable"],
                                            "coverage": 0.0,
                                            "note": "no panel for this symbol - gate not "
                                                    "evaluable, not failed"}
            s["evidence"] = ev
            # A family-proxy measurement is evidence about the FAMILY, not about the
            # row's own rule on its own symbols, so it may neither promote nor kill the
            # row. Without this cap the scanner silently eliminated 6 rows and promoted
            # 1 on a proxy - the ladder must only move on the rule's own trades.
            # A data-integrity gate outranks the generic attribution: a row blocked
            # because its ledger is degenerate or its prices contradict the panel
            # must not be re-described as "computed from ledger" (nor downgraded to a
            # mere proxy OBSERVE), because that erases the reason it is unranked.
            if _gate:
                pass
<<<<<<< HEAD
=======
            elif s.get("status_before_dsr"):
                # Keep the DSR demotion's own reason: it names the count at which
                # the row failed. Re-labelling it "computed from ledger" erases
                # exactly the fact the gate was added to publish.
                pass
>>>>>>> origin/main
            elif str(ev.get("measure_note") or "").startswith("family-proxy"):
                s["status"] = "OBSERVE"
                s["status_source"] = "proxy measurement - ladder not applied"
            else:
                s["status_source"] = "computed from ledger"
            # A withdrawal outranks the ladder. The submitter retracted the row (it
            # shipped ELIMINATED/RETIRED), so its old ledger is not a licence to
            # promote it back: only NEW forward-tier evidence can reopen it, which
            # is the same rule that lets a forward ledger outrank a backtest one.
            _fwd = any(str(tr.get("tier") or "").upper() in ("PAPER_FORWARD", "LIVE_PAPER")
                       for tr in tr)
            if s.get("status_submitted") in WITHDRAW_STATUSES and not _fwd:
                s["status_before_withdraw"] = s["status"]
                s["status"] = s["status_submitted"]
                s["status_source"] = "submission (withdrawn)"
                s["status_note"] = ("withdrawn by %s: %s"
                                    % (s.get("agent") or "submitter",
                                       (s.get("submission_note") or "no reason given")[:240]))


def ingest():
    files = sorted(glob.glob(os.path.join(SUB, "*.json")))
    errors, rows, agents = [], [], []
    for p in files:
        try:
            with open(p) as fh:
                d = json.load(fh)
        except Exception as e:
            errors.append(f"{os.path.basename(p)}: unreadable ({e})")
            continue
        if d.get("protocol") != "strategy-record/v1":
            errors.append(f"{os.path.basename(p)}: protocol must be strategy-record/v1")
            continue
        agents.append(d.get("agent") or os.path.basename(p)[:-5])
        for s in d.get("strategies", []):
            missing = [k for k in MANDATORY if s.get(k) in (None, "")]
            if missing:
                errors.append(f"{d.get('agent')}/{s.get('id', '?')}: missing {','.join(missing)}")
                continue
            if s["asset_class"] not in CLASSES:
                errors.append(f"{d.get('agent')}/{s['id']}: bad asset_class {s['asset_class']}")
                continue
            if s["status"] not in STATUSES:
                errors.append(f"{d.get('agent')}/{s['id']}: bad status {s['status']}")
                continue
            ev = s.get("evidence") or {}
            s = dict(s)
            s["agent"] = d.get("agent")
            s["source_file"] = os.path.basename(p)
            # A submitter may WITHDRAW its own row (ELIMINATED/RETIRED). Re-laddering
            # the ledger later would quietly promote it back, so the submitted status
            # is captured here, before reclassify_from_trades() overwrites `status`.
            if s.get("status") in WITHDRAW_STATUSES:
                s["status_submitted"] = s["status"]
                s["submission_note"] = (s.get("status_note") or s.get("notes")
                                        or (s.get("evidence") or {}).get("notes"))
            s["code_path"] = (s.get("code_path") or s.get("source_doc")
                              or (d.get("code_path") if isinstance(d.get("code_path"), str) else ""))
            rows.append(s)
    # The ledger is the source of truth. If per-trade rows exist, recompute n / mean / t
    # from them and derive the status from the pre-registered ladder - never trust a
    # headline that shipped alongside its own trades, because the two can disagree.
    reclassify_from_trades(rows)

    # One id must appear once. Keep the copy with the most trades (freshest evidence)
    # and record the collision instead of silently rendering two rows.
    _byid = {}
    _deduped = []
    for s in rows:
        prev = _byid.get(s["id"])
        if prev is None:
            _byid[s["id"]] = s
            _deduped.append(s)
            continue
        keep, drop = (s, prev) if len(((s.get("evidence") or {}).get("trades") or [])) > \
            len(((prev.get("evidence") or {}).get("trades") or [])) else (prev, s)
        if not keep.get("data_kind") and drop.get("data_kind"):
            keep["data_kind"] = drop["data_kind"]
        # A forward_window declaration on ANY copy of an id is a submitter intent
        # to track that row forward. Union it across duplicates so the flag is
        # never lost just because the copy with the most trades did not carry it.
        if not keep.get("forward_window") and drop.get("forward_window"):
            keep["forward_window"] = True
        # A forward_window declaration on ANY copy of an id is a submitter intent
        # to track that row forward. Union it across duplicates so the flag is
        # never lost just because the copy with the most trades did not carry it.
        if not keep.get("forward_window") and drop.get("forward_window"):
            keep["forward_window"] = True
        NOTES.append("%s: duplicate id %s - kept the copy with n=%s"
                     % (s.get("agent"), s["id"], (keep.get("evidence") or {}).get("n")))
        if keep is s:
            _deduped[_deduped.index(prev)] = s
            _byid[s["id"]] = s
    rows = _deduped

    # duplicate registrations are surfaced, never dropped
    seen = {}
    for s in rows:
        key = (s["asset_class"], slug(s["name"]))
        seen.setdefault(key, []).append(s)
    for key, group in seen.items():
        if len(group) > 1:
            names = ", ".join(sorted({g["agent"] for g in group}))
            for s in group:
                s["duplicate_of"] = [g["id"] for g in group if g["id"] != s["id"]]
                s["cross_agent"] = names
    return rows, errors, agents


def is_alias(s):
    """An alias row declares that two agents are the same desk. It is a fact about the
    fleet, not a strategy: it must not be counted, pooled, or listed as a pick."""
    return bool(s.get("alias_of")) or "alias" in str(s.get("name", "")).lower()


def has_ledger(s):
    """Trackable only if it ships per-trade rows (PROTOCOL.md, Evidence minimum v1.1).

    A submitted n/mean/t triple with no rows behind it is a claim, not evidence: nobody
    can re-derive it, check the entry times, or see whether one trade carried the mean.
    """
    ev = s.get("evidence") or {}
    return isinstance(ev.get("trades"), list) and len(ev["trades"]) > 0


def linkable(cp):
    """A path the page may turn into a link.

    os.path.exists() is not enough: it returns True for a directory, which is how
    `tools/ml_lab_poc/` shipped as three "source" links that open a file listing.
    Only a regular file with a code extension can be someone's implementation.
    """
    cp = str(cp or "")
    if not cp:
        return False
    p = os.path.join(ROOT, cp)
    return os.path.isfile(p) and cp.endswith((".py", ".pine", ".sh", ".ipynb"))


def _source_doc_ok(s):
    """A source_doc exists somewhere under the repo root (doc, not code)."""
    rel = str(s.get("source_doc") or "")
    return bool(rel) and os.path.exists(os.path.join(ROOT, rel.lstrip("/").replace("/", os.sep)))


def code_link_audit(rows):
    """Every code_path that is not a code file in this repo.

    A row is only auditable when its code_path resolves to a file somebody can
    open. A path that names a file on its author's machine, or a directory, is a
    claim, not code: the page must not link it, and a build must say so out loud
    instead of shipping 150 rows that look sourced and are not.
    """
    out = []
    for s in rows:
        cp = str(s.get("code_path") or "")
        if cp and not linkable(cp):
            out.append((s.get("agent"), s["id"], cp))
    return out


def report_code_links(rows, limit=12):
    """Print the code-link audit. Returns how many code_paths do not resolve.

    A warning, not an error, on purpose: a lane may pre-register a rule before
    it commits its engine, and that must not take the whole page down. Pass
    --strict-links to make --check fail on it instead.
    """
    bad = code_link_audit(rows)
    if not bad:
        print("code links: every code_path resolves to a file in this repo")
        return 0
    good = sum(1 for s in rows
               if str(s.get("code_path") or "")
               and os.path.exists(os.path.join(ROOT, str(s["code_path"]))))
    print("WARN: %d of %d code_path(s) are not files in this repo "
          "(%d resolve). The page shows those as absent, never as a link."
          % (len(bad), len(rows), good))
    per_agent = {}
    for ag, _, _ in bad:
        per_agent[ag] = per_agent.get(ag, 0) + 1
    print("  by agent: " + ", ".join("%s=%d" % (k, v)
                                     for k, v in sorted(per_agent.items())))
    for ag, sid, cp in bad[:limit]:
        print("  - %s/%s: %s" % (ag, sid, cp))
    if len(bad) > limit:
        print("  +%d more" % (len(bad) - limit))
    return len(bad)


def class_capital_book(trades):
    """One equal-weight daily book across whatever legs a class had open.

    A class mean pools trades from many rules whose holding periods overlap, so
    adding their per-trade percentages would pretend one account took every leg
    at full size. This instead accrues each trade's net % evenly across its
    holding days, equal-weights the legs open on each calendar day, compounds
    those daily returns, and reports the peak-to-trough drawdown of that curve
    and how many legs were open. net_pct already carries the modelled round-trip
    cost. It is a hypothetical basket of every ledger row, not a book anyone ran:
    it ignores borrow, capacity and the fact that correlated legs fall together,
    so read the drawdown as a floor on risk and the return as a ceiling.
    """
    daily = {}
    dated = 0
    for t in trades:
        v = _trade_net(t)
        if v is None:
            continue
        a = _trade_entry_key(t)
        b = _trade_exit_key(t)
        try:
            a = _dt.date.fromisoformat(str(a)[:10])
        except Exception:
            continue
        try:
            b = _dt.date.fromisoformat(str(b)[:10]) if b else a
        except Exception:
            b = a
        if b < a:
            b = a
        hold = max(1, (b - a).days)
        dated += 1
        for i in range(hold):
            day = a + _dt.timedelta(days=i)
            daily.setdefault(day, []).append(v / hold)
    if not daily:
        return None
    days = sorted(daily)
    nav = peak = 1.0
    mdd = 0.0
    legs = []
    for day in days:
        xs = daily[day]
        legs.append(len(xs))
        nav *= 1.0 + (sum(xs) / len(xs)) / 100.0
        if nav > peak:
            peak = nav
        if peak > 0:
            dd = (peak - nav) / peak
            if dd > mdd:
                mdd = dd
    span = (days[-1] - days[0]).days
    ann = None
    if span > 0 and nav > 0:
        ann = (nav ** (365.25 / span) - 1.0) * 100.0
    return {"n": dated, "first": days[0].isoformat(), "last": days[-1].isoformat(),
            "days": span, "nav_multiple": round(nav, 4),
            "max_dd_pct": round(mdd * 100.0, 2),
            "ann_return_pct": round(ann, 2) if ann is not None else None,
            "avg_open_legs": round(sum(legs) / len(legs), 2),
            "max_open_legs": max(legs)}


def class_performance(rows):
    """Closed-trade evidence pooled per asset class.

    Pooling is fixed-effect across disjoint strategy strata: the mean is n-weighted and
    each strategy's standard error is recovered from its own (mean, t) pair, SE = |mean|/|t|.
    This is deliberately NOT a per-trade t and does not replace the day-clustered t; it
    only stops one thin strategy from making a whole class look stronger than it is.
    A class with no closed trades reports closed_n = 0 and no mean/t rather than a zero.

    Since 2026-12-07 the block also publishes what the class's pooled mean cannot say
    by itself: pooled_pf (gross win / gross loss over the deduplicated ledger) and a
    capital-scaled book (capital_max_dd_pct, avg/max open legs). Five rows shipped the
    same fill twice; the class totals are deduplicated here and the count is reported
    in duplicate_fills_removed so the difference from closed_n is visible.
    """
    # A fill can be published under two asset classes: CM-05 (COMMODITY) and ET-10
    # (ETF) are the same 170 GC=F/SI=F fills. The per-class ledgers are deduplicated
    # WITHIN a class, so a row whose ledger crosses a class boundary makes the class
    # strip read as disjoint evidence when it is not. Counted from the pair audit
    # (identical / contained / overlapping ledgers), not from raw date coincidences:
    # two unrelated rules on SPY share dates without being each other's evidence.
    _lt_audit = cross_ledger_audit(rows)
    _xclass_rows = {rid: blk for rid, blk in _lt_audit["per_row"].items()
                    if blk.get("cross_class")}
    out = {}
    for c in CLASSES:
        rs = [s for s in rows if s["asset_class"] == c]
        if not rs:
            continue
        num = den = var = 0.0
        with_ev = 0
        baselines = 0
        pooled = []
        for s in rs:
            if str(s.get("id") or "").startswith("BH-"):
                # A baseline is the yardstick, not a claim. Pooling it printed
                # CRYPTO +1.50% (t 1.53) where the rules themselves are
                # +0.05% (t 0.21), and did the same to EQUITY and ETF: the
                # class strip was reporting the benchmark as if it were skill.
                baselines += 1
                continue
            ev = s.get("evidence") or {}
            n = ev.get("n") or 0
            m = ev.get("mean_net_pct")
            t = ev.get("t")
            if not n:
                continue
            if not has_ledger(s):
                continue  # aggregate-only claim: excluded from every headline number
            with_ev += 1
            den += n
            for tr in (ev.get("trades") or []):
                pooled.append(tr)
            if isinstance(m, (int, float)):
                num += n * m
                if isinstance(t, (int, float)) and t:
                    se = abs(m) / abs(t)
                    var += (n * se) ** 2
        pm = (num / den) if den else None
        pt = None
        if den and var:
            se_pool = (var ** 0.5) / den
            if se_pool:
                pt = pm / se_pool
        pooled, dup_removed = _dedupe_trades(pooled)
        nets = [v for v in (_trade_net(t) for t in pooled) if v is not None]
        gross_win = sum(v for v in nets if v > 0)
        gross_loss = -sum(v for v in nets if v < 0)
        pf = (gross_win / gross_loss) if gross_loss > 0 else None
        lmean = (sum(nets) / len(nets)) if nets else None
        # Entry-day clustered t of the deduped class ledger: rows enter many
        # symbols on one day, so per-trade independence would overstate this.
        by_day = {}
        for t_ in pooled:
            v = _trade_net(t_)
            k = _trade_entry_key(t_)
            if v is None or not k:
                continue
            by_day.setdefault(str(k)[:10], []).append(v)
        cmeans = [sum(v) / len(v) for v in by_day.values() if v]
        lct = None
        if len(cmeans) >= 3:
            mu = sum(cmeans) / len(cmeans)
            sd = (sum((x - mu) ** 2 for x in cmeans) / (len(cmeans) - 1)) ** 0.5
            if sd > 0:
                lct = round(mu / (sd / len(cmeans) ** 0.5), 2)
        _xclass = sum(min(int(_xclass_rows[s["id"]].get("shared") or 0),
                          int((s.get("evidence") or {}).get("n") or 0))
                      for s in rs if s["id"] in _xclass_rows)
        book = class_capital_book(pooled)
        rec = {"strategies": len(rs), "with_closed_evidence": with_ev,
               "baselines_excluded": baselines, "closed_n": int(den),
               "mean_net_pct": round(pm, 4) if pm is not None else None,
               "pooled_t": round(pt, 2) if pt is not None else None,
               "ledger_n": len(nets),
               "ledger_mean_net_pct": round(lmean, 4) if lmean is not None else None,
               "ledger_cluster_t": lct,
               "duplicate_fills_removed": dup_removed,
               "cross_class_shared_fills": _xclass,
               "pooled_pf": round(pf, 3) if pf is not None else None}
        if book:
            rec.update({"capital_n": book["n"], "capital_days": book["days"],
                        "capital_max_dd_pct": book["max_dd_pct"],
                        "capital_nav_multiple": book["nav_multiple"],
                        "capital_ann_return_pct": book["ann_return_pct"],
                        "capital_avg_open_legs": book["avg_open_legs"],
                        "capital_max_open_legs": book["max_open_legs"],
                        "capital_method": ("equal-weight daily across the legs open that "
                                           "day, net of modelled cost")})
        out[c] = rec
    return out




_SPY = {}


def spy_series():
    """SPY daily closes, cached. The benchmark every row is judged against."""
    if _SPY:
        return _SPY
    # 2026-12-04: prefer the full-history hub_scan cache (1993+). The research_cache
    # copy held only 2021-12-06+ and deflated every benchmark (5y return annualized
    # over a 45y window). Longest available series wins by position, not content.
    for rel in ("data/cache/hub_scan/SPY_1d.csv", "data/cache/etf_fwd/SPY_1d.csv",
                "data/cache/buyhold/SPY_1d.csv", "data/cache/live_daily/SPY.csv",
                "data/cache/live_daily/SPY_1d.csv", "data/research_cache/SPY.csv"):
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            continue
        try:
            rr = list(csv.reader(open(p)))
            hdr = [h.strip().lower() for h in rr[0]]
            di = next(i for i, h in enumerate(hdr) if "date" in h or "datetime" in h)
            ci = next(i for i, h in enumerate(hdr) if h == "close")
            for r in rr[1:]:
                try:
                    _SPY[r[di][:10]] = float(r[ci])
                except (ValueError, IndexError):
                    pass
            break
        except (OSError, StopIteration):
            continue
    if not _SPY:
        # A worktree without the gitignored cache would otherwise report every row as
        # "no benchmark" and silently drop the laggards from the page.
        try:
            import yfinance as yf
            df = yf.download("SPY", period="10y", interval="1d", progress=False,
                             auto_adjust=False)
            if getattr(df.columns, "nlevels", 1) > 1:
                df.columns = [c[0] for c in df.columns]
            for ts_, row in df.dropna().iterrows():
                _SPY[str(ts_)[:10]] = float(row["Close"])
        except Exception:
            pass
    return _SPY


def _dts(x):
    s = str(x or "").replace("Z", "+00:00")
    try:
        return _dt.datetime.fromisoformat(s)
    except ValueError:
        try:
            return _dt.datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None


_SERIES = {}

# A crypto rule judged against SPY is measured against the wrong instrument: it can
# "beat the index" while losing to simply holding the coin it trades. Same-asset
# buy-and-hold is the only baseline that answers "was the rule worth running?".
<<<<<<< HEAD
CLASS_BENCH = {"CRYPTO": ("BTC-USD", "BTC buy-and-hold"),
               "MEMECOIN": ("BTC-USD", "BTC buy-and-hold"),
               "COMMODITY": ("GLD", "GLD buy-and-hold"),
               "BOND": ("TLT", "TLT buy-and-hold"),
               "FOREX": ("EURUSD=X", "EUR/USD buy-and-hold"),
               "EQUITY": ("SPY", "SPY buy-and-hold"),
               "ETF": ("SPY", "SPY buy-and-hold")}
=======
# The class -> buy-and-hold series map lives in tools/class_benchmarks.json so the
# generator and the published-artifact gate (tools/check_class_benchmarks.py) read
# ONE declaration. A missing file is a build failure, never an excuse to fall back
# to SPY: that silent fallback retagged 223 rows on 2026-12-08T03:39Z.
CLASS_BENCH_MAP = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "class_benchmarks.json")
try:
    with open(CLASS_BENCH_MAP, encoding="utf-8") as _cb_fh:
        _CB = json.load(_cb_fh)
except (OSError, ValueError) as _cb_exc:
    raise RuntimeError("class benchmark map %s unreadable: %r"
                       % (CLASS_BENCH_MAP, _cb_exc))
CLASS_BENCH = {c: (v["series"], v["label"]) for c, v in _CB["classes"].items()}
# Published copy per series, DECLARED in the map: building a filename from a symbol
# is the pattern panel-filename-guard banned (EURUSD_X vs EURUSD=X resolved to a
# 2021-only file). Series -> published filename.
CLASS_PANELS = {v["series"]: v["panel"] for v in _CB["classes"].values()
                if v.get("panel")}
# Classes with no defensible buy-and-hold series at all. An option position has
# nothing to hold, so any "excess" for an OPTIONS row is invented by the choice of
# baseline. Those rows publish the absence and SUPPRESS the verdict instead of
# defaulting it to a substituted series.
NO_CLASS_BENCH = {c: v["reason"]
                  for c, v in _CB.get("no_class_benchmark", {}).items()}
# data/cache/ is gitignored, so a verdict whose panel lives only there cannot be
# re-derived from a checkout. publish_class_panels() writes the exact series the
# run used here, and class_benchmarks_block() names the file + window per class.
CLASS_PANEL_DIR = os.path.join(HUB, "class_benchmarks")
_SERIES_SRC = {}
>>>>>>> origin/main


def close_series(sym):
    """Daily closes for one cached symbol, or {} when the cache is absent.

    Resolve through panel_paths.panel_file(), never by building the filename: the
    panel stores two spellings of the same instrument (EURUSD=X_1d.csv holds 5,971
    rows from 2003; EURUSD_X_1d.csv holds 1,300 from 2021), so a hand-built name can
    silently measure a FOREX rule against a series with no in-sample period.
    """
    if sym in _SERIES:
        return _SERIES[sym]
    out = {}
    paths = []
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from tools.panel_paths import panel_file
        got = panel_file(sym)
        if got:
            paths.append(got)
    except Exception:
        pass
    # Direct spellings as well as the resolver: panel_paths imports pandas for its
    # row-count check, and a numpy/pandas import that fails under AV (observed
    # "DLL load failed ... Access is denied") used to leave only the live_daily
    # path, producing an EMPTY class series and a silent SPY fallback benchmark
    # (BOND_TLT_TREND read 8.7 LAGS instead of -0.1 BEATS). The class baseline is
    # loadable straight from the hub_scan panel, so try it explicitly.
    paths.append(os.path.join(ROOT, "data", "cache", "hub_scan", "%s_1d.csv" % sym))
    paths.append(os.path.join(ROOT, "data", "cache", "live_daily", "%s.csv" % sym))
    for p in paths:
        if not os.path.exists(p):
            continue
        got = {}
        try:
            rr = list(csv.reader(open(p)))
            hdr = [h.strip().lower() for h in rr[0]]
            di = next(i for i, h in enumerate(hdr) if "date" in h)
            ci = hdr.index("close")
            for r in rr[1:]:
                try:
                    got[r[di][:10]] = float(r[ci])
                except (ValueError, IndexError):
                    pass
        except (OSError, StopIteration, ValueError):
            continue
        if got:
            out = got
<<<<<<< HEAD
=======
            _SERIES_SRC[sym] = p
>>>>>>> origin/main
            break
    _SERIES[sym] = out
    return out


def benchmark_vs_spy(s):
    """Annualised excess over the row's OWN class buy-and-hold on its OWN window.

    Per-trade means hide the question a user actually asks: would holding the
    asset have beaten this? Both sides are compounded over the same first-entry-
    to-last-exit dates. The baseline is per-class (BTC for CRYPTO, GLD for
    COMMODITY, TLT for BOND, EUR/USD for FOREX, SPY for EQUITY/ETF), because a
    crypto rule judged against SPY can "beat the index" while losing to the coin.
    Rows with fewer than 5 dated trades or under ~6 weeks get no verdict.

    Compounding is vintage-cohort: legs are grouped by their entry (rebalance)
    vintage and the cohorts' equal-weight mean returns are compounded, so
    overlapping-hold rules (6 legs open at once) are not double-counted. Legs that
    re-enter DAILY into a multi-day hold defeat that grouping (each vintage holds
    one leg, yet ~21 legs share the same capital), so those are chained on a
    non-overlapping subsequence instead - otherwise 1,859 legs of a 21-day hold
    multiplied out to +205,978%/yr.
    """
    tr = [x for x in ((s.get("evidence") or {}).get("trades") or [])
          if isinstance(x.get("net_pct"), (int, float))]
    rows = []
    for x in tr:
        e = None
        x_ = None
        for ek, nk in (("exit_ts", "entry_ts"), ("exit_date", "entry_date"),
                       ("exit_utc", "entry_utc")):
            e = _dts(x.get(nk))
            x_ = _dts(x.get(ek))
            if e is not None or x_ is not None:
                break
        d = x_ or e
        if d is None:
            continue
        rows.append((e or d, x_ or e, x["net_pct"]))
    if len(rows) < 5:
        return None
    rows.sort(key=lambda r: (r[0], r[1]))
<<<<<<< HEAD
    sym, bench_label = CLASS_BENCH.get(str(s.get("asset_class") or "").upper(),
                                       ("SPY", "SPY buy-and-hold"))
    base = close_series(sym)
    if base:
        spy = base
    else:
        # Never present a substitute as the named class baseline: an empty TLT
        # series once made a bond row read as "lags SPY" with no trace of why.
        spy = spy_series()
        print("WARN class baseline %s unavailable for %s; falling back to SPY"
              % (sym, s.get("id")))
        bench_label = "%s unavailable - SPY used" % bench_label
    if not spy:
        return None
=======
    cls = str(s.get("asset_class") or "").upper()
    spec = CLASS_BENCH.get(cls)
>>>>>>> origin/main
    # Window: first ENTRY to last EXIT (was first exit, which silently shifted the
    # start later than the strategy actually committed capital).
    a = rows[0][0].date().isoformat()
    b = rows[-1][1].date().isoformat()
<<<<<<< HEAD
    ks = [k for k in spy if a <= k <= b]
    yrs = (rows[-1][1] - rows[0][0]).days / 365.25
    if len(ks) < 2 or yrs <= 0.12:
=======
    yrs = (rows[-1][1] - rows[0][0]).days / 365.25
    if yrs <= 0.12:
>>>>>>> origin/main
        return None
    # Vintage-cohort compounding: group legs by rebalance vintage (entry date).
    # Overlapping-hold rows (e.g. ETF-SWEEP-1: hold 42d over 21d steps => 6 legs
    # open at once) were previously compounded sequentially, double-counting the
    # capital each period. Equal-weight mean per vintage cohort, then compound the
    # cohorts. For non-overlapping ledgers each cohort is one trade, so this is
    # identical to the old product.
    _holds = sorted((x - e).days for e, x, _ in rows if (x - e).days > 0)
    _gaps = sorted((rows[i][0] - rows[i - 1][0]).days for i in range(1, len(rows)))
    _gaps = [g for g in _gaps if g > 0]
    _uniq = len({e.date() for e, _, _ in rows}) == len(rows)
    _ovl = bool(_uniq and _holds and _gaps
                and _holds[len(_holds) // 2] > 2 * _gaps[len(_gaps) // 2])
    method = "vintage-portfolio-compounded (cohort mean, entry-date vintages)"
    if _ovl:
        hold = _holds[len(_holds) // 2]
        keep, last = [], None
        for e, _x, pct in rows:
            if last is None or (e - last).days >= hold:
                keep.append(pct)
                last = e
        eq = 1.0
        for pct in keep:
            eq *= (1 + pct / 100.0)
        method = ("non-overlapping chain (%d of %d legs; %dd hold vs daily entry, "
                  "overlapping legs would double-count capital)" % (len(keep), len(rows), hold))
    else:
        cohorts = {}
        for e, ex, pct in rows:
            cohorts.setdefault(e.date().isoformat(), []).append(pct)
        eq = 1.0
        for key in sorted(cohorts):
            pcts = cohorts[key]
            eq *= (1 + (sum(pcts) / len(pcts)) / 100.0)
    # A ledger with a sub -100% cohort drives compounded equity to zero or below;
    # a fractional power of a negative base is complex, so clamp to a total loss.
    strat = -100.0 if eq <= 0 else (eq ** (1 / yrs) - 1) * 100
<<<<<<< HEAD
    bench = ((spy[ks[-1]] / spy[ks[0]]) ** (1 / yrs) - 1) * 100
=======
>>>>>>> origin/main
    # A row that IS the benchmark cannot beat it. BH-SPY reported "beats SPY
    # +2.6%/yr" because its own returns come from its buyhold cache while the
    # right-hand side comes from the SPY series - same instrument, two sources.
    # That number has to be zero by construction, so say what the row is instead
<<<<<<< HEAD
    # of inventing an excess for it.
    # Every BH-* row IS a buy-and-hold baseline, so measuring it against the
    # class baseline is measuring it against itself: BH-BTC read "LAGS BTC
    # buy-and-hold -0.9%/yr" once the per-class baselines landed. Only BH-SPY
    # was special-cased before, because SPY was the only baseline in use.
    is_bench = str(s.get("id") or "").upper().startswith("BH-")
    return {"benchmark": bench_label, "window": "%s to %s" % (a, b),
            "ann_method": method, "overlapping_holds": _ovl,
            "strat_ann_pct": round(strat, 1), "bench_ann_pct": round(bench, 1),
            "excess_ann_pct": 0.0 if is_bench else round(strat - bench, 1),
            "verdict": "IS_BENCHMARK" if is_bench else
                       ("LAGS_BENCHMARK" if strat < bench else "BEATS_BENCHMARK")}
=======
    # of inventing an excess for it. Every BH-* row is a buy-and-hold baseline, so
    # measuring it against the class baseline is measuring it against itself
    # (BH-BTC read "LAGS BTC buy-and-hold -0.9%/yr" once per-class baselines landed).
    is_bench = str(s.get("id") or "").upper().startswith("BH-")
    out = {"window": "%s to %s" % (a, b), "ann_method": method,
           "overlapping_holds": _ovl, "strat_ann_pct": round(strat, 1),
           "bench_class": cls, "bench_series": None, "bench_ann_pct": None,
           "excess_ann_pct": None, "benchmark": None, "verdict": None}
    if spec is None:
        # No class series exists at all (e.g. OPTIONS: a position that expires has
        # nothing to hold). Do NOT substitute SPY - the substitution is the defect
        # this field exists to expose. Name the absence and suppress the verdict.
        out["benchmark"] = ("no class benchmark available for %s - verdict suppressed"
                            % cls)
        out["bench_suppressed"] = (NO_CLASS_BENCH.get(cls)
                                   or "no class buy-and-hold series defined for %s" % cls)
        return out
    sym, bench_label = spec
    base = close_series(sym)
    if not base:
        # A class mapping whose panel is missing FAILS CLOSED: it may never publish
        # another class's series under this class's name. The render gate escalates
        # this state to a hard render failure; on a publish host the fix is to seed
        # data/cache/hub_scan/<SYM>_1d.csv, not to let SPY through.
        out["bench_series"] = sym
        out["benchmark"] = ("no class benchmark available for %s - panel %s missing - "
                            "verdict suppressed" % (cls, sym))
        out["bench_suppressed"] = "class panel %s is not loadable on this host" % sym
        return out
    ks = sorted(k for k in base if a <= k <= b)
    if len(ks) < 2:
        out["bench_series"] = sym
        out["benchmark"] = ("no class benchmark available for %s - %s has no prices in "
                            "this window - verdict suppressed" % (cls, sym))
        out["bench_suppressed"] = ("class panel %s has no rows between %s and %s"
                                   % (sym, a, b))
        return out
    # Annualise the baseline over the span it actually covers. When a panel starts
    # after the row's first trade the two spans differ; say so instead of measuring
    # 26 years of strategy against 10 years of holding and calling it an excess.
    _ba = _dt.date.fromisoformat(ks[0][:10])
    _bb = _dt.date.fromisoformat(ks[-1][:10])
    bench_yrs = max((_bb - _ba).days / 365.25, 1.0 / 365.25)
    bench = ((base[ks[-1]] / base[ks[0]]) ** (1 / bench_yrs) - 1) * 100
    out.update({"benchmark": bench_label, "bench_series": sym,
                "bench_ann_pct": round(bench, 1),
                "excess_ann_pct": 0.0 if is_bench else round(strat - bench, 1),
                "verdict": "IS_BENCHMARK" if is_bench else
                           ("LAGS_BENCHMARK" if strat < bench else "BEATS_BENCHMARK")})
    if ks[0][:10] != a or ks[-1][:10] != b:
        out["bench_window"] = "%s to %s" % (ks[0][:10], ks[-1][:10])
    return out


def class_benchmark_gate(rows):
    """Fail-closed: a class with a panel may never publish a substituted series.

    THE defect this closes: a 2026-12-08T03:39Z regen ran on a host without the
    class panels, retagged 223 rows "<CLASS> buy-and-hold unavailable - SPY used"
    and flipped 46 verdicts. The substitute was visible in a text field but
    UNQUALIFIED in the ranking, so `render()` must refuse rather than ship it.

    A violation is any row whose class has a declared panel (CLASS_BENCH) but
      * carries "unavailable"/"SPY used" in its benchmark string, or
      * has a suppressed verdict (the panel was not loadable at run time), or
      * names a different series than its class panel.
    Classes with no buy-and-hold series (NO_CLASS_BENCH) are exempt: they publish
    "no class benchmark available ..." and a null verdict by design.
    """
    bad = []
    for s in rows:
        cls = str(s.get("asset_class") or "").upper()
        spec = CLASS_BENCH.get(cls)
        if spec is None:
            continue
        b = s.get("benchmark") or {}
        if not b:
            continue  # no window (<5 dated trades): nothing was judged
        rid = s.get("id")
        label = str(b.get("benchmark") or "")
        low = label.lower()
        if "unavailable" in low or "spy used" in low:
            bad.append("%s (%s): benchmark still carries the fallback string %r"
                       % (rid, cls, label))
        if b.get("verdict") is None:
            bad.append("%s (%s): class panel %s exists but the verdict is suppressed (%s)"
                       % (rid, cls, spec[0], b.get("bench_suppressed") or "no reason stamped"))
        elif b.get("bench_series") != spec[0]:
            bad.append("%s (%s): benchmarked against %r, class panel is %r"
                       % (rid, cls, b.get("bench_series"), spec[0]))
    return bad

def benchmark_window_gate(rows):
    """Fail-closed: no benchmark figure may publish without its window and method.

    THE defect this closes: the page printed "Annualised over its own window:
    +49.9 %/yr vs SPY buy-and-hold +8.7 %/yr" and never printed the window, so 223
    rows quoting 33 different SPY returns (and 8 different IWC returns) all read as
    ONE class benchmark. The two IWC figures that looked contradictory (10.7 and
    11.9) were both correct - over different spans - and the page gave a reader no
    way to see that. The payload always carried ``window`` and ``ann_method``; this
    gate makes the render refuse to publish a benchmark block that has lost either,
    so a future generator run cannot quietly drop them again.
    """
    bad = []
    for s in rows:
        b = s.get("benchmark")
        if not isinstance(b, dict) or not b:
            continue
        rid = s.get("id")
        if not str(b.get("window") or "").strip():
            bad.append("%s: benchmark block carries no window - an annualised figure "
                       "cannot be attributed to a span, so it cannot be compared with "
                       "another row's figure" % rid)
        if not str(b.get("ann_method") or "").strip():
            bad.append("%s: benchmark block carries no ann_method - 'compounded over "
                       "entry-date vintages' is not the same claim as buy-and-hold" % rid)
    return bad


def bench_window_label(b):
    """The window (and compounding method) a benchmark figure is only valid inside."""
    b = b or {}
    win = str(b.get("window") or "").strip()
    if not win:
        return ""
    shown = win.replace(" to ", " &rarr; ")
    method = str(b.get("ann_method") or "").strip()
    return ("%s &middot; %s" % (shown, html.escape(method)) if method else shown)


def benchmark_window_chip(b):
    """Row-window marker printed beside the verdict text in the status cell.

    "LAGS IWC 11.9%/yr" is a claim about a span that is not on the row. Printing
    the number without the span is exactly how two correct IWC figures (10.7 over
    2009-12-28..2026-01-30 and 11.9 over 2009-04-06..2026-11-24) were read as a
    contradiction.
    """
    b = b or {}
    win = str(b.get("window") or "").strip()
    if not win:
        return ""
    title = "row-window %s" % win
    method = str(b.get("ann_method") or "").strip()
    if method:
        title += " \u00b7 annualised: %s" % method
    return ("<br><span class='bwin' title='%s'>row-window %s</span>"
            % (html.escape(title, quote=True),
               html.escape(win.replace(" to ", " \u2192 "))))


def bench_cells(b):
    """Three table cells: the class series, its annualised return, and the span.

    The window is not decoration. The same series annualises to a different value on
    every row (SPY: 33 distinct values on one page; IWC: 8), so a row's figure is
    only comparable to another row measured over the same span.
    """
    if not isinstance(b, dict) or not b:
        return ("<td class='bser'>-</td>"
                "<td class='num bann'>-</td>"
                "<td class='bwin'>-</td>")
    label = str(b.get("benchmark") or "").strip()
    series = str(b.get("bench_series") or "").strip()
    ann = b.get("bench_ann_pct")
    win = str(b.get("window") or "").strip()
    method = str(b.get("ann_method") or "").strip()
    verdict = b.get("verdict")
    if series:
        ser_td = ("<td class='bser' title='class buy-and-hold series this row is "
                  "judged against: %s'>%s</td>"
                  % (html.escape(label, quote=True), html.escape(series)))
    elif "no class benchmark" in label.lower():
        ser_td = ("<td class='bser'><span class='ext' title='%s'>none</span></td>"
                  % html.escape(label, quote=True))
    else:
        ser_td = "<td class='bser'>-</td>"
    if isinstance(ann, (int, float)):
        tone = ("beat" if verdict == "BEATS_BENCHMARK" else
                "lag" if verdict == "LAGS_BENCHMARK" else "ext")
        tip = "annualised %s over %s" % (label or "class benchmark",
                                         win or "no stated window")
        if method:
            tip += " \u00b7 %s" % method
        ann_td = ("<td class='num bann' title='%s'><span class='%s'>%+.1f</span></td>"
                  % (html.escape(tip, quote=True), tone, ann))
    else:
        ann_td = ("<td class='num bann' title='no annualised benchmark: %s'>-</td>"
                  % html.escape(str(b.get("bench_suppressed")
                                    or "verdict suppressed for this class"), quote=True))
    if win:
        tip = ("row-window: first entry to last exit. The benchmark return beside this "
               "cell is compounded over exactly this span%s"
               % ((" \u00b7 " + method) if method else ""))
        win_td = ("<td class='bwin' title='%s'>%s</td>"
                  % (html.escape(tip, quote=True),
                     html.escape(win.replace(" to ", " \u2192 "))))
    else:
        win_td = "<td class='bwin'>-</td>"
    return ser_td + ann_td + win_td


def bench_sentence_html(b):
    """One row's headline annualised sentence - the window is inside the sentence.

    A figure whose window is missing is not printed at all: the render gate
    (benchmark_window_gate) fails the run before this is reached, and a silent
    omission beats an unattributed number that reads like a class benchmark.
    """
    b = b or {}
    if not isinstance(b.get("strat_ann_pct"), (int, float)):
        return ""
    if not str(b.get("window") or "").strip():
        return ""
    label = bench_window_label(b)
    where = (" (%s)" % label) if label else ""
    if b.get("verdict") is None:
        return ("Annualised over its own row window%s: <b>%+.1f%%/yr</b>. %s. "
                % (where, b["strat_ann_pct"],
                   html.escape(str(b.get("benchmark") or ""))))
    return ("Annualised over its own row window%s: <b>%+.1f%%/yr</b> vs %s "
            "<b>%+.1f%%/yr</b> (%s). "
            % (where, b["strat_ann_pct"], html.escape(str(b.get("benchmark"))),
               b.get("bench_ann_pct") or 0.0, b.get("verdict")))


def class_benchmark_cell(desc):
    """The CLASS benchmark, stated once per class with the window its number is over.

    The counterpart to the per-row bench cells: one figure for the class, so a
    reader can tell "the class benchmark is +9.1%/yr" from "this row, over its own
    window, measured +10.7%/yr against it".
    """
    desc = desc or {}
    if desc.get("series") is None:
        return ("<div class='csub2'>class benchmark: <b>none</b> &mdash; %s</div>"
                % html.escape(str(desc.get("reason")
                                  or desc.get("label")
                                  or "no class buy-and-hold series")))
    label = str(desc.get("label") or desc.get("series"))
    ann = desc.get("ann_pct")
    win = str(desc.get("ann_window") or desc.get("window") or "")
    if isinstance(ann, (int, float)) and win:
        return ("<div class='csub2'>class benchmark: <b>%s</b> <b>%+.1f%%/yr</b> over "
                "<b>%s</b> &mdash; class window. The bench %%/yr column is a different "
                "number for every row because it uses that row's own window.</div>"
                % (html.escape(label), ann,
                   html.escape(win.replace(" to ", " \u2192 "))))
    return ("<div class='csub2'>class benchmark: <b>%s</b> &mdash; no annualised class "
            "figure: %s</div>"
            % (html.escape(label),
               html.escape(str(desc.get("ann_reason") or "no declared window"))))


def _panel_basis_label():
    """The price basis every class baseline is measured on, as recorded by the fetch.

    ``tools/cron_explore_strategies.py`` writes ``data/cache/hub_scan/PANEL_BASIS.json``
    next to the panels; that file is the run's own declaration of whether the closes are
    price-only or dividend-adjusted. Both bases exist in yfinance (``auto_adjust``), they
    are not interchangeable, and mixing them inside one board moved PC-09's baseline by
    1.3 pp/yr on 2026-12-09. Publishing the label makes the next basis silently attached
    to a verdict visible on the page instead of only in a rebuilder's memory.
    """
    p = os.path.join(ROOT, "data", "cache", "hub_scan", "PANEL_BASIS.json")
    try:
        with open(p, encoding="utf-8") as fh:
            doc = json.load(fh)
        basis = str(doc.get("basis") or "").strip()
        if basis:
            return ("%s (%s; dividends %s)" % (
                basis,
                "auto_adjust=False" if doc.get("auto_adjust") is False else "auto_adjust=True",
                "excluded" if doc.get("adjusted") is False else "included"))
    except (OSError, ValueError):
        pass
    return "close column of the panel the run loaded (basis unrecorded)"


def class_benchmarks_block(rows):
    """Per-class baseline series actually used, with the window it was measured over.

    Published so ONE verdict can be recomputed by hand from the repository: the
    series id, the panel file (docs/strategy_hub/class_benchmarks/), its coverage
    window, the union of the windows the class's rows used, and how many rows carry
    a verdict vs a suppression. A class with no buy-and-hold series says so
    (series null + reason) - it never inherits another class's series.
    """
    per = {}
    for s in rows:
        per.setdefault(str(s.get("asset_class") or "").upper(), []).append(s)
    order = [c for c in CLASSES if c in per] + sorted(c for c in per if c not in CLASSES)
    out = {}
    for cls in order:
        rs = per[cls]
        spec = CLASS_BENCH.get(cls)
        rec = {"class": cls, "series": None, "label": None, "rows": len(rs),
               "rows_with_verdict": 0, "rows_suppressed": 0, "rows_without_window": 0}
        if spec is None:
            rec["label"] = "no class benchmark available"
            rec["reason"] = (NO_CLASS_BENCH.get(cls)
                             or "no class buy-and-hold series defined for %s" % cls)
            for s in rs:
                b = s.get("benchmark") or {}
                if not b:
                    rec["rows_without_window"] += 1
                elif b.get("verdict") is None:
                    rec["rows_suppressed"] += 1
                else:
                    rec["rows_with_verdict"] += 1
            out[cls] = rec
            continue
        sym, label = spec
        series = close_series(sym)
        dates = sorted(series)
        src = _SERIES_SRC.get(sym) or os.path.join(
            ROOT, "data", "cache", "hub_scan", "%s_1d.csv" % sym)
        rec.update({"series": sym, "label": label,
                    "panel_file": os.path.relpath(src, ROOT).replace(os.sep, "/"),
                    "published_panel": "docs/strategy_hub/class_benchmarks/%s"
                                       % CLASS_PANELS.get(sym, ""),
                    "series_start": dates[0][:10] if dates else None,
                    "series_end": dates[-1][:10] if dates else None,
                    "basis": _panel_basis_label()})
        used = []
        for s in rs:
            b = s.get("benchmark") or {}
            if not b:
                rec["rows_without_window"] += 1
            elif b.get("verdict") is None:
                rec["rows_suppressed"] += 1
            else:
                rec["rows_with_verdict"] += 1
                if b.get("window"):
                    used.append(b["window"])
        if used:
            rec["used_first"] = min(u.split(" to ")[0] for u in used)
            rec["used_last"] = max(u.split(" to ")[-1] for u in used)
            rec["window"] = "%s to %s" % (rec["used_first"], rec["used_last"])
        out[cls] = rec
    return out


def _published_panel_series(sym):
    """Date -> close from the published class panel, or {} when it is absent.

    data/cache/ is gitignored, so a checkout (or a mirror) holds only the panel
    copies under docs/strategy_hub/class_benchmarks/. This is the fallback when
    the run loaded no in-memory series, never a substitute series.
    """
    name = CLASS_PANELS.get(sym)
    if not name:
        return {}
    p = os.path.join(CLASS_PANEL_DIR, name)
    if not os.path.exists(p):
        return {}
    out = {}
    try:
        rr = list(csv.reader(open(p)))
        hdr = [h.strip().lower() for h in rr[0]]
        di = next(i for i, h in enumerate(hdr) if "date" in h)
        ci = hdr.index("close")
        for r in rr[1:]:
            try:
                out[r[di][:10]] = float(r[ci])
            except (ValueError, IndexError):
                pass
    except (OSError, StopIteration, ValueError):
        return {}
    return out


def _class_panel_ann(sym, lo, hi):
    """Annualised buy-and-hold return of a class panel over [lo, hi].

    Returns {ann_pct, ann_window, ann_basis} on success or {ann_pct: None,
    ann_reason} when no honest number exists: a panel that is not loadable, has
    fewer than two prices inside the class's declared window, or carries a
    non-positive close (a return cannot be compounded from it). A descriptor
    with no number beats a number with no basis.
    """
    series = close_series(sym)
    source = "the panel this run loaded"
    if not series:
        series = _published_panel_series(sym)
        source = ("the published panel docs/strategy_hub/class_benchmarks/%s"
                  % CLASS_PANELS.get(sym, ""))
    if not series:
        return {"ann_pct": None,
                "ann_reason": ("class panel %s is not loadable on this host and no "
                               "published copy exists" % sym)}
    ks = sorted(k for k in series if lo <= k <= hi)
    if len(ks) < 2:
        return {"ann_pct": None,
                "ann_reason": ("class panel %s has no prices between %s and %s"
                               % (sym, lo, hi))}
    p0, p1 = series[ks[0]], series[ks[-1]]
    if p0 <= 0 or p1 <= 0:
        return {"ann_pct": None,
                "ann_reason": ("class panel %s carries a non-positive close (%s -> %s); "
                               "an annualised return is undefined" % (sym, p0, p1))}
    a = _dt.date.fromisoformat(ks[0][:10])
    b = _dt.date.fromisoformat(ks[-1][:10])
    days = (b - a).days
    yrs = max(days / 365.25, 1.0 / 365.25)
    ann = ((p1 / p0) ** (1 / yrs) - 1) * 100
    return {"ann_pct": round(ann, 2),
            "ann_window": "%s to %s" % (ks[0][:10], ks[-1][:10]),
            "ann_basis": ("close of %s in %s at the window bounds, compounded and "
                          "annualised over %d days" % (sym, source, days))}


def class_benchmark_descriptors(rows):
    """Which buy-and-hold series each asset class is judged against.

    Identity, not a verdict: the series and label come from
    tools/class_benchmarks.json (the one map the generator and the artifact gate
    share), so the summary can answer "what is BOND measured against?" with no
    other file open. A class with no defensible series publishes series null,
    label "no class benchmark available" and the map's reason - never a missing
    key (indistinguishable from "not yet fixed") and never another class's
    series. A class that is not declared at all also publishes series null with
    a reason naming the missing decision.

    ann_pct is the class panel's own annualised return over the union of the
    windows the class's rows were measured on, clipped to the prices the panel
    actually holds; ann_window names the span the number is built from, because
    a row window can predate the panel. Without an honest basis ann_pct is null
    and ann_reason says why. The per-row benchmark_ann_pct_per_year values stay
    the per-row measurement; this adds class identity and a stated basis.
    """
    per = {}
    for s in rows:
        cls = str(s.get("asset_class") or "").upper()
        if cls:
            per.setdefault(cls, []).append(s)
    out = {}
    for cls, rs in per.items():
        verdict = suppressed = no_window = 0
        used = []
        for s in rs:
            b = s.get("benchmark") or {}
            if not b:
                no_window += 1
            elif b.get("verdict") is None:
                suppressed += 1
            else:
                verdict += 1
                if b.get("window"):
                    used.append(b["window"])
        counts = {"rows_with_verdict": verdict, "rows_suppressed": suppressed,
                  "rows_without_window": no_window}
        spec = CLASS_BENCH.get(cls)
        if spec is None:
            desc = {"series": None, "label": "no class benchmark available",
                    "reason": (NO_CLASS_BENCH.get(cls)
                               or ("class %s has no entry in tools/class_benchmarks.json "
                                   "- declare its benchmark before publishing it" % cls))}
            desc.update(counts)
            out[cls] = desc
            continue
        sym, label = spec
        desc = {"series": sym, "label": label}
        desc.update(counts)
        if not used:
            desc["window"] = None
            desc["ann_pct"] = None
            desc["ann_reason"] = ("no row in this class carries a benchmark verdict, "
                                  "so there is no declared window to annualise over")
            out[cls] = desc
            continue
        lo = min(u.split(" to ")[0] for u in used)
        hi = max(u.split(" to ")[-1] for u in used)
        desc["window"] = "%s to %s" % (lo, hi)
        desc.update(_class_panel_ann(sym, lo, hi))
        out[cls] = desc
    return out


def publish_class_panels():
    """Copy the class baseline panels a run used into the published artifact tree.

    data/cache/ is gitignored, so a verdict whose baseline lives only there cannot
    be re-derived from a checkout. Write Date,Close for every mapped series the run
    loaded, plus a README with the recompute formula, under
    docs/strategy_hub/class_benchmarks/.
    """
    os.makedirs(CLASS_PANEL_DIR, exist_ok=True)
    written = []
    for sym, name in sorted(CLASS_PANELS.items()):
        series = close_series(sym)
        if not series:
            continue
        lines = ["Date,Close"]
        for d in sorted(series):
            lines.append("%s,%s" % (d[:10], repr(float(series[d]))))
        _write_atomic(os.path.join(CLASS_PANEL_DIR, name), "\n".join(lines) + "\n")
        written.append(name)
    rows = ["# Class benchmark panels", "",
            "Copies of the daily close series each asset class is judged against.",
            "`data/cache/` is gitignored, so these copies are what makes a published",
            "verdict re-derivable from the repository.", "",
            "Recompute one row:",
            "",
            "```",
            "p0 = close[first date in the row's benchmark window]",
            "p1 = close[last  date in the row's benchmark window]",
            "years = (last - first).days / 365.25",
            "bench_ann_pct = ((p1 / p0) ** (1 / years) - 1) * 100",
            "verdict = IS_BENCHMARK  if the row id starts with BH-",
            "          BEATS_BENCHMARK if strat_ann_pct >= bench_ann_pct",
            "          LAGS_BENCHMARK  otherwise",
            "```", "",
            "`class_benchmarks` in `strategies_hub.json` names the file, the coverage",
            "window and the windows the class's rows used. Classes with no buy-and-hold",
            "series (OPTIONS) are absent here and publish a suppressed verdict.", "",
            "| class | series | panel |", "|---|---|---|"]
    for cls, (sym, _lbl) in sorted(CLASS_BENCH.items()):
        rows.append("| %s | %s | %s |" % (cls, sym, CLASS_PANELS.get(sym, "-")))
    _write_atomic(os.path.join(CLASS_PANEL_DIR, "README.md"), "\n".join(rows) + "\n")
    return written
>>>>>>> origin/main


def last_closed_trade(s):
    """Date of the most recent closed trade in a row's own ledger."""
    best = None
    for x in ((s.get("evidence") or {}).get("trades") or []):
        if not isinstance(x.get("net_pct"), (int, float)):
            continue
        d = None
        for ek, nk in (("exit_ts", "entry_ts"), ("exit_date", "entry_date"),
                       ("exit_utc", "entry_utc")):
            d = _dts(x.get(ek) or x.get(nk))
            if d:
                break
        if d is None:
            continue
        if d.tzinfo is None:
            d = d.replace(tzinfo=_dt.timezone.utc)
        if best is None or d > best:
            best = d
    return best


def staleness_days(s, ref=None):
    """Days since the row's last closed trade, or None without a dated ledger.

    A rule whose last closed trade is from 2021 has not been tested on the years
    since. Sitting beside a row that closed yesterday implies a freshness its
    evidence does not have, and a reader quoting both as "current" is wrong.
    """
    d = last_closed_trade(s)
    if d is None:
        return None
    ref = ref or _dt.datetime.now(_dt.timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=_dt.timezone.utc)
    return max(0, (ref - d).days)


def ladder_of(s):
    """The published ladder re-applied to this row's own evidence.

    Calls the SAME `ladder()` that ingest uses, then applies the two documented
    caps, instead of re-implementing the thresholds. The first version of this
    function reinvented them and reported 40 disagreements, 30 of which were its
    own arithmetic: FORWARD is capped at CANDIDATE on BACKTEST evidence, and the
    ladder never eliminates on t alone (a t of -3 on two trades is arithmetic,
    not a verdict). A recompute that disagrees with the code it describes is
    worse than no recompute.
    """
    ev = s.get("evidence") or {}
    n = ev.get("n") or 0
    m, t, pf = ev.get("mean_net_pct"), ev.get("t"), ev.get("pf")
    # A forward ledger outranks the backtest one: it is the only evidence that
    # cannot be fitted to the data it scores.
    fw = ev.get("forward") or {}
    if ((fw.get("n") or 0) >= 100 and (fw.get("mean_net_pct") or 0) > 0
            and (fw.get("t") or 0) >= 2 and (fw.get("pf") or 0) >= 1.2):
        return "FORWARD"
    if not n:
        return "OBSERVE"
    if not isinstance(m, (int, float)):
        return "ACCUMULATING"
    st = ladder(n, m, t, pf)
    if st in ("FORWARD", "PROVEN"):
        _tier = str(s.get("tier") or "")
        if _tier.upper() not in ("PAPER_FORWARD", "LIVE_PAPER"):
            st = "CANDIDATE"
    if str(ev.get("measure_note") or "").startswith("family-proxy"):
        st = "OBSERVE"
    if str(s.get("falsifier_state") or "") == "TRIGGERED":
        st = "ELIMINATED"
    return st


# ---------------------------------------------------------------------------
# Plain-English layer.
#
# An operator reads this page before the person who wrote the rule does, and a
# bare label ("in-sample only", "t", "PF") is a dead end for them - they cannot
# tell whether it is good news or bad news. So every technical word goes through
# jarg(), which renders a dotted underline carrying a one-line definition, and
# every section opens with slead(), which says what the section means before it
# shows a single number.

JARGON = {
    "forward": "Trades recorded after the rule was written down and marked as they "
               "happened. The only evidence that can ever promote a rule.",
    "backtest": "A replay of the rule over past price bars. It is a history test, "
                "not money and not a forecast.",
    "in-sample": "Scored on the same history the rule was tuned on. The rule was "
                 "chosen because it looked good there, so that score flatters it.",
    "in-sample only": "Scored on the history it was tuned on and never re-tested on "
                      "later data, so the number is the best case, not a forecast.",
    "out-of-sample": "Scored on later bars that the tuning never saw. This is the "
                     "first number that can be trusted.",
    "OOS": "Out-of-sample: the slice of history hidden while the rule was tuned, "
           "then used once as a check.",
    "holdout": "A block of later data kept back and looked at once, after the rule "
               "was frozen.",
    "t": "How many standard errors the average sits away from zero. Under 2 it "
         "cannot be told apart from luck.",
    "clustered t": "Significance counted per entry date rather than per trade, "
                   "because twenty symbols entering on the same day are one bet, "
                   "not twenty.",
    "PF": "Profit factor: total wins divided by total losses. 1.2 means 1.20 won "
          "for every 1.00 lost.",
    "DSR": "Deflated Sharpe ratio: a Sharpe ratio discounted for how many variants "
           "were tried before the winner was picked.",
    "deflated": "Adjusted downward for the number of variants tried, so a lucky "
                "sweep does not read as a discovery.",
    "lift": "Return above simply buying and holding the same asset.",
    "excess": "Return above the thing you could have bought instead - usually "
              "buy-and-hold.",
    "n": "Closed round trips after cost. Not signals, not open positions.",
}


def jarg(label, term=None):
    """A technical word that defines itself on hover."""
    desc = JARGON.get(term or label)
    if not desc:
        return label
    return "<abbr class='j' title='%s'>%s</abbr>" % (html.escape(desc, quote=True), label)


def slead(tag, text, tone="info"):
    """The 'what this section means' strip that sits under every heading."""
    return ("<div class='slead %s'><span class='tag'>%s</span><div>%s</div></div>"
            % (tone, html.escape(tag), text))


def glossary_panel():
    """One line per technical word, so no label on the page is a dead end."""
    order = ["forward", "backtest", "in-sample", "out-of-sample", "holdout",
             "OOS", "t", "clustered t", "PF", "DSR", "deflated", "lift",
             "excess", "n"]
    trs = ["<tr><td><code>%s</code></td><td>%s</td></tr>" % (html.escape(k), html.escape(JARGON[k]))
           for k in order if JARGON.get(k)]
    return ("<details class='zone' open><summary>Glossary &mdash; every technical word on "
            "this page, in one line <small>%d terms</small></summary><div class='zonebody'>"
            "<table class='legend'><tr><th>term</th><th>plain English</th></tr>%s</table>"
            "</div></details>" % (len(trs), "".join(trs)))


def misread_panel(rows):
    """Units and staleness - the traps that turn this page into a wrong decision.

    Written after an outside model read four live rows and reported a per-trade
    mean as an annual edge, an 11-trade bucket as out-of-sample confirmation, and
    a ledger that stops in 2021 as a current result. Every number below is read
    from the same payload the table uses, so the examples cannot go stale.
    """
    def pct(v):
        return ("%+.3f%%" % v) if isinstance(v, (int, float)) else "&mdash;"

    def ann(v):
        return ("%+.1f%%" % v) if isinstance(v, (int, float)) else "&mdash;"

    live = [s for s in rows
            if isinstance((s.get("evidence") or {}).get("mean_net_pct"), (int, float))]
    # 1. per-trade mean vs the same row compounded per year
    cand = [s for s in live
            if s["evidence"]["mean_net_pct"] > 0
            and isinstance((s.get("benchmark") or {}).get("strat_ann_pct"), (int, float))]
    pt = max(cand, key=lambda s: s["evidence"].get("n") or 0) if cand else None
    if pt is None:
        pt_html = ("No live row currently carries both a per-trade mean and a compounded "
                   "annual benchmark, so the units example is unavailable.")
    else:
        pt_html = ("<b>%s</b>: %s mean net <i>per closed trade</i> across %s trades is "
                   "%s <i>per year</i> compounded &mdash; the same row, two units, both "
                   "correct. A summary that prints one and labels it the other is wrong."
                   % (html.escape(pt["name"]), pct(pt["evidence"]["mean_net_pct"]),
                      pt["evidence"].get("n"), ann(pt["benchmark"]["strat_ann_pct"])))

    # 2. a compounded annual figure that can print -100% while the per-trade mean
    #    is a small negative number
    wiped = [s for s in live
             if isinstance((s.get("benchmark") or {}).get("strat_ann_pct"), (int, float))
             and s["benchmark"]["strat_ann_pct"] <= -50]
    w = base = None
    if wiped:
        w = max(wiped, key=lambda s: s["evidence"].get("n") or 0)
        base = w["benchmark"]
    wipe_html = ("" if not w else
                 "<b>%s</b> reads %s per trade &mdash; almost flat &mdash; and %s per year "
                 "compounded, because %s round trips of a %s mean destroy the account. "
                 "Quoting the second as slippage or the first as harmless is a misread of "
                 "the same ledger."
                 % (html.escape(w["name"]), pct(w["evidence"]["mean_net_pct"]),
                    ann(base["strat_ann_pct"]), w["evidence"].get("n"),
                    pct(w["evidence"]["mean_net_pct"])))

    # 3. OOS buckets too small to confirm anything
    thin = []
    for s in live:
        # A baseline row is the yardstick, not a strategy: quoting buyhold_btc as
        # an example of a thin OOS bucket teaches the wrong lesson.
        if str(s.get("id") or "").startswith("BH-") or str(s.get("name") or "").startswith("buyhold_"):
            continue
        _, det = row_split((s.get("evidence") or {}).get("trades") or [])
        o = (det or {}).get("oos") or {}
        if 5 <= (o.get("n") or 0) < 30 and isinstance(o.get("mean"), (int, float)) \
                and o["mean"] > 0:
            thin.append((o["mean"], s, o))
    thin.sort(key=lambda x: -x[0])
    thin = thin[:3]
    thin_html = ("" if not thin else
                 "Out-of-sample is <b>computed here</b> as the trades after %s, and a thin "
                 "one is not a confirmation: %s. Read the OOS n before the OOS mean."
                 % (OOS_START, "; ".join("%s %s on <b>%d</b> trades"
                                          % (html.escape(s["name"]), pct(o["mean"]), o["n"])
                                          for _, s, o in thin)))

    # 4. windows that stop years ago
    stale = []
    for s in live:
        d = staleness_days(s)
        if d is not None and d > 365:
            stale.append((d, s))
    stale.sort(key=lambda x: -x[0])
    stale_html = ("" if not stale else
                  "<b>%d row(s) have not closed a trade in over a year</b> (%s). The rule is " "kept, not retired, but its ledger does not cover the period since &mdash; saying it " "works now from that window is a claim the evidence cannot make."
                  % (len(stale),
                     ", ".join("%s %dy" % (html.escape(s["name"]), d // 365)
                               for d, s in stale[:4])))

    # 5. n above the floor but status still ACCUMULATING
    odd = [s for s in live
           if (s["evidence"].get("n") or 0) >= 30 and s["status"] in ("ACCUMULATING", "OBSERVE")]
    odd.sort(key=lambda s: -(s["evidence"].get("n") or 0))
    odd_html = ("" if not odd else
                "<b>%d row(s) carry n&ge;30 and still show ACCUMULATING/OBSERVE</b> (%s). "
                "That label means \"not decided\", never \"too few trades\": read the t "
                "and PF columns for the reason."
                % (len(odd), ", ".join("%s n=%s t=%s" % (
                    html.escape(s["name"]), s["evidence"].get("n"),
                    s["evidence"].get("t")) for s in odd[:4])))

    block = ("<h3 style='margin:16px 0 4px'>Before quoting any number from this page</h3>"
             "<div class='meta'>Each line is generated from the rows below, so it describes "
             "this render rather than a remembered one.</div>"
             "<table class='lbtab'>"
             "<tr><th>the trap</th><th>what the column actually means</th></tr>"
             "<tr><td><b>mean net %</b></td><td>Average return of <b>one closed round trip</b> "
             "after the row's stated cost. Not hourly, not annual, not a portfolio return. "
             "A row can hold 6,000 of these.</td></tr>"
             "<tr><td><b>ann. % / excess</b></td><td>The same trades <b>compounded over the "
             "window</b>, annualised. This is the only figure comparable to \"beats the "
             "index by X% a year\", and it depends entirely on the window.</td></tr>"
             "<tr><td><b>IS / OOS</b></td><td>Computed split at __OOSSTART__, not a submitted holdout. "
             "An OOS bucket under 30 trades is a direction, not a verdict.</td></tr>"
             "<tr><td><b>n</b></td><td>Closed trades. Open picks contribute nothing.</td></tr>"
             "<tr><td><b>t / PF</b></td><td>Distance from zero and gross-win / gross-loss. "
             "Both are gates: t&ge;2 and PF&ge;1.2 at n&ge;100 before anything is FORWARD.</td></tr>"
             "<tr><td><b>status</b></td><td>Declared by the submitter or computed from the "
             "ledger. A large mean on a row that is not CANDIDATE or better is not a "
             "recommendation &mdash; it is a row that failed a gate.</td></tr>"
             "</table>"
             "<div class='meta' style='margin-top:8px'>"
             + " ".join(x for x in (pt_html, wipe_html, thin_html, stale_html, odd_html) if x)
             + "</div>"
             "<div class='fresh'><b>What this page does <i>not</i> contain:</b> a submitted "
             "out-of-sample estimate, position sizing, a live fill, or a link to an external "
             "repository. Every number here is recomputable from "
             "<a href='strategies_hub.json'>strategies_hub.json</a> and "
             "the per-trade ledgers beside it. A summary citing an \"OOS\" figure, a "
             "downloadable backtest, or an annual edge that is not in that file did not "
             "come from this page. Machine summary with the unit of every field: "
             "<a href='strategies.json'>strategies.json</a>.</div>"
             ).replace("__OOSSTART__", OOS_START)
    return block


HORIZONS = [("INTRADAY", "intraday", 0, 1), ("SHORT", "1-5d", 1, 5),
            ("SWING", "5-30d", 5, 30), ("POSITION", "1-4mo", 30, 120),
            ("LONG_TERM", ">4mo", 120, 10 ** 9)]


def open_pick_of(s):
    """The row's live pick, wherever the lane filed it.

    A submission puts it in `evidence.current_pick`; ingestion lifts it to the
    row's own `current_pick`. A reader that looks in only one place reports
    "OPEN picks: 0" while the row is holding a position with a TP and an SL
    (T-CONTROL-SPY did exactly this), so every reader goes through here.
    """
    ev = s.get("evidence") or {}
    for p in (s.get("current_pick"), ev.get("current_pick"), ev.get("open_pick")):
        if p:
            return p
    return None


def horizon_of(s):
    """Holding horizon, recomputed from the trades when they exist.

    The declared `hold` field is a promise; the trade timestamps are what happened.
    When at least three dated trades exist the measured median wins and the source
    says so, because "1-3d" declared but 21 days held is a different strategy.
    """
    tr = [x for x in ((s.get("evidence") or {}).get("trades") or [])
          if isinstance(x.get("net_pct"), (int, float))]
    holds = []
    for x in tr:
        a, b = _dts(x.get("entry_ts") or x.get("signal_ts")), _dts(x.get("exit_ts") or x.get("entry_ts"))
        if a and b:
            holds.append((b - a).total_seconds() / 86400.0)
    med = None
    src = "declared"
    if len(holds) >= 3:
        holds.sort()
        med = holds[len(holds) // 2]
        src = "trades"
    elif s.get("horizon") in [h[0] for h in HORIZONS]:
        h = [x for x in HORIZONS if x[0] == s["horizon"]][0]
        return {"code": h[0], "label": h[1], "median_hold_days": None, "source": "declared"}
    else:
        hold = str(s.get("hold") or "").lower()
        m = re.search(r"(\d+)\s*-\s*(\d+)\s*([dm])", hold)
        if m:
            days = (float(m.group(1)) + float(m.group(2))) / 2 * (1 if m.group(3) == "d" else 30)
            med = days
        elif re.search(r"\bmonth|\bmo\b", hold):
            med = 45.0
        elif re.search(r"\byear", hold):
            med = 400.0
        elif re.search(r"\b\d+\s*h", hold):
            med = 0.2
        if med is None:
            return {"code": None, "label": "undeclared", "median_hold_days": None, "source": "none"}
    for code, label, lo, hi in HORIZONS:
        if lo <= med < hi:
            return {"code": code, "label": label, "median_hold_days": round(med, 1), "source": src}
    return {"code": None, "label": "undeclared", "median_hold_days": None, "source": "none"}


def symbol_stats(trades):
    """Per-symbol math behind a row's headline mean.

    A pooled mean of +0.39% over 86 trades hides that 3 symbols carry almost all of
    the t-stat. This is the breakdown that lets someone check it: n, mean, t, win
    rate, median hold and the first/last date each symbol traded.
    """
    by = {}
    for t_ in trades:
        t_ = _split_side_symbol(t_)
        s = t_.get("symbol") or "n/a"
        b = by.setdefault(s, {"symbol": s, "nets": [], "holds": [], "first": None,
                              "last": None, "long": 0, "short": 0})
        if isinstance(t_.get("net_pct"), (int, float)):
            b["nets"].append(t_["net_pct"])
        a, c = _dts(t_.get("entry_ts") or t_.get("signal_ts")), _dts(t_.get("exit_ts") or t_.get("entry_ts"))
        if a and c:
            b["holds"].append((c - a).total_seconds() / 86400.0)
            b["first"] = b["first"] or a
            b["last"] = c
        b["long" if str(t_.get("side")).upper() in ("LONG", "BUY") else "short"] += 1
    out = []
    for s, b in by.items():
        nets = b["nets"]
        if not nets:
            continue
        m = sum(nets) / len(nets)
        sd = (sum((x - m) ** 2 for x in nets) / (len(nets) - 1)) ** 0.5 if len(nets) > 1 else 0.0
        holds = sorted(b["holds"])
        out.append({"symbol": s, "n": len(nets), "mean_pct": round(m, 4),
                    "t": round(m / (sd / len(nets) ** 0.5), 2) if sd else None,
                    "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / len(nets), 1),
                    "med_hold_d": round(holds[len(holds) // 2], 1) if holds else None,
                    "first": b["first"].date().isoformat() if b["first"] else None,
                    "last": b["last"].date().isoformat() if b["last"] else None,
                    "long": b["long"], "short": b["short"]})
    out.sort(key=lambda x: -x["n"])
    return out


def span_stats(trades):
    """Calendar span and trade rate: what the return % is actually per."""
    ds = [( _dts(x.get("entry_ts") or x.get("signal_ts")), _dts(x.get("exit_ts") or x.get("entry_ts")))
          for x in trades]
    ds = [(a, b) for a, b in ds if a]
    if len(ds) < 2:
        return {}
    first = min(a for a, _ in ds)
    last = max((b or a) for a, b in ds)
    days = max(1, (last - first).days)
    holds = sorted((b - a).total_seconds() / 86400.0 for a, b in ds if b)
    n = sum(1 for x in trades if isinstance(x.get("net_pct"), (int, float)))
    return {"first": first.date().isoformat(), "last": last.date().isoformat(),
            "days": days, "years": round(days / 365.25, 2),
            "n": n, "trades_per_year": round(n / (days / 365.25), 1) if days else None,
            "median_hold_days": round(holds[len(holds) // 2], 1) if holds else None,
            "mean_hold_days": round(sum(holds) / len(holds), 1) if holds else None}


def _fmt_px(v, digits=2):
    """Human price for OPEN table — avoid float dump like 739.6300048828125."""
    if v is None or v == "":
        return "-"
    try:
        return ("%." + str(digits) + "f") % float(v)
    except (TypeError, ValueError):
        return str(v)


def _stamp(x, date_only=False):
    """(UTC, America/New_York) strings for one timestamp, or (None, None).

    Audit needs the clock, not just a date: entry and exit in both UTC and ET, with
    the zone abbreviation, so an 04:00 UTC fill is visibly 23:00 EST the day before.

    A date-only (daily bar) stamp must NOT be run through that conversion. The bar
    date is normalised to 00:00 UTC as a placeholder, and rendering it in ET moved
    every such trade to 19:00 the previous evening - a 2026-12-04 bar displayed as
    "2026-12-03 19:00 EST", which is a session that never happened. Date-only rows
    now keep their date and say so.
    """
    d = _dts(x)
    if not d:
        return (None, None)
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)
    if date_only or not (d.hour or d.minute or d.second):
        day = d.astimezone(_dt.timezone.utc).strftime("%Y-%m-%d")
        return (day, "%s (date only)" % day)
    utc = d.astimezone(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
    try:
        from zoneinfo import ZoneInfo
        et = d.astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M %Z")
    except Exception:
        et = d.strftime("%Y-%m-%d %H:%M UTC")
    return (utc, et)


def _stamp_kind(*vals):
    """Classify a timestamp set: 'intraday' (real clock) or 'date_only' (daily bar).

    A daily bar only knows the date, and the hub normalises it to 00:00 UTC so the
    field stays a datetime. That 00:00 is a bar stamp, not a fill time, so any claim
    about when inside a session a trade happened can only be made for rows carrying a
    real hour:minute. Computing it once here keeps the CSV, the JSON payload and the
    page filter from disagreeing about which rows are which.
    """
    kinds = []
    for v in vals:
        d = _dts(v)
        if not d:
            continue
        kinds.append("intraday" if (d.hour or d.minute or d.second) else "date_only")
    if not kinds:
        return "unknown"
    return "intraday" if "intraday" in kinds else "date_only"


_ROW_HAS_TP_CACHE = {}


def _row_has_tp(s):
    """Does this row's ledger record a TARGET barrier anywhere?

    The stop-vs-target ordering question only exists when a target barrier is in
    play. A stop-only design has one barrier, so the tie-break is vacuous for it -
    and judging that per TRADE from the trade alone mislabelled every stop exit in
    a row that never had a target as an "unreproducible bracket".
    """
    k = id(s)
    if k not in _ROW_HAS_TP_CACHE:
        _ROW_HAS_TP_CACHE[k] = any(
            (t.get("tp") if t.get("tp") is not None else t.get("tp_px")) is not None
            for t in ((s.get("evidence") or {}).get("trades") or []))
    return _ROW_HAS_TP_CACHE[k]


BRACKET_STATES = ("reproducible", "ambiguous_no_tie_break",
                  "stop_level_only", "stop_only_unlevelled", "label_only")


def _bracket_state(x, has_tp=None):
    """Put a STOP/TARGET exit in one of five MEASURED buckets.

    reproducible          levels + the policy that ordered them are on the record
                          (a stop-only design needs only its stop level).
    ambiguous_no_tie_break both a stop and a target level are recorded but no
                          policy says which wins when one bar contains both -
                          the only state where a target-first reading can
                          manufacture wins out of the same bars.
    stop_level_only       a stop exit with the stop level on record and no target
                          barrier anywhere in the row: ordering is moot, the
                          level can be checked, only the policy label is absent.
    stop_only_unlevelled  a stop exit with NO target barrier in the row and no
                          stop level: not ambiguous, just not re-derivable.
    label_only            a target exit (or a row that carries targets) with no
                          level at all: the reason is a label nobody can re-derive.

    None for a time/rule exit (no bracket to reconstruct).
    """
    er = str(x.get("exit_reason") or "").upper()
    if er not in ("STOP", "TARGET"):
        return None
    sl = x.get("sl") if x.get("sl") is not None else x.get("sl_px")
    tp = x.get("tp") if x.get("tp") is not None else x.get("tp_px")
    tb = str(x.get("tie_break") or "")
    if tp is not None and sl is not None:
        return "reproducible" if tb else "ambiguous_no_tie_break"
    if tb == "stop_only" and sl is not None:
        return "reproducible"
    if sl is not None and tp is None and not (has_tp or False):
        return "stop_level_only"
    if sl is None and tp is None:
        if er == "STOP" and not (has_tp or False):
            return "stop_only_unlevelled"
        return "label_only"
    return "label_only" if tp is not None else "stop_only_unlevelled"


def _bracket_ok(x, has_tp=None):
    """True only when the exit is fully re-derivable under a stated policy.

    Kept as a boolean for the CSV's legacy column; the five-state answer lives in
    _bracket_state.
    """
    return _bracket_state(x, has_tp) == "reproducible"




_SIDE_SYMBOL_RE = re.compile(r"^(LONG|SHORT|BUY|SELL)[_ ]([A-Za-z0-9.=^:\-]+)$")
_PAIR_SIDE_RE = re.compile(r"^(LONG|BUY)[_ ]([A-Za-z0-9.=^:\-]+)[_ ](SHORT|SELL)[_ ]([A-Za-z0-9.=^:\-]+)$")

def _split_side_symbol(x):
    """Recover symbol+side when a submission packed both into 'side'.

    Some ledgers record side as 'LONG_ETH' / 'SHORT_USDCHF=X' with no separate
    symbol field. Split it so the symbol column shows the instrument and the
    side column shows LONG/SHORT; leave already-clean trades untouched."""
    side = x.get("side")
    sym = x.get("symbol") or x.get("ticker") or x.get("proxy")
    if side is None:
        return x
    m = _SIDE_SYMBOL_RE.match(str(side).strip())
    if m and not sym:
        out = dict(x)
        out["side"] = m.group(1)
        out["symbol"] = m.group(2)
        return out
    pm = _PAIR_SIDE_RE.match(str(side).strip())
    if pm and not sym:
        out = dict(x)
        out["side"] = "LONG"
<<<<<<< HEAD
        out["symbol"] = "%s/%s (pair %s %s)" % (pm.group(2), pm.group(4), pm.group(1), pm.group(3))
=======
        # The composite is a display label, not a symbol any join can use; publish the
        # two legs machine-readably beside it (LONG|SHORT) so both surfaces agree.
        out["symbol"] = "%s/%s (pair %s %s)" % (pm.group(2), pm.group(4), pm.group(1), pm.group(3))
        out.setdefault("symbol_legs", "%s|%s" % (pm.group(2).upper(), pm.group(4).upper()))
        out.setdefault("legs_source", "pair_label")
        out.setdefault("symbol_role", "pair")
>>>>>>> origin/main
        return out
    return x


<<<<<<< HEAD
=======
_SYMBOL_PLACEHOLDERS = {"", "n/a", "na", "none", "null", "nan", "-"}
_SYMBOL_DIRECTION_WORDS = {"LONG", "SHORT", "BUY", "SELL", "FLAT", "HOLD", "NONE", "CASH", "L", "S"}
_SYMBOL_TOKEN = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}(?:=F|=X)?$")


def _clean_symbol(value):
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in _SYMBOL_PLACEHOLDERS else text.upper()


def _symbol_from_position(label):
    """A single-instrument position label: `FXA` -> FXA, `LONG ES=F` -> ES=F.

    An underscore after a direction prefix SEPARATES a side from ONE instrument,
    exactly like the space in `LONG ES=F`: `long_tlt` -> TLT, `short_vxx` -> VXX.
    Measured 2026-12-08: 370 fills published as n/a carried such a label through the
    old `"_" in text` refusal, although the engine had named its instrument. A pair
    label (`long_tlt_short_tip`) still names no ONE instrument and returns None: the
    row needs legs[], not a guess.
    """
    text = str(label).strip()
    upper = text.upper()
    match = re.match(r"^(LONG|SHORT)[ _]+(.+)$", upper)
    if match:
        rest = match.group(2).strip()
        if "_" in rest:
            return None
        upper = rest
    elif "_" in text:
        return None
    if upper in _SYMBOL_DIRECTION_WORDS or not _SYMBOL_TOKEN.match(upper):
        return None
    return upper


def _pair_legs(x):
    """(symbol_legs, source) when a fill's OWN record names two instruments.

    Measured 2026-12-08: 835 hub fills published no instrument while their own dict
    named both legs - `long`/`short` fields (361, e.g. XRP-USD/DOGE-USD) or a pair
    label in `position`/`side` (474, e.g. `long_tlt_short_tip`, `LONG_BTC_SHORT_ETH`).
    A pair has no single symbol, so the disclosure belongs in `symbol_legs` =
    LONG|SHORT: two scalar tokens, CSV-safe, ordered by side rather than by however
    the label happened to be written.
    """
    long_leg = _clean_symbol(x.get("long"))
    short_leg = _clean_symbol(x.get("short"))
    if long_leg and short_leg and long_leg != short_leg \
            and _SYMBOL_TOKEN.match(long_leg) and _SYMBOL_TOKEN.match(short_leg):
        return "%s|%s" % (long_leg, short_leg), "long_short_fields"
    for key in ("position", "side"):
        label = x.get(key)
        if label is None or not str(label).strip():
            continue
        longs, shorts, pending = [], [], None
        for part in re.split(r"[_\s]+", str(label).strip().lower()):
            if not part:
                continue
            if part in ("long", "buy"):
                pending = longs
                continue
            if part in ("short", "sell"):
                pending = shorts
                continue
            token = part.upper()
            if pending is None or token in _SYMBOL_DIRECTION_WORDS or not _SYMBOL_TOKEN.match(token):
                continue
            if token not in pending:
                pending.append(token)
        if len(longs) == 1 and len(shorts) == 1 and longs[0] != shorts[0]:
            return "%s|%s" % (longs[0], shorts[0]), "pair_label"
    return None, None


def promote_symbol_aliases(x):
    """Give a fill the instrument it names, whichever key it named it under.

    Measured 2026-12-08: 6,934 of 106,981 hub fills published `symbol: n/a`, and
    2,714 of those named their instrument in the SAME dict under `ticker` (43),
    `instrument` (187), `proxy` (2,345 - the series the engine actually traded) or a
    single-token `position` (139). write_all_trades() read only `symbol`, so the flat
    ledger published them as n/a and no price test could ever apply to them. The rule
    mirrors the date-key fallback (`_ts -> _date -> _utc`) that already lives here:
    symbol -> ticker -> instrument -> proxy -> single-token position -> single-token
    side (`LONG_ETH`, `LONG USDCHF=X`), and nothing is invented. `symbol_source` records where the name came from so a reader can tell a
    traded proxy from the instrument itself.
    """
    if _clean_symbol(x.get("symbol")):
        return x
    for key in ("ticker", "instrument", "proxy"):
        value = _clean_symbol(x.get(key))
        if value:
            x["symbol"] = value
            x["symbol_source"] = key
            if key == "proxy":
                x["symbol_role"] = "traded_proxy"
            return x
    for key in ("position", "side"):
        label = x.get(key)
        if label is None or not str(label).strip():
            continue
        token = _symbol_from_position(label)
        if token:
            x["symbol"] = token
            x["symbol_source"] = key
            x["symbol_role"] = "position_label" if key == "position" else "side_label"
            break
    if not _clean_symbol(x.get("symbol")) and not x.get("symbol_legs"):
        legs, legs_source = _pair_legs(x)
        if legs:
            x["symbol_legs"] = legs
            x["legs_source"] = legs_source
            x["symbol_role"] = "pair"
    return x


>>>>>>> origin/main
def _normalize_trade(x):
    """Canonicalise one trade dict in place; idempotent.

    Reuses _split_side_symbol() so the symbol/side convention is exactly the
<<<<<<< HEAD
    rendered rows' (a 'LONG_ETH' side recovers symbol=ETH, side=LONG) and
    promotes date-only stamps (entry_date/exit_date) into the entry_ts/
    exit_ts fields the hub reads, so every consumer sees a parseable timestamp.
=======
    rendered rows' (a 'LONG_ETH' side recovers symbol=ETH, side=LONG), promotes
    date-only stamps (entry_date/exit_date) into the entry_ts/exit_ts fields the
    hub reads, and promotes the instrument when a fill named it under ticker /
    instrument / proxy / a single-token position instead of `symbol`, so every
    consumer sees a parseable timestamp AND an attributable instrument.
>>>>>>> origin/main
    """
    if not isinstance(x, dict):
        return x
    x = _split_side_symbol(x)
    if not x.get("entry_ts") and x.get("entry_date"):
        x["entry_ts"] = x["entry_date"]
    if not x.get("exit_ts") and x.get("exit_date"):
        x["exit_ts"] = x["exit_date"]
<<<<<<< HEAD
=======
    x = promote_symbol_aliases(x)
>>>>>>> origin/main
    return x


def _normalize_trades(trs):
    if isinstance(trs, list):
        for t in trs:
            _normalize_trade(t)
    return trs

def _norm_side(x):
    """Display side: replace underscore with space when a symbol is packed in."""
    s = str(x.get("side") or "")
    pm = _PAIR_SIDE_RE.match(s.strip())
    if pm:
        return "%s %s %s %s" % (pm.group(1), pm.group(2), pm.group(3), pm.group(4))
    m = _SIDE_SYMBOL_RE.match(s.strip())
    if m:
        return "%s %s" % (m.group(1), m.group(2))
    return s


<<<<<<< HEAD
def _entry_stamp(x):
    """The trade's entry date across every stamp family the ledgers use.

    Reading only entry_ts/signal_ts here wrote an EMPTY entry_utc and
    stamp_kind 'unknown' into trade_log.csv for all 26 date-stamped ledgers
    (3,284 trades), so the reconciliation tool could not re-derive their
    clusters from the flat log even though the hub held the dates.
    """
    for _k in _HUB_ENTRY_DAY_KEYS:
        if x.get(_k):
            return x.get(_k)
    return None


def _exit_stamp(x):
    for _k in _HUB_EXIT_DAY_KEYS:
        if x.get(_k):
            return x.get(_k)
    return None


def _trade_row(s, x, idx=0):
    """One closed trade, normalised for display and for trade_log.csv."""
    _ein, _eout = _entry_stamp(x), _exit_stamp(x)
    _kind = _stamp_kind(_ein, _eout)
    _date_only = (_kind == "date_only")
    eu, ee = _stamp(_ein, _date_only)
    xu, xe = _stamp(_eout, _date_only)
    a = _dts(_ein)
    b = _dts(_eout)
=======
def _trade_row(s, x, idx=0):
    """One closed trade, normalised for display and for trade_log.csv."""
    _kind = _stamp_kind(x.get("entry_ts") or x.get("signal_ts"), x.get("exit_ts"))
    _date_only = (_kind == "date_only")
    eu, ee = _stamp(x.get("entry_ts") or x.get("signal_ts"), _date_only)
    xu, xe = _stamp(x.get("exit_ts"), _date_only)
    a = _dts(x.get("entry_ts") or x.get("signal_ts"))
    b = _dts(x.get("exit_ts"))
>>>>>>> origin/main
    _x = _split_side_symbol(x)
    return {
        "trade_id": "%s:%s:%d" % (s.get("agent"), s.get("id"), idx),
        "agent": s.get("agent"), "row_id": s.get("id"), "row": s.get("name"),
        "symbol": _x.get("symbol"), "side": _x.get("side"),
        "entry_utc": eu, "entry_et": ee, "exit_utc": xu, "exit_et": xe,
        "hold_days": round((b - a).total_seconds() / 86400.0, 2) if (a and b) else None,
        "gross_pct": x.get("gross_pct"), "net_pct": x.get("net_pct"),
        "cost_bps_rt": x.get("cost_bps_rt"), "exit_reason": x.get("exit_reason"),
        "tier": x.get("tier"),
        # The submission protocol names these tp_px/sl_px; older ledgers use tp/sl.
        # Reading only one spelling silently blanked the levels on every row that
        # used the other.
        "tp": x.get("tp") if x.get("tp") is not None else x.get("tp_px"),
        "sl": x.get("sl") if x.get("sl") is not None else x.get("sl_px"),
        # A bracket stop/target is only reconstructable if the levels and the
        # policy that ordered them are both recorded. 'unset' means the exit
        # reason is a label nobody can re-derive.
        "tie_break": x.get("tie_break"),
        "stamp_kind": _kind,
        # Fill prices: present on 43,372 of 46,851 trades. Without them a trade can
        # be counted but not re-derived.
        "entry_px": x.get("entry_px"), "exit_px": x.get("exit_px"),
        # A STOP/TARGET exit is only reconstructable when the levels AND the
        # ordering policy are both on the record. All 688 bracket trades fail
        # this, so say so per row instead of leaving a blank that reads as "n/a".
        "bracket_state": _bracket_state(x, _row_has_tp(s)),
        "bracket_ok": _bracket_ok(x, _row_has_tp(s)),
    }


def trade_records(rows):
    recs = []
    for s in rows:
        for i, x in enumerate((s.get("evidence") or {}).get("trades") or []):
            recs.append(_trade_row(s, x, i))
    recs.sort(key=lambda r: (r["exit_utc"] or "", r["entry_utc"] or ""), reverse=True)
    return recs


def _timestamp_view(recs):
    """Split the closed log by stamp quality: real clocks vs date-only daily bars.

    Per strategy, because a board total hides that one row's whole ledger is intraday
    and another's is bars. An intraday question ('did the stop fire at 09:31 or
    15:55?') is answerable only for the former, and mixing the two in one count is how
    a daily-bar row gets credited with a fill time it never had.
    """
    by = {}
    for r in recs:
        key = "%s:%s" % (r.get("agent"), r.get("row_id"))
        b = by.setdefault(key, {"agent": r.get("agent"), "row_id": r.get("row_id"),
                                "row": r.get("row"), "intraday": 0,
                                "date_only": 0, "unknown": 0})
        b[r.get("stamp_kind") or "unknown"] += 1
    per = [b for b in by.values() if b["intraday"] or b["date_only"]]
    per.sort(key=lambda b: (-b["intraday"], -b["date_only"]))
    intraday = sum(1 for r in recs if (r.get("stamp_kind") or "") == "intraday")
    date_only = sum(1 for r in recs if (r.get("stamp_kind") or "") == "date_only")
    return {"intraday_trades": intraday, "date_only_trades": date_only,
            "unknown_trades": len(recs) - intraday - date_only,
            "strategies_with_intraday": sum(1 for b in per if b["intraday"]),
            "by_strategy": per}


TRADE_LOG_COLS = ["trade_id", "agent", "row_id", "row", "symbol", "side",
                  "entry_utc", "entry_et", "exit_utc", "exit_et", "hold_days",
                  "gross_pct", "net_pct", "cost_bps_rt", "exit_reason", "tier", "tp", "sl",
                  "tie_break", "stamp_kind", "entry_px", "exit_px",
                  "bracket_state", "bracket_ok"]


def write_trade_log(recs):
    """Durable, auditable export: every closed trade with UTC and ET stamps."""
    path = os.path.join(HUB, "trade_log.csv")
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=TRADE_LOG_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(recs)
    return path


# Canonical tiers a flat-export row may carry. Anything a submission puts in a
# trade's `tier` field that is not one of these (None, or an exit label such as
# 'pivot'/'loss') is not a tier at all and is exported as BACKTEST - the same
# weakest-tier reading apply_evidence_hygiene() applies at row level. That keeps
# the export total: 100% of rows carry a tier, and the split it reports is the
# split the hub page's own _tier_mix() reports.
ALL_TRADES_TIERS = ("BACKTEST", "PAPER_FORWARD", "LIVE_PAPER")


def export_tier(t):
    """Canonical tier for ONE trade in the flat all_trades export (never None).

    Canonical spellings survive case-insensitively; 'bt'/'bar replay' collapse to
    BACKTEST; a missing tier or an exit label falls back to BACKTEST. A trade
    with no tier is weakest-tier evidence - it must not read as forward.
    """
    nt, _warn = _normalize_trade_tier(t if isinstance(t, dict) else {})
    if nt is not None and str(nt).strip().upper() in ALL_TRADES_TIERS:
        return str(nt).strip().upper()
    return "BACKTEST"


def trade_tier_counts(trades):
    """Tier histogram of a trade list, keyed by every canonical tier name."""
    counts = {name: 0 for name in ALL_TRADES_TIERS}
    for t in trades:
        counts[export_tier(t)] += 1
    return counts


# `tier` is appended (not inserted) so every existing positional consumer of the
# 13 identity/diagnostic columns keeps reading the same offsets.
<<<<<<< HEAD
ALL_TRADES_COLS = ["strategy_id", "symbol", "side", "entry_ts", "exit_ts", "net_pct",
                   "gross_pct", "cost_bps_rt", "exit_reason", "hold_days",
                   "entry_px", "exit_px", "lev", "tier"]
=======
# `symbol_legs` / `legs_source` are appended for the same reason `tier` was: a pair fill
# has no single symbol, and the export must not publish it as if the instruments were
# unknown when the fill's own record names both legs (LONG|SHORT).
ALL_TRADES_COLS = ["strategy_id", "symbol", "side", "entry_ts", "exit_ts", "net_pct",
                   "gross_pct", "cost_bps_rt", "exit_reason", "hold_days",
                   "entry_px", "exit_px", "lev", "tier", "symbol_legs", "legs_source",
                   "legs_px"]


def _legs_px_export(legs):
    """Compact, CSV-safe rendering of a fill's legs[] (empty for a one-leg fill)."""
    if not isinstance(legs, list) or not legs:
        return None
    bits = []
    for l in legs:
        if not isinstance(l, dict):
            continue
        bits.append("%s %s %s>%s" % (l.get("symbol") or "?",
                                     l.get("side") or "?",
                                     l.get("entry_px"), l.get("exit_px")))
    return " | ".join(bits) or None
>>>>>>> origin/main


def write_all_trades(rows, hub_dir=None):
    """Consolidate every row's evidence.trades[] into one strict-JSON + CSV pair.

    Each trade carries the identity fields plus the diagnostic pass-through
    (gross_pct, cost_bps_rt, exit_reason, hold_days, entry_px, exit_px, lev) and
    the canonical `tier` (BACKTEST / PAPER_FORWARD / LIVE_PAPER). Without that
    column a pooled statistic over the flat ledger cannot tell a bar replay from
    a forward paper trade, so the export would be unusable for forward claims.
    Trades go through _normalize_trade() - the same canonicalisation the
    rendered rows use - so symbols/sides here match the page, and the JSON is
    written with allow_nan=False after _json_safe(), so it is strict JSON.
    """
    hub_dir = hub_dir or HUB
    recs = []
    for s in rows:
        sid = s.get("id")
        for x in ((s.get("evidence") or {}).get("trades") or []):
            nx = _normalize_trade(x)
            recs.append({
                "strategy_id": sid,
                "symbol": nx.get("symbol") or "n/a",
                "side": nx.get("side"),
                "entry_ts": nx.get("entry_ts") or nx.get("signal_ts") or nx.get("entry_date"),
                "exit_ts": nx.get("exit_ts") or nx.get("exit_date"),
                "net_pct": nx.get("net_pct"),
                # Diagnostic pass-through. The ledger used to publish six fields, which
                # silently dropped the exit reason (present on 88.8% of the evidence
                # trades), the fill prices (93.2%), the gross return and the engine's
                # leverage multiplier (lev, 4,412 rows). Every audit that then tried to
                # re-derive a trade from all_trades.json reported "absent" for fields the
                # submissions actually carry, and the achievability test compared a
                # leveraged return against an unlevered price envelope.
                "gross_pct": nx.get("gross_pct"),
                "cost_bps_rt": nx.get("cost_bps_rt"),
                "exit_reason": nx.get("exit_reason"),
                "hold_days": nx.get("hold_days"),
                "entry_px": nx.get("entry_px"),
                "exit_px": nx.get("exit_px"),
                "lev": nx.get("lev") if nx.get("lev") is not None else nx.get("scale"),
                # Always a canonical tier - see export_tier(). Never blank, so a
                # ledger audit can split backtest from forward/paper per row.
                "tier": export_tier(x),
<<<<<<< HEAD
=======
                # Both legs of a pair fill, in side order (LONG|SHORT); empty for a
                # fill that names one instrument.
                "symbol_legs": nx.get("symbol_legs"),
                "legs_source": nx.get("legs_source"),
                # Per-leg prices for a pair fill, in the row's own leg order:
                # "LQD LONG 101.9072>102.2192 | HYG SHORT 60.5177>61.2886".
                # A flat ledger with no leg prices cannot be re-priced at all, so
                # a multi-leg fill used to look unpriced next to its own record.
                "legs_px": _legs_px_export(nx.get("legs")),
>>>>>>> origin/main
            })
    recs.sort(key=lambda r: (str(r["strategy_id"] or ""), str(r["entry_ts"] or ""),
                             str(r["exit_ts"] or "")))
    safe = _json_safe(recs)
    jpath = os.path.join(hub_dir, "all_trades.json")
<<<<<<< HEAD
    _write_atomic(jpath, json.dumps(safe, indent=2, allow_nan=False))
=======
    # 2026-12-09: compact for the same reason as the hub - 46.4 MB published at indent=2
    # for 106,785 trade records whose only reader is json.load.
    _write_atomic(jpath, json.dumps(safe, separators=(",", ":"), allow_nan=False))
>>>>>>> origin/main
    cpath = os.path.join(hub_dir, "all_trades.csv")
    with open(cpath, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ALL_TRADES_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(safe)
    return safe


TRADE_TABLE = "strategy_hub_trades"
PICK_TABLE = "strategy_hub_open_picks"

_TRADE_DDL = (
    "CREATE TABLE IF NOT EXISTS " + TRADE_TABLE + " ("
    " trade_id VARCHAR(160) NOT NULL,"
    " agent VARCHAR(64) NULL, row_id VARCHAR(64) NULL, row_name VARCHAR(160) NULL,"
    " symbol VARCHAR(40) NULL, side VARCHAR(8) NULL,"
    " entry_utc DATETIME NULL, entry_et VARCHAR(40) NULL,"
    " exit_utc DATETIME NULL, exit_et VARCHAR(40) NULL,"
    " hold_days DECIMAL(12,3) NULL, gross_pct DECIMAL(14,4) NULL, net_pct DECIMAL(14,4) NULL,"
    " cost_bps_rt DECIMAL(10,2) NULL, exit_reason VARCHAR(40) NULL, tier VARCHAR(24) NULL,"
    " tp DECIMAL(20,6) NULL, sl DECIMAL(20,6) NULL, stamp_kind VARCHAR(12) NULL,"
    " published_at DATETIME NOT NULL,"
    " PRIMARY KEY (trade_id), KEY ix_agent_row (agent, row_id), KEY ix_symbol (symbol),"
    " KEY ix_stamp (stamp_kind), KEY ix_exit (exit_utc)"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
)
_PICK_DDL = (
    "CREATE TABLE IF NOT EXISTS " + PICK_TABLE + " ("
    " pick_key VARCHAR(200) NOT NULL,"
    " agent VARCHAR(64) NULL, row_id VARCHAR(64) NULL, row_name VARCHAR(160) NULL,"
    " symbol VARCHAR(40) NULL, side VARCHAR(8) NULL, entry_px DECIMAL(20,6) NULL,"
    " entry_utc DATETIME NULL, entry_et VARCHAR(40) NULL,"
    " tp DECIMAL(20,6) NULL, sl DECIMAL(20,6) NULL, expires_ts VARCHAR(40) NULL,"
    " stamp_kind VARCHAR(12) NULL, published_at DATETIME NOT NULL,"
    " PRIMARY KEY (pick_key), KEY ix_agent_row (agent, row_id), KEY ix_symbol (symbol)"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
)


def _sql_dt(v):
    """Datetime string from a hub stamp (which is already UTC), or None."""
    d = _dts(v)
    if not d:
        return None
    if d.tzinfo is not None:
        d = d.astimezone(_dt.timezone.utc).replace(tzinfo=None)
    return d.strftime("%Y-%m-%d %H:%M:%S")


def _pick_record(s, p):
    eu, ee = _stamp(p.get("entry_ts"))
    return {
        "pick_key": "%s:%s:%s:%s" % (s.get("agent"), s.get("id"), p.get("symbol"), p.get("side")),
        "agent": s.get("agent"), "row_id": s.get("id"), "row": s.get("name"),
        "symbol": p.get("symbol"), "side": p.get("side"), "entry_px": p.get("entry_px"),
        "entry_utc": eu, "entry_et": ee,
        "tp": p.get("tp") if p.get("tp") is not None else p.get("tp_pct"),
        "sl": p.get("sl") if p.get("sl") is not None else p.get("sl_pct"),
        "expires_ts": p.get("expires_ts"),
        "stamp_kind": _stamp_kind(p.get("entry_ts")),
    }


def publish_db(recs, picks):
    """Upsert the closed-trade log and open picks into MySQL, idempotently.

    trade_log.csv lives in one worktree; anyone asking 'what did row X trade' should
    not need that checkout. Both tables key on a stable id (trade_id = agent:row:index,
    pick_key = agent:row_id:symbol:side) and are upserted, so re-running every hour
    refreshes rather than duplicates. Returns (closed_rows, open_picks).
    """
    try:
        import pymysql
    except ImportError as e:  # pragma: no cover - environment problem, not logic
        raise RuntimeError("pymysql is required for --publish-db") from e
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from tools.db_env import get_stocks_creds
    conn = pymysql.connect(**get_stocks_creds())
    now = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    trade_sql = (
        "INSERT INTO " + TRADE_TABLE +
        " (trade_id, agent, row_id, row_name, symbol, side, entry_utc, entry_et,"
        " exit_utc, exit_et, hold_days, gross_pct, net_pct, cost_bps_rt, exit_reason,"
        " tier, tp, sl, stamp_kind, published_at)"
        " VALUES (" + ",".join(["%s"] * 20) + ")"
        " ON DUPLICATE KEY UPDATE agent=VALUES(agent), row_id=VALUES(row_id),"
        " row_name=VALUES(row_name), symbol=VALUES(symbol), side=VALUES(side),"
        " entry_utc=VALUES(entry_utc), entry_et=VALUES(entry_et),"
        " exit_utc=VALUES(exit_utc), exit_et=VALUES(exit_et),"
        " hold_days=VALUES(hold_days), gross_pct=VALUES(gross_pct),"
        " net_pct=VALUES(net_pct), cost_bps_rt=VALUES(cost_bps_rt),"
        " exit_reason=VALUES(exit_reason), tier=VALUES(tier), tp=VALUES(tp),"
        " sl=VALUES(sl), stamp_kind=VALUES(stamp_kind),"
        " published_at=VALUES(published_at)"
    )
    pick_sql = (
        "INSERT INTO " + PICK_TABLE +
        " (pick_key, agent, row_id, row_name, symbol, side, entry_px, entry_utc,"
        " entry_et, tp, sl, expires_ts, stamp_kind, published_at)"
        " VALUES (" + ",".join(["%s"] * 14) + ")"
        " ON DUPLICATE KEY UPDATE agent=VALUES(agent), row_id=VALUES(row_id),"
        " row_name=VALUES(row_name), symbol=VALUES(symbol), side=VALUES(side),"
        " entry_px=VALUES(entry_px), entry_utc=VALUES(entry_utc),"
        " entry_et=VALUES(entry_et), tp=VALUES(tp), sl=VALUES(sl),"
        " expires_ts=VALUES(expires_ts), stamp_kind=VALUES(stamp_kind),"
        " published_at=VALUES(published_at)"
    )
    trade_rows = [
        (r.get("trade_id"), r.get("agent"), r.get("row_id"), r.get("row"),
         r.get("symbol"), r.get("side"), _sql_dt(r.get("entry_utc")), r.get("entry_et"),
         _sql_dt(r.get("exit_utc")), r.get("exit_et"), r.get("hold_days"),
         r.get("gross_pct"), r.get("net_pct"), r.get("cost_bps_rt"),
         r.get("exit_reason"), r.get("tier"), r.get("tp"), r.get("sl"),
         r.get("stamp_kind"), now) for r in recs
    ]
    pick_rows = [
        (p.get("pick_key"), p.get("agent"), p.get("row_id"), p.get("row"),
         p.get("symbol"), p.get("side"), p.get("entry_px"), _sql_dt(p.get("entry_utc")),
         p.get("entry_et"), p.get("tp"), p.get("sl"), p.get("expires_ts"),
         p.get("stamp_kind"), now) for p in picks
    ]
    # pymysql's `with conn:` closes the connection on exit, so an explicit
    # commit/rollback keeps the success path from raising "Already closed"
    # after the rows were already written.
    try:
        with conn.cursor() as cur:
            cur.execute(_TRADE_DDL)
            cur.execute(_PICK_DDL)
            for i in range(0, len(trade_rows), 500):
                cur.executemany(trade_sql, trade_rows[i:i + 500])
            if pick_rows:
                cur.executemany(pick_sql, pick_rows)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return len(trade_rows), len(pick_rows)


def publish_from_rows(rows):
    recs = trade_records(rows)
    picks = [_pick_record(s, p) for s in rows
             for p in [open_pick_of(s)] if p]
    return publish_db(recs, picks)


CLASS_BASELINE = {"CRYPTO": "BH-BTC", "EQUITY": "BH-SPY", "ETF": "BH-SPY",
                  "COMMODITY": "BH-GLD", "MEMECOIN": "BH-BTC",
                  "BOND": "BH-TLT", "FUTURES": "BH-ES"}


def trade_shape_panel(rows):
    """Read-only trade-shape decomposition for the closest futures row.

    PF alone hides a 24% win rate: the width of the loss distribution decides whether
    a row is a standalone book or an overlay. The verdict in trade_shape.json is
    computed by tools/hub_trade_shape.py against rules fixed before the numbers, and
    this panel only prints it.
    """
    path = os.path.join(HUB, "trade_shape.json")
    if not os.path.exists(path):
        return ""
    try:
        v = json.load(open(path))
    except (OSError, ValueError):
        return ""
    sh = v.get("shape") or {}
    vd = v.get("verdict") or {}
    if not sh.get("n"):
        return ""

    def f(k, form):
        x = sh.get(k)
        return (form % x) if x is not None else "&mdash;"

    per = " &middot; ".join(
        "%s %d tr %+.0f%%" % (html.escape(str(s)), d.get("n") or 0,
                              d.get("net_sum_pct") or 0)
        for s, d in (sh.get("per_symbol") or {}).items()) or "&mdash;"
    streak = ("%d in a row (%+.1f%%)" % (sh["longest_loss_streak"],
                                         sh.get("longest_streak_pct") or 0.0)
              if sh.get("longest_loss_streak") else "&mdash;")
    reasons = "".join("<li>%s</li>" % html.escape(r) for r in (vd.get("reasons") or []))
    # The lab is a re-implementation; its number must never be read as the hub row's
    # record. Print the hub's own closest futures row beside it and say they disagree.
    hubnote = ""
    fut = [x for x in (money_readiness(rows) if rows else [])
           if x.get("class") == "FUTURES" and x.get("row")]
    if fut:
        f0 = fut[0]
        hubnote = ("<div class='meta'><b>Not the hub's row.</b> The hub's closest FUTURES "
                   "row is <code>%s</code> (%s, n=%d, PF %s, status %s). This panel "
                   "decomposes the lab's own re-implementation on 4 futures, and the two "
                   "disagree, so this PF must not be quoted as that row's record - the "
                   "ledger on the page is the authority.</div>"
                   % (html.escape(str(f0["row"])[:40]), html.escape(str(f0.get("agent") or "?")),
                      f0.get("n") or 0,
                      ("%.2f" % f0["pf"]) if isinstance(f0.get("pf"), (int, float)) else "&mdash;",
                      html.escape(str(f0.get("status") or "?"))))
    tone = "beat" if vd.get("standalone_tradeable") else "lag"
    size = ("%.2fx" % vd["max_size"]) if vd.get("max_size") is not None else "&mdash;"
    return (
        "<h3 style='margin:16px 0 4px'>Trade shape &mdash; the lab's trend_vol rule: PF 2.4 "
        "at a 24%% win rate is not a standalone book</h3>"
        "<div class='meta'>%s &middot; %d closed trades &middot; per symbol: %s. "
        "The check rules live in <code>tools/hub_trade_shape.py</code> and were fixed "
        "before the numbers.</div>"
        "%s"
        "<table class='lbtab'><tr><th>n</th><th>win %%</th><th>avg win</th>"
        "<th>avg loss</th><th>payoff</th><th>PF</th><th>PF without best 3</th>"
        "<th>median trade</th><th>max DD</th><th>loss streak</th><th>mean hold</th></tr>"
        "<tr><td class='num'>%d</td><td class='num'>%s</td><td class='num'>%s</td>"
        "<td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td>"
        "<td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td>"
        "<td class='num'>%s</td><td class='num'>%s</td></tr></table>"
        "<div class='meta'><b>Verdict:</b> <span class='%s'>%s</span> &middot; "
        "maximum size %s of a full book</div><ul class='meta'>%s</ul>"
        % (html.escape(str(v.get("label") or v.get("family"))), sh["n"], per, hubnote,
           sh["n"], f("win_pct", "%.1f"), f("avg_win_pct", "%+.2f%%"),
           f("avg_loss_pct", "%+.2f%%"), f("payoff_ratio", "%.1fx"),
           f("pf", "%.2f"), f("pf_without_best_3", "%.2f"),
           f("median_net_pct", "%+.2f%%"), f("max_dd_pct", "%+.1f%%"),
           streak,
           (("%.0f d" % sh["mean_hold_days"])
            if sh.get("mean_hold_days") is not None else "&mdash;"), tone,
           html.escape(str(vd.get("headline") or "?")), size, reasons))


def prereg_panel():
    """Two shortlisted variations, filed before their forward bars existed.

    The variation lab is in-sample: its shortlist was chosen on the same bars it
    scored. These rows are the honest continuation - parameters, universe and gate are
    fixed in docs/strategy_hub/kyt_preregistrations.json, and this panel prints the
    running count. It never promotes: a FORWARD_GATE_PASSED row still needs a human.
    """
    path = os.path.join(HUB, "prereg_forward.json")
    if not os.path.exists(path):
        return ""
    try:
        v = json.load(open(path))
    except (OSError, ValueError):
        return ""
    tests = v.get("tests") or []
    if not tests:
        return ""
<<<<<<< HEAD
    rows = []
    for t in tests:
        g = t.get("gate") or {}
=======
    # The hurdle is computed from the registry on every render. `g.get("t_min") or 0.0`
    # used to stand in for it, which printed "need 0.00" -- a free pass -- whenever the
    # runner had no denominator for that family. An uncomputable bar now reads UNKNOWN.
    try:
        with open(os.path.join(HUB, "kyt_preregistrations.json"), encoding="utf-8") as fh:
            registry = json.load(fh)
    except (OSError, ValueError):
        registry = {}
    bars = _prereg_bar.family_bars(registry)
    rows = []
    for t in tests:
        g = t.get("gate") or {}
        hurdle, hurdle_why = _prereg_bar.test_bar(t, bars)
        need_t = ("%.2f" % hurdle) if hurdle is not None else _prereg_bar.UNKNOWN
>>>>>>> origin/main
        opens = t.get("open_positions") or []
        opentxt = ("; ".join("%s %s" % (html.escape(str(o.get("symbol"))),
                                       html.escape(str(o.get("side"))))
                            for o in opens) or "flat")
        verdict = str(t.get("verdict") or "?")
        tone = ("beat" if verdict.startswith("FORWARD_GATE_PASSED") else
                "lag" if verdict.startswith("FORWARD_FAILED") else "")
        p = t.get("params") or {}
        rows.append(
            "<tr><td>%s<br><span class='meta'>z_fade lb %s / th %s</span></td>"
            "<td>%s</td><td class='num'>%d / %s</td><td>%s</td>"
            "<td class='num'>%s</td>"
<<<<<<< HEAD
            "<td class='num'>%s<br><span class='meta'>need %.2f</span></td>"
=======
            "<td class='num'>%s<br><span class='meta' title='%s'>need %s</span></td>"
>>>>>>> origin/main
            "<td class='num'>%s<br><span class='meta'>need %.2f</span></td>"
            "<td class='%s'>%s</td></tr>"
            % (html.escape(str(t.get("id"))), p.get("lookback"), p.get("threshold"),
               html.escape(str(t.get("forward_start"))), t.get("n") or 0,
               g.get("min_n"), html.escape(opentxt),
               ("%+.3f%%" % t["mean_net_pct"]) if t.get("mean_net_pct") is not None
               else "&mdash;",
               t.get("t") if t.get("t") is not None else "&mdash;",
<<<<<<< HEAD
               g.get("t_min") or 0.0,
=======
               html.escape(str(hurdle_why or "max(own filed t_min, bonferroni_t(family trials))")),
               html.escape(need_t),
>>>>>>> origin/main
               ("%.2f" % t["pf"]) if t.get("pf") is not None else "&mdash;",
               g.get("pf_min") or 0.0, tone, html.escape(verdict)))
    caveats = "".join("<li>%s</li>" % html.escape(c) for c in (v.get("caveats") or []))
    return (
        "<h3 style='margin:18px 0 4px'>Pre-registered forward tests &mdash; the clock "
        "started before the result</h3>"
        "<div class='meta'>The variation lab above is <b>in-sample</b> &mdash; its shortlist "
        "was picked on the same bars it was scored on, so those numbers are the best case, "
        "not a forecast. These two rows are that shortlist filed "
        "<b>before</b> any forward bar existed, with the gate fixed in "
        "<code>docs/strategy_hub/kyt_preregistrations.json</code>. Only entries strictly "
        "after <code>forward_start</code> count, and the runner refuses a forward_start "
        "earlier than its registration. Generated %s by "
        "<code>tools/hub_prereg_forward.py</code>, run hourly by "
        "<code>.github/workflows/strategy-hub-db-publish.yml</code>.</div>"
        "<table class='lbtab'><tr><th>test</th><th>start</th>"
        "<th>closed forward trades</th><th>open now</th><th>mean %%</th><th>t</th>"
        "<th>PF</th><th>verdict</th></tr>%s</table>"
        "<ul class='meta'>%s</ul>"
        % (html.escape(str(v.get("generated_at"))[:19]), "".join(rows), caveats))


def forward_progress_panel():
    """Each pre-registered test's forward clock, realized beside expected.

    prereg_forward.json says how many forward trades closed; it does not say how far
    that is from the gate, or when the gate can speak. The full page
    (docs/strategy_hub/forward_progress.html) is written by
    tools/hub_forward_progress.py; this panel repeats its two rows and links there.
    """
    path = os.path.join(HUB, "forward_progress.json")
    if not os.path.exists(path):
        return ""
    try:
        v = json.load(open(path))
    except (OSError, ValueError):
        return ""
    tests = v.get("tests") or []
    if not tests:
        return ""
    trs = []
    for t in tests:
        pr = t.get("progress") or {}
        gs = t.get("gates") or {}
        r = t.get("realized") or {}
        p = t.get("params") or {}
        eta = pr.get("eta_date") or "no pace yet"
        if pr.get("pace_note"):
            eta = pr["pace_note"]
        trs.append(
            "<tr><td>%s<br><span class='meta'>%s %s/%s</span></td>"
            "<td class='num'>%d / %d</td><td class='num'>%s</td>"
            "<td class='num'>%s</td><td>%s</td><td class='%s'>%s</td></tr>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               p.get("lookback"), p.get("threshold"),
               pr.get("n") or 0, pr.get("min_n") or 0,
               ("%+.3f%%" % r["mean_net_pct"]) if r.get("mean_net_pct") is not None else "&mdash;",
               ("%.2f" % r["pf"]) if r.get("pf") is not None else "&mdash;",
               html.escape(str(eta)),
               "beat" if gs.get("n") else "lag",
               html.escape(str(t.get("verdict") or "?"))))
    return (
        "<h3 style='margin:16px 0 4px'>Realized vs expected &mdash; the clock on each "
        "pre-registered test</h3>"
        "<div class='meta'>The pre-registration rows say how many forward trades "
        "closed; this one adds the gate, the pace since <code>forward_start</code> and "
        "the date the n gate is reached, plus realized vs in-sample on the same "
        "measures. With 0 closed trades there is no pace, so no date is printed. Full "
        "page: <a href='forward_progress.html'>forward_progress.html</a> (generated by "
        "<code>tools/hub_forward_progress.py</code>).</div>"
        "<table class='lbtab'><tr><th>test</th><th>closed / gate</th><th>mean %%</th>"
        "<th>PF</th><th>n gate projected</th><th>verdict</th></tr>%s</table>"
        % "".join(trs))


def variation_panel():
    """Read-only render of the variation lab (tools/hub_variation_lab.py).

    The hub does not re-rank or promote anything here: it prints the lab's own trial
    count, its Bonferroni-style threshold and its verdict, because a page that sorts
    variants by t is exactly the instrument that turns a sweep into a false positive.
    """
    path = os.path.join(HUB, "variations.json")
    if not os.path.exists(path):
        return ""
    try:
        v = json.load(open(path))
    except (OSError, ValueError):
        return ""

    def _vrow(r):
        keys = [k for k in ("lookback", "threshold", "entry_below", "sma", "vol_pct") if k in r]
        label = " ".join("%s %s" % (k, r[k]) for k in keys)
        # "in-sample only" was a dead end for a non-quant reader. Say what it
        # costs them: the score was earned on the same bars the variant was
        # chosen on, so it is the best case and not a forecast.
        flag = ("<span class='beat'>passes trial-count gate</span>"
                if r.get("promotable_in_sample") else
                "<span class='lag' title='Scored on the same history the variant was "
                "chosen on. No later bars were tested, so this is the best case, not "
                "a forecast.'>tuned on this data &mdash; never re-tested later</span>")
        return ("<tr><td>%s</td><td class='num'>%d</td><td class='num'>%s</td>"
                "<td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td>"
                "<td class='num'>%s</td><td class='num'>%s</td><td>%s</td></tr>"
                % (html.escape(label), r.get("n") or 0,
                   ("%+.3f" % r["mean_net_pct"]) if r.get("mean_net_pct") is not None else "-",
                   r.get("t") if r.get("t") is not None else "-",
                   r.get("win_pct") if r.get("win_pct") is not None else "-",
                   r.get("pf") if r.get("pf") is not None else "-",
                   ("%+.3f" % r["mean_2x_cost_pct"]) if r.get("mean_2x_cost_pct") is not None else "-",
                   r.get("max_dd_pct") if r.get("max_dd_pct") is not None else "-", flag))

    blocks = []
    for fam in v.get("families", []):
        rows = "".join(_vrow(r) for r in fam.get("variants", [])[:8])
        blocks.append(
            "<div style='margin-top:10px'><b>%s</b> &middot; %d variants tested &middot; a variant "
            "must beat <b>t=%.2f</b> for the family to hold at alpha 0.05</div>"
            "<table class='lbtab'><tr><th>variant</th><th>n</th><th>mean %%</th><th>t</th>"
            "<th>win %%</th><th>PF</th><th>mean @2x cost</th><th>max DD %%</th><th>verdict</th></tr>%s</table>"
            % (html.escape(fam.get("name", "?")), fam.get("trials", 0),
               fam.get("bonferroni_t", 0), rows))
    fw = []
    for name, f in (v.get("forward") or {}).items():
        opens = f.get("open_positions") or []
        fw.append("<li><b>%s</b>: %d closed after %s, mean %s%%, verdict <b>%s</b>%s</li>" % (
            html.escape(name), f.get("n") or 0, html.escape(str(f.get("after"))),
            ("%+.3f" % f["mean_net_pct"]) if f.get("mean_net_pct") is not None else "n/a",
            html.escape(str(f.get("verdict"))),
            ("; currently OPEN: " + ", ".join(
                "%s %s @ %s" % (html.escape(str(o.get("symbol"))), html.escape(str(o.get("side"))),
                                 o.get("entry_px")) for o in opens)) if opens else ""))
    caveats = "".join("<li>%s</li>" % html.escape(c) for c in (v.get("caveats") or []))
    d = v.get("data") or {}
    return ("<h3 style='margin:18px 0 4px'>Variation lab &mdash; do slightly tweaked entry "
            "criteria actually beat the base rule?</h3>"
            "<div class='meta'>%s &middot; %s &rarr; %s &middot; %d symbols &middot; %s bps round trip. "
            "Generated %s by <code>tools/hub_variation_lab.py</code>. This panel is read-only: it "
            "prints the lab's own threshold and verdict and does not rank for you.</div>"
            "%s"
            "<div style='margin-top:10px'><b>Forward read</b> (same rule, bars after the backtest "
            "window; under 30 closed trades is not evidence):</div><ul>%s</ul>"
            "<div class='meta'><b>Why a good t here can still be junk:</b></div><ul class='meta'>%s</ul>"
            % (html.escape(str(d.get("source"))), html.escape(str(d.get("from"))),
               html.escape(str(d.get("to"))), len(d.get("symbols") or []),
               d.get("cost_bps_rt"), html.escape(str(v.get("generated_at"))[:19]),
               "".join(blocks), "".join(fw) or "<li>no forward rows yet</li>", caveats))


def money_readiness(rows):
    """Closest row per class to the FORWARD gate, and the exact gaps.

    'Is any of this ready for real money?' is answered by the ladder, not by the
    best mean. Per class this picks the row with the most closed trades that also
    has a ledger (ties by t), then names the gap: trades still needed, the t floor,
    the PF floor. A class with no ledger is stated as such rather than omitted.
    """
    out = []
    for c in CLASSES:
        rs = [s for s in rows if s["asset_class"] == c]
        if not rs:
            continue
        # A quarantined row is retained for audit, never offered as a class's
        # closest row to the gate: its prices cannot reproduce its return.
        ev_rows = [s for s in rs if has_ledger(s) and s["status"] != "QUARANTINED"
                   and ((s.get("evidence") or {}).get("n") or 0) > 0]
        if not ev_rows:
            out.append({"class": c, "row": None,
                        "state": "no closed-trade ledger yet - nothing to measure"})
            continue

        def _score(s):
            ev = s["evidence"]
            return (min(ev.get("n") or 0, 100), float(ev.get("t") or 0),
                    float(ev.get("mean_net_pct") or 0))

        best = max(ev_rows, key=_score)
        ev = best["evidence"]
        n = ev.get("n") or 0
        t = ev.get("t")
        pf = ev.get("pf")
        gaps = []
        if n < 100:
            gaps.append("%d more closed trades" % (100 - n))
        if not isinstance(ev.get("mean_net_pct"), (int, float)) or ev["mean_net_pct"] <= 0:
            gaps.append("positive net after cost")
        if t is None or t < 2:
            gaps.append("t %s -> needs >= 2" % ("n/a" if t is None else "%.2f" % t))
        if pf is None:
            gaps.append("PF not stated -> needs >= 1.2")
        elif pf < 1.2:
            gaps.append("PF %.2f -> needs >= 1.2" % pf)
        out.append({"class": c, "row": best["name"], "id": best["id"],
                    "agent": best["agent"], "tier": best.get("tier"),
                    "n": n, "mean": ev.get("mean_net_pct"), "t": t, "pf": pf,
                    "status": best["status"], "gaps": gaps})
    return out


def class_leaderboard(rows):
    """Every row against the buy-and-hold baseline of its OWN class.

    SPY is the right yardstick for an equity rule and the wrong one for a crypto
    rule, so a single SPY column understates a crypto row and overstates a bond row.
    This compares each row with the baseline a holder of that class could actually
    have bought, and says which baseline was used.
    """
    by_id = {r["id"]: r for r in rows}
    out = []
    for r in rows:
        if r["id"].startswith("BH-"):
            continue  # a baseline is the yardstick, not a competitor
        bid = CLASS_BASELINE.get(r["asset_class"])
        base = by_id.get(bid) if bid else None
        if not base:
            continue
        rs = (r.get("benchmark") or {}).get("strat_ann_pct")
        bs = (base.get("benchmark") or {}).get("strat_ann_pct")
        if rs is None or bs is None:
            continue
        out.append({"id": r["id"], "name": r["name"], "class": r["asset_class"],
                    "baseline": base["name"], "baseline_symbol": base["name"].replace("buyhold_", "").upper(),
                    "row_ann_pct": rs, "baseline_ann_pct": bs,
                    "excess_pct": round(rs - bs, 1),
                    "horizon": (r.get("horizon") or {}).get("label"),
                    "status": r["status"],
                    "n": (r.get("evidence") or {}).get("n") or 0,
                    "t": (r.get("evidence") or {}).get("t"),
                    "flag": ("IMPLAUSIBLE" if rs > 200 else
                             "SHORT_WINDOW" if rs > 60 else "")})
    # Only rows with a sample and a signal may be annualised: compounding 15
    # trades, or a row whose t is 0.29, produces a number nobody can act on.
    # Those sort last and print as suppressed rather than as a headline.
    def _annualisable(x):
        return ((x.get("n") or 0) >= 100 and x.get("t") is not None
                and abs(x["t"]) >= 2 and abs(x["excess_pct"]) < 200)
    out.sort(key=lambda x: (not _annualisable(x), -x["excess_pct"]))
    return out


def _binom_sf(wins, n):
    """P(X >= wins) for X ~ Binomial(n, 0.5), summed in log space.

    comb(n, k) * 0.5**n overflows float at the sample sizes this hub reaches (one
    row carries 666 trades), which used to crash the page instead of reporting a
    p-value.
    """
    from math import lgamma, log, exp
    if n <= 0 or wins <= 0:
        return 1.0
    if wins > n:
        return 0.0
    terms = [lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1) - n * log(2.0)
             for k in range(wins, n + 1)]
    m = max(terms)
    return min(1.0, exp(log(sum(exp(t - m) for t in terms)) + m))


def audit3_gates_for_row(s: dict) -> dict:
    """Compute audit3 gates for a strategy row with trade-level evidence."""
    ev = s.get("evidence") or {}
    trades = ev.get("trades") or []
    if not trades:
        return {"gates": {}, "verdict": "INSUFFICIENT_N", "notes": ["no trade-level evidence"]}

    # Extract net returns (cost-deducted) per trade
    nets = []
    for t in trades:
        net = t.get("net_pct")
        if isinstance(net, (int, float)):
            nets.append(float(net))

    if len(nets) < WR_MIN_N:
        return {"gates": {"G0": {"n": len(nets), "min_n": WR_MIN_N, "pass": False}},
                "verdict": "INSUFFICIENT_N",
                "notes": [f"n={len(nets)} < {WR_MIN_N}"]}

    # G0: Sample floor
    g0 = {"n": len(nets), "min_n": WR_MIN_N, "pass": len(nets) >= WR_MIN_N}

    # G1: Edge direction - one-sided binomial test WR > 0.5
    #
    # comb(n, k) * 0.5**n overflows float for the sample sizes this hub actually
    # reaches (one row carries 666 trades), which crashed the page rather than
    # reporting a p-value. Sum in log space and exponentiate once.
    wins = sum(1 for v in nets if v > 0)
    p_val = _binom_sf(wins, len(nets))
    g1 = {"wins": wins, "total": len(nets), "wr": wins / len(nets), "p_value": p_val, "pass": p_val <= 0.05}

    # G2: Net expectancy bootstrap CI (block bootstrap for clustered trades)
    boot = bootstrap_mean_ci(nets, n_boot=BOOT_N, seed=BOOT_SEED, block=True)
    ci_lo = boot["ci_lo"]
    g2 = {"mean": boot["mean"], "ci_lo": ci_lo, "ci_hi": boot["ci_hi"], "pass": ci_lo is not None and ci_lo > 0}

    # G3: Multiplicity - Benjamini-Hochberg (we report individual q-value here)
    # In practice this is done across all cells; we compute per-cell p-value
    g3 = {"p_value": p_val, "q_value": p_val, "pass": p_val <= FDR_Q}

    # G4: Deflated Sharpe Ratio
    n_trials = GLOBAL_TRIAL_FLOOR
    dsr_result = deflated_sharpe(nets, n_trials)
    dsr = dsr_result["dsr"] if dsr_result else None
<<<<<<< HEAD
    g4 = {"dsr": dsr, "sharpe": dsr_result["sharpe"] if dsr_result else None,
          "sr0": dsr_result["sr0"] if dsr_result else None, "n_trials": n_trials,
=======
    # A DSR is not reproducible without the dispersion that set its hurdle, the
    # trade count and the implementation. Carry all three beside the number.
    g4 = {"dsr": dsr, "sharpe": dsr_result["sharpe"] if dsr_result else None,
          "sr0": dsr_result["sr0"] if dsr_result else None, "n_trials": n_trials,
          "v": dsr_result["v"] if dsr_result else None,
          "n": dsr_result["n"] if dsr_result else None,
          "impl": dsr_result["impl"] if dsr_result else None,
>>>>>>> origin/main
          "pass": dsr is not None and dsr >= DSR_THRESHOLD}

    # G5: Split-half stability
    split_pass, split_info = split_half_ok(nets)
    g5 = {"pass": split_pass, **split_info}

    # G6: Concentration - symbol and source
    symbols = [t.get("symbol", "").upper() for t in trades if t.get("symbol")]
    from collections import Counter
    sym_counts = Counter(symbols)
    max_sym_share = max(sym_counts.values()) / len(symbols) if symbols else 0
    sources = [t.get("tier", "UNKNOWN") for t in trades]
    src_counts = Counter(sources)
    max_src_share = max(src_counts.values()) / len(sources) if sources else 0
    g6 = {"max_symbol_share": round(max_sym_share, 3),
          "max_source_share": round(max_src_share, 3),
          "pass": max_sym_share <= MAX_SYMBOL_SHARE and max_src_share <= MAX_SOURCE_SHARE}

    # G7: Cost realism - already applied (net_pct includes costs)
    # Check if slippage was applied
    has_costs = any(t.get("cost_bps_rt") is not None for t in trades)
    g7 = {"costs_applied": has_costs, "pass": has_costs}

    # G8: Selection alpha - need benchmark returns
    # Check if benchmark data available
    has_bench = any(t.get("benchmark_leg_ret") is not None for t in trades)
    excess_vals = []
    if has_bench:
        for t in trades:
            bench = t.get("benchmark_leg_ret")
            net = t.get("net_pct")
            if bench is not None and net is not None:
                excess_vals.append(net - bench * 100)  # benchmark_leg_ret is already in fraction
    if excess_vals:
        excess_boot = bootstrap_mean_ci(excess_vals, n_boot=BOOT_N, seed=BOOT_SEED, block=True)
        excess_ci_lo = excess_boot["ci_lo"]
    else:
        excess_ci_lo = None
    g8 = {"excess_mean": sum(excess_vals) / len(excess_vals) if excess_vals else None,
          "excess_ci_lo": excess_ci_lo,
          "bench_coverage": sum(1 for t in trades if t.get("benchmark_leg_ret") is not None) / len(trades) if trades else 0,
          "pass": excess_ci_lo is not None and excess_ci_lo > 0}

    # G9: Cost stress - 2x slippage
    asset_class = s.get("asset_class", "").upper()
    base_slip = SLIPPAGE_PCT.get(asset_class, DEFAULT_SLIPPAGE_PCT)
    stress_nets = []
    for t in trades:
        net = t.get("net_pct")
        cost_bps = t.get("cost_bps_rt")
        if net is not None and cost_bps is not None:
            # Approximate: net already has 1x cost, so subtract 1x more cost
            extra_cost_pct = cost_bps / 10000.0
            stress_nets.append(net - extra_cost_pct)
    if stress_nets:
        stress_boot = bootstrap_mean_ci(stress_nets, n_boot=BOOT_N, seed=BOOT_SEED, block=True)
        stress_ci_lo = stress_boot["ci_lo"]
    else:
        stress_ci_lo = None
    g9 = {"stress_ci_lo": stress_ci_lo,
          "base_slippage_pct": base_slip,
          "pass": stress_ci_lo is not None and stress_ci_lo > 0}

    # Determine verdict
    gates = {"G0": g0, "G1": g1, "G2": g2, "G3": g3, "G4": g4,
             "G5": g5, "G6": g6, "G7": g7, "G8": g8, "G9": g9}

    n = len(nets)
    all_pass = all(g.get("pass", False) for g in gates.values())
    g0_pass = g0.get("pass", False)
    g2_pass = g2.get("pass", False)
    g4_pass = g4.get("pass", False)
    g8_pass = g8.get("pass", False)
    g9_pass = g9.get("pass", False)

    if n >= PROVEN_MIN_N and all_pass and g8_pass and g9_pass:
        verdict = "PROVEN_T2"
    elif n >= CANDIDATE_MIN_N and g0_pass and g2_pass and g4_pass:
        verdict = "CANDIDATE"
    elif n >= WR_MIN_N:
        verdict = "WEAK"
    else:
        verdict = "INSUFFICIENT_N"

    # Check for KILL (harm)
    if g2.get("ci_hi") is not None and g2["ci_hi"] < 0:
        verdict = "KILL"

    # A gate metric can be legitimately uncomputable (too few clusters for a
    # bootstrap, one distinct source, a benchmark that is the row itself) and is
    # then None. Formatting it blindly took the whole page down, so every note
    # renders through _n(): the diagnosis says "n/a" and the build survives.
    def _n(x, spec):
        try:
            return format(x, spec)
        except (TypeError, ValueError):
            return "n/a"

    notes = []
    if not g0_pass:
        notes.append(f"G0: n={n} < {WR_MIN_N}")
    if not g1.get("pass"):
        notes.append("G1: WR=%s p=%s" % (_n(g1.get('wr'), '.1%'), _n(g1.get('p_value'), '.3f')))
    if not g2_pass:
        notes.append("G2: CI=%s..%s excludes 0: %s" % (_n(g2.get('ci_lo'), '.3f'),
                                                        _n(g2.get('ci_hi'), '.3f'), g2.get('pass')))
    if not g3.get("pass"):
        notes.append("G3: q=%s > %s" % (_n(g3.get('q_value'), '.3f'), FDR_Q))
    if not g4_pass:
        notes.append("G4: DSR=%s < %s" % (_n(g4.get('dsr'), '.3f'), DSR_THRESHOLD))
    if not g5.get("pass"):
        notes.append("G5: split-half failed")
    if not g6.get("pass"):
        notes.append("G6: concentration symbol=%s source=%s"
                     % (_n(g6.get('max_symbol_share'), '.0%'),
                        _n(g6.get('max_source_share'), '.0%')))
    if not g8_pass:
        notes.append("G8: excess CI-LB=%s <= 0" % _n(g8.get('excess_ci_lo'), '.3f'))
    if not g9_pass:
        notes.append("G9: 2x cost CI-LB=%s <= 0" % _n(g9.get('stress_ci_lo'), '.3f'))

    return {"gates": gates, "verdict": verdict, "notes": notes}



# ---------------------------------------------------------------------------
# Tab panels (owner-requested 2026-12-04 redesign). Every number in these
# panels is computed from the rows themselves at render time; none is typed in.
# ---------------------------------------------------------------------------
FWD_TIERS = ("PAPER_FORWARD", "LIVE_PAPER")


def _tier_mix(trades):
    fwd = sum(1 for t in trades if str(t.get("tier") or "").upper() in FWD_TIERS)
    return {"fwd": fwd, "bt": len(trades) - fwd, "n": len(trades)}


def data_trust_panel(rows):
    markers = ("dummy", "synthetic", "mock", "fake", "simulated", "placeholder",
               "test data", "sample data")
    flagged = []
    for s in rows:
        blob = " ".join(str(s.get(k) or "") for k in ("data_source", "rule", "name", "id"))
        blob += " " + " ".join(str(t.get(k) or "")
                                for t in (s.get("evidence") or {}).get("trades") or []
                                for k in ("symbol", "exit_reason"))
        low = blob.lower()
        low = re.sub(r"(no|not|zero|without|excluding)\s+(synthetic|dummy|mock|fake|simulated|placeholder)", "", low)
        for m in markers:
            if m in low:
                flagged.append("%s (matched %r)" % (s["id"], m))
    census = {}
    for s in rows:
        d = str(s.get("data_source") or "unspecified")
        census[d] = census.get(d, 0) + 1
    census_rows = "".join(
        "<tr><td>%s</td><td class='num'>%d</td></tr>" % (html.escape(k), v)
        for k, v in sorted(census.items(), key=lambda x: (-x[1], x[0])))
    n_intra = n_date = 0
    for s in rows:
        for t in (s.get("evidence") or {}).get("trades") or []:
            ts = str(t.get("entry_ts") or t.get("exit_ts") or "")
            hms = ts.split("T", 1)[1] if "T" in ts else ""
            if hms and hms[:8] not in ("", "00:00:00"):
                n_intra += 1
            else:
                n_date += 1
    total = n_intra + n_date
    pct = 100.0 * n_intra / total if total else 0.0
    if flagged:
        flag_html = ("<div class='err'><b>SYNTHETIC/DUMMY DATA FLAG:</b> "
                     + html.escape("; ".join(flagged)) + "</div>")
    else:
        flag_html = (
            "<div class='fresh' style='border-color:#238636'><b>Dummy / synthetic data: "
            "FORBIDDEN &mdash; and none found.</b> This scan checks all %d rows' declared "
            "sources, rules, ledger symbols and exit reasons for dummy/synthetic/mock/fake/"
            "placeholder markers and found none. A submission containing fabricated data is a "
            "protocol violation, not a data gap: the hub recomputes every statistic from "
            "per-trade ledgers, so a number that cannot be re-derived from real bars is not "
            "a number.</div>" % len(rows))
    return (
        "<div class='fresh'><b>Data trust &mdash; where every bar comes from</b><br>"
        "Every statistic on this page is recomputed by the hub from per-trade ledgers over "
        "<b>real market bars</b> cached from public feeds (yfinance daily bars for equities/"
        "ETFs/FX/futures, Binance for crypto and funding, FRED for rates, long roll files for "
        "deep-history futures). No simulated, synthetic or dummy data is accepted into this "
        "registry. "
        "<br><span class='meta'>Timestamp resolution across all ledgers: %d of %d closed-trade "
        "rows carry an intraday clock (%.1f%%); the remaining %d are stamped on daily bars. A "
        "statistic measured on daily bars cannot claim intraday resolution &mdash; rows whose "
        "horizon says INTRADAY but whose ledger is date-only are flagged SCORED ON DAILY BARS "
        "in the library.</span>"
        "<br><span class='meta'>Timezone convention: Daily-bar trades (equities, ETFs, FX, futures, bonds) are modeled at US market close (4:00 PM ET). Crypto trades use UTC. Intraday-clock trades carry their exchange-native timestamp. No timezone conversion is applied across asset classes.</span>"
        "<br><span class='meta'>P/L convention: All trade-level P/L in evidence.trades[] is REALIZED (closed positions only). net_pct = (exit_px - entry_px) / entry_px * side_multiplier - cost_bps_rt/10000. Unrealized (open) positions are tracked separately in Live Signals, not in the trade ledger. gross_pct is the pre-cost return; net_pct is after round-trip cost.</span>"
        "<br><span class='meta'>Declared data sources across %d rows:</span> "
        "<table class='legend'><tr><th>data source</th><th>rows</th></tr>%s</table>%s</div>"
        % (n_intra, total, pct, n_date, len(rows), census_rows, flag_html))


# The audit must NOT carry its own falsifier parser. A text regex and the
# evaluator drift apart, and a row the evaluator cannot kill then reads as
# "parsable" (and the reverse), so audit_issues_panel calls falsifier_check and
# the two agree by construction.
def _fals_note(s):
    ev = s.get("evidence") or {}
    _t, _w, _note = falsifier_check(
        s, ev.get("n") or 0, ev.get("mean_net_pct"), ev.get("t"), ev.get("pf"))
    return str(_note or "")


def audit_issues_panel(rows):
    missing_px, ambiguous_tb, unlevelled, unparsed, no_impl = [], [], [], [], []
    code_paths, trip = {}, {}
    for s in rows:
        ev = s.get("evidence") or {}
        tr = ev.get("trades") or []
        if any(not (t.get("entry_px") and t.get("exit_px")) for t in tr):
            missing_px.append(s["id"])
        # A missing tie_break is only a defect where a target barrier exists: a
        # stop-only design has one barrier and nothing to order. Counting every
        # unlabelled STOP as "no tie_break" flagged 29 rows whose ledgers carry no
        # target at all, while the genuinely ambiguous state (both levels, no
        # policy) is empty. Track the two separately.
        _ht = _row_has_tp(s)
        _st = {_bracket_state(t, _ht) for t in tr}
        if "ambiguous_no_tie_break" in _st:
            ambiguous_tb.append(s["id"])
        if _st & {"stop_only_unlevelled", "label_only"}:
            unlevelled.append(s["id"])
        fals = str(s.get("falsifier") or "").strip()
        if fals and (ev.get("n") or 0) >= 30 and _fals_note(s).startswith("unparsed"):
            unparsed.append(s["id"])
        cp = str(s.get("code_path") or "")
        if cp:
            code_paths[cp] = code_paths.get(cp, 0) + 1
        else:
            no_impl.append(s["id"])
        for t in tr:
            k = (str(t.get("symbol")), str(t.get("entry_ts")), str(t.get("exit_ts")))
            trip.setdefault(k, set()).add(s["id"])
    # Cross-row ledger relationships are computed by cross_ledger_audit(): identical
    # ledgers (the same fills under two row ids), containment (one row's trades all
    # sit inside another's) and plain overlap are different findings and are now
    # reported as such. Rows whose trades carry no symbol are excluded and counted,
    # because str(None) used to pair them on dates alone.
    _lt = cross_ledger_audit(rows)
    _ident = [p for p in _lt["pairs"] if p["kind_a"] == "identical"]
    _near = [p for p in _lt["pairs"] if p["kind_a"] == "near_identical"]
    _cont = [p for p in _lt["pairs"] if "contained" in (p["kind_a"], p["kind_b"])]
    _over = [p for p in _lt["pairs"] if p["kind_a"] == "overlap"]

    def pair_txt(ps):
        out = "; ".join("%s vs %s (%d fill(s) shared%s)" % (
            p["a"], p["b"], p["shared"],
            ", %s/%s" % (p["class_a"], p["class_b"]) if p["cross_class"] else "")
            for p in sorted(ps, key=lambda x: -x["shared"])[:8])
        if len(ps) > 8:
            out += " &hellip; +%d more" % (len(ps) - 8)
        return html.escape(out)
    shared = sorted(((k, v) for k, v in code_paths.items() if v > 1), key=lambda x: -x[1])

    def ids(lst):
        more = (" &hellip; +%d more" % (len(lst) - 12)) if len(lst) > 12 else ""
        return html.escape(", ".join(lst[:12])) + more

    def sect(title, items, body, unit="row(s)"):
        if not items:
            return ("<div class='fresh' style='border-color:#238636'><b>%s</b> "
                    "&mdash; none found.</div>" % title)
        return ("<div class='err'><b>%s</b> (%d %s) &mdash; %s</div>"
                % (title, len(items), unit, body))

    parts = ["<div class='fresh'><b>Audit issues &mdash; computed at render time from the "
             "ledgers</b> (the page lists its own defects instead of hiding them):</div>"]
    parts.append(sect("Ledger rows missing entry or exit prices", missing_px, ids(missing_px)))
    parts.append(sect("Bracket exits with BOTH a stop and a target level but no "
                      "tie_break (the only state where target-first can manufacture wins)",
                      ambiguous_tb, ids(ambiguous_tb)))
    parts.append(sect("Bracket exits recorded as a label only (no level on the record, "
                      "so the barrier price cannot be re-derived)",
                      unlevelled, ids(unlevelled)))
    parts.append(sect("No machine-evaluable falsifier at n&ge;30 (the machine cannot kill these rows)",
                      unparsed, ids(unparsed)))
    parts.append(sect("Identical ledgers (the same closed fills published under two row ids)",
                      _ident, pair_txt(_ident), "pair(s)"))
    parts.append(sect("Nearly identical ledgers (at least 99% of both rows' fills shared)",
                      _near, pair_txt(_near), "pair(s)"))
    parts.append(sect("One row's ledger is entirely contained in another's (same signals, "
                      "wider rule)", _cont, pair_txt(_cont), "pair(s)"))
    parts.append(sect("Ledgers sharing at least 60% of the smaller row's fills (dependent "
                      "evidence)", _over, pair_txt(_over), "pair(s)"))
    parts.append("<div class='meta'>Cross-row ledger check: %d row(s) compared on "
                 "symbol + entry + exit; %d row(s) excluded because their trades carry no "
                 "symbol; %d pair(s) cross an asset-class boundary.</div>"
                 % (_lt["rows_compared"], _lt["rows_dropped_no_symbol"],
                    _lt["counts"]["cross_class"]))
    if shared:
        cp_rows = "".join("<tr><td><code>%s</code></td><td class='num'>%d</td></tr>"
                          % (html.escape(k), v) for k, v in shared[:12])
        parts.append("<div class='err'><b>code_path concentration</b> (%d path(s) serve &gt;1 "
                     "row &mdash; one file cannot be %d different strategies): "
                     "<table class='legend'><tr><th>code path</th><th>rows</th></tr>%s</table>"
                     "</div>" % (len(shared), sum(v for _, v in shared), cp_rows))
    else:
        parts.append("<div class='fresh' style='border-color:#238636'><b>code_path "
                     "concentration</b> &mdash; every implementation file maps to exactly one "
                     "row.</div>")
    parts.append(sect("Rows with no implementation file (untraceable &mdash; the number "
                      "cannot be re-derived from code)", no_impl, ids(no_impl)))
    return "".join(parts)


def hermes_forward_panel():
    lab = os.path.join(ROOT, "research", "hermes_edge_lab")
    path = os.path.join(lab, "forward_state.json")
    if not os.path.exists(path):
        cands = sorted(glob.glob(os.path.join(lab, "forward_picks_*.json")))
        if not cands:
            return ("<div class='fresh'><b>Forward book (hermes edge lab):</b> no forward "
                    "state yet; the 2026-12-04 picks live in <code>research/hermes_edge_lab/"
                    "</code>.</div>")
        path = cands[-1]
    try:
        d = json.load(open(path))
    except Exception as e:
        return "<div class='err'>Forward book unreadable: %s</div>" % html.escape(str(e))
    src_name = os.path.basename(path)
    asof = d.get("as_of") or d.get("signal_date") or d.get("generated") or ""
    entry = d.get("entry_date") or ""
    book = d.get("state") or {}
    open_rows, closed_rows = [], []
    n_open = n_closed = 0
    for key in sorted(book):
        b = book[key]
        for p in b.get("open_positions") or []:
            n_open += 1
            last = p.get("last")
            px = p.get("entry_px")
            side = str(p.get("side") or "LONG").upper()
            if isinstance(last, (int, float)) and isinstance(px, (int, float)) and px:
                chg = (last / px - 1.0) * 100.0 * (1 if side == "LONG" else -1)
                un = "%+.2f%%" % chg
            else:
                un = "<span class='ext'>pending first mark</span>"
            stop = p.get("stop")
            open_rows.append(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class='num'>%s</td>"
                "<td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
                % (html.escape(str(b.get("name") or key)), html.escape(str(p.get("symbol") or "")),
                   side, html.escape(str(p.get("entry_date") or p.get("entry_ts") or "")),
                   px, stop if stop is not None else "&mdash;",
                   last if last is not None else "<span class='ext'>no mark yet</span>", un))
        for t in b.get("closed_forward_trades") or []:
            n_closed += 1
            netp = t.get("net_pct")
            closed_rows.append(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class='num'>%s</td>"
                "<td>%s</td></tr>"
                % (html.escape(str(b.get("name") or key)), html.escape(str(t.get("symbol") or "")),
                   html.escape(str(t.get("entry_ts") or "")), html.escape(str(t.get("exit_ts") or "")),
                   ("%+.2f%%" % float(netp)) if isinstance(netp, (int, float)) else "&mdash;",
                   html.escape(str(t.get("exit_reason") or ""))))
    open_tbl = ("<table class='legend'><tr><th>strategy</th><th>symbol</th><th>side</th>"
                "<th>entry (fill)</th><th>entry px</th><th>stop</th><th>last</th>"
                "<th>unrealized</th></tr>%s</table>" % "".join(open_rows)) if open_rows else (
                "<i>No open position right now &mdash; the next pick fires on the next "
                "signal close.</i>")
    closed_tbl = ("<table class='legend'><tr><th>strategy</th><th>symbol</th><th>entry</th>"
                  "<th>exit</th><th>net &percnt;</th><th>exit reason</th></tr>%s</table>"
                  % "".join(closed_rows)) if closed_rows else ""
    return (
        "<div class='fresh'><b>Forward book &mdash; hermes edge lab (live paper, started "
        "2026-12-04)</b><br> Picks were made at the <b>%s close</b> and filled at the <b>%s "
        "open</b>; this is a FORWARD test, not a backtest &mdash; the rule existed before "
        "these bars. Updated daily by <code>tools/hub_hermes_forward_daily.py</code>; closed "
        "trades are appended to the rows' ledgers as tier PAPER_FORWARD, so the hub's own "
        "ladder scores them. Source: <code>research/hermes_edge_lab/%s</code>. PAPER ONLY."
        "<br>%d open position(s), %d closed forward trade(s)."
        % (asof, entry, src_name, n_open, n_closed)
        + open_tbl + closed_tbl + "</div>")


def live_signals_panel():
    lab = os.path.join(ROOT, "research", "hermes_edge_lab")
    path = os.path.join(lab, "forward_state.json")
    if not os.path.exists(path):
        return "<div class='fresh'><b>Live Signals:</b> no forward_state.json yet.</div>"
    try:
        d = json.load(open(path))
    except Exception as e:
        return "<div class='err'>Live signals unreadable: %s</div>" % html.escape(str(e))
    book = d.get("state") or {}
    rows_html = []
    n_open = 0
    for key in sorted(book):
        b = book[key]
        name = b.get("name") or key
        for p in b.get("open_positions") or []:
            n_open += 1
            side = str(p.get("side") or "LONG").upper()
            px = p.get("entry_px"); last = p.get("last"); last = last if last is not None else p.get("last_close")
            un = p.get("unrealized_pct_net")
            # A position whose cost is undeclared has no net mark. Falling back to the
            # gross move here would print a cost-free number in the net column, which
            # is the exact substitution tools/cost_readers.py exists to prevent.
            if p.get("cost_status") == COST_UNDECLARED:
                un_s = ("<span class='ext'>Unavailable &mdash; cost undeclared</span>")
            elif un is None and isinstance(px,(int,float)) and isinstance(last,(int,float)) and px:
                un = (last/px-1)*100*(1 if side=="LONG" else -1)
                un_s = ("%+.2f%%" % un)
            else:
                un_s = ("%+.2f%%" % un) if isinstance(un,(int,float)) else "<span class='ext'>pending first mark</span>"
            stop = p.get("stop")
            entry_d = p.get("entry_date") or p.get("entry_ts") or ""
            last_d = p.get("last_date") or ""
            age = p.get("age_days"); due = p.get("exit_due_days")
            age_s = ("%d" % age) if isinstance(age,int) else "&mdash;"
            due_s = ("%d" % due) if isinstance(due,int) else "&mdash;"
            rule = b.get("rule") or b.get("spec") or b.get("falsifier") or ""
            rule_s = html.escape(rule)[:160]
            rows_html.append(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class='num'>%s</td>"
                "<td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td>"
                "<td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td>%s</td></tr>"
                % (html.escape(name), html.escape(str(p.get("symbol") or "")), side,
                   html.escape(str(entry_d)), px, stop if stop is not None else "&mdash;",
                   last if last is not None else "<span class='ext'>no mark yet</span>",
                   un_s, age_s, due_s, last_d, rule_s))
    tbl = ("<table class='legend'><tr><th>strategy</th><th>symbol</th><th>side</th><th>entry fill</th>"
           "<th>entry px</th><th>stop</th><th>last close</th><th>unrealized net</th><th>days held</th>"
           "<th>exit due (sessions)</th><th>as of</th><th>rule (first 160 chars)</th></tr>%s</table>"
           % "".join(rows_html)) if rows_html else "<i>No open forward positions right now.</i>"
    return (
        "<div class='fresh'><b>Live Signals &mdash; confirmed paper fills (the coordinator's "
        "SYMBOL|SIDE|PRICE|UTC|RULE rows, as of the latest close)</b><br>"
        "Every open position here was entered at the next market open after its signal close; "
        "marks come from the daily tracker (<code>tools/forward_tracker.py</code>), which replays "
        "the shipped ledgers and records closures as tier PAPER_FORWARD in the rows' ledgers. "
        "Source: <code>research/hermes_edge_lab/forward_state.json</code>. PAPER ONLY - no orders, "
        "no capital, not investment advice.<br>%d open position(s), %d closed forward trade(s)."
        % (n_open, sum(len(b.get("closed_forward_trades") or []) for b in book.values()))
        + tbl + "</div>")

def _capital_books():
    """Forward + live numbers, computed by tools/forward_capital_sim.py.

    Imported, never re-implemented here: one copy of the arithmetic means the
    page and the CLI artifact cannot disagree, and the page cannot show a stale
    hand-copied total.
    """
    tp = os.path.join(ROOT, "tools")
    if tp not in sys.path:
        sys.path.insert(0, tp)
    try:
        import forward_capital_sim as sim
        return sim.forward_book(), sim.live_book()
    except Exception as e:  # a broken import must not take the page down
        return {"error": str(e)}, {"error": str(e)}


def _usd(x):
    """Signed money, grouped. Python's %-format has no ',' flag, so format()."""
    return format(float(x or 0.0), "+,.2f")


def _loss_causes(fwd, live):
    """Reasons the forward book loses money, each backed by a number computed
    in this render - no sentence here is a general claim."""
    causes = []
    bs = fwd.get("by_side") or {}
    lo, sh = bs.get("LONG") or {}, bs.get("SHORT") or {}
    if lo.get("n") and sh.get("n"):
        tie = ("The book's whole net gain is short-side; the longs are the loss engine."
               if lo["sum_pnl"] < 0 < sh["sum_pnl"] else "Neither side carries the book alone.")
        causes.append(
            "<b>Direction, not signal quality.</b> Longs: %d trades, %.1f%% win, "
            "%+.2f%% each, %s USD. Shorts: %d trades, %.1f%% win, %+.2f%% each, %s USD. %s"
            % (lo["n"], lo["win_pct"], lo["mean_pct"], _usd(lo["sum_pnl"]),
               sh["n"], sh["win_pct"], sh["mean_pct"], _usd(sh["sum_pnl"]), tie))
    g, c = fwd.get("gross_sum_pnl") or 0.0, abs(fwd.get("cost_sum_pnl") or 0.0)
    los = fwd.get("losers") or {}
    if g and los.get("net_pct"):
        causes.append(
            "<b>Friction eats winners rather than creating losers.</b> Modelled costs remove "
            "%s USD of %s USD gross (%.0f%%). The average losing trade is %+.2f%% net, "
            "of which %.2f pp is cost (%.0f%%) &mdash; the losers lose on price, not on fees."
            % (_usd(-c), _usd(g), 100 * c / g, los["net_pct"], abs(los.get("cost_pct") or 0),
               100 * abs(los.get("cost_pct") or 0) / abs(los["net_pct"])))
    groups = fwd.get("groups") or {}
    if len(groups) > 1:
        ranked = sorted(groups.items(), key=lambda kv: kv[1]["summary"]["sum_pnl"])
        worst_h, best_h = ranked[0], ranked[-1]
        causes.append(
            "<b>Concentration.</b> %d of %d hypotheses are net-negative; the worst, <code>%s</code>, "
            "is %s USD over %d trades and the best, <code>%s</code>, is %s USD over %d. "
            "Dropping the worst one alone would move the book from %s to %s USD."
            % (sum(1 for _, gv in groups.items() if gv["summary"]["sum_pnl"] < 0), len(groups),
               html.escape(str(worst_h[0])), _usd(worst_h[1]["summary"]["sum_pnl"]),
               worst_h[1]["summary"]["n"], html.escape(str(best_h[0])),
               _usd(best_h[1]["summary"]["sum_pnl"]), best_h[1]["summary"]["n"],
               _usd(fwd["all"]["sum_pnl"]),
               _usd(fwd["all"]["sum_pnl"] - worst_h[1]["summary"]["sum_pnl"])))
    pos = live.get("positions") or []
    nostop = [p for p in pos if p.get("stop") is None]
    if nostop:
        causes.append(
            "<b>Unbounded position(s).</b> %s open with no stop. The tracker now logs this "
            "instead of letting it pass, because a loss limit the rule never declared cannot "
            "be invented for it."
            % ", ".join("<code>%s %s</code>" % (html.escape(str(p.get("strategy"))),
                                                 html.escape(str(p.get("symbol")))) for p in nostop))
    overdue = [p for p in pos if isinstance(p.get("exit_due_days"), int) and p["exit_due_days"] < 0]
    if overdue:
        causes.append(
            "<b>%d position(s) past their exit date.</b> %s &mdash; the time exit has not been "
            "applied, so these are held by inaction rather than by rule."
            % (len(overdue), ", ".join("<code>%s</code>" % html.escape(str(p.get("symbol")))
                                       for p in overdue)))
    return "<ol>%s</ol>" % "".join("<li>%s</li>" % c for c in causes)


def capital_sim_panel(where="forward"):
    """$1,000 per trade, honestly labelled: realised forward book vs open marks."""
    fwd, live = _capital_books()
    if "error" in fwd:
        return ("<div class='err'>Capital simulation unavailable: %s. Run "
                "<code>python3 tools/forward_capital_sim.py</code>.</div>"
                % html.escape(str(fwd["error"])))
    a, flat = fwd["all"], fwd["flat"]
    rows = [
        ("closed forward trades", "%d" % a["n"]),
        ("win rate", "%.1f%%" % a["win_pct"]),
        ("mean net per trade", "%+.2f%%" % a["mean_pct"]),
        ("gross P&amp;L", "%s USD" % _usd(fwd["gross_sum_pnl"])),
        ("modelled costs", "%s USD" % _usd(-fwd["cost_sum_pnl"])),
        ("<b>net P&amp;L</b>", "<b>%s USD</b>" % _usd(a["sum_pnl"])),
        ("10,000 USD account, flat 1,000/trade", "<b>%s USD (%+.2f%%)</b>"
         % (format(flat["end"], ",.2f"), flat["ret_pct"])),
        ("max drawdown on that curve", "%.2f%%" % flat["max_dd_pct"]),
    ]
    tbl = "<table class='legend'>%s</table>" % "".join(
        "<tr><td>%s</td><td class='num'>%s</td></tr>" % r for r in rows)
    head = ("<b>What $1,000 per closed trade would have done</b> &mdash; forward book, "
            "resolved from real bars. This is realised paper P&amp;L, not a projection, and "
            "it is the only out-of-sample record on the page. PAPER ONLY.")
    if where == "livesig":
        pos = live.get("positions") or []
        live_rows = "".join(
            "<tr><td>%s</td><td>%s</td><td>%s</td><td class='num'>%+.2f%%</td>"
            "<td class='num'>%s USD</td><td class='num'>%s</td></tr>"
            % (html.escape(str(p.get("strategy")))[:34], html.escape(str(p.get("symbol"))),
               html.escape(str(p.get("side"))), p.get("net_pct") or 0.0, _usd(p.get("pnl")),
               "&mdash;" if p.get("stop") is None else "set")
            for p in sorted(pos, key=lambda x: (x.get("pnl") or 0.0)))
        live_tbl = ("<table class='legend'><tr><th>strategy</th><th>symbol</th><th>side</th>"
                    "<th>unrealized net</th><th>at 1,000 USD</th><th>stop</th></tr>%s</table>"
                    % live_rows) if pos else "<i>No open position to size.</i>"
        closed = live.get("closed") or []
        body = ("<b>%d open position(s) &times; $1,000 = $%s deployed; unrealised %s USD "
                "(%+.2f%%), still able to reverse.</b> %d closed forward trade(s) are realised "
                "and sit in the book above, not in this line."
                % (live.get("n_open") or 0, format(1000 * (live.get("n_open") or 0), ","),
                   _usd(live.get("open_pnl")), live.get("summary", {}).get("mean_pct") or 0.0,
                   live.get("n_closed") or 0)
                + live_tbl)
    else:
        by = fwd.get("by_side") or {}
        side_rows = "".join(
            "<tr><td>%s</td><td class='num'>%d</td><td class='num'>%.1f%%</td>"
            "<td class='num'>%+.2f%%</td><td class='num'>%s USD</td></tr>"
            % (html.escape(k), v["n"], v["win_pct"], v["mean_pct"], _usd(v["sum_pnl"]))
            for k, v in sorted(by.items()))
        body = ("<table class='legend'><tr><th>side</th><th>trades</th><th>win</th>"
                "<th>mean net</th><th>at 1,000/trade</th></tr>%s</table>" % side_rows)
    return ("<div class='add' style='border-color:#58a6ff'>%s%s%s"
            "<div style='margin-top:10px'><b>What causes the losing trades</b></div>%s"
            "<div class='meta'>Source: <code>tools/forward_capital_sim.py</code> "
            "(<code>reports/forward_capital_sim_*.json</code>), computed on this render from "
            "<code>reports/forward_observations.jsonl</code> and "
            "<code>research/hermes_edge_lab/forward_state.json</code>. Costs are the "
            "observation's own slippage_bps; no fee is invented.</div></div>"
            % (head, tbl, body, _loss_causes(fwd, live)))


def audit_kpi_strip(closed_total=None):
    """One-line census from docs/strategy_hub/audit_summary.json (zoo's recipe).

    Reads the audit artifact rather than recomputing in the hub: the audit is the
    thing that hashes the CSV, so the page quotes it and shows its timestamp.
    """
    p = os.path.join(HUB, "audit_summary.json")
    if not os.path.exists(p):
        return ""
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return ""
    ladder = d.get("ladder") or {}

    def pill(label, val, title=""):
        return "<span class='pill'%s>%s: <b>%s</b></span>" % (
            (" title='%s'" % html.escape(title, quote=True)) if title else "",
            html.escape(str(label)), html.escape(str(val)))
    bits = []
    if closed_total is not None:
        bits.insert(0, pill("registry closed trades", format(closed_total, ","),
                             "per-trade ledger rows across all rows (canonical)"))
    bits += [
        pill("csv trades", "%s" % format(d.get("csv_trades") or 0, ","),
             "independent audit re-read of trade_log.csv (snapshot; may lag the registry)"),
        pill("csv sha", str(d.get("csv_sha256") or "?")[:8], "sha256 prefix of the CSV audited"),
        pill("duplicate trades", "%s" % format(d.get("duplicate_trades") or 0, ","),
             "rows repeated on (agent,row,symbol,entry,exit)"),
        pill("rows with ledger", "%d/%d" % (d.get("rows_with_trades") or 0, d.get("hub_rows") or 0)),
        pill("no code", d.get("rows_no_code") or 0, "rows without a resolving code_path"),
        pill("missing spec", d.get("rows_missing_source_doc") or 0,
             "rows whose source document is absent"),
        pill("status conflicts", len(ladder.get("conflicts") or []),
             "published status differs from the recomputed one"),
        pill("baseline beat", "%d/%d" % (d.get("baseline_beat") or 0,
                                          d.get("baseline_board_rows") or 0)),
        pill("open picks", d.get("open_picks") or 0),
    ]
    return ("<div class='add' style='border-color:#3fb950'>"
            "<b>Pick audit &mdash; what the board's own CSV says</b> "
            "<span class='rule'>(independent re-read by <code>hub_pick_audit</code>; the "
            "hub does not compute these)</span><br>%s"
            "<div class='meta'>as of %s &mdash; <a href='audit.html'>full pick audit</a>. "
            "A conflict is a row whose published status the recomputed evidence does not "
            "support; it is listed, never silently corrected.</div></div>"
            % (" ".join(bits), html.escape(str(d.get("generated_at") or "unknown"))))


def gate_audit_panel():
    path = os.path.join(ROOT, "research", "hermes_edge_lab", "gate_audit.json")
    if not os.path.exists(path):
        return ("<div class='fresh'><b>Gate audit &mdash; do the gates need work?</b><br>"
                "Multi-model backtest panel: independent models propose exact specs, the "
                "engine computes every number, the hub ladder scores each. Results land in "
                "<code>research/hermes_edge_lab/gate_audit.json</code> and this panel "
                "renders them &mdash; pending.</div>")
    try:
        d = json.load(open(path))
    except Exception as e:
        return "<div class='err'>gate_audit.json unreadable: %s</div>" % html.escape(str(e))
    panels = d.get("panels") or []

    def passers(p):
        return [s for s in (p.get("strategies") or [])
                if str(s.get("gate") or "").upper() in ("CANDIDATE", "FORWARD", "PROVEN")]

    n_spec = sum(len(p.get("strategies") or []) for p in panels)
    n_pass = sum(len(passers(p)) for p in panels)
    out = ["<div class='fresh'><b>Gate audit &mdash; are the strategies the real deal? "
           "(multi-model panel, engine-computed, %s)</b><br> %d model(s) proposed %d "
           "mechanically exact specs across %d families; the engine backtested every one "
           "under the hub contract (signal close t / entry open t+1, stop-first, stated "
           "cost, entry-date clustered t, IS/OOS split 2019-01-01). <b>%d cleared the "
           "gates.</b> Click any panel below to expand its spec table and full verdict."
           % (d.get("generated_at") or "?", len(panels), n_spec, len(panels),
              n_pass)]
    for p in panels:
        pid = html.escape(str(p.get("subagent") or "?"))
        fam = html.escape(str(p.get("family") or ""))
        model = html.escape(str(p.get("model_served") or "n/a"))
        verdict = html.escape(str(p.get("verdict") or ""))
        verdict_short = (verdict[:220] + "…") if len(verdict) > 220 else verdict
        ps = passers(p)
        out.append("<details class='gatepanel'><summary>Panel %s &mdash; %s "
                   "<span class='meta'>(model served: %s)</span>"
                   " <span class='gverdict'>verdict:</span> <i>%s</i>"
                   " <span class='gtoggle'>&#9656;</span></summary>"
                   % (pid, fam, model, verdict_short))
        out.append("<div class='body'>")
        if ps:
            tr = "".join(
                "<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td>"
                "<td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td>"
                "<td>%s</td></tr>"
                % (html.escape(str(s.get("name"))), s.get("n"), s.get("t_clustered"),
                   s.get("pf"), s.get("oos_t"), s.get("t_2x_cost"),
                   html.escape(str(s.get("gate"))))
                for s in ps)
            out.append("<table class='legend'><tr><th>spec (engine numbers)</th><th title='closed round trips after cost'>n</th>"
                       "<th title='significance counted per entry date, so same-day entries count as one bet'>t clustered</th>"
                       "<th title='profit factor: total wins / total losses'>PF</th>"
                       "<th title='out-of-sample t on the slice of history hidden during tuning'>OOS t</th>"
                       "<th title='t when every trade is charged double the stated cost'>t @ 2x cost</th>"
                       "<th title='which readiness gate this row clears'>gate</th></tr>%s</table>" % tr)
        out.append("<div class='meta'>Full verdict: %s</div>" % verdict)
        out.append("<div class='meta' style='margin-top:4px'><a href='%sresearch/hermes_edge_lab/gate_audit.json' target='_blank'>open gate_audit.json source</a> &middot; panel %s</div>" % (CODE_BLOB, pid))
        out.append("</div></details>")
    if d.get("consensus"):
        out.append("<div class='fresh' style='border-color:#58a6ff'><b>Consensus:</b> %s</div>"
                   % html.escape(str(d["consensus"])))
    if d.get("recommendations"):
        recs = "".join("<li>%s</li>" % html.escape(str(r)) for r in d["recommendations"])
        out.append("<div class='fresh'><b>Proposed gate changes</b> (proposal only &mdash; "
                   "not implemented until the owner approves; the ladder is unchanged "
                   "today): <ul style='margin:6px 0 0 18px'>%s</ul></div>" % recs)
    out.append("</div>")
    return "".join(out)


def _load_qol_js(name):
    """Load a QoL JS block from its sidecar file.
    Kept out of the page template so regex-heavy JS never has to survive
    Python string-literal escaping. A missing file yields an empty string: the
    token simply disappears and the page still works.
    """
    p = os.path.join(ROOT, "tools", name)
    try:
        with open(p, encoding="utf-8") as fh:
            return fh.read()
    except Exception:
        return ""

def _load_qol_searchcsv_js():
    return _load_qol_js("strategy_hub_qol_searchcsv.js")

def _load_qol_navigator_js():
    return _load_qol_js("strategy_hub_qol_navigator.js")

def registry_coverage_stats(rows, registry_path=None):
    """Coverage numbers behind registry_coverage_panel().

    Shared with the overview TL;DR so the two places that quote the caveat can
    never drift apart - the panel and the prose must name the same counts.
    Returns None when the registry file cannot be read.
    """
    p = registry_path or os.path.join(ROOT, "reports", "hypothesis_registry.json")
    try:
        with open(p, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None
    hyp = doc.get("hypotheses") if isinstance(doc, dict) else doc
    if isinstance(hyp, dict):
        hyp = list(hyp.values())
    if not isinstance(hyp, list) or not hyp:
        return None

    def _keys(d):
        """Identity fields only. `family` is deliberately NOT here: it is a coarse
        grouping (H-310's duration_momentum is a BOND elimination; a board row with
        the same family name is a different rule), so matching on it would report a
        registered rule as boarded because someone else used the same label."""
        out = set()
        for k in ("id", "name", "strategy_name", "strategy_id"):
            v = d.get(k)
            if isinstance(v, str) and v.strip():
                out.add(v.strip().lower())
        return out

    def _filed(x):
        """The registration date, from whichever field this entry carries."""
        for k in ("pre_reg_date", "pre_registered_utc", "registered_at",
                  "registered_utc", "first_registered_at", "id_assigned_utc",
                  "decided_at"):
            v = x.get(k)
            if isinstance(v, str) and len(v) >= 10:
                return v[:10]
        return ""

    def _cls(x):
        v = x.get("asset_class") or (x.get("tags") or [None])[0]
        return str(v or "?").upper()

    row_keys = set()
    for s in rows:
        row_keys |= _keys(s)
    hyp_keys = set()
    for x in hyp:
        if isinstance(x, dict):
            hyp_keys |= _keys(x)

    off, on = [], []
    for x in hyp:
        if not isinstance(x, dict) or not x.get("id"):
            continue
        (on if (_keys(x) & row_keys) else off).append(x)
    unregistered = [s for s in rows if not (_keys(s) & hyp_keys)]

    # Newest first, and the recent window is what the table shows. Sorting by class
    # put a rule filed this morning behind forty older cells of the same class, so
    # the cap hid exactly the work a reader came to see.
    dated = sorted((x for x in off if _filed(x)), key=_filed, reverse=True)
    undated = sorted((x for x in off if not _filed(x)), key=lambda x: str(x.get("id")))
    ordered = dated + undated
    recent_days = 7
    cutoff = ""
    if dated:
        try:
            cutoff = (_dt.date.fromisoformat(_filed(dated[0]))
                      - _dt.timedelta(days=recent_days)).isoformat()
        except ValueError:
            cutoff = ""
    recent = [x for x in ordered if cutoff and _filed(x) >= cutoff]
    older = [x for x in off if x not in recent]
    return {"hyp": hyp, "off": off, "on": on, "unregistered": unregistered,
            "undated": undated, "ordered": ordered, "recent": recent,
            "older": older, "cutoff": cutoff, "recent_days": recent_days,
            "_cls": _cls, "_filed": _filed}


def registry_coverage_panel(rows, registry_path=None):
    """Registered hypotheses that carry no row on this board.

    reports/hypothesis_registry.json is the append-only pre-registration record:
    a rule is written down with its falsifier BEFORE it is measured. The board is
    a different object - it only shows rules an agent submitted with evidence. So
    a registered hypothesis nobody submitted was invisible here, and a reader
    could not tell "nobody tried this" from "tried and never filed". This panel
    names every registry entry with no row, and every row that matches no
    registry entry (evidence produced before the rule was written down).

    It promotes nothing. A registry entry has no track record; a board row's
    status still comes only from its own closed-trade ledger.
    """
    _st = registry_coverage_stats(rows, registry_path)
    if not _st:
        return ""
    hyp, off, on = _st["hyp"], _st["off"], _st["on"]
    unregistered, undated = _st["unregistered"], _st["undated"]
    recent, older, cutoff = _st["recent"], _st["older"], _st["cutoff"]
    recent_days, ordered = _st["recent_days"], _st["ordered"]
    _filed, _cls = _st["_filed"], _st["_cls"]
    if not off and not unregistered:
        return ""
    shown = recent[:80] if recent else ordered[:40]

    trs = []
    for x in shown:
        post = ""
        if str(x.get("m107_status") or "").upper().startswith("POST_HOC"):
            post = " <span class='lag' title='filed after the result was known'>post-hoc</span>"
        label = str(x.get("name") or x.get("strategy_name") or x.get("family") or "")
        trs.append(
            "<tr><td class='st'>%s</td><td>%s</td><td>%s%s</td><td>%s</td>"
            "<td>%s</td><td class='num'>%s</td></tr>"
            % (html.escape(str(x.get("id"))), html.escape(_cls(x)),
               html.escape(label[:90]), post,
               html.escape(str(x.get("status") or "?")),
               html.escape(str(x.get("verdict") or "")[:26]),
               html.escape(_filed(x) or "-")))

    by_class = {}
    for x in off:
        by_class[_cls(x)] = by_class.get(_cls(x), 0) + 1
    breakdown = ", ".join("%s %d" % (k, v) for k, v in sorted(by_class.items()))
    head = ("<p class='meta'>reports/hypothesis_registry.json is append-only and is a "
            "different object from this board: registration comes before measurement, a "
            "row comes after. Off-board by class: %s. A registered rule has <b>no</b> "
            "track record until it has closed trades, so nothing here is a candidate.</p>"
            % html.escape(breakdown or "none"))
    if recent:
        scope = ("<p>%d rule(s) filed in the last %d days of registry activity (since %s); "
                 "%d older date-less registration(s) stay in the file.</p>"
                 % (len(recent), recent_days, html.escape(cutoff),
                    len(undated))) if undated else (
                 "<p>%d rule(s) filed in the last %d days of registry activity (since %s). "
                 "%d older registered rule(s) are not listed here.</p>"
                 % (len(recent), recent_days, html.escape(cutoff), len(older)))
    else:
        scope = "<p>Newest %d of %d registered rule(s) with no row.</p>" % (len(shown), len(off))
    more = ("" if len(recent) <= len(shown) else
            "<div class='meta'>showing newest %d of %d recent; the rest are in "
            "<a href='%sreports/hypothesis_registry.json'>the registry file</a>.</div>" % CODE_BLOB
            % (len(shown), len(recent)))
    unreg = ""
    if unregistered:
        unreg = ("<p><b>%d board row(s) match no registry entry</b> &mdash; their evidence "
                 "was produced before the rule was written down, so it is a post-hoc "
                 "result even where the row reads like a prediction.</p>" % len(unregistered))
    return (
        "<div class='add' style='border-color:#58a6ff'>"
        "<h3 style='margin:0 0 6px'>Hypothesis registry &mdash; %d registered rule(s), "
        "%d with no row on this board</h3>%s%s"
        "%s<table><thead><tr><th>id</th><th>class</th><th>registered rule</th>"
        "<th>status</th><th>verdict</th><th>filed</th></tr></thead><tbody>%s</tbody></table>"
        "%s%s</div>"
        % (len(hyp), len(off), head, scope,
           ("<p>%d of %d registered rule(s) do carry a board row.</p>" % (len(on), len(hyp)))
           if on else "",
           "".join(trs), more, unreg))


def render(rows, errors, agents):
    os.makedirs(HUB, exist_ok=True)
    aliases = [s for s in rows if is_alias(s)]
    rows = [s for s in rows if not is_alias(s)]
    # Selection provenance travels with the payload, so it is stamped here as well
    # as in main(): a render driven from any row list still publishes the field.
    rows = apply_variants_provenance(rows)
    counts = {}
    for s in rows:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    # Benchmark every row BEFORE the payload snapshot, otherwise the page shows the
    # verdict while strategies_hub.json - the machine-readable artifact - omits it.
    for _s in rows:
        _s["benchmark"] = benchmark_vs_spy(_s)
        _s["horizon"] = horizon_of(_s)
<<<<<<< HEAD
=======
    # Fail the render, not the reader: a class with a panel must never publish a
    # substituted ("... unavailable - SPY used") baseline or a suppressed verdict.
    # This is the gate the 2026-12-08T03:39Z regen would have tripped (223 rows).
    _cb_gate = class_benchmark_gate(rows)
    if _cb_gate:
        raise SystemExit(
            "class benchmark gate: %d row(s) would publish a substituted class "
            "baseline; seed data/cache/hub_scan/ for the class panels named in "
            "CLASS_BENCH and re-run\n  %s"
            % (len(_cb_gate), "\n  ".join(_cb_gate[:20])))
    # A benchmark figure with no window is the same defect one step later: 223 rows
    # quoted 33 different SPY returns and every one of them read as "the" SPY
    # benchmark, because the sentence said "over its own window" and omitted it.
    _bw_gate = benchmark_window_gate(rows)
    if _bw_gate:
        raise SystemExit(
            "benchmark window gate: %d row(s) would publish an annualised benchmark "
            "figure with no window/ann_method; every such figure must name the span "
            "it was measured over\n  %s"
            % (len(_bw_gate), "\n  ".join(_bw_gate[:20])))
>>>>>>> origin/main
    # A row claiming a result at n>=100 must carry a condition it can fail.
    _defaulted = apply_falsifier_defaults(rows)
    if _defaulted:
        print("falsifier default applied to %d row(s) that shipped a caveat at "
              "n>=100" % _defaulted)
    # The falsifier pass runs after the benchmark, because some falsifiers are
    # written against excess and cannot be evaluated before it exists.
    _falsifier_fired = apply_falsifiers(rows)
    if _falsifier_fired:
        counts = {}
        for _s in rows:
            counts[_s["status"]] = counts.get(_s["status"], 0) + 1
    # Price-identity quarantine: the LAST status writer. A row whose stated
    # return cannot be reproduced from its own quoted prices is retained for
    # audit but must never be read as evidence. The registry -- not this code --
    # carries which rows and why, so the quarantine survives a regen and a
    # mirror instead of being re-applied by hand. See
    # docs/strategy_hub/price_identity_quarantine.json.
    _quarantined, _quarantine_missing = apply_price_identity_quarantine(rows)
    if _quarantine_missing:
        raise SystemExit("price-identity quarantine names row(s) the hub does not "
                         "publish: %s" % ", ".join(_quarantine_missing))
    if _quarantined:
        counts = {}
        for _s in rows:
            counts[_s["status"]] = counts.get(_s["status"], 0) + 1
        print("price-identity quarantine: %d row(s) held out of evidence (%s)"
              % (len(_quarantined), ", ".join(sorted(_quarantined))))
    # Cross-row ledger siblings (identical / contained / overlapping ledgers) are
    # stamped before the payload is written so the chip, the drilldown and the
    # machine-readable hub all carry the same disclosure.
    _twin_audit = stamp_ledger_twins(rows)
    if _twin_audit["pairs"]:
        print("ledger twins: %d row(s) compared, %d pair(s) disclosed (%d identical, "
              "%d near-identical, %d containment, %d overlap; %d cross-class); "
              "%d row(s) without a symbol excluded from pairing"
              % (_twin_audit["rows_compared"], len(_twin_audit["pairs"]),
                 _twin_audit["counts"]["identical"],
                 _twin_audit["counts"]["near_identical"],
                 _twin_audit["counts"]["containment"],
                 _twin_audit["counts"]["overlap"],
                 _twin_audit["counts"]["cross_class"],
                 _twin_audit["rows_dropped_no_symbol"]))
    _recs = trade_records(rows)
    _closed_total = len(_recs)  # canonical closed-trade count: per-trade ledger rows
    # Same canonicalisation the flat export uses, so the page footer's split and
    # the all_trades.csv tier column cannot disagree about the same trade.
    _tier_counts = trade_tier_counts(
        [_t for _s in rows for _t in ((_s.get("evidence") or {}).get("trades") or [])])

    # Compute audit3 gates summary for all rows
    audit3_summary = {}
    for s in rows:
        if s.get("evidence", {}).get("trades"):
            audit3_result = audit3_gates_for_row(s)
            audit3_summary[s["id"]] = {
                "verdict": audit3_result["verdict"],
                "gates_passed": sum(1 for g in audit3_result["gates"].values() if g.get("pass")),
                "total_gates": len(audit3_result["gates"]),
                "notes": audit3_result["notes"][:3],  # limit notes
            }

    payload = {
        "protocol": "strategy-record/v1",
        "generated_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(),
        "agents": agents, "count": len(rows), "status_counts": counts,
        "validation_errors": errors, "dedupe_notes": NOTES, "money_ready": False,
        "variants_tried_summary": variants_summary(rows),
        "disclaimer": "PAPER ONLY - no orders, no capital, not investment advice",
        "class_performance": class_performance(rows),
        "quarantine": price_identity_quarantine_block(rows),
        "class_baseline_leaderboard": class_leaderboard(rows),
<<<<<<< HEAD
=======
        "class_benchmarks": class_benchmarks_block(rows),
>>>>>>> origin/main
        "open_picks": [{"agent": s["agent"], "row_id": s["id"], "row": s["name"],
                        "asset_class": s.get("asset_class"),
                        "code_path": s.get("code_path"),
                        "entry_et": _stamp(p.get("entry_ts"))[1],
                        **p}
                       for s in rows for p in [open_pick_of(s)] if p],
        "recent_closed": _recs[:40], "closed_trade_count": _closed_total,
        "closed_trade_scope": "per-trade ledger rows across all rows",
        "timestamp_view": _timestamp_view(_recs),
        "strategies": rows,
        "audit3_summary": audit3_summary,
    }
<<<<<<< HEAD
    _write_atomic(os.path.join(HUB, "strategies_hub.json"),
                  json.dumps(_json_finite(payload), indent=2, allow_nan=False))
=======
    _panels = publish_class_panels()
    if _panels:
        print("published %d class benchmark panel(s): %s"
              % (len(_panels), ", ".join(_panels)))
    # 2026-12-09: written COMPACT (separators, no indent). Measured on the published file:
    # strategies[] is 30.86 MB compact but 46.32 MB at indent=2 - 15.46 MB (50% of the
    # compact size) was whitespace in a 49.7 MB artefact that every 6-hour regen pushes
    # into a main that takes a commit every 10 s (measured median). Every consumer parses
    # this with json.load / JSON.parse; no reader depends on the pretty spacing.
    _write_atomic(os.path.join(HUB, "strategies_hub.json"),
                  json.dumps(_json_finite(payload), separators=(",", ":"), allow_nan=False))
>>>>>>> origin/main
    write_trade_log(_recs)
    write_all_trades(rows)

    # One yardstick per class, so the row badge and the class leaderboard cannot
    # disagree about the same row: the badge used to always say SPY, while the
    # class panel correctly compared a crypto row with BTC and a bond row with TLT.
    _lb_by_id = {x["id"]: x for x in class_leaderboard(rows)}
    trs = []
    for s in sorted(rows, key=lambda r: (CLASSES.index(r["asset_class"]),
                                         STATUSES.index(r["status"]), r["name"])):
        ev = s.get("evidence") or {}
        n = ev.get("n", 0)
        t = ev.get("t")
        mean = ev.get("mean_net_pct")
        dup = f'<span class="dup" title="{html.escape(s.get("cross_agent",""))}">DUP</span>' if s.get("duplicate_of") else ""
        cp = str(s.get("code_path") or "")
        if linkable(cp):
            code_cell = "<a href='%s%s' target='_blank'>%s</a>" % (
                CODE_BLOB, html.escape(cp), html.escape(os.path.basename(cp)))
        elif cp or s.get("blocked_reason"):
            # A path that is not code in this repo is a claim about another machine.
            # Name the absence instead of printing a dead path - the path itself
            # reads as evidence of code that nobody can open. The row still has to
            # be auditable, so fall back to the agent's own strategy record (its
            # submission JSON) and keep the reason in a tooltip.
            _why = str(s.get("blocked_reason") or "")
            _title = ("no implementation in this repo - " + _why if _why else
                      "declared code_path %s - not in this repo" % cp
                      if cp else "no implementation in this repo")
            _rec = str(s.get("source_file") or "")
            if not (_rec and os.path.exists(os.path.join(ROOT, _rec))):
                _guess = os.path.join("docs", "strategy_hub", "submissions",
                                      "%s.json" % str(s.get("agent") or ""))
                _rec = _guess if os.path.exists(os.path.join(ROOT, _guess)) else ""
            if _rec:
                code_cell = ("<span class='ext' title='%s'>"
                             "no impl</span> <a href='%s%s' target='_blank'>record</a>"
                             % (html.escape(_title, quote=True), CODE_BLOB, html.escape(_rec)))
            else:
                code_cell = ("<span class='ext' title='%s'>no impl</span>"
                             % html.escape(_title, quote=True))
        else:
            code_cell = "<span class='ext'>none supplied</span>"
        _tr = (s.get("evidence") or {}).get("trades") or []
        _stamp_mix = {"intraday": 0, "date_only": 0, "unknown": 0}
        for _x in _tr:
            _stamp_mix[_stamp_kind(_x.get("entry_ts") or _x.get("signal_ts"),
                                   _x.get("exit_ts"))] += 1
        _tiers = {t.get("tier") for t in _tr if t.get("tier")}
        _tier = _tiers.pop() if len(_tiers) == 1 else ("MIXED" if _tiers else "")
        _valid = {"BACKTEST", "PAPER_FORWARD", "LIVE_PAPER"}
        if _tier and str(_tier).upper() in _valid:
            _label = str(_tier).upper()
        elif _tier:
            # An exit label or a mixed set is not a tier. Absence of evidence has
            # to read as the weakest tier, not the strongest - the old "tier
            # unstated (MIXED)" let a bar replay past the FORWARD cap.
            _label = "UNKNOWN (%s) - treated as BACKTEST" % html.escape(str(_tier)[:14]).upper()
        else:
            _label = "UNKNOWN - treated as BACKTEST"
        s["tier"] = _label
        # A ledger that stops years ago is not a current result. The chip carries
        # the last trade date so the row says so where the row is, not in a
        # tooltip a printed page never shows.
        _last = last_closed_trade(s)
        _stale_n = staleness_days(s)
        _stalechip = ("" if (_stale_n is None or _stale_n <= 365) else
                      "<br><span class='stale' title='last closed trade %s'>"
                      "STALE %dy</span>" % (_last.date().isoformat(), _stale_n // 365))
        # 2026-12-06: restored. #1530 deleted these four lines while fixing the
        # headline overlap. Without them a strategy whose claimed stats have no
        # per-trade ledger behind it renders identically to one with a real
        # ledger — the exact regression that got #1517 rejected (#1529). The
        # disclosure is the only thing keeping unbacked numbers distinguishable.
        _proof_status = str(s.get("proof_status") or "")
        _is_declared_only = (_proof_status == "declared_only_no_ledger")
        _uncertain_chip = ("<span class='uncertain' title='declared_only_no_ledger: claimed stats with zero per-trade ledger'>UNCERTAIN</span>" if _is_declared_only else "")
        # A confirmation_note is a submitter/auditor statement about the row's
        # evidence (e.g. "NOT CONFIRMED as of ..."). It was invisible everywhere;
        # render it on the row so a reader never mistakes an unconfirmed row for
        # a live one. The note text is escaped wholesale; it is a string, not HTML.
        _conf_note = str(s.get("confirmation_note") or "").strip()
        _conf_chip = ("<br><span class='stale' title='%s'>CONFIRMATION: %s</span>"
                      % (html.escape(_conf_note, quote=True),
                         html.escape(_conf_note))) if _conf_note else ""
        prov = ("LEDGER &middot; " + _label) if has_ledger(s) else (
            "<span class='tt tt-none' title='reports n > 0 but ships no per-trade rows, so the number cannot be checked'>NOT TRACKABLE</span>" + _uncertain_chip if n else
            "<span class='tt tt-none' title='no closed trades at all - declared evidence only, nothing to check or claim yet'>no closed trades</span>")
        # Backtest vs forward: the status and the mean are only as forward as the trade
        # tier says, so the test type renders right next to the evidence label.
        _tm = _tier_mix((s.get("evidence") or {}).get("trades") or [])
        if _tm["fwd"] and _tm["bt"]:
            prov += ("<br><span class='tt tt-mix'>test: mixed &mdash; backtest %d / forward %d</span>"
                     % (_tm["bt"], _tm["fwd"]))
        elif _tm["fwd"]:
            prov += ("<br><span class='tt tt-fwd'>test: FORWARD paper (%d)</span>" % _tm["fwd"])
        elif _tm["bt"]:
            prov += ("<br><span class='tt tt-bt'>test: BACKTEST (%d)</span>" % _tm["bt"])
        # A kill from a backtest is a weaker verdict than a kill from forward paper.
        # They must not render identically.
        st_disp = s["status"]
        if s["status"] == "ELIMINATED" and _label == "BACKTEST":
            st_disp = "ELIMINATED (BACKTEST)"
        elif s["status"] == "ELIMINATED" and _label == "PAPER_FORWARD":
            st_disp = "ELIMINATED (FORWARD)"
        _bench = benchmark_vs_spy(s)
        s["benchmark"] = _bench
        pcls = "p-led" if has_ledger(s) else ("p-not" if n else "p-none")
        # "Beats SPY" must not be printed for a rule that loses money just because
        # the index fell further in the same window - that is a smaller loss, not an edge.
        _hz = s.get("horizon") or {}
        hzcell = ("<span class='hz'>%s</span><br><span class='hzsub'>%s</span>"
                  % (html.escape(_hz.get("label") or "undeclared"),
                     html.escape(_hz.get("source") or ""))) if _hz else "-"
        # An INTRADAY label on an all-date-only ledger claims a horizon the trades
        # never saw. Say which bar the number actually came from.
        _bar_res = ("intraday" if _stamp_mix["intraday"] else
                    "daily" if _stamp_mix["date_only"] else "unknown")
        if _hz and (_hz.get("code") == "INTRADAY") and _bar_res == "daily":
            hzcell += ("<br><span class='stale' title='every trade in this ledger is "
                       "stamped on a daily bar, so the intraday label describes the "
                       "rule and not the resolution it was measured at'>"
                       "SCORED ON DAILY BARS</span>")
        _ibc = (s.get("evidence") or {}).get("intrabar_check") or {}
        if _ibc:
            _ibs = _ibc.get("summary") or {}
            hzcell += ("<br><span class='stale' title='re-run on 15-minute bars - "
                       "the daily ledger cannot see whether the target was hit before "
                       "the session reversed'>15m CHECK n=%s %s%% (%s)</span>"
                       % (_ibs.get("n"),
                          ("%+.2f" % _ibs["mean"]) if isinstance(_ibs.get("mean"), (int, float)) else "-",
                          html.escape(str(_ibc.get("verdict") or "").replace("_", " ").lower())))
        _cel = _lb_by_id.get(s["id"])
        if _bench:
<<<<<<< HEAD
            _blabel = _bench["benchmark"].replace(" buy-and-hold", "")
            _bex, _bver = _bench["excess_ann_pct"], _bench["verdict"]
            if _cel and _bench["verdict"] != "IS_BENCHMARK":
                _blabel = "buy-and-hold " + str(_cel["baseline_symbol"])
                _bex = _cel["excess_pct"]
                _bver = "LAGS_BENCHMARK" if _bex < 0 else "BEATS_BENCHMARK"
        lag_html = ("" if not _bench else
                    ("<br><span class='ext'>IS the benchmark - no excess to report</span>"
=======
            _blabel = str(_bench.get("benchmark") or "").replace(" buy-and-hold", "")
            _bex, _bver = _bench.get("excess_ann_pct"), _bench.get("verdict")
            if _cel and _bver is not None and _bver != "IS_BENCHMARK":
                _blabel = "buy-and-hold " + str(_cel["baseline_symbol"])
                _bex = _cel["excess_pct"]
                _bver = "LAGS_BENCHMARK" if _bex < 0 else "BEATS_BENCHMARK"
        # A suppressed verdict is a STATUS, not a missing number: the row's class has
        # no buy-and-hold series (or its panel was absent at run time), and the page
        # must say which. Printing nothing would let a reader assume a default.
        lag_html = ("" if not _bench else
                    (("<br><span class='stale' title='%s'>no class benchmark - verdict "
                      "suppressed</span>"
                      % html.escape(str(_bench.get("bench_suppressed")
                                        or "no class buy-and-hold series for this class")))
                     if _bver is None else
                     "<br><span class='ext'>IS the benchmark - no excess to report</span>"
>>>>>>> origin/main
                     if _bver == "IS_BENCHMARK" else
                     "<br><span class='lag'>LOSES %+.1f%%/yr</span>" % _bench["strat_ann_pct"]
                     if _bench["strat_ann_pct"] <= 0 else
                     "<br><span class='lag'>LAGS %s %+.1f%%/yr</span>" % (_blabel, _bex)
                     if _bver == "LAGS_BENCHMARK" else
<<<<<<< HEAD
                     "<br><span class='beat'>beats %s %+.1f%%/yr</span>" % (_blabel, _bex)))
=======
                     "<br><span class='beat'>beats %s %+.1f%%/yr</span>" % (_blabel, _bex))
                    # The verdict is about a span that is not otherwise on the row.
                    + benchmark_window_chip(_bench))
>>>>>>> origin/main
        evd = s.get("evidence") or {}
        # PF is not always submitted; derive it from the ledger when it is missing so
        # the TL;DR and drill-down never show a dash where the trades allow a number.
        # The numerator must be gross winning PERCENT, not the count of winners: a
        # count/sum mix turned 300 wins and 622 lost points into PF 0.48 on FU-06
        # while its ledger's real PF was 1.46 (see tools/hub_row_reconcile.py).
        if evd.get("pf") is None and _tr:
            _nets = [x["net_pct"] for x in _tr if isinstance(x.get("net_pct"), (int, float))]
            _g = sum(v for v in _nets if v > 0)
            _l = abs(sum(v for v in _nets if v <= 0))
            if _l:
                evd["pf"] = round(_g / _l, 2)
        # The table cell below only links a code_path that exists. The drilldown
        # panel is built in JS from this dict, so it needs the same answer as a
        # boolean - otherwise a lane's Windows-only path (tools/poc/... never
        # committed) renders a link that 404s on the hub.
        code_ok = linkable(s.get("code_path"))
        # The published strategies_hub.json is built from a copy taken before this
        # loop, so the split lives on the row cell and in the drilldown detail, not
        # in the JSON payload - writing s["split"] here would be silently dropped.
        splitcell, _split_det = row_split(evd.get("trades") or [])
        # Compute audit3 gates for rows with trade evidence
        audit3_result = audit3_gates_for_row(s) if _tr else {"gates": {}, "verdict": "INSUFFICIENT_N", "notes": ["no trade-level evidence"]}

        # Cost drag, split out of the net column. A row that loses money GROSS is not
        # a slippage story, and while only the net figure was on the row the page
        # invited that reading (three_black_crows_commodity is -0.431% gross against
        # -0.551% net: it never had a gross edge to defend).
        _gross = [x["gross_pct"] for x in _tr if isinstance(x.get("gross_pct"), (int, float))]
        _netv = [x["net_pct"] for x in _tr if isinstance(x.get("net_pct"), (int, float))]
        _gmean = round(sum(_gross) / len(_gross), 3) if _gross else None
        _nmean = round(sum(_netv) / len(_netv), 3) if _netv else None
        _drag = (round((_gmean - _nmean) * 100, 1)
                 if (_gmean is not None and _nmean is not None) else None)
        # Field-integrity flags. Each one is a way a row can look like evidence
        # without being readable: a rule that is only its own id, a name that
        # contradicts its side (death_spiral_short is LONG), and a clustered t
        # that flipped sign against the unclustered one.
        _rid = str(s.get("rule") or "").strip()
        _rule_is_id = bool(_rid) and _rid in (str(s.get("name")), str(s.get("id")))
        _side_u = str(s.get("side") or "").upper()
        _name_l = str(s.get("name") or "").lower()
        _side_conflict = (("short" in _name_l and _side_u == "LONG")
                          or ("long" in _name_l and _side_u == "SHORT"))
        _flip = (isinstance(evd.get("t_iid"), (int, float))
                 and isinstance(evd.get("t"), (int, float))
                 and evd["t_iid"] * evd["t"] < 0)
        _flags = ""
        if _rule_is_id:
            _flags += ("<br><span class='stale' title='the rule field is just the id, "
                       "so the rule cannot be read or falsified by inspection'>RULE = ID</span>")
        if _side_conflict:
            _flags += ("<br><span class='stale' title='the name says one direction, the "
                       "side field says the other'>SIDE CONFLICT</span>")
        if _flip:
            _flags += ("<br><span class='stale' title='clustering on entry date flipped "
                       "the sign of t; the ladder reads the clustered value'>CLUSTER FLIP</span>")
        # A promising row that exists in no hypothesis record was found after its
        # evidence, not before it. Only flagged where it matters: at CANDIDATE or
        # better, where the label is doing work.
        _pre = preregistered_names()
        _posthoc = (s["status"] in ("CANDIDATE", "FORWARD", "PROVEN")
                    and bool(_tr)
                    and not ({str(s.get("name") or "").lower(),
                              str(s.get("id") or "").lower()} & _pre))
        if _posthoc:
            _flags += ("<br><span class='stale' title='no matching entry in "
                       "reports/hypothesis_registry.json: the rule was filed after "
                       "the evidence that promoted it'>POST-HOC</span>")
        _ooss = s.get("oos") or {}
        if s.get("oos_contradicts"):
            _flags += ("<br><span class='stale' title='%s'>REGIME FLIP</span>"
                       % html.escape(s["oos_contradicts"]))
        if _ooss.get("verdict") == "OOS_HOLDS":
            _flags += ("<br><span class='ok' title='the last 40%% of trades, entered after "
                       "%s, keep a positive mean at cluster t=%s on n=%s'>OOS HOLDS</span>"
                       % (_ooss.get("cutoff"), _ooss.get("cluster_t"), _ooss.get("n")))
        elif _ooss.get("verdict") == "OOS_FAILS":
            _flags += ("<br><span class='stale' title='entered after %s the mean is "
                                               "%+.3f%%/trade - the edge scored on the history it was tuned on did "
                       "not survive the later holdout'>"
                       "OOS FAILS</span>" % (_ooss.get("cutoff"), _ooss.get("mean_net_pct") or 0))
        elif _ooss.get("verdict") == "OOS_WEAK":
            _flags += ("<br><span class='stale' title='entered after %s the mean is "
                       "%+.3f%%/trade but it does not reach the gate: %s'>OOS WEAK</span>"
                       % (_ooss.get("cutoff"), _ooss.get("mean_net_pct") or 0,
                          ", ".join(_ooss.get("fails") or [])))
        if _ooss.get("submitted_disagrees"):
            _flags += ("<br><span class='stale' title='the submission shipped a %s-trade "
                       "holdout with mean %s%%; the gated chronological split recomputed "
                       "it at n=%s, mean %+.3f%% - the gated block is authoritative'>"
                       "OOS RECOMPUTED</span>"
                       % (_ooss.get("submitted_n"), _ooss.get("submitted_mean_net_pct"),
                          _ooss.get("n"), _ooss.get("mean_net_pct") or 0))
        elif (s.get("evidence") or {}).get("oos_gated") is False:
            _flags += ("<br><span class='stale' title='%s'>OOS UNGATED</span>"
                       % html.escape(((s.get("evidence") or {}).get("oos_note") or "")[:300]))
        # A forward_window flag declares the submitter is tracking this row forward
        # (a monitoring window), not that forward paper trades exist yet. Render it
        # as a distinct chip so the declaration is visible, but keep the tooltip
        # honest: evidence.forward is still None on these rows until the engine
        # records forward fills.
        if s.get("forward_window"):
            _fwd_ev = (s.get("evidence") or {}).get("forward") or {}
            _fwd_n = _fwd_ev.get("n") or 0
            if _fwd_n:
                _fwd_title = ("submitter declares a forward-tracking window; %d forward "
                              "paper trade(s) recorded (evidence.forward n=%d)"
                              % (_fwd_n, _fwd_n))
            else:
                _fwd_title = ("submitter declares a forward-tracking window for this row; "
                              "no forward paper trades are recorded yet (evidence.forward is none)")
            _flags += ("<br><span class='ok' title='%s'>FWD WINDOW</span>" % _fwd_title)
        # Audit3 verdict on the badge: a CANDIDATE label must never understate a
        # gate failure. Surface pass/total whenever any audit3 gate fails.
        _a3 = audit3_result
        if s["status"] == "CANDIDATE" and _a3.get("gates"):
            _ap = sum(1 for g in _a3["gates"].values() if g.get("pass"))
            _at = len(_a3["gates"])
            if _at and _ap < _at:
                _flags += ("<br><span class='stale' title='audit3 %s: %d/%d gates passed'>AUDIT3 %d/%d FAIL</span>"
                           % (html.escape(str(_a3.get("verdict") or "")), _ap, _at, _ap, _at))
        # The submission's own headline vs this hub's recompute. Silent until
        # 2026-12-07: 9 rows differed by >0.25 pp/trade on the mean and 20 by >0.10
        # on PF, with nothing on the page saying which number was the claim and
        # which was the evidence. The chip names both and states the tolerance.
        _hmf = s.get("headline_mismatch")
        if _hmf:
            _flags += ("<br><span class='stale' title='the submission published mean "
                       "%s%%/trade over n=%s with PF %s; this hub recomputes %s%% over "
                       "n=%s with PF %s from the deduplicated per-trade ledger - a "
                       "difference beyond the %.2f pp / %.2f PF tolerance. The ledger "
                       "numbers are the ones shown on this page.'>HEADLINE OFF</span>"
                       % (_hmf.get("submitted_mean_net_pct"), _hmf.get("submitted_n"),
                          _hmf.get("submitted_pf"), _hmf.get("ledger_mean_net_pct"),
                          _hmf.get("ledger_n"), _hmf.get("ledger_pf"),
                          HEADLINE_MEAN_TOL_PP, HEADLINE_PF_TOL))
        # Same claim/evidence rule as HEADLINE OFF, applied to the win rate. The
        # submitted number is normalised out of any 0-1 fraction first, so only a
        # genuine disagreement (>5 pp after normalisation) earns a chip - today one
        # row (E1-MIMO), not the 29 a raw comparison suggested.
        _wrf = s.get("winrate_mismatch")
        if _wrf:
            _wru = ("%s%% (published as a 0-1 fraction)" % _wrf.get("submitted_pct_normalized")
                    if _wrf.get("submitted_unit") == "fraction"
                    else "%s%%" % _wrf.get("submitted_pct"))
            _flags += ("<br><span class='stale' title='the submission published a win "
                       "rate of %s; this hub recomputes %s%% from the deduplicated net "
                       "ledger over n=%s - the submitted rate is %+.2f pp from the ledger "
                       "rate, beyond the %.1f pp tolerance. The ledger rate is the one "
                       "shown on this page.'>"
                       "WINRATE OFF</span>" % (_wru, _wrf.get("ledger_pct"),
                                               _wrf.get("ledger_n"),
                                               -float(_wrf.get("delta_pp") or 0),
                                               _wrf.get("tolerance_pp")))
        # Fill prices: until 2026-12-07 nothing on the page said whether a ledger could
        # be re-priced. Prices shipped under another column name are normalised upstream
        # (renamed, never invented - see _fill_price_coverage); what remains unpriced
        # earns a chip naming how much and why.
        _pxf = s.get("fills_unpriced")
        if _pxf:
            _pxn = int(_pxf.get("n") or 0)
            _pxu = int(_pxf.get("n_unpriced") or 0)
            _pxt = ("%d of %d closed fill(s) carry no entry/exit price, so this row's ledger "
                    "cannot be re-priced trade by trade. %s"
                    % (_pxu, _pxn, _pxf.get("note") or ""))
            _flags += ("<br><span class='stale' title='%s'>%s</span>"
                       % (html.escape(_pxt, quote=True),
                          "FILLS UNPRICED" if _pxu == _pxn else "FILLS PARTIAL"))
        # Bracket accounting: name the row whose bracket exits are labels, not
        # re-derivable exits. Stop-only rows are NOT accused of a missing tie_break.
        _bcf = s.get("bracket_coverage") or {}
        _bcs = _bcf.get("states") or {}
        _bc_bad = (_bcs.get("stop_only_unlevelled", 0) + _bcs.get("label_only", 0)
                   + _bcs.get("ambiguous_no_tie_break", 0))
        if _bcf and _bc_bad:
            _bct = ("%d of %d bracket exit(s) carry no barrier price on the record "
                    "(stop-only unlevelled %d, label-only %d, both levels w/o policy %d), "
                    "so those exits are labels, not re-derivable trades. Stop-only exits "
                    "need no tie_break - the ordering question only exists when a target "
                    "barrier does."
                    % (_bc_bad, _bcf.get("n_bracket") or 0,
                       _bcs.get("stop_only_unlevelled", 0), _bcs.get("label_only", 0),
                       _bcs.get("ambiguous_no_tie_break", 0)))
            _flags += ("<br><span class='stale' title='%s'>BRACKET UNLEVELLED</span>"
                       % html.escape(_bct, quote=True))
        # Cross-row ledger relationship: identical fills under two row ids are the
        # same strategy counted twice; containment/overlap is dependent evidence.
        _ltw = s.get("ledger_twin") or {}
        _ltk = _ltw.get("kind")
        _ltt = ""
        if _ltk in ("identical", "near_identical"):
            _ltt = ("%d of this row's %d closed fill(s) are also published by %s (%s) - "
                    "the same trades, not independent evidence.%s"
                    % (int(_ltw.get("shared") or 0), int(_ltw.get("n_this") or 0),
                       _ltw.get("peer"), _ltw.get("peer_class"),
                       " The two rows also disagree on asset class, so one of the class "
                       "labels is wrong and the fills are counted twice in the class strip."
                       if _ltw.get("cross_class") else ""))
            _ltl = "CLASS CONFLICT" if _ltw.get("cross_class") else "SAME LEDGER"
        elif _ltk in ("contained", "contains", "overlap"):
            _ltt = ("%d fill(s) shared with %s (%s): %d of this row's %d and %d of the "
                    "peer's %d overlap - dependent evidence, so the two rows are not two "
                    "independent tests."
                    % (int(_ltw.get("shared") or 0), _ltw.get("peer"),
                       _ltw.get("peer_class"), int(_ltw.get("shared") or 0),
                       int(_ltw.get("n_this") or 0), int(_ltw.get("shared") or 0),
                       int(_ltw.get("n_peer") or 0)))
            _ltl = "CLASS OVERLAP" if _ltw.get("cross_class") else "SHARED LEDGER"
        if _ltt:
            _flags += ("<br><span class='stale' title='%s'>%s</span>"
                       % (html.escape(_ltt, quote=True), _ltl))
        if _gmean is None:
            gcell = "<span class='ext'>&mdash;</span>"
        else:
            gcell = ("<span class='gross'>%+.3f</span><br><span class='hzsub'>%s</span>"
                     % (_gmean, ("&minus;%gbps" % _drag) if _drag is not None else "cost n/a"))
        detail = {
            "id": s["id"], "name": s["name"], "agent": s["agent"],
            "class": s["asset_class"], "status": s["status"], "tier": _label,
<<<<<<< HEAD
=======
            # The DSR travels with the dispersion that set its hurdle, the trade
            # count and the implementation version, so a reader can reproduce it
            # and tell which admissible basis it used (docs/DSR_PBO_CONTRACT.md).
            "dsr": {k: evd.get(k) for k in (
                "dsr", "dsr_sr0", "dsr_trials", "dsr_basis", "dsr_v", "dsr_sd",
                "dsr_n", "dsr_impl", "dsr_at_n", "dsr_class", "dsr_class_trials",
                "dsr_indeterminate", "dsr_gate") if evd.get(k) is not None},
>>>>>>> origin/main
            "side": s["side"], "rule": s["rule"], "falsifier": s["falsifier"],
            "hold": s.get("hold"), "cost_bps_rt": s.get("cost_bps_rt"), "horizon": _hz,
            "required_n": s.get("required_n"), "data_source": s.get("data_source"),
            "window": evd.get("window"), "window_ledger": evd.get("window_ledger"),
            "declared_window": evd.get("declared_window"),
            "window_note": evd.get("window_note"),
            # The panel renders "N entry dates for d.n trades ... t d.t" — both keys
            # were missing from this payload, so the clusters line printed
            # "undefined trades ... t undefined" on every row of the merged page.
            "n": evd.get("n"), "t": evd.get("t"), "pf": evd.get("pf"),
            # Win rate: derived from the row's own deduped net ledger by
            # reclassify_from_trades; winrate_claim_pct keeps any submitted number.
            "winrate_pct": evd.get("winrate_pct"),
            "winrate_claim_pct": evd.get("winrate_claim_pct"),
            "headline_winrate_pct": evd.get("headline_winrate_pct"),
            "winrate_note": evd.get("winrate_note"),
            "winrate_unit_error": evd.get("winrate_unit_error"),
            "winrate_mismatch": s.get("winrate_mismatch"),
            # Whether the ledger can be re-priced fill by fill, and why not when it
            # cannot (multi-leg blends, or no price column at all).
            "price_coverage": evd.get("price_coverage"),
            "fills_unpriced": s.get("fills_unpriced"),
            # Bracket states per row: how many of this row's STOP/TARGET exits can be
            # re-derived, and in which measured bucket the rest sit.
            "bracket_coverage": s.get("bracket_coverage"),
            # Cross-row ledger disclosure: kind (identical/contained/overlap), the peer
            # row and how many fills are shared, so the drilldown can show it too.
            "ledger_twin": s.get("ledger_twin"),
            # The submission's published headline beside this hub's recompute: the
            # drilldown is where a reader checks a number, so the claim and the
            # difference have to travel with it (see HEADLINE OFF chip).
            "headline": evd.get("headline"),
            "headline_mismatch": s.get("headline_mismatch"),
            "ledger_vs_headline": evd.get("ledger_vs_headline"),
            "ledger_vs_headline_pf": evd.get("ledger_vs_headline_pf"),
            "ledger_vs_headline_winrate": evd.get("ledger_vs_headline_winrate"),
            # Carried from the row/evidence: the page otherwise shows a vol-scaled
            # trend rule with SHORT legs and no way to reproduce gross_pct.
            "leverage_note": evd.get("leverage_note") or s.get("leverage_note"),
            "universe": evd.get("universe"),
            "symbols": sorted({x.get("symbol") for x in (evd.get("trades") or []) if x.get("symbol")})[:15],
            "open_pick": open_pick_of(s),
            "status_source": s.get("status_source"), "source_file": s.get("source_file"),
            "last_trades": [_trade_row(s, x, len(evd.get("trades") or []) - 5 + i)
                            for i, x in enumerate((evd.get("trades") or [])[-5:])],
            "code_path": s.get("code_path"), "code_ok": code_ok,
            "n_clusters": evd.get("n_clusters"), "t_iid": evd.get("t_iid"),
            "t_source": evd.get("t_source"), "design_effect": evd.get("design_effect"),
<<<<<<< HEAD
            "distinct_entry_dates": evd.get("distinct_entry_dates"),
            "t_iid_suppressed": evd.get("t_iid_suppressed"),
=======
>>>>>>> origin/main
            "falsifier_state": s.get("falsifier_state"),
            "falsifier_caveat": s.get("falsifier_caveat"),
            "falsifier_source": s.get("falsifier_source"),
            # Registration metadata: what required_n counts, the basis for the
            # count, and the scope the falsifier is read in. "n>=72" is not a
            # trade count, and a forward-only clause has to say so on the page -
            # the detail pane is where a reader checks it.
            "required_n_unit": s.get("required_n_unit"),
            "required_n_note": s.get("required_n_note"),
            "falsifier_scope": s.get("falsifier_scope"),
            "falsifier_historical": s.get("falsifier_historical"),
            "source_doc": s.get("source_doc"),
            "benchmark": _bench,
            "by_symbol": symbol_stats(evd.get("trades") or []),
            "span": span_stats(evd.get("trades") or []),
            "stamp_mix": _stamp_mix,
            "split": _split_det,
            "last_trade": _last.date().isoformat() if _last else None,
            "staleness_days": _stale_n,
            "gross_mean_pct": _gmean, "net_mean_pct": _nmean, "cost_drag_bps": _drag,
            "bar_resolution": _bar_res,
            "intrabar_check": _ibc or None,
            "forward": (s.get("evidence") or {}).get("forward"),
            "oos_split": s.get("oos") or None,
            "oos_contradicts": s.get("oos_contradicts"),
            "forward_blocked": s.get("forward_blocked"),
            # 2026-12-06: restored (also dropped by #1530). The row renders from
            # this payload, so losing the key silently disabled the forward_window
            # declaration on every row while the dedupe union at ~L847 kept it.
            "forward_window": s.get("forward_window"),
            "rule_is_id": _rule_is_id, "side_conflict": _side_conflict,
            "cluster_sign_flip": _flip, "post_hoc": _posthoc,
            "ladder": ladder_of(s),
            "notes": evd.get("notes"),
            "audit3": audit3_result,
        }
        _dd_id = str(s.get("id") or s.get("name") or "")
        _dd_cp = str(s.get("code_path") or "")
        _dd_owner = html.escape(str(s.get("agent") or ""), quote=True)
        _dd_base = html.escape(os.path.basename(_dd_cp)) if _dd_cp else ""
        _q = " ".join([str(s.get("asset_class") or ""), str(s.get("agent") or ""),
                       str(s.get("name") or ""), str(s.get("rule") or ""),
                       str(s.get("id") or ""), str(s.get("data_source") or ""),
                       _dd_cp, str(s.get("falsifier") or "")]).lower()
        if linkable(_dd_cp):
            dd_cell = ("<a class='ddlink' href='drilldown_v4.html#%s' title='drilldown v4 - code_path owner: %s'>v4 &#10548; %s &middot; %s</a>"
                       % (html.escape(_dd_id, quote=True), _dd_owner, _dd_owner, _dd_base))
        else:
            dd_cell = ("<a class='ddlink' href='drilldown_v4.html#%s' title='drilldown v4 - code_path owner: %s (no local code_path)'>v4 &#10548; %s</a>"
                       % (html.escape(_dd_id, quote=True), _dd_owner, _dd_owner))
<<<<<<< HEAD
        trs.append(
            "<tr class='row' data-cls='{cls}' data-agent='{ag}' data-status='{st}' data-trackable='{tk}'"
            " data-hz='{hz}' data-stamp='{ds}'"
            " data-n='{nv}' data-mean='{meanv}' data-gross='{gv}' data-t='{tv}' data-pf='{pfv}' data-wr='{wrv}' data-rank='{rk}' data-name='{namea}' data-detail='{detail}' data-q='{q}'>"
            "<td>{cls}</td><td>{ag}</td><td><b>{name}</b> {dup}<br><span class='rule'>{rule}</span></td>"
            "<td>{side}</td><td>{hzcell}</td><td class='st s-{st}'>{stdisp}{lag}{split}{stale}{flags}{uncertain}{conf}</td><td class='prov {pcls}'>{prov}</td>"
            "<td class='num'>{n}</td><td class='num'>{gross}</td><td class='num'>{mean}</td><td class='num'>{t}</td><td class='num'>{pf}</td><td class='num'>{wr}</td>"
=======
        _bk = _bench or {}
        _bann = _bk.get("bench_ann_pct")
        trs.append(
            "<tr class='row' data-cls='{cls}' data-agent='{ag}' data-status='{st}' data-trackable='{tk}'"
            " data-hz='{hz}' data-stamp='{ds}'"
            " data-n='{nv}' data-mean='{meanv}' data-gross='{gv}' data-t='{tv}' data-pf='{pfv}' data-wr='{wrv}' data-rank='{rk}'"
            " data-bser='{bserv}' data-bann='{bannv}' data-bwin='{bwinv}' data-name='{namea}' data-detail='{detail}' data-q='{q}'>"
            "<td>{cls}</td><td>{ag}</td><td><b>{name}</b> {dup}<br><span class='rule'>{rule}</span></td>"
            "<td>{side}</td><td>{hzcell}</td><td class='st s-{st}'>{stdisp}{lag}{split}{stale}{flags}{uncertain}{conf}</td><td class='prov {pcls}'>{prov}</td>"
            "<td class='num'>{n}</td><td class='num'>{gross}</td><td class='num'>{mean}</td><td class='num'>{t}</td><td class='num'>{pf}</td><td class='num'>{wr}</td>{bcols}"
>>>>>>> origin/main
            "<td>{src}</td><td class='code'>{code}</td><td class='fals'>{fals}</td>"
            "<td class='why'>{why}</td><td class='dd'>{dd}</td></tr>".format(
                cls=s["asset_class"], ag=html.escape(str(s["agent"])), st=s["status"],
                name=html.escape(s["name"]), dup=dup, rule=html.escape(s["rule"][:170]),
                side=s["side"], prov=prov, pcls=pcls, stdisp=st_disp, lag=lag_html, hzcell=hzcell,
                split=splitcell, stale=_stalechip, flags=_flags, hz=(_hz.get("code") or ""),
                # Same vocabulary as a closed row's stamp_kind, plus 'mixed'/'none',
                # so one chip value filters both tables instead of silently matching
                # only one of them.
                ds=("mixed" if _stamp_mix["intraday"] and _stamp_mix["date_only"] else
                    "intraday" if _stamp_mix["intraday"] else
                    "date_only" if _stamp_mix["date_only"] else
                    "unknown" if _stamp_mix["unknown"] else "none"),
                tk=1 if has_ledger(s) else 0, n=n if n is not None else "",
<<<<<<< HEAD
=======
                bcols=bench_cells(_bench),
                bserv=html.escape(str(_bk.get("bench_series") or ""), quote=True),
                bannv=(_bann if isinstance(_bann, (int, float)) else ""),
                bwinv=html.escape(str(_bk.get("window") or ""), quote=True),
>>>>>>> origin/main
                uncertain=_uncertain_chip, conf=_conf_chip,
                gross=gcell, gv=_gmean if _gmean is not None else "",
                nv=n if n is not None else 0, meanv=mean if isinstance(mean, (int, float)) else "",
                tv=t if t is not None else "",
                pfv=evd.get("pf") if isinstance(evd.get("pf"), (int, float)) else "",
                wrv=evd.get("winrate_pct") if isinstance(evd.get("winrate_pct"), (int, float)) else "",
                rk=STATUSES.index(s["status"]),
                namea=html.escape(s["name"], quote=True),
                detail=html.escape(json.dumps(detail), quote=True),
                q=html.escape(_q, quote=True), dd=dd_cell,
                mean=f"{mean:+.3f}" if isinstance(mean, (int, float)) else "-",
                # A t on 2 trades is arithmetic, not evidence: the two marks agree
                # to 4 decimal places and the ratio prints t=-17.89. Anyone ranking
                # on this number optimises against noise, so below 30 trades the
                # column says why it is empty instead of printing a t.
                t=("<span class='ext' title='n=%s, below the 30-trade floor for a t'>"
                   "&ndash; (n&lt;30)</span>" % n) if (n or 0) < 30 else
                  (f"{t:.2f}" if isinstance(t, (int, float)) else "-"),
                pf=("%0.2f" % evd["pf"]) if isinstance(evd.get("pf"), (int, float)) else "-",
                # Win rate is the same claim class as t: derived from the row's own
                # deduped net ledger, so it can never be a submitter's gross number.
                # Under 30 trades it is still shown but dimmed - the page's policy
                # is to refuse precision the sample cannot carry, not to hide it.
                wr=(("<span class='ext' title='n=%s, below the 30-trade floor - the rate is arithmetic, not evidence'>%0.1f%%</span>" % (n, evd["winrate_pct"])) if (n or 0) < 30 else ("%0.1f%%" % evd["winrate_pct"])) if isinstance(evd.get("winrate_pct"), (int, float)) else "-",
                src=html.escape(str(s["data_source"])[:40]), code=code_cell,
                fals=html.escape(str(s["falsifier"])[:120]),
                # The 51 feed-blocked rows carried the reason only in a tooltip, which
                # is invisible on a phone and in a printed page. A read-only column
                # says it where the row is.
                why=("<span class='whytext'>%s</span>" % html.escape(str(s["blocked_reason"])[:70])
                     if s.get("blocked_reason") else "")))

    _mr = money_readiness(rows)

    def _mrrow(x):
        if x.get("row") is None:
            return ("<tr><td>%s</td><td colspan='8' class='meta'>%s</td></tr>"
                    % (html.escape(x["class"]), html.escape(x["state"])))
        # "at the gate" read as a verdict. It is not one: it means every number
        # the gate asks for is already met - by a backtest, which is a replay of
        # past bars. Say both halves so nobody books it as progress.
        gaps = ("<br>".join(html.escape(g) for g in x["gaps"]) or
                "<span class='beat' title='Every number the FORWARD gate asks for is "
                "already met - but by a backtest, which replays past bars. There are "
                "still 0 forward (live paper) trades.'>"
                "&#10003; all 4 numbers pass &mdash; on backtest only &middot; 0 live trades"
                "</span>")
        return ("<tr><td>%s</td><td>%s</td><td>%s</td><td class='st s-%s'>%s</td>"
                "<td class='num'>%d</td><td class='num'>%s</td><td class='num'>%s</td>"
                "<td class='num'>%s</td><td>%s</td></tr>"
                % (html.escape(x["class"]), html.escape(str(x["row"])[:32]),
                   html.escape(str(x["agent"])), x["status"], x["status"], x["n"],
                   ("%+.3f" % x["mean"]) if isinstance(x["mean"], (int, float)) else "&mdash;",
                   ("%.2f" % x["t"]) if isinstance(x["t"], (int, float)) else "&mdash;",
                   ("%.2f" % x["pf"]) if isinstance(x["pf"], (int, float)) else "&mdash;",
                   gaps))

    money_html = (
        "<h3 style='margin:16px 0 4px'>Path to real money &mdash; the closest row in each class, "
        "and exactly what is missing</h3>"
        + slead("ELI5",
                "<b>The scoreboard decides, not the best-looking number.</b> To call a rule "
                "&ldquo;ready&rdquo; it needs <b>100+ finished trades</b>, a <b>positive average "
                "after fees</b>, a %s of at least <b>2</b> and a %s of at least <b>1.2</b> &mdash; "
                "and those trades must be <b>%s</b>: recorded after the rule was written down, "
                "not replayed over old bars. Each row below is the closest rule in its class "
                "plus the exact distance left. &ldquo;N more closed trades&rdquo; cannot be "
                "bought or argued down, because it is calendar time. <b>A rule that passes every "
                "number on old data is a shortlist entry, not a result.</b>"
                % (jarg("t", "t"), jarg("PF", "PF"), jarg("forward", "forward")),
                "ok")
        + "<div class='meta'>Last column: a green <b>&#10003; all 4 numbers pass</b> means the "
          "backtest already meets every numeric gate &mdash; and the rule still cannot be "
          "promoted, because it has no forward trades. An amber line is the literal distance "
          "left, e.g. <code>t 0.81 -&gt; needs &gt;= 2</code>.</div>"
        "<details class='howto'><summary>Show the exact gate and the full list (technical version "
        "of the paragraph above)</summary><div class='meta'>The ladder, not the best mean, "
        "decides readiness: <b>FORWARD</b> needs n&gt;=100, net&gt;0 after cost, t&gt;=2 and "
        "PF&gt;=1.2. Each row is the closest in its class (most closed trades, ties by t) with "
        "the gaps listed. \"N more closed trades\" cannot be bought or argued away - it is "
        "forward time. __GATE__</div></details>"
        "<table class='lbtab'><tr><th>class</th><th>closest row</th><th>agent</th><th>status</th>"
        "<th>n</th><th>mean %</th><th>t</th><th>PF</th><th>what is missing</th></tr>"
        + "".join(_mrrow(x) for x in _mr) + "</table>")

    perf = class_performance(rows)
<<<<<<< HEAD
=======
    # One stated class benchmark per class, with the window its number is measured
    # over. The per-row bench columns are row-window figures from the same series;
    # without this line a reader has no way to tell which of the two they are seeing.
    _class_bench_descs = class_benchmark_descriptors(rows)
>>>>>>> origin/main
    excluded = sum(1 for s in rows
                   if ((s.get("evidence") or {}).get("n") or 0) > 0 and not has_ledger(s))
    cards = []
    for c, d in perf.items():
        m = d["mean_net_pct"]
        t = d["pooled_t"]
        tone = "pos" if (m or 0) > 0 else ("neg" if (m or 0) < 0 else "flat")
        _pf = d.get("pooled_pf")
        _dd = d.get("capital_max_dd_pct")
        _legs = d.get("capital_avg_open_legs")
        _ml = d.get("capital_max_open_legs")
        _lm = d.get("ledger_mean_net_pct")
        _lct = d.get("ledger_cluster_t")
        cards.append(
            "<div class='card' data-cls='%s'><div class='cname'>%s</div>"
            "<div class='cbig %s'>%s</div>"
            "<div class='csub'>closed n <b>%d</b> &middot; pooled t <b>%s</b></div>"
            "<div class='csub2'>ledger mean <b>%s</b> over <b>%d</b> deduplicated fills"
            " &middot; clustered t <b>%s</b></div>"
            "<div class='csub2'>PF <b>%s</b> &middot; capital max DD <b>%s</b>"
            " &middot; %s legs open on average (max %s)</div>"
<<<<<<< HEAD
=======
            "%s"
>>>>>>> origin/main
            "<div class='csub2'>%d/%d strategies with closed trades"
            " &mdash; %d baseline row(s) excluded%s</div></div>" % (
                c, c, tone, ("%+.2f%%" % m) if m is not None else "&mdash;",
                d["closed_n"], ("%.2f" % t) if t is not None else "&mdash;",
                ("%+.2f%%" % _lm) if isinstance(_lm, (int, float)) else "&mdash;",
                d.get("ledger_n") or 0,
                ("%.2f" % _lct) if isinstance(_lct, (int, float)) else "&mdash;",
                ("%.2f" % _pf) if _pf is not None else "&mdash;",
                ("%.1f%%" % _dd) if _dd is not None else "&mdash;",
                ("%.1f" % _legs) if _legs is not None else "&mdash;",
                ("%d" % _ml) if _ml is not None else "&mdash;",
<<<<<<< HEAD
=======
                class_benchmark_cell(_class_bench_descs.get(c)),
>>>>>>> origin/main
                d["with_closed_evidence"], d["strategies"],
                d.get("baselines_excluded") or 0,
                ((" &middot; %d duplicate fill(s) removed"
                  % d["duplicate_fills_removed"])
                 if d.get("duplicate_fills_removed") else "")
                + ((" &middot; %d fill(s) also published under another class"
                    % d["cross_class_shared_fills"])
                   if d.get("cross_class_shared_fills") else "")))
    strip_html = "".join(cards)
    lb = payload["class_baseline_leaderboard"]
    def _lbrow(x):
        tone = "beat" if x["excess_pct"] > 0 else "lag"
        _n, _t = x.get("n") or 0, x.get("t")
        annualisable = (_n >= 100 and _t is not None and abs(_t) >= 2
                        and abs(x["excess_pct"]) < 200)
        if not annualisable:
            _why = ("n=%s" % _n) if _n < 100 else ("t=%s" % _t)
            return ("<tr><td>%s</td><td>%s</td><td>%s</td>"
                    "<td class='num'><span class='ext' title='annualising this sample manufactures a number nobody can act on'>&mdash; not annualisable</span></td>"
                    "<td class='num'>%s</td><td class='num'>&mdash;</td><td>%s <span class='lbtab-flag'>%s TOO SMALL</span></td></tr>"
                    % (html.escape(x["class"]), html.escape(x["name"][:34]),
                       html.escape(x["baseline"]),
                       ("%+.1f%%" % x["baseline_ann_pct"]),
                       html.escape(str(x.get("horizon") or "-")), _why))
        return ("<tr><td>%s</td><td>%s</td><td>%s</td><td class='num'>%+.1f%%</td>"
                "<td class='num'>%s</td><td class='num %s'>%+.1f%%</td><td>%s%s</td></tr>"
                % (html.escape(x["class"]), html.escape(x["name"][:34]),
                   html.escape(x["baseline"]), x["row_ann_pct"],
                   ("%+.1f%%" % x["baseline_ann_pct"]), tone, x["excess_pct"],
                   html.escape(str(x.get("horizon") or "-")),
                   (" <span class='lbtab-flag'>" + x["flag"] + "</span>") if x.get("flag") else ""))
    lb_html = ("<h3>Each row against buying and holding its own class</h3>"
               "<div class='meta'>SPY is the wrong yardstick for crypto and the wrong one for bonds. "
               "This compares each row with the class baseline a holder could actually buy "
               "(ETF/EQUITY&rarr;SPY, CRYPTO&rarr;BTC, COMMODITY&rarr;GLD); classes with no baseline "
               "are omitted rather than guessed. <b>Backtest performance only</b> &mdash; every "
               "number in this table is a replay of past bars, not live performance. Rows tagged "
               "SHORT_WINDOW (5&ndash;30d holds) are not comparable to month+ horizons. The 1993 "
               "cache boundary and the 2026-12-04 deflation fix are documented in Overview &rarr; "
               "Benchmark honesty.</div>"
               "<table class='lbtab'><tr><th>class</th><th>row</th><th>baseline</th>"
               "<th>row ann.</th><th>baseline ann.</th><th>excess</th><th>horizon</th></tr>"
               + "".join(_lbrow(x) for x in lb[:8])
               + ("" if len(lb) <= 8 else
                  "<tr><td colspan='7' class='meta'>... and the worst 4 of %d</td></tr>" % len(lb)
                  + "".join(_lbrow(x) for x in lb[-4:]))
               + "</table>") if lb else ""

    excl_html = ("" if not excluded else
                 "<b>%d</b> row(s) report n&gt;0 with no per-trade ledger and are excluded "
                 "from these numbers (see Evidence minimum v1.1)." % excluded)
    if aliases:
        excl_html += (" &nbsp; <b>%d alias declaration(s)</b> not counted: %s." % (
            len(aliases), ", ".join("%s &rarr; %s" % (a["agent"], a.get("alias_of") or "same desk")
                                    for a in aliases)))

    _picks = [(s, p) for s in rows for p in [open_pick_of(s)] if p]
    def _pickrow(s, p):
        bracket = ("TP %s / SL %s" % (p.get("tp"), p.get("sl"))
                   if (p.get("tp") is not None or p.get("sl") is not None) else "no bracket recorded")
        return ("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (html.escape(str(p.get("symbol"))), html.escape(str(p.get("side"))),
                   html.escape(str(p.get("entry_px"))), html.escape(str(p.get("entry_ts"))),
                   html.escape(bracket), html.escape(str((s.get("horizon") or {}).get("label") or "-")),
                   html.escape(s["agent"])))
    def _closedrow(r):
        _sk = str(r.get("stamp_kind") or "unknown")
        _b = r.get("bracket_state")
        _btag = ("" if _b is None else
                 (" <span style='color:#3fb950' title='levels and tie-break policy on the "
                  "record: re-derivable'>br</span>" if _b == "reproducible" else
                  " <span style='color:#d29922' title='STOP/TARGET exit whose barrier price is "
                  "not on the record, so the outcome cannot be re-derived from the ledger'>"
                  "unreproducible</span>"))
        return ("<tr data-stamp='%s'><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (html.escape(_sk, quote=True),
                   html.escape(str(r.get("symbol"))), html.escape(str(r.get("side"))),
                   html.escape(_fmt_px(r.get("entry_px"))), html.escape(_fmt_px(r.get("exit_px"))),
                   html.escape(str(r.get("entry_utc") or "-")), html.escape(str(r.get("entry_et") or "-")),
                   html.escape(str(r.get("exit_utc") or "-")), html.escape(str(r.get("exit_et") or "-")),
                   html.escape(str(r.get("hold_days"))),
                   html.escape("%.4f" % r["net_pct"] if isinstance(r.get("net_pct"), (int, float)) else str(r.get("net_pct"))),
                   html.escape(_sk.replace("_", " ")) + _btag,
                   html.escape("%s / %s" % (r.get("agent"), r.get("row_id")))))
    _hdr_open = ("<table class='lbtab'><tr><th>symbol</th><th>side</th><th>entry px</th>"
                 "<th>entry (UTC)</th><th>entry (ET)</th><th>TP</th><th>SL</th><th>expires</th><th>agent / row</th></tr>")
    if _picks:
        open_html = ("<b>OPEN picks (%d)</b>" % len(_picks)) + _hdr_open + "".join(
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s<br><span class='hzsub'>%s</span></td><td>%s</td></tr>"
            % (html.escape(str(pk.get("symbol"))), html.escape(str(pk.get("side"))),
               html.escape(_fmt_px(pk.get("entry_px"))), html.escape(str(eu or "-")),
               html.escape(str(ee or "-")),
               html.escape(_fmt_px(pk.get("tp") if pk.get("tp") is not None else pk.get("tp_pct"))),
               html.escape(_fmt_px(pk.get("sl") if pk.get("sl") is not None else pk.get("sl_pct"))),
               html.escape(str(xu or "-")), html.escape(str(xe or "-")),
               html.escape("%s / %s" % (s["agent"], s["id"])))
            for s, pk in _picks
            for eu, ee in [_stamp(pk.get("entry_ts"))]
            for xu, xe in [_stamp(pk.get("expires_ts"))]) + "</table>"
    else:
        open_html = ("<b>OPEN picks: 0.</b> No row on this board reports an open position, so there is no "
                     "live entry, TP or SL to show. Closed history is below; the live scanner is a "
                     "separate pipeline at "
                     "<a href='https://findtorontoevents.ca/audit/picks-now.html' target='_blank' rel='noopener'>"
                     "findtorontoevents.ca/audit/picks-now.html</a>.")
    # ---- PICK AUDIT: open date/time in ET, per asset class, with a source link ----
    # The question "what is open, when did it open, in which class, and where is the
    # code?" used to need a JSON reader. This answers it on the page, and lists every
    # class on the board so a class with no live pick is visibly empty, not absent.
    def _codelink(s):
        cp = str(s.get("code_path") or "").strip()
        if cp and os.path.exists(os.path.join(ROOT, cp)):
            return "<a href='%s%s' target='_blank' rel='noopener'>%s</a>" % (
                CODE_BLOB, html.escape(cp, quote=True), html.escape(os.path.basename(cp)))
        _rec = os.path.join("docs", "strategy_hub", "submissions",
                            "%s.json" % str(s.get("agent") or ""))
        if os.path.exists(os.path.join(ROOT, _rec)):
            return ("<span class='ext'>no impl</span> "
                    "<a href='%s%s' target='_blank' rel='noopener'>record</a>"
                    % (CODE_BLOB, html.escape(_rec)))
        return "<span class='fals'>none</span>"

    def _age_h(ts):
        d = _dts(ts)
        if not d:
            return "-"
        if d.tzinfo is None:
            d = d.replace(tzinfo=_dt.timezone.utc)
        h = (_dt.datetime.now(_dt.timezone.utc) - d).total_seconds() / 3600.0
        return ("%.1f h" % h) if h < 48 else ("%.1f d" % (h / 24.0))

    _classes = sorted({str(s.get("asset_class") or "UNKNOWN") for s in rows})
    _by_class = {}
    for s, pk in _picks:
        _by_class.setdefault(str(s.get("asset_class") or "UNKNOWN"), []).append((s, pk))
    _empty = [c for c in _classes if c not in _by_class]
    _audit_rows = []
    for c in _classes:
        for s, pk in sorted(_by_class.get(c, []),
                            key=lambda sp: str(sp[1].get("entry_ts") or ""), reverse=True):
            eu, ee = _stamp(pk.get("entry_ts"))
            _audit_rows.append(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                "<td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (html.escape(c), html.escape(str(ee or "-")), html.escape(str(eu or "-")),
                   html.escape(_age_h(pk.get("entry_ts"))),
                   html.escape(str(pk.get("symbol"))), html.escape(str(pk.get("side"))),
                   html.escape(_fmt_px(pk.get("entry_px"))),
                   html.escape("TP %s / SL %s" % (
                       _fmt_px(pk.get("tp") if pk.get("tp") is not None else pk.get("tp_pct")),
                       _fmt_px(pk.get("sl") if pk.get("sl") is not None else pk.get("sl_pct")))),
                   html.escape("%s / %s" % (s["agent"], s["id"])), _codelink(s)))
    audit_html = (
        "<div style='margin-top:14px'><b>PICK AUDIT &mdash; open date/time in ET, per asset class</b> "
        "<a href='audit.html'>full pick audit</a> "
        "<span class='rule'>(%d open pick(s) in %d class(es). ET is America/New_York with the zone "
        "abbreviation, so a 23:00 EST fill opened the previous UTC day. Every class on the board is "
        "listed: %s)</span></div>"
        % (len(_picks), len(_by_class),
           ("empty: " + ", ".join(html.escape(c) for c in _empty)) if _empty else "no empty class")
    ) + (
        "<table class='lbtab' id='audittb'><tr><th>asset class</th><th>open (ET)</th><th>open (UTC)</th>"
        "<th>age</th><th>symbol</th><th>side</th><th>entry px</th><th>TP / SL</th>"
        "<th>strategy</th><th>code</th></tr>"
    ) + ("".join(_audit_rows) if _audit_rows else
         "<tr><td colspan='10' class='fals'>No open pick on the board right now; closed history is below.</td></tr>"
         ) + "</table>"
    open_html += audit_html
    # A preview built from `_recs[:12]` is all intraday today, so the date-only
    # filter rendered an empty table and looked broken. Take the newest of each
    # stamp kind instead, so both filters have rows to show and the label says so.
    _rc_i = [r for r in _recs if (r.get("stamp_kind") or "") == "intraday"][:8]
    _rc_d = [r for r in _recs if (r.get("stamp_kind") or "") == "date_only"][:8]
    _rc = sorted(_rc_i + _rc_d, key=lambda r: (r.get("exit_utc") or ""), reverse=True)
    closed_html = (("<div style='margin-top:8px'><b>LATEST CLOSED picks</b> "
                    "(newest 8 intraday-clock + newest 8 date-only rows, newest exit first, "
                    "%d previewed of %d; full log: <a href='trade_log.csv'>trade_log.csv</a>)</div>"
                    "<table class='lbtab' id='closedtb'><tr><th>symbol</th><th>side</th><th>entry px</th><th>exit px</th>"
                    "<th>entry (UTC)</th><th>entry (ET)</th>"
                    "<th>exit (UTC)</th><th>exit (ET)</th><th>hold d</th><th>net %%</th><th title='how the timestamp was recorded: intraday clock vs daily close bar'>stamp</th><th>agent / row</th></tr>"
                    % (len(_rc), len(_recs))) + "".join(_closedrow(r) for r in _rc)
                    + "</table><div id='closed_empty' style='display:none;color:#d29922;font-size:.78rem;margin-top:4px'>"
                    "No preview row has this stamp (the preview is 8 intraday + 8 date-only). "
                    "The filter still applies to the full __NT__-row log and the database table; "
                    "use trade_log.csv or <code>SELECT * FROM strategy_hub_trades WHERE stamp_kind=...</code>.</div>"
                   ) if _rc else "<div style='margin-top:8px'>No closed trades on the board.</div>"
    _intraday = sum(1 for r in _recs if (r.get("stamp_kind") or "") == "intraday")
    _daily = sum(1 for r in _recs if (r.get("stamp_kind") or "") == "date_only")
    _unstamped = len(_recs) - _intraday - _daily
    stamp_pills = ("<div style='margin:8px 0 2px'>closed-trade stamp: "
                   "<button class='s on' data-s='all'>all (%d)</button>"
                   "<button class='s' data-s='intraday'>intraday clock (%d)</button>"
                   "<button class='s' data-s='date_only'>date-only daily bars (%d)</button>%s</div>" % (
                       len(_recs), _intraday, _daily,
                       ("<button class='s' data-s='unknown'>no parseable stamp (%d)</button>"
                        % _unstamped) if _unstamped else ""))
    picks_html = open_html + closed_html + stamp_pills + (
        "<div style='color:#8b949e;font-size:.78rem;margin-top:4px'>"
        "<b>Intraday clock</b> = the source supplied a real hour:minute. "
        "<b>Date-only</b> = a daily bar: the source knows the date and the hub prints 00:00 UTC "
        "because that is the bar's stamp, <b>not a fill time</b> &mdash; so 'did the stop fire at "
        "09:31 or 15:55?' can only be answered for the intraday rows. The buttons above screen "
        "this table and the strategy table by stamp quality, so the two are never added into one "
        "count. ET is America/New_York, so 04:00 UTC prints as 23:00 EST the previous day. Every "
        "trade has a stable trade_id (agent:row:index).</div>")
    summary = "".join(
        f"<span class='pill'>{k}: {v}</span>" for k, v in
        sorted(counts.items(), key=lambda kv: STATUSES.index(kv[0])))
    # ---- TL;DR: what is actually best, per the published ladder ----
    tracked_all = [s for s in rows if has_ledger(s)
                   and ((s.get("evidence") or {}).get("n") or 0) > 0
                   and s["status"] not in ("RETIRED", "QUARANTINED")]
    tracked = [s for s in tracked_all
               if (s.get("benchmark") or {}).get("verdict") != "LAGS_BENCHMARK"
               and (s.get("benchmark") or {}).get("strat_ann_pct", 0) > 0]
    lag_n = len(tracked_all) - len(tracked)
    lag_names = [s["name"] for s in tracked_all
                 if (s.get("benchmark") or {}).get("verdict") == "LAGS_BENCHMARK"]
    def _rank(s):
        ev = s.get("evidence") or {}
        return (STATUSES.index(s["status"]), -float(ev.get("t") or 0),
                -float(ev.get("mean_net_pct") or 0), -(ev.get("n") or 0), s["name"])
    top = sorted(tracked, key=_rank)[0] if tracked else None
    _opens = [s for s in rows if open_pick_of(s)]
    _bracketed = [s for s in _opens if any(k in (open_pick_of(s) or {})
                                           for k in ("tp", "sl", "tp_pct", "sl_pct"))]
    _tr_all = [t for s in rows for t in ((s.get("evidence") or {}).get("trades") or [])]
    _tgt = sum(1 for x in _tr_all if str(x.get("exit_reason") or "").upper() == "TARGET")
    _stp = sum(1 for x in _tr_all if str(x.get("exit_reason") or "").upper() == "STOP")
    _ba = bracket_audit(rows)
    # Rows whose ladder rung is PROVEN at the old fixed 3.0 but FORWARD at the live
    # multiplicity hurdle. Recomputed here rather than counted from status, because
    # every one of them is backtest-tier and therefore already capped at CANDIDATE:
    # the rung moved, the published label did not, and saying otherwise would
    # overstate today's effect.
    _hurdle = max(3.0, trial_hurdle(TRIAL_COUNT))
    def _num(_ev, _k):
        _v = _ev.get(_k) if isinstance(_ev, dict) else None
        return _v if isinstance(_v, (int, float)) else None
    _hurdle_moved = sum(
        1 for _s in rows
        if (_num(_s.get("evidence"), "n") or 0) >= 300
        and (_num(_s.get("evidence"), "mean_net_pct") or 0) > 0
        and 3.0 <= (_num(_s.get("evidence"), "t") or 0) < _hurdle
        and (_num(_s.get("evidence"), "pf") or 0) >= 1.3)
    # DSR: the demoted set and the contested set. A row whose two V conventions
    # straddle 0.95 was demoted for safety, not because a measurement failed, and
    # the page has to say which of the two it is reporting.
    _dsr_dem = [s for s in rows if s.get("status_before_dsr")]
    _dsr_ind = [s for s in rows if s.get("dsr_indeterminate")]
    # Population digest. A deployed hub lost 33 rows between two regens 2 minutes
    # apart with validation_errors [] (2026-12-07, HRV-ETF-1 n=417 among them), so
    # a reader who served the older snapshot had no way to see it. Hash the row
    # inventory into the page: same digest + same count means same population.
    _inv = "\n".join(sorted("%s|%s" % (s.get("id") or s.get("name"),
                                      (s.get("evidence") or {}).get("n"))
                            for s in rows))
    _pop_digest = hashlib.sha256(_inv.encode("utf-8")).hexdigest()[:16]
    _n_with = sum(1 for _s in rows
                  if ((_s.get("evidence") or {}).get("trades") or []))
    # Gate power: over Y years, a t of 2 implies an annualised Sharpe of about
    # 2/sqrt(Y). Print it so a reader can see which gate actually binds instead of
    # assuming all six pre-registered conditions are independent tests.
    _yrs = []
    for _s in rows:
        _w = str((_s.get("evidence") or {}).get("window") or "")
        _d = re.findall(r"(?:19|20)\d\d-\d\d-\d\d", _w)
        if len(_d) >= 2:
            try:
                _a = _dt.date.fromisoformat(_d[0])
                _b = _dt.date.fromisoformat(_d[-1])
                _yy = (_b - _a).days / 365.25
                if 0.5 <= _yy <= 40:
                    _yrs.append(_yy)
            except ValueError:
                pass
    _yrs.sort()
    _med_years = _yrs[len(_yrs) // 2] if _yrs else None
    _power_html = (
        " Of %d row(s) whose window parses, the median measured window is "
        "%.1f years, where t&ge;2 already implies an annualised Sharpe of about "
        "<b>%.2f</b> &mdash; so the Sharpe floor in a pre-registered gate is slack "
        "next to the t gate, not an extra independent condition."
        % (len(_yrs), _med_years, 2.0 / math.sqrt(_med_years))
        if _med_years else
        " No row states a parseable window, so the implied Sharpe floor behind "
        "t&ge;2 cannot be computed here.")
    # Selection provenance printed beside N: the trial count is a board count of
    # rows with trades, and this says how much of it anyone attested.
    _variants_html = variants_attested_clause(variants_summary(rows))
    _pol = ", ".join("%s=%d" % (k, v) for k, v in sorted(_ba["tie_break"].items())) or "none"
    _fals_trig = [s for s in rows if (s.get("falsifier_state") or "") == "TRIGGERED"]
    _fals_unp = [s for s in rows
                 if str(s.get("falsifier_state") or "").startswith("unparsed")]
    _fals_clean = [s for s in rows
                   if str(s.get("falsifier_state") or "").startswith("evaluated")]
    # Notes are prefixed "evaluated - ...", so startswith("excess clause") counted
    # zero forever; the honest measure is any state saying a clause could not be
    # evaluated yet.
    _fals_noeval = [s for s in rows
                    if "not evaluable" in str(s.get("falsifier_state") or "")]
    tpsl_html = ("%d row(s) report an open pick; %d of those declare a TP and/or SL. "
                 "The schema requires tp/sl keys on a pick (null allowed) so 'no bracket' "
                 "is distinguishable from 'not supplied'. "
                 "%d of %d closed trades exited by a bracket (%d TARGET, %d STOP), in %d "
                 "row(s); tie_break across those exits reads %s. Of those exits: %d are "
                 "re-derivable under a stated policy (a level plus the policy that ordered "
                 "it are both on the record), %d record both a "
                 "stop and a target level but no policy - the only state where a "
                 "target-first reading could manufacture wins - %d record a stop level "
                 "with no target barrier in the row (nothing to order), %d are stop-only "
                 "with no level at all, and %d are label-only target exits with no level. "
                 "A missing tie_break is therefore NOT counted as a defect on a stop-only "
                 "row: with one barrier there is no ordering question. Only %d of %d "
                 "bracket exits are re-derivable from the recorded levels, which is the "
                 "number a reader should carry, not the raw count of stop labels. "
                 "Observed TARGET share %s%% against %s%% expected on a driftless walk with "
                 "a 4xATR target and a 2xATR stop - the mix leans the other way, so either "
                 "there is real trend drift or target-first labelling is manufacturing it, "
                 "and with no level or policy recorded the board cannot tell which. "
                 "Every trade now carries bracket_state and tie_break in trade_log.csv: "
                 "send tp_px, sl_px and tie_break per trade and the bracket exits become "
                 "re-derivable. "
                 "Falsifiers: %d row(s) fired their own written falsifier and were "
                 "ELIMINATED this render; %d were evaluated and held; %d state a "
                 "clause this board cannot evaluate yet (no holdout, no class baseline, "
                 "or a sample below the clause's own threshold); %d are prose the page "
                 "cannot read. "
                 "<b>Multiple-testing gates.</b> PROVEN requires t &ge; %s, the expected "
                 "maximum of %d independent null draws (sqrt(2&middot;ln&nbsp;N)); the "
                 "ladder's fixed 3.0 was below it, so %d row(s) that used to compute as "
                 "PROVEN now compute as FORWARD. That is a <i>t</i> threshold, not a "
                 "Sharpe - a 3.37 Sharpe is roughly a t of 6.7 over four years, and "
                 "quoting it as a Sharpe hurdle is a category error. Separately, "
                 "deflated Sharpe is now a GATE rather than a badge: %d row(s) carried "
                 "DSR &lt; %.2f against %d trials and were demoted out of the ranking; "
                 "%d of those straddle the threshold when V is the same-asset-class "
                 "trial count instead of the whole board, and are labelled "
<<<<<<< HEAD
                 "INDETERMINATE rather than counted as a measured fail. "
=======
                 "INDETERMINATE rather than counted as a measured fail. Every "
                 "published DSR prints its dispersion V_row = 1/n, its trade count n "
                 "and its implementation version (dsr-v2.0.0), and the promotion gate "
                 "binds both N=110 and N=296 rather than whichever count is friendlier. "
>>>>>>> origin/main
                 "%d of %d published row(s) carry trades and therefore contribute a "
                 "null draw, so the count above is a FLOOR: variants this pipeline "
                 "has discarded are not visible to it, and the hurdle can only be "
                 "too lenient, never too strict.%s%s"
                 "<br><b>Population pin.</b> digest <code>%s</code> over %d row(s) "
                 "x (id, n); %d closed trade(s). The same digest with a different "
                 "row count is a different board, so two readers comparing notes can "
                 "tell whether they are looking at the same one."
                 % (len(_opens), len(_bracketed), _ba["bracket_exits"], len(_tr_all),
                    _ba["targets"], _ba["stops"], _ba["bracket_rows"], _pol,
                    _ba["reproducible"], _ba["ambiguous_no_tie_break"],
                    _ba["stop_level_only"], _ba["stop_only_unlevelled"],
                    _ba["label_only"], _ba["reproducible"], _ba["bracket_exits"],
                    _ba["target_share"],
                    _ba["driftless_target_share"], len(_fals_trig), len(_fals_clean),
                    len(_fals_noeval), len(_fals_unp),
                    "%.2f" % _hurdle, TRIAL_COUNT, _hurdle_moved,
                    len(_dsr_dem), DSR_THRESHOLD, TRIAL_COUNT, len(_dsr_ind),
                    _n_with, len(rows), _power_html, _variants_html,
                    _pop_digest, len(rows), len(_tr_all)))
    # E0.3 / E0.4: two data-integrity gates that publish no verdict at all. Their
    # counts belong in the same breath as the other gates, because "0 proven" is
    # only honest if the reader can see how many rows were excluded for being
    # unmeasurable rather than for failing.
    _deg_rows = [s for s in rows if (s.get("evidence") or {}).get("degenerate_ledger")]
    _deg_ex = [s for s in rows if (s.get("evidence") or {}).get("degenerate_exempt")]
    _pr_rows = [s for s in rows
                if ((s.get("evidence") or {}).get("price_reproduction") or {}).get("priced")]
    _pr_priced = sum((s["evidence"]["price_reproduction"].get("priced") or 0) for s in _pr_rows)
    _pr_mis = sum((s["evidence"]["price_reproduction"].get("mismatch") or 0) for s in _pr_rows)
    _pr_block = [s for s in rows if s.get("status_source") == "entry price does not reproduce"]
    _pr_share = (100.0 * _pr_mis / _pr_priced) if _pr_priced else None
    _deg_names = ", ".join(str(s.get("id")) for s in _deg_rows) or "none"
    tpsl_html += (
        " <b>Data-integrity gates (report-only, never a pass).</b> "
        "<i>Degenerate ledger:</i> %d row(s) print fewer than %d distinct net returns "
        "at below %.0f%% density (%s), so their t, PF and status are arithmetic on a "
        "value that was repeated rather than measured; they are BLOCKED_ON_DATA - "
        "not promoted and not killed. %d row(s) repeat a value because a declared "
        "stop books it, which is legitimate and is exempted explicitly. "
        "<i>Price reproduction:</i> %d of %d row(s) with trades have panel bars for "
        "their symbols; %s of %s priceable trade(s) reproduce a documented OHLC "
        "series on their entry date within %.0f%%, so %s (%s%%) contradict it and "
        "%d row(s) are blocked. %d row(s) are NOT_EVALUABLE because the local "
        "58-symbol cache has no bars for them - unevaluable is not a fail."
        % (len(_deg_rows), DEGENERATE_MIN_DISTINCT, 100 * DEGENERATE_MAX_DISTINCT_SHARE,
           html.escape(_deg_names), len(_deg_ex),
           len(_pr_rows), _n_with,
           "{:,}".format(_pr_priced - _pr_mis), "{:,}".format(_pr_priced),
           100 * PRICE_REPRO_TOL, "{:,}".format(_pr_mis),
           ("%.2f" % _pr_share) if _pr_share is not None else "n/a",
           len(_pr_block), _n_with - len(_pr_rows)))
    blocked_n = sum(1 for s in rows if s["status"] == "BLOCKED_ON_DATA")
    no_closed = len(rows) - len(tracked)
    def _last_bar(rel):
        try:
            with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as fh:
                lines = [ln for ln in fh.read().splitlines() if ln.strip()]
            if not lines:
                return None
            first = lines[0].split(",")[0]
            last = lines[-1]
            return first + ":" + (last.split(",")[0] if "," in last else last[:10])
        except OSError:
            return None
    fresh = []
    for label, rel in (("futures daily", "data/cache/futures_roll/CL_CONT_1d.csv"),
                       ("SPY daily (live refresh)", "data/cache/live_daily/SPY.csv"),
                       ("TLT daily (live refresh)", "data/cache/live_daily/TLT.csv"),
                       ("SPY daily (old cache)", "data/research_cache/SPY.csv"),
                       ("TLT daily (old cache)", "data/research_cache/TLT.csv")):
        got = _last_bar(rel)
        if got:
            fresh.append("%s last bar %s" % (label, got.split(":")[1]))
    fresh_html = "; ".join(fresh) if fresh else "no local bars found"
    if top:
        tev = top.get("evidence") or {}
        ttrades = tev.get("trades") or []
        syms = []
        for tr_ in ttrades:
            sy = tr_.get("symbol")
            if sy and sy not in syms:
                syms.append(sy)
        sym_html = ", ".join(html.escape(str(x)) for x in syms[:12]) or "&mdash;"
        if len(syms) > 12:
            sym_html += " (+%d more)" % (len(syms) - 12)
        open_pick = open_pick_of(top)
        open_html = ("1 open &mdash; %s %s @ %s" % (
            html.escape(str(open_pick.get("symbol"))), html.escape(str(open_pick.get("side"))),
            open_pick.get("entry_px"))) if open_pick else "0 open (no open pick recorded)"
        top_code = str(top.get("code_path") or "")
        top_code_html = ("<a href='%s%s'>%s</a>" % (CODE_BLOB, html.escape(top_code), html.escape(top_code))
                         if top_code and os.path.exists(os.path.join(ROOT, top_code))
                         else "not supplied")
        # Say what the rule actually does, in the reader's words: a name like
        # "multi-timeframe momentum 20d/50d, 21d hold" is read as a 20-50 day
        # price forecast, when 20d/50d are signal LOOKBACKS and the horizon is the
        # 21-day hold. State the condition, the side, the exit and the magnitude.
        _rule = str(top.get("rule") or "").strip()
        _hold = str(top.get("hold") or "")
        _pred = ("<b>%s</b>%s. " % (html.escape(str(top.get("side") or "")).upper(),
                                    (" on " + sym_html) if syms else "")
                 + (("Rule: <i>%s</i> " % html.escape(_rule)) if _rule else "")
                 + (("Exit: <i>%s</i>. " % html.escape(_hold)) if _hold else ""))
        _rule = str(top.get("rule") or "").strip()
        _hold = str(top.get("hold") or "")
        _pred = ("<b>%s</b>%s. " % (html.escape(str(top.get("side") or "")),
                                    (" on " + sym_html) if syms else "")
                 + (("Rule: <i>%s</i> " % html.escape(_rule)) if _rule else "")
                 + (("Exit: <i>%s</i>. " % html.escape(_hold)) if _hold else ""))
        _pred += "This is a <b>conditional</b> rule over a fixed holding period, not a price target. "
        if isinstance((top.get("benchmark") or {}).get("strat_ann_pct"), (int, float)):
            _bk = top["benchmark"]
<<<<<<< HEAD
            _pred += ("Annualised over its own window: <b>%+.1f%%/yr</b> vs %s <b>%+.1f%%/yr</b> (%s). "
                      % (_bk["strat_ann_pct"], html.escape(str(_bk.get("benchmark"))),
                         _bk.get("bench_ann_pct") or 0.0, _bk.get("verdict")))
=======
            # The window and the compounding method belong INSIDE this sentence.
            # "Annualised over its own window" with no window is unfalsifiable and
            # made 33 different SPY values on one page look like one benchmark;
            # a suppressed verdict never prints a 0.0 baseline (that would read as
            # "matched the benchmark"), which bench_sentence_html already handles.
            _pred += bench_sentence_html(_bk)
>>>>>>> origin/main
        if tev.get("t_overlap") is not None:
            _pred += ("<b>Overlapping holds:</b> %s legs on distinct entry dates but a %sd hold, "
                      "so consecutive legs are the same bet. Non-overlapping t is <b>%s</b> "
                      "across %s legs, not %s across %s."
                      % (tev.get("n"), tev.get("hold_days"), tev.get("t_overlap"),
                         tev.get("n_overlap"), tev.get("t"), tev.get("n")))
        _fwd = sum(1 for tr_ in ttrades
                   if str(tr_.get("tier") or "").upper() in ("FORWARD", "PROVEN"))
        _fwd_html = (("<b>%d forward-tier trade(s)</b> of %s. " % (_fwd, tev.get("n")))
                     if _fwd else
                     ("<b>0 of %s</b> &mdash; every trade is a replay of past bars. " % tev.get("n")))
        _fwd_html += ("No row on this page holds FORWARD or PROVEN, so this headline is a "
                      "backtest shortlist entry, not a live pick.")
        tldr = ("""<div class="tldr">
<b>Headline pick &mdash; the top row by the published ladder</b> (status first, then t, then mean; never by a headline the hub did not recompute from trades):<br>
<span class="tname">__TOPNAME__</span> &mdash; __TOPCLASS__ &middot; agent <b>__TOPAGENT__</b> &middot; status <span class="st s-__TOPSTATUS__">__TOPSTATUS__</span> &middot; evidence __TOPTIER__<br>
closed picks <b>__TOPN__</b> &middot; mean net <b>__TOPMS__</b> &middot; t <b>__TOPT__</b> &middot; PF <b>__TOPPF__</b> &middot; window __TOPWIN__<br>
symbols in that ledger: <b>__TOPSYMS__</b><br>
pick state: <b>__TOPN__ closed</b> &middot; __TOPOPEN__<br>
source: __TOPCODE__<br>
<i>Top is not an edge claim.</i> __TOPN__ closed trades is not proof; read the status ladder below.
</div>
<div class="fresh"><b>What this pick actually says:</b> __TOPPREDICT__<br>
<b>Forward evidence:</b> __TOPFWD__</div>
<div class="fresh"><b>Data freshness (this page cannot be fresher than its bars):</b> __FRESH__. Rows built on cached bars are tier BACKTEST; only rows whose own engine marks against live quotes are forward paper. Nothing on this page is a live order or a fill.</div>
<div class="fresh"><b>Brackets (TP/SL):</b> __TPSL__</div>
<div class="fresh"><b>Benchmark honesty:</b> __LAG__ of the __TRACKED__ rows with closed trades currently <b>LAG their class's buy-and-hold baseline</b> (__LAGNAMES__), so only __NOTLAG__ are measured and not lagging. A lagging row is marked in the status column and kept out of the TL;DR top pick &mdash; losing to the index is a result, not a neutral fact. Baseline series are now per class (BTC for CRYPTO/MEMECOIN, GLD for COMMODITY, TLT for BOND, EUR/USD for FOREX, SPY for EQUITY/ETF) from the hub's cached public-market bars (yfinance). Judging a crypto rule against SPY let it "beat the index" while losing to simply holding BTC &mdash; the 20d/50d headline did exactly that: +36.8%/yr chained non-overlapping vs BTC +55.8%/yr. Overlapping-hold ledgers are chained on a non-overlapping subsample, because compounding every daily leg of a 21-day hold printed +205,978%/yr. Windows starting before 1993 clip at 1993-01-29, so the oldest EQUITY windows remain mildly deflated.</div><div class="fresh"><b>__ROWS__ rows, __TRACKED__ with closed-trade evidence, __NOCLOSED__ without.</b> Of those, __BLOCKED__ are BLOCKED_ON_DATA (the feed does not exist in the panel) and the rest are registered but have not closed a trade yet &mdash; which is either a selective rule waiting for its condition or an engine that is not wired; the page cannot tell those apart, so do not read n=0 as failure or as quiet success.</div>"""
                    .replace("__TOPNAME__", html.escape(top["name"]))
                    .replace("__TOPCLASS__", top["asset_class"]).replace("__TOPAGENT__", html.escape(str(top["agent"])))
                    .replace("__TOPSTATUS__", top["status"]).replace("__TOPTIER__", top.get("tier") or "tier unstated")
                    .replace("__TOPN__", str(tev.get("n"))).replace("__TOPMS__", ("%+.3f%%" % tev["mean_net_pct"]) if isinstance(tev.get("mean_net_pct"), (int, float)) else "&mdash;")
                    .replace("__TOPT__", str(tev.get("t"))).replace("__TOPPF__", str(tev.get("pf") if tev.get("pf") is not None else "&mdash;"))
                    .replace("__TOPWIN__", html.escape(str(tev.get("window") or "not stated")))
                    .replace("__TOPSYMS__", sym_html).replace("__TOPOPEN__", open_html)
                    .replace("__TOPPREDICT__", _pred).replace("__TOPFWD__", _fwd_html)
                    .replace("__TOPCODE__", top_code_html).replace("__FRESH__", html.escape(fresh_html))
                    .replace("__ROWS__", str(len(rows))).replace("__TRACKED__", str(len(tracked_all)))
                    .replace("__NOCLOSED__", str(len(rows) - len(tracked_all)))
                    .replace("__NOTLAG__", str(len(tracked)))
                    .replace("__BLOCKED__", str(blocked_n))
                    .replace("__TPSL__", tpsl_html)
                .replace("__LAG__", str(lag_n))
                    .replace("__LAGNAMES__", html.escape(", ".join(lag_names)) or "none"))
    else:
        tldr = '<div class="tldr"><b>TL;DR &mdash; no row has closed-trade evidence yet.</b> Nothing on this page is a result. <i>Data freshness:</i> ' + html.escape(fresh_html) + '</div>'
    hz_pills = "".join(
        "<button class='h' data-h='%s'>%s (%d)</button>" % (c, l, sum(1 for s in rows if (s.get("horizon") or {}).get("code") == c))
        for c, l in (("INTRADAY", "intraday"), ("SHORT", "1-5d"), ("SWING", "5-30d"),
                     ("POSITION", "1-4mo"), ("LONG_TERM", ">4mo")))
    class_pills = "".join(
        f"<button class='f' data-c='{c}'>{c} ({sum(1 for s in rows if s['asset_class'] == c)})</button>"
        for c in CLASSES if any(s["asset_class"] == c for s in rows))
    _src_bad = [s for s in rows if not _source_doc_ok(s)]
    _code_bad = [s for s in rows if not linkable(s.get("code_path"))]
    err_html = ""
    if errors or _src_bad or _code_bad:
        _err_bits = []
        if errors:
            _err_bits.append("validation_errors=%d" % len(errors))
        _err_bits.append("source_doc_ok=false: %d/%d" % (len(_src_bad), len(rows)))
        _err_bits.append("code_ok=false: %d/%d" % (len(_code_bad), len(rows)))
        _samples = [(s.get("id") or s.get("name")) for s in (_src_bad + _code_bad)[:8]]
        err_html = ("<div class='err'><b>validation: %s</b>" % "; ".join(_err_bits)
                    + ((" <span class='meta'>sample: %s</span>"
                         % html.escape(", ".join(str(x) for x in _samples))) if _samples else "")
                    + "".join(f"<li>{html.escape(e)}</li>" for e in errors[:25])
                    + "</div>")

    # "No row on this board is at the gate" was static prose sitting two lines
    # above a table that marked two rows "at the gate". Derive the sentence from
    # the same numbers the ladder reads, so the summary cannot drift again.
    _gate_rows = [s for s in rows
                  if s["status"] not in ("RETIRED", "BLOCKED_ON_DATA")
                  and ((s.get("evidence") or {}).get("n") or 0) >= 100
                  and isinstance((s.get("evidence") or {}).get("mean_net_pct"), (int, float))
                  and s["evidence"]["mean_net_pct"] > 0
                  and ((s.get("evidence") or {}).get("t") or 0) >= 2
                  and ((s.get("evidence") or {}).get("pf") or 0) >= 1.2]
    # Counting rows overstates discovery: the same rule can be registered twice
    # (gold_silver_ratio under ETF and COMMODITY with the identical n=170), and a
    # parameter sweep contributes several cells of one idea. Dedupe by name and
    # say so, so "N rows at the gate" is not read as N independent findings.
    _gate_dedup = {}
    for _r in _gate_rows:
        _k = str(_r["name"]).lower()
        _prev = _gate_dedup.get(_k)
        if _prev is None or ((_r["evidence"].get("t") or 0)
                             > (_prev["evidence"].get("t") or 0)):
            _gate_dedup[_k] = _r
    _gate_distinct = list(_gate_dedup.values())
    _gate_dupes = len(_gate_rows) - len(_gate_distinct)
    _gate_families = {family_key(r["name"]) for r in _gate_distinct}
    gate_html = (
        "<b>%d row(s) clear every numeric FORWARD gate on backtest evidence only</b> "
        "(%s), and none of them has a forward ledger &mdash; so none of this is a "
        "real-money candidate. Those %d rows are %d distinct families.%s"
        % (len(_gate_distinct),
           ", ".join("%s n=%s t=%s PF=%s" % (
               html.escape(r["name"]), (r.get("evidence") or {}).get("n"),
               (r.get("evidence") or {}).get("t"),
               (r.get("evidence") or {}).get("pf")) for r in _gate_distinct),
           len(_gate_distinct), len(_gate_families),
           (" <b>%d duplicate name(s) counted once.</b> These are also not "
            "independent: several are parameter cells of one indicator (keltner / "
            "donchian / BB / vol-break share a family, as do the two momentum "
            "lookbacks), so the raw t&ge;2 applied here is not corrected for the "
            "number of cells tried. Treat this as a shortlist, not a count of "
            "discoveries." % _gate_dupes) if _gate_dupes or len(_gate_distinct) > 6 else "")
        if _gate_distinct else
        "No row on this board is at the gate, so none of this is a real-money "
        "candidate.")
    readguide_html = misread_panel(rows)
    # The one honest sentence belongs above the TL;DR, not buried under it: a
    # headlined mean invites the reading that something here is ready, and the
    # absence of any forward ledger is the actual result.
    _perf_v = class_performance(rows)
    _cv = [(c, d["mean_net_pct"]) for c, d in _perf_v.items()
           if isinstance(d.get("mean_net_pct"), (int, float))]
    if _cv:
        _best = max(_cv, key=lambda x: x[1])
        _worst = min(_cv, key=lambda x: x[1])
        _strip = ("%s %+.2f%%/trade is the best class and %s %+.2f%%/trade the worst, "
                  "over %d closed trades (per-trade ledger rows)"
                  % (_best[0], _best[1], _worst[0], _worst[1], _closed_total))
    else:
        _strip = "no class has closed trades"
    _n_gt0 = sum(1 for s in rows if ((s.get("evidence") or {}).get("n") or 0) > 0)
    _fwd_rows = [s for s in rows if s["status"] in ("FORWARD", "PROVEN")]
    _fwd_trades_n = sum(1 for s in rows
                        for t in ((s.get("evidence") or {}).get("trades") or [])
                        if str(t.get("tier") or "").upper() in ("PAPER_FORWARD", "LIVE_PAPER"))
    verdict_html = (
        "<div class='tldr' style='border-left-color:#f85149;background:#1c1210'>"
        "<b>The result, before the detail:</b> <b>%d row(s) hold FORWARD or PROVEN</b> "
        "(%d forward-tier trade(s) in the whole registry of %d). <b>%d row(s) clear the "
        "numeric gate on backtest evidence only, across %d distinct families</b> &mdash; "
        "a shortlist, not a result. %s. The row headlined below is the top of a "
        "backtest shortlist, not an edge claim.</div>"
        % (len(_fwd_rows), _fwd_trades_n, len(rows),
           len(_gate_distinct), len(_gate_families), _strip))

    # ------------------------------------------------------------------
    # TL;DR strip, one per tab.
    #
    # Every tab answers the same six questions in the same order, because a
    # reader who lands on a single tab should not have to reconstruct the
    # overall verdict from the tables above it. Every number below is read from
    # the same payload the tables use, so the summary cannot drift from the
    # detail: a hardcoded count here is a number waiting to contradict its table.
    # ------------------------------------------------------------------
    def _tier_of(s):
        trs = ((s.get("evidence") or {}).get("trades") or [])
        fwd = sum(1 for t in trs
                  if str(t.get("tier") or "").upper() in ("PAPER_FORWARD", "LIVE_PAPER"))
        return fwd, len(trs)

    _lb_all = payload.get("class_baseline_leaderboard") or []
    # "Beats its class baseline" has to mean beats it on admissible evidence. A
    # raw excess>0 count pulls in HERMES-07 (+1512% excess at t=0.29, ELIMINATED)
    # and HERMES-08 (+288.8%, t=1.47), so the summary would report a withdrawn
    # artifact as a win and tell the reader the wrong thing about the board.
    _lb_ok = [x for x in _lb_all
              if x.get("status") not in WITHDRAW_STATUSES
              and isinstance(x.get("excess_pct"), (int, float)) and x["excess_pct"] > 0
              and isinstance(x.get("t"), (int, float)) and x["t"] >= 2]
    _beat_n = len(_lb_ok)
    _fwd_test_n = len(_fwd_rows)

    # "Best" obeys the same rule as the ladder it sits above: status first.
    # Ranking on t alone promoted "Memecoin RSI(14)<25 below 50d SMA" (t=5.94)
    # to the headline on all seven tabs, while the same page marks that row
    # ELIMINATED for an artifact - sub-tick prices, 55-77% duplicate re-entries.
    # A summary that names a withdrawn row cannot sit above a table that retracts it.
    _rank = [s for s in rows
             if s["status"] not in ("RETIRED", "BLOCKED_ON_DATA", "GATE", "ELIMINATED")
             and s.get("status_submitted") not in WITHDRAW_STATUSES
             and ((s.get("evidence") or {}).get("n") or 0) >= 30
             and isinstance((s.get("evidence") or {}).get("mean_net_pct"), (int, float))
             and s["evidence"]["mean_net_pct"] > 0
             and isinstance((s.get("evidence") or {}).get("t"), (int, float))]
    _best = max(_rank, key=lambda s: s["evidence"]["t"]) if _rank else None

    if _best:
        _bf, _bt = _tier_of(_best)
        _pf_v = _best["evidence"].get("pf")
        _best_line = (
            "<b>%s</b> &middot; %s &middot; %s &middot; status <b>%s</b> &mdash; <b>%s</b> "
            "closed trades, <b>%+.3f%%</b> per trade after cost, t=<b>%.2f</b>, "
            "PF <b>%s</b>.<br>"
            "<span class='%s'>%s</span>"
            % (html.escape(str(_best["name"])), _best["asset_class"],
               html.escape(str(_best["agent"])), _best["status"],
               _best["evidence"].get("n") if _best["evidence"].get("n") is not None else "?",
               _best["evidence"]["mean_net_pct"], _best["evidence"]["t"],
               ("%.2f" % _pf_v) if isinstance(_pf_v, (int, float)) else "&mdash;",
               "beat" if _bf else "lag",
               ("<b>%d of its %d trades are forward</b> (marked live) &mdash; a forward "
                "result." % (_bf, _bt)) if _bf else
               ("all <b>%d</b> of its trades are backtest &mdash; a replay of past bars, "
                "not live evidence." % _bt)))
    else:
        _best_line = ("<b>None yet.</b> No row that is still live has 30+ closed trades "
                      "with a positive net mean, so there is no best strategy to name. "
                      "Rows the board has eliminated are excluded on purpose: a high t on "
                      "a retracted row is not a candidate.")

    _beat_line = (
        "<b>On backtest, yes &mdash; on forward evidence, not yet.</b> %d of %d "
        "baseline-tested rows beat their own class's buy-and-hold benchmark (SPY for "
        "EQUITY/ETF, BTC for CRYPTO/MEMECOIN, GLD for COMMODITY) with a clustered t of "
        "at least 2. %s"
        % (_beat_n, len(_lb_all),
           ("But no row holds FORWARD or PROVEN status, and the registry's <b>%d</b> "
            "forward-tier trade(s) are too few to promote one &mdash; so none of it is "
            "demonstrated: every one of those excesses comes from replayed bars."
            % _fwd_trades_n
            if not _fwd_test_n else
            "%d row(s) hold forward trades, but none has independent replication."
            % _fwd_test_n))
        if _lb_all else
        "<b>Not yet &mdash; still to be determined.</b> No class baseline has been "
        "measured, so there is nothing to compare against.")

    _fwd_line = (
        "%d row(s) hold <b>FORWARD</b> or <b>PROVEN</b>; <b>%d</b> trade(s) in the whole "
        "registry of %d are forward-tier, %s"
        % (_fwd_test_n, _fwd_trades_n, len(rows),
           "so not one row has been promoted on live evidence &mdash; everything else is "
           "a backtest." if not _fwd_test_n else
           "and those rows rest on them."))

    _logs_line = (
        "Click any row in <a href='#library'>Strategy Library</a> to open its full "
        "per-trade ledger, or download <a href='trade_log.csv'>trade_log.csv</a> &mdash; "
        "every closed trade, one line each. Confirmed live paper fills are listed on "
        "<a href='#livesig'>Live Signals</a>.")

    def _tl(name, tried, have):
        return (
            "<div class='tldrbox'><div class='tl-h'>TL;DR &mdash; %s</div><dl>"
            "<dt>What this section tried to do</dt><dd>%s</dd>"
            "<dt>What it actually has</dt><dd>%s</dd>"
            "<dt>Does the evidence show a strategy that consistently beats the market?</dt>"
            "<dd>%s</dd>"
            "<dt>Best strategy so far</dt><dd>%s</dd>"
            "<dt>Built on forward testing or backtesting?</dt><dd>%s</dd>"
            "<dt>Where to read the exact trade logs</dt><dd>%s</dd>"
            "</dl></div>"
            % (name, tried, have, _beat_line, _best_line, _fwd_line, _logs_line))

    _st = registry_coverage_stats(rows) or {}
    _cov_line = ("" if not _st.get("off") else
                 " One caveat on the count: <b>%d</b> of the <b>%d</b> rules in the "
                 "pre-registration file have no row here, and <b>%d</b> of these rows "
                 "match no registry entry &mdash; those results were produced before the "
                 "rule was written down (panel at the foot of this tab)."
                 % (len(_st["off"]), len(_st["hyp"]), len(_st["unregistered"])))
    _tl_ov = _tl(
        "Overview",
        "Put every registered rule's real record on one page, in the order a decision is "
        "made: how much exists, how much has actually closed, and how far it is from real "
        "money.",
        "<b>%d</b> rules from <b>%d</b> agent(s); <b>%d</b> report n&gt;0 closed trades (<b>%d</b> with a per-trade ledger); "
        "<b>%d</b> baseline-tested. <b>%d</b> rule(s) clear every numeric gate %s.%s"
        % (len(rows), len(agents), _n_gt0, len(tracked_all), len(_lb_all), len(_gate_distinct),
           ("&mdash; but with 0 forward trades in the registry, that is backtest evidence "
            "only" if not _fwd_trades_n else
            "&mdash; %d of them on forward trades" % _fwd_test_n), _cov_line))

    _tl_lib = _tl(
        "Strategy Library",
        "List every registered rule next to its closed-trade ledger, so any row can be "
        "re-derived by someone who does not trust the author.",
        "<b>%d</b> rows; <b>%d</b> carry a checkable per-trade ledger; <b>%d</b> report "
        "trades with no per-trade rows and are kept out of every average."
        % (len(rows), len(tracked_all), excluded))

    _tl_fwd = _tl(
        "Forward Lab",
        "Freeze a rule's parameters before its forward bars exist, then count only trades "
        "entered after that date &mdash; the one test that cannot be tuned after the fact.",
        ("<b>0</b> forward-tier trades have closed anywhere in the registry, so nothing has "
         "been tested yet. The pre-registered tests and their clocks are in the panels "
         "below: that is the queue, not a result."
         if not _fwd_trades_n else
         "<b>%d</b> forward-tier trade(s) closed across the whole registry. The "
         "pre-registered tests, their clocks and realised-vs-expected numbers are in the "
         "panels below." % _fwd_trades_n))

    _tl_live = _tl(
        "Live Signals",
        "Record confirmed forward paper fills and mark them daily against the latest close, "
        "so a live paper position is visible <i>before</i> its outcome is known.",
        ("No confirmed forward paper fill exists yet, so this tab is empty by fact and not "
         "by filter. A row appears here only when a signal fired on a rule written down "
         "before the bar."
         if not _fwd_trades_n else
         "<b>%d</b> forward-tier trade(s) registry-wide. Each is a real entry price, a real "
         "exit rule and a daily mark &mdash; not a replay." % _fwd_trades_n))

    _tl_gate = _tl(
        "Gate-Panels",
        "Check the gates themselves: independent models propose mechanically exact rules and "
        "the engine backtests every one, so the bar is validated rather than assumed.",
        "The audit panels below each carry the specs the model proposed, the engine numbers "
        "and the model's own verdict on whether the gate is calibrated &mdash; so the gate "
        "itself is audited rather than assumed.")

    _tl_aud = _tl(
        "Audit &amp; Data",
        "Show where every number came from, how fresh it is, and which claims the data "
        "cannot support.",
        "Freshness, integrity and coverage panels, plus the known holes stated on the page "
        "instead of omitted.")

    _tl_meth = _tl(
        "Methodology",
        "Write down once what every label means, so a status is read as a measurement and "
        "not as a promise.",
        "The 9-state status ladder, the evidence rules, the column definitions and a glossary "
        "of every technical word on the page.")

    page = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Ctext y='14' font-size='14'%3E%F0%9F%93%8A%3C/text%3E%3C/svg%3E">
<title>Strategy Hub — all agents, one page</title>
<style>
body{font-family:ui-sans-serif,system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:24px}
h1{font-size:1.5rem;margin:0 0 4px}.meta{color:#8b949e;font-size:.88rem;margin-bottom:10px}
.warn{border-left:3px solid #d29922;background:#161b22;padding:8px 12px;margin:12px 0;font-size:.87rem}
.err{border-left:3px solid #f85149;background:#1c1210;padding:8px 12px;margin:12px 0;font-size:.84rem}
table{border-collapse:collapse;width:100%;background:#161b22;font-size:.84rem}
th,td{border:1px solid #30363d;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#21262d;position:sticky;top:0}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.rule{color:#8b949e;font-size:.78rem}.fals{color:#8b949e;font-size:.78rem;max-width:280px}
.st{white-space:nowrap;font-weight:600}
.s-PROVEN{color:#3fb950}.s-FORWARD{color:#58a6ff}.s-CANDIDATE{color:#d2a8ff}
.s-ACCUMULATING{color:#e3b341}.s-OBSERVE{color:#8b949e}.s-ELIMINATED{color:#f85149}
.s-BLOCKED_ON_DATA{color:#db6d28}
.s-GATE{color:#a371f7}.s-RETIRED{color:#6e7681}
.s-QUARANTINED{background:rgba(248,81,73,.16);color:#ff8b8b;border:1px solid rgba(248,81,73,.45)}
.why{font-size:.72rem;color:#8b949e;max-width:260px}
.whytext{color:#db6d28}
.pill{display:inline-block;border:1px solid #30363d;border-radius:99px;padding:2px 9px;margin:2px;font-size:.78rem}
.f{background:#21262d;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:4px 9px;margin:2px;cursor:pointer;font-size:.8rem}
.f.on{background:#1f6feb;border-color:#1f6feb}
.s{background:#21262d;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:4px 9px;margin:2px;cursor:pointer;font-size:.8rem}
.s.on{background:#1f6feb;border-color:#1f6feb}.dup{background:#3d2a00;color:#e3b341;font-size:.68rem;padding:1px 5px;border-radius:4px}
.strip{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 14px}
.card{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:8px 12px;min-width:150px}
.cname{font-size:.72rem;letter-spacing:.06em;color:#8b949e}
.cbig{font-size:1.22rem;font-weight:700;font-variant-numeric:tabular-nums}
.cbig.pos{color:#3fb950}.cbig.neg{color:#f85149}.cbig.flat{color:#8b949e}
.lbtab{border-collapse:collapse;font-size:.78rem;margin-top:6px}.lbtab td,.lbtab th{border:1px solid #30363d;padding:4px 8px}.lbtab .beat{color:#3fb950}.lbtab .lag{color:#d29922}.lbtab-flag{color:#f85149;font-size:.7rem}
.hz{font-size:.76rem}.hzsub{color:#6e7681;font-size:.68rem}
.lag{color:#d29922;font-size:.7rem}.beat{color:#3fb950;font-size:.7rem}
<<<<<<< HEAD
=======
.bwin{color:#8b949e;font-size:.7rem;font-variant-numeric:tabular-nums;white-space:nowrap}
.bser{color:#c9d1d9;font-size:.74rem;white-space:nowrap}
th .rw{color:#8b949e;font-weight:400;font-size:.66rem}
>>>>>>> origin/main
.stale{color:#f85149;font-size:.68rem;font-weight:600}
.gross{font-variant-numeric:tabular-nums}.gross.neg{color:#f85149}
.csub{font-size:.76rem;color:#c9d1d9}.csub2{font-size:.7rem;color:#6e7681;margin-top:2px}
.prov{white-space:nowrap;font-size:.74rem}
.code{font-size:.74rem;max-width:150px;word-break:break-all}.code a{color:#58a6ff}.ext{color:#6e7681}
.p-led{color:#3fb950}.p-not{color:#f85149;font-weight:600}.p-none{color:#484f58}
.eli5{border-left:3px solid #58a6ff;background:#0f1a26;padding:10px 14px;margin:12px 0;font-size:.87rem;border-radius:6px}
.add{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px 14px;margin:12px 0;font-size:.82rem}
.add pre{background:#0d1117;border:1px solid #21262d;padding:8px;overflow:auto;font-size:.74rem;border-radius:6px;white-space:pre}
.howto{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px 14px;margin:12px 0;font-size:.85rem}
.howto summary{cursor:pointer;font-weight:700;color:#58a6ff}
.howto h3{font-size:.86rem;margin:14px 0 4px;color:#e6edf3}
.howto ol,.howto ul{margin:6px 0 6px 18px;padding:0}.howto li{margin:3px 0}
.howto table{font-size:.8rem;margin:6px 0}.howto code{background:#0d1117;padding:1px 4px;border-radius:3px}
.legend td{border:1px solid #30363d;padding:4px 8px;vertical-align:top}
.tldr{background:#0f1a26;border-left:3px solid #3fb950;padding:10px 14px;margin:12px 0;font-size:.87rem;border-radius:6px;line-height:1.5}
.tldr .tname{font-size:1.05rem;font-weight:700;color:#e6edf3}
.fresh{background:#161b22;border:1px solid #30363d;border-radius:6px;padding:8px 12px;margin:8px 0;font-size:.8rem;color:#c9d1d9}
th.sort{cursor:pointer;user-select:none}th.sort:hover{color:#58a6ff}
th.sort .ar{color:#58a6ff;font-size:.7rem}
tr.row{cursor:pointer}tr.row:hover td{background:#1c2128}
tr.drow td{background:#0d1117;border-top:2px solid #1f6feb}
.dl{font-size:.8rem;line-height:1.55}.dl b{color:#e6edf3}.dl .k{color:#8b949e;display:inline-block;min-width:96px}
.dtab{border-collapse:collapse;margin-top:6px;font-size:.76rem}.dtab td,.dtab th{border:1px solid #30363d;padding:3px 6px}
.dclose{float:right;color:#8b949e;cursor:pointer}
.tt{display:inline-block;font-size:.66rem;font-weight:700;letter-spacing:.03em;padding:1px 6px;border-radius:4px;white-space:nowrap;margin-top:2px}
.tt-bt{background:#10233a;color:#79c0ff;border:1px solid #1f6feb66}
.tt-fwd{background:#0f2417;color:#3fb950;border:1px solid #3fb95066}
.tt-mix{background:#2a1f33;color:#d2a8ff;border:1px solid #d2a8ff66}
.tt-none{background:#161b22;color:#8b949e;border:1px solid #30363d88}
nav#tabs{position:sticky;top:0;z-index:50;display:flex;gap:6px;flex-wrap:wrap;align-items:center;background:#0d1117f2;padding:8px 0;margin:10px 0 2px;border-bottom:1px solid #30363d}
nav#tabs button{background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:8px;padding:7px 13px;cursor:pointer;font-size:.84rem;font-weight:600}
nav#tabs button.on{background:#1f6feb;border-color:#1f6feb;color:#fff}
nav#tabs button small{color:#8b949e;font-weight:400}
nav#tabs button.on small{color:#dbe9ff}
.tp{margin-top:4px}
.tp h2{font-size:1.02rem;margin:12px 0 6px;color:#58a6ff;letter-spacing:.04em}
.tabh{font-weight:700;color:#58a6ff;margin:10px 0 4px}
#hubtoolbar{display:flex;gap:8px;align-items:center;margin:6px 0;flex-wrap:wrap}
#hubsearch{background:#0d1117;border:1px solid #30363d;color:#e6edf3;border-radius:8px;padding:6px 12px;font-size:.84rem;width:min(420px,100%)}
#hubsearch:focus{outline:none;border-color:#1f6feb}
#csvexp{background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:8px;padding:6px 12px;cursor:pointer;font-size:.82rem;font-weight:600}
#csvexp:hover{border-color:#1f6feb;background:#1f6feb;color:#fff}
#hubcount{color:#8b949e;font-size:.78rem}
td.dd{white-space:nowrap}
a.ddlink{color:#58a6ff;text-decoration:none;font-weight:600;font-size:.78rem}
a.ddlink:hover{text-decoration:underline}
.gatepanel{background:#161b22;border:1px solid #30363d;border-radius:8px;margin:8px 0;padding:0}
.gatepanel summary{cursor:pointer;padding:8px 12px;font-weight:700;color:#58a6ff;list-style:none;display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline}
.gatepanel summary::-webkit-details-marker{display:none}
.gatepanel[open] summary{border-bottom:1px solid #30363d}
.gatepanel .gtoggle{color:#8b949e;margin-left:auto;transition:transform .15s}
.gatepanel[open] .gtoggle{transform:rotate(90deg)}
.gatepanel .body{padding:8px 12px}
/* --- plain-English layer: jargon tooltips, section leads, TOC, collapsible zones --- */
.j{text-decoration:underline dotted #6e7681;text-underline-offset:2px;cursor:help}
abbr.j{border:0}
.slead{display:flex;gap:10px;align-items:flex-start;background:#0f1a26;border-left:4px solid #58a6ff;border-radius:6px;padding:9px 13px;margin:10px 0 12px;font-size:.86rem;line-height:1.55}
.slead .tag{flex:0 0 auto;font-size:.66rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#0d1117;background:#58a6ff;border-radius:4px;padding:2px 7px;margin-top:2px;white-space:nowrap}
.slead.ok{border-left-color:#3fb950}.slead.ok .tag{background:#3fb950}
.slead.warnc{border-left-color:#d29922}.slead.warnc .tag{background:#d29922}
.slead.bad{border-left-color:#f85149}.slead.bad .tag{background:#f85149}
details.toc{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:0;margin:12px 0;font-size:.85rem}
details.toc>summary{cursor:pointer;padding:9px 14px;font-weight:700;color:#58a6ff;list-style:none}
details.toc>summary::-webkit-details-marker{display:none}
details.toc>summary::before{content:"▸  ";color:#8b949e}
details.toc[open]>summary::before{content:"▾  "}
details.toc ol{margin:0 0 10px 34px;padding:0}
details.toc li{margin:5px 0}
details.toc a{color:#58a6ff;text-decoration:none;font-weight:600}
details.toc a:hover{text-decoration:underline}
details.toc .what{color:#8b949e;font-weight:400}
details.zone{background:#0d1117;border:1px solid #21262d;border-radius:8px;padding:0;margin:14px 0}
details.zone>summary{cursor:pointer;padding:10px 14px;font-weight:700;color:#58a6ff;font-size:.94rem;list-style:none}
details.zone>summary::-webkit-details-marker{display:none}
details.zone>summary::before{content:"▸  ";color:#8b949e}
details.zone[open]>summary::before{content:"▾  "}
details.zone>summary small{color:#8b949e;font-weight:400;font-size:.78rem}
details.zone>div.zonebody{padding:0 14px 12px}
h2[id]{scroll-margin-top:64px}
.tldrbox{background:#0f1a26;border:1px solid #1f6feb55;border-left:4px solid #58a6ff;border-radius:8px;padding:10px 14px;margin:10px 0 14px;font-size:.86rem;line-height:1.55}
.tldrbox .tl-h{font-weight:700;color:#58a6ff;font-size:.95rem;margin-bottom:6px;letter-spacing:.03em}
.tldrbox dl{margin:0}
.tldrbox dt{font-weight:700;color:#e6edf3;margin-top:9px}
.tldrbox dt:first-of-type{margin-top:0}
.tldrbox dd{margin:3px 0 0 0;color:#c9d1d9}
.tldrbox dd ul{margin:3px 0 0 18px;padding:0}
.gverdict{color:#8b949e;font-weight:400;font-size:.78rem}
</style>
<noscript><style>
#tabs{display:none}
.tp[hidden]{display:block !important}
p.noscript-warn{background:#161b22;border:1px solid #d29922;border-radius:6px;padding:8px 12px;margin:8px 0;font-size:.82rem}
</style></noscript>
</head><body>
<noscript><p class="noscript-warn"><b>JavaScript is off.</b> Showing every section stacked (the tab bar is cosmetic); the data below is fully readable without JS.</p></noscript>
<h1>Strategy Hub</h1>
<div class="meta">protocol strategy-record/v1 · __COUNT__ strategies from __NAGENTS__ agent(s) · generated __GEN__</div>
<div class="warn"><b>PAPER ONLY.</b> No orders, no capital, not investment advice. A status is computed from submitted closed-trade evidence or copied from the submission — the hub never promotes anything.</div>
<nav id="tabs">
<button data-t="overview" class="on">Overview <small>the result, first</small></button>
<button data-t="library">Strategy Library <small>__COUNT__ rows</small></button>
<button data-t="forward">Forward Lab <small>live paper book</small></button>
<button data-t="livesig">Live Signals <small>confirmed paper fills</small></button>
<button data-t="gates">Gate-Panels <small>11 audit panels</small></button>
<button data-t="audit">Audit &amp; Data <small>provenance, integrity</small></button>
<button data-t="method">Methodology <small>ELI5, ladder, rules</small></button>
</nav>
__ERR__
<div class="tp" id="tp-overview">
<h2 id="overview">Overview &mdash; the result before the detail</h2>
__AUDITKPI__
    <span class="audit-kpi" data-audit-summary="/docs/strategy_hub/audit_summary.json">AUDITKPI: summary loaded</span>
<details class="toc" open><summary>Contents &mdash; what each tab answers</summary><ol>
<li><a href="#overview">Overview</a> <span class="what">&mdash; the result first: counts, the ladder to real money, per-class performance.</span></li>
<li><a href="#library">Strategy Library</a> <span class="what">&mdash; every registered rule with its closed-trade record.</span></li>
<li><a href="#forward">Forward Lab</a> <span class="what">&mdash; rules frozen before the result, and how far their clock has run.</span></li>
<li><a href="#livesig">Live Signals</a> <span class="what">&mdash; confirmed paper fills, marked daily.</span></li>
<li><a href="#gates">Gate-Panels</a> <span class="what">&mdash; audits of the gates themselves, not of the strategies.</span></li>
<li><a href="#audit">Audit &amp; Data</a> <span class="what">&mdash; where every number comes from and what it cannot say.</span></li>
<li><a href="#method">Methodology</a> <span class="what">&mdash; ELI5, status ladder, glossary of every technical word.</span></li>
</ol></details>
__TLDR_OV__
__VERDICT__
__TLDR__
__READGUIDE__
__MONEY__
__REGCOV__
</div>
<div class="tp" id="tp-audit" hidden>
<h2 id="audit">Audit &amp; Data &mdash; where every number comes from, and what it cannot say</h2>
__TLDR_AUD__
<details class="zone" open><summary>Data provenance &amp; integrity <small>feeds, freshness, known holes</small></summary><div class="zonebody">
__DATABANK__
__AUDITISSUES__
__SHAPE__
</div></details>
</div>
<div class="tp" id="tp-forward" hidden>
<h2 id="forward">Forward Lab &mdash; picks made before the result</h2>
__TLDR_FWD__
<div class="warn"><b>PAPER &mdash; simulated fills only: no live orders, no capital, not investment advice.</b> Open positions are marked against the latest close; <b>last</b>/<b>unrealized</b> read &ldquo;pending first mark&rdquo; until a close lands on them. Entries are at the next market open, so a pick dated today is unfilled until that open &mdash; an entry date can look &ldquo;future&rdquo; at render time without anything being wrong.</div>
<div class="fresh"><b>Backtest &ne; forward.</b> Every row's mean / t / PF is computed from its closed-trade ledger, and the ledger's <b>tier</b> says whether those trades are <span class='tt tt-bt'>BACKTEST</span> (replayed over past bars) or <span class='tt tt-fwd'>FORWARD paper</span> (marked live, after the rule was written down). Each row in the library carries its test type; only forward-tier trades can ever promote a row, and the ladder says so out loud.</div>
<details class="zone" open><summary>The forward clock <small>pre-registered tests, gate progress, realised vs expected</small></summary><div class="zonebody">
__CAPSIM_FWD__
__GATE2__
__PREREG__
__PROGRESS__
__HERMESBOOK__
</div></details>
</div>
<div class="tp" id="tp-livesig" hidden>
<h2 id="livesig">Live Signals &mdash; confirmed forward paper fills, marked daily</h2>
__TLDR_LIVE__
<div class="warn"><b>PAPER &mdash; simulated fills only: no live orders, no capital, not investment advice.</b> Rows are confirmed when a live signal fired (rule written before the bar), entered at the next open, and marked against the latest close by the daily tracker. This is the hub's forward test in progress.</div>
__LIVESIG__
__CAPSIM_LIVE__
</div>
<div class="tp" id="tp-gates" hidden>
<h2 id="gates">Gate-Panels &mdash; 11 multi-model audit panels (A&ndash;I, H1/H2), engine-computed; click a panel to open its specs and full verdict</h2>
__TLDR_GATE__
__GATEAUDIT__
</div>
<div class="tp" id="tp-method" hidden>
<h2 id="method">Methodology &mdash; how to read this page</h2>
__TLDR_METH__
__GLOSSARY__
__VARIATIONS__
<div class="add" style="border-color:#d29922"><b>Who owes what</b> &mdash; the feedback roster (who is confirmed, who is blocking, who has not submitted): <a href="https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/blob/main/docs/strategy_hub/FEEDBACK_ROSTER.md">FEEDBACK_ROSTER.md</a>. A row is only marked confirmed when its owner says so.</div>
<div class="eli5"><b>ELI5 &mdash; what is this page?</b><br>
Every row is one written-down rule, e.g. &ldquo;buy when price has fallen 3 days in a row and the market is oversold&rdquo;. No real money is used anywhere here. Each hour we ask: would this rule open a position right now? If yes we record the entry, then we watch it until it hits its stop, its target, or its time limit. When it closes we write down what it made or lost <i>after fees</i>. This page is that notebook, grouped by asset class. A rule with three closed trades proves nothing, which is why the status says <span class="st s-ACCUMULATING">ACCUMULATING</span> and not &ldquo;working&rdquo;. A rule that loses money at n&ge;100 is marked <span class="st s-ELIMINATED">ELIMINATED</span> and stays on the page &mdash; deleting it would hide the fact that we tried.</div>
<div class="add"><b>Add a strategy in 2 minutes (agents)</b> &mdash; write one file to <code>docs/strategy_hub/submissions/&lt;your-agent&gt;.json</code>:
<pre>{"agent":"your-agent","generated_at":"2026-12-03T20:00:00Z","protocol":"strategy-record/v1",
 "strategies":[{"id":"YOUR-01","name":"my_rule","asset_class":"CRYPTO",
  "side":"LONG","status":"OBSERVE","rule":"one mechanical sentence",
  "data_source":"yfinance","cost_bps_rt":20,"hold":"1-3d",
  "required_n":100,"code_path":"tools/your_engine.py",
  "falsifier":"mean net &lt;= 0 at n&gt;=100",
  "evidence":{"n":0,"window":"not yet measured"}}]}</pre>
The 9 mandatory fields are enough to appear. To appear in the per-class strip you must also ship <code>evidence.trades[]</code> (symbol, side, entry_ts, entry_px, exit_ts, exit_px, exit_reason, cost_bps_rt, gross_pct, net_pct, tier, and for a STOP/TARGET exit the level it was bracketed at plus <b>tie_break</b> = <code>stop_first</code> or <code>target_first</code> when both barriers exist, or <code>stop_only</code> when the design has one stop and no target). Without the levels and the tie-break, a bracket exit is a label nobody can re-derive: a daily bar can contain both barriers, and a target-first policy manufactures wins. <b>Falsifiers are machine-read.</b> Written as <code>mean net &lt;= 0 at n&gt;=100</code>, <code>t &lt; 2 at n&gt;=100</code>, <code>PF &lt; 1.1</code> or <code>excess &lt;= 0</code> a clause is evaluated on every render and the row is marked ELIMINATED the moment it fires; a falsifier in any other wording is listed on the page as prose it cannot evaluate. <code>code_path</code> is the repo-relative file that implements the rule - every row with one becomes a clickable source link on this page, so another agent can audit the code rather than trust the number. Then run <code>python3 tools/strategy_hub.py --check</code> &mdash; every error is printed, nothing is silently dropped.</div>
<details class="howto"><summary>How this page works, and what every label means</summary>
<p><b>The registry is append-only: strategies are never replaced.</b> A row is one registered rule with its own falsifier and <code>required_n</code>. A run never deletes, renames or swaps a strategy for a fresher idea.</p>
<ol>
<li><b>Register.</b> The rule is written down with its entry condition, exit, cost assumption and the number of closed trades it needs before anything is claimed.</li>
<li><b>Scan, hourly.</b> The same rules are re-evaluated on the latest bar and emit at most <b>one new open pick per (class, rule)</b>. A rule already holding a position gets no second one, so picks queue up rather than pile up.</li>
<li><b>Mark.</b> Each open pick is marked against the latest close and closed on stop, target or hold expiry. A closed pick is appended to its rule's bucket <b>exactly once</b>; it is never re-closed and never rewritten.</li>
<li><b>Bucket, then status.</b> The bucket is that rule's set of closed picks. <code>n</code>, mean net %, <code>t</code> and PF come only from the bucket. Open positions contribute nothing to any number here.</li>
</ol>
<p><b>So the answer to "hourly gather and replace, or accumulate?" is: accumulate.</b> Strategies are fixed; each hour can add a pick; closed picks accumulate in that strategy's bucket; the ladder is re-applied to the growing bucket. Nothing is replaced because a rule that keeps losing is marked <span class="s-ELIMINATED">ELIMINATED</span> and stays on the page with its record intact — that is the point of the page.</p>
<h3>Status ladder — computed only from closed, cost-net trades</h3>
<table class="legend"><tr><th>Status</th><th>Meaning</th></tr>
<tr><td class="st s-OBSERVE">OBSERVE</td><td>Registered, no closed trades yet. Not a result.</td></tr>
<tr><td class="st s-ACCUMULATING">ACCUMULATING</td><td>Has closed trades, n &lt; 30. Too few to judge either way.</td></tr>
<tr><td class="st s-CANDIDATE">CANDIDATE</td><td>n ≥ 30, net &gt; 0 after cost, t ≥ 2.</td></tr>
<tr><td class="st s-FORWARD">FORWARD</td><td>n ≥ 100, net &gt; 0, t ≥ 2, PF ≥ 1.2.</td></tr>
<tr><td class="st s-PROVEN">PROVEN</td><td>n ≥ 300, t ≥ 3, PF ≥ 1.3, positive in both halves of the sample.</td></tr>
<tr><td class="st s-ELIMINATED">ELIMINATED</td><td>net ≤ 0 at n ≥ 100, or t ≤ −1, or PF &lt; 0.8 at n ≥ 100, or dead at 2× cost. Stays visible.</td></tr>
<tr><td class="st s-BLOCKED_ON_DATA">BLOCKED_ON_DATA</td><td>The feed the rule needs does not exist in the panel yet (no option chain, no intraday futures series). Not a verdict on the idea.</td></tr>
<tr><td class="st s-GATE">GATE</td><td>A condition, not a signal (a liquidity floor, a holder-concentration check). It never produces trades, so n=0 is the intended answer and not a backlog item.</td></tr>
<tr><td class="st s-RETIRED">RETIRED</td><td>No closed trade in over two years. The rule and its record stay on the page, but the ledger is not evidence about the current period and the row is excluded from every ranking. Retirement is set automatically from the last trade date, never by hand.</td></tr></table>
<h3>Evidence column</h3>
<table class="legend"><tr><th>Label</th><th>Meaning</th></tr>
<tr><td class="prov p-led">LEDGER</td><td>Per-trade rows were supplied (symbol, timestamps, prices, exit reason, cost, net, tier). The row can be reproduced by someone else.</td></tr>
<tr><td class="prov p-not"><span class="tt tt-none">NOT TRACKABLE</span></td><td>Reports n &gt; 0 but ships no per-trade rows, so the number cannot be checked. Listed, excluded from the per-class strip.</td></tr>
<tr><td class="prov p-none"><span class="tt tt-none">no closed trades</span></td><td>No closed trades at all. Declared evidence only &mdash; nothing to check yet, and nothing to claim.</td></tr></table>
<h3>Column meanings</h3>
<ul>
<li><b>n</b> — closed trades, after cost. Not signals, not open positions.</li>
<li><b>mean net %</b> — average return per closed trade, round-trip cost deducted. <code>+3.900</code> means +3.9% per trade.</li>
<li><b>t</b> — how many standard errors the mean sits from zero. Below ~2 the mean is indistinguishable from noise; <code>-</code> means n is too small to compute it.</li>
<<<<<<< HEAD
=======
<li><b>bench / bench %/yr / bench window</b> — the buy-and-hold baseline of the row's OWN asset class, its annualised return, and the <b>row window</b> (first entry to last exit) that return is compounded over. This is a per-row figure, not the class benchmark: the same series annualises to a different value on every row (SPY carries 33 distinct values on this page, IWC 8), so two rows quoting different numbers for one series are measured over different spans, not in disagreement.</li>
>>>>>>> origin/main
<li><b>data</b> — the feed the rule reads. <b>falsifier</b> — the pre-written condition that kills the strategy. It is set at registration and never edited afterwards.</li>
</ul>
<p><b>Current honest state:</b> the hourly scheduler exists as a workflow file but is <b>not deployed</b> (nothing in this session has been pushed), so today's numbers come from manual runs. __CLOSED__ closed trades sit across __WITHEV__ of the __NROWS__ strategies. <b>Ledger tier split (docs/strategy_hub/all_trades.csv, one tier on every row): __BT__ BACKTEST &middot; __PFN__ PAPER_FORWARD &middot; __LPN__ LIVE_PAPER</b> &mdash; __FORW__ forward-or-paper trades in total, so the forward sample this page gates on is __FORW__ and every other number here is a bar replay. That is what the page is supposed to look like on day one.</p>
</details>
</div>
<div class="tp" id="tp-forward2" hidden>
<div class="fresh">__PICKS__</div>
</div>
<div class="tp" id="tp-library" hidden>
<h2 id="library">Strategy Library &mdash; every registered row; click any row for its ledger, math and caveats</h2>
<div class="eli5"><b>What this page tells you:</b> every registered rule is one row, scored only on its closed trades after fees. The status column says how much proof a rule has earned, and clicking any row shows the math underneath. If a number looks surprising, the tooltips and the glossary explain what it means.</div>
__TLDR_LIB__
<<<<<<< HEAD
<div class="fresh"><b>How to read a row:</b> n = closed round trips; mean net % = return per closed trade after the stated round-trip cost (not hourly, not annualised); t = mean / standard error (below ~2 is noise); PF = gross wins / gross losses; win % = share of closed trades that finished positive after cost on the same ledger (dimmed under 30 trades - read it with PF, never alone); window = first to last trade. A <b>HEADLINE OFF</b> chip means the submission published a different mean or PF than this hub recomputes from the same deduplicated per-trade ledger: every number on this page is the ledger recompute, and the chip's tooltip shows both. A <b>WINRATE OFF</b> chip applies the same rule to the win rate: a submitted 0-1 fraction is first read as a percentage (28 rows shipped one), and the chip appears only when the rate still differs from the ledger by more than 5 pp. A <b>FILLS UNPRICED</b> / <b>FILLS PARTIAL</b> chip means the submission recorded dates and returns but no fill prices, so the ledger cannot be re-priced trade by trade - prices that arrived under another column name (entry_price, entry_tlt_price, entry_long_px ...) are renamed, not invented, and a multi-leg fill is labelled with its legs instead of being blended into one price. Click any row for its per-symbol math, its span and its benchmark.</div>
<div class="meta" style="margin-top:6px"><b>Evidence chips:</b> <span class="tt tt-bt">BACKTEST</span> replayed over past bars &middot; <span class="tt tt-fwd">FORWARD</span> paper, marked after the rule was written down &middot; <span class="tt tt-mix">MIXED</span> both (split shown in the chip) &middot; <span class="tt tt-none">no closed trades</span> / <span class="tt tt-none">NOT TRACKABLE</span> = no checkable ledger. Backtest &ne; forward: only forward-tier trades can ever promote a row.</div>
<div>__SUMMARY__</div>
<div class="meta" style="margin-top:10px">Per-class closed-trade evidence: net is n-weighted across strategies; t is pooled fixed-effect over disjoint strata, so it is <b>not</b> a per-trade t. PF is gross win / gross loss over the deduplicated class ledger. Capital max DD compounds one equal-weight daily book across the legs open each day &mdash; a hypothetical basket, not an account anyone ran, so treat it as a floor on risk and its return as a ceiling. __EXCL__</div>
=======
<div class="fresh"><b>How to read a row:</b> n = closed round trips; mean net % = return per closed trade after the stated round-trip cost (not hourly, not annualised); t = mean / standard error (below ~2 is noise); PF = gross wins / gross losses; win % = share of closed trades that finished positive after cost on the same ledger (dimmed under 30 trades - read it with PF, never alone); window = first to last trade. A <b>HEADLINE OFF</b> chip means the submission published a different mean or PF than this hub recomputes from the same deduplicated per-trade ledger: every number on this page is the ledger recompute, and the chip's tooltip shows both. A <b>WINRATE OFF</b> chip applies the same rule to the win rate: a submitted 0-1 fraction is first read as a percentage (28 rows shipped one), and the chip appears only when the rate still differs from the ledger by more than 5 pp. A <b>FILLS UNPRICED</b> / <b>FILLS PARTIAL</b> chip means the submission recorded dates and returns but no fill prices, so the ledger cannot be re-priced trade by trade - prices that arrived under another column name (entry_price, entry_tlt_price, entry_long_px ...) are renamed, not invented, and a multi-leg fill is labelled with its legs instead of being blended into one price. Click any row for its per-symbol math, its span and its benchmark. <b>bench / bench %/yr / bench window</b> are one claim in three cells: which series the row is judged against, its annualised return, and the span that return is measured over &mdash; the window is printed because the figure is meaningless without it (33 distinct SPY values and 8 distinct IWC values appear on this page, none of them wrong).</div>
<div class="meta" style="margin-top:6px"><b>Evidence chips:</b> <span class="tt tt-bt">BACKTEST</span> replayed over past bars &middot; <span class="tt tt-fwd">FORWARD</span> paper, marked after the rule was written down &middot; <span class="tt tt-mix">MIXED</span> both (split shown in the chip) &middot; <span class="tt tt-none">no closed trades</span> / <span class="tt tt-none">NOT TRACKABLE</span> = no checkable ledger. Backtest &ne; forward: only forward-tier trades can ever promote a row.</div>
<div>__SUMMARY__</div>
<div class="meta" style="margin-top:10px">Per-class closed-trade evidence: net is n-weighted across strategies; t is pooled fixed-effect over disjoint strata, so it is <b>not</b> a per-trade t. PF is gross win / gross loss over the deduplicated class ledger. Capital max DD compounds one equal-weight daily book across the legs open each day &mdash; a hypothetical basket, not an account anyone ran, so treat it as a floor on risk and its return as a ceiling. __EXCL__
<br><b>Two benchmark numbers, never one:</b> each class card below states the <b>class benchmark</b> once, over the class window. Each row in the library states its own <b>row-window</b> benchmark over the window that row's trades actually span. They differ because the windows differ. A row is only comparable to another row whose bench window matches.</div>
>>>>>>> origin/main
<div class="strip">__STRIP__</div>
__BHLB__
<div style="margin:10px 0">__CLASSPILLS__ <button class="f" data-c="all">ALL</button></div>
<div style="margin:6px 0">horizon: __HZPILLS__ <button class="h" data-h="all">ALL</button></div>
<div id="hubtoolbar"><input id="hubsearch" type="text" placeholder="Search id / agent / rule / class / code_path..." autocomplete="off"> <button id="csvexp" type="button">&#11015; CSV export (filtered)</button> <button id="exptoggle" type="button" title="Hide/show technical columns (evidence, fees, falsifier, data, code, blocked, v4 link)">Expert mode</button> <span id="hubcount"></span></div>
<details class="zone"><summary>Status ladder &mdash; what each status means in plain English</summary><div class="zonebody">
<table class="legend"><tr><th>Status</th><th>Plain English</th></tr>
<tr><td class="st s-OBSERVE">OBSERVE</td><td>Registered but no closed trades yet; nothing measured.</td></tr>
<tr><td class="st s-ACCUMULATING">ACCUMULATING</td><td>Has a few closed trades &mdash; too few to judge either way.</td></tr>
<tr><td class="st s-CANDIDATE">CANDIDATE</td><td>Enough trades and a positive edge after cost to take seriously.</td></tr>
<tr><td class="st s-FORWARD">FORWARD</td><td>Cleared the numeric gate on a large sample; being tested forward.</td></tr>
<tr><td class="st s-PROVEN">PROVEN</td><td>Large sample, strong edge, positive across both halves of the sample.</td></tr>
<tr><td class="st s-ELIMINATED">ELIMINATED</td><td>The rule's own falsifier fired; it failed and stays visible.</td></tr>
<tr><td class="st s-BLOCKED_ON_DATA">BLOCKED_ON_DATA</td><td>Needs data the hub does not have yet; no verdict either way.</td></tr>
<tr><td class="st s-GATE">GATE</td><td>A filter, not a trading rule &mdash; it never makes trades by design.</td></tr>
<tr><td class="st s-RETIRED">RETIRED</td><td>No closed trade in over two years; excluded from rankings.</td></tr>
</table></div></details>
<table id="hub"><thead><tr>
<th class="sort" data-k="cls" data-t="s">Class</th>
<th class="sort" data-k="agent" data-t="s">Agent</th>
<th class="sort" data-k="name" data-t="s">Strategy</th>
<th title="direction of the rule: LONG (bet on rise) or SHORT (bet on fall)">Side</th>
<th class="sort" data-k="hz" data-t="s">Horizon</th>
<th class="sort" data-k="rank" data-t="n">Status</th>
<th data-adv="1" title="What record backs this row: a checkable per-trade ledger, or a claimed number">evidence</th>
<th class="sort" data-k="n" data-t="n"><abbr class="j" title="Closed round trips after cost. Not signals, not open positions.">n</abbr></th>
<th class="sort" data-k="gross" data-t="n" data-adv="1"><abbr class="j" title="Mean gross return per closed trade before fees, and the round-trip cost deducted to reach the net column.">gross &rarr; net</abbr></th>
<th class="sort" data-k="mean" data-t="n"><abbr class="j" title="Average return per closed trade, round-trip cost deducted. +3.900 means +3.9% per trade.">mean net %</abbr></th>
<th class="sort" data-k="t" data-t="n"><abbr class="j" title="How many standard errors the mean sits from zero. Below ~2 it is indistinguishable from noise.">t</abbr> (per strategy)</th>
<th class="sort" data-k="pf" data-t="n"><abbr class="j" title="Profit factor: total wins divided by total losses. 1.2 = 1.20 won per 1.00 lost.">PF</abbr></th>
<th class="sort" data-k="wr" data-t="n"><abbr class="j" title="Share of this row's closed trades that finished net-positive after the stated round-trip cost, on the same deduplicated ledger as n, mean and PF. Read it WITH PF: a high win % with PF near 1 means many small wins eaten by a few large losses. Rows under 30 trades are dimmed - the rate is arithmetic, not evidence.">win %</abbr></th>
<<<<<<< HEAD
=======
<th class="sort" data-k="bser" data-t="s" title="The buy-and-hold series this row is judged against - its OWN asset class's baseline (PENNY: IWC micro-cap, CRYPTO: BTC, BOND: TLT, EQUITY/ETF: SPY, FUTURES: ES=F, FOREX: EUR/USD, COMMODITY: GLD). Rows with no closed trades or no class series show a dash.">bench</th>
<th class="sort" data-k="bann" data-t="n" title="Annualised return of that series over THIS ROW'S OWN window (first entry to last exit) - a row-window figure, NOT the class benchmark. The same series gives a different value on every row: SPY carries 33 distinct values on this page and IWC 8, all correct, because the windows differ. Compare two rows only when their bench window column matches.">bench %/yr <span class="rw">row-window</span></th>
<th class="sort" data-k="bwin" data-t="s" title="The first-entry to last-exit span the annualised benchmark above is compounded over. This is what makes the figure reproducible and what stops two different values for the same series from reading as a contradiction.">bench window</th>
>>>>>>> origin/main
<th data-adv="1" title="The feed the rule reads">data</th>
<th data-adv="1" title="Repo-relative source file implementing this rule">code</th>
<th data-adv="1"><abbr class="j" title="The pre-written condition that kills the strategy. Set at registration, never edited afterwards.">falsifier</abbr></th>
<th data-adv="1" title="Why a row is blocked on data or flagged">blocked / why</th>
<th data-adv="1" title="Link to the deeper drilldown page for this row">Drilldown v4</th></tr></thead>
<tbody>__ROWS__</tbody></table>
</div>
<script>
(function(){
  const tb=document.querySelector('#hub tbody');
  const rows=()=>[...tb.querySelectorAll('tr.row')];
<<<<<<< HEAD
  const num=k=>k==='n'||k==='mean'||k==='t'||k==='pf'||k==='wr'||k==='rank'||k==='gross';
=======
  const num=k=>k==='n'||k==='mean'||k==='t'||k==='pf'||k==='wr'||k==='rank'||k==='gross'||k==='bann';
>>>>>>> origin/main
  let classFilter='all', hzFilter='all', stampFilter='all', sortKey='', sortDir=1, q='';

  function show(r){
    const ok = (classFilter==='all' || r.dataset.cls===classFilter)
            && (hzFilter==='all' || r.dataset.hz===hzFilter)
            && (stampFilter==='all' || r.dataset.stamp===stampFilter)
            && (q==='' || (r.dataset.q||'').indexOf(q)!==-1);
    r.style.display = ok ? '' : 'none';
    const d = r.nextElementSibling;
    if (d && d.classList.contains('drow') && !ok) { d.remove(); }
    return ok;
  }

  function updCount(){
    const el=document.getElementById('hubcount'); if(!el) return;
    let n=0; rows().forEach(r=>{ if(r.style.display!=='none') n++; });
    el.textContent = n + ' / ' + rows().length + ' rows shown';
  }

  function showClosed(){
    let any = false;
    document.querySelectorAll('#closedtb tr[data-stamp]').forEach(r=>{
      const ok = (stampFilter==='all' || r.dataset.stamp===stampFilter);
      r.style.display = ok ? '' : 'none';
      if (ok) any = true;
    });
    const empty = document.getElementById('closed_empty');
    if (empty) empty.style.display = any ? 'none' : '';
  }

  // --- class filter ---
  document.querySelectorAll('.h').forEach(b=>b.onclick=()=>{
    document.querySelectorAll('.h').forEach(x=>x.classList.remove('on'));b.classList.add('on');
    hzFilter=b.dataset.h; rows().forEach(show);
  });
  document.querySelectorAll('.f').forEach(b=>b.onclick=()=>{
    document.querySelectorAll('.f').forEach(x=>x.classList.remove('on'));b.classList.add('on');
    classFilter=b.dataset.c; rows().forEach(show);
  });
  document.querySelectorAll('.s').forEach(b=>b.onclick=()=>{
    document.querySelectorAll('.s').forEach(x=>x.classList.remove('on'));b.classList.add('on');
    stampFilter=b.dataset.s; rows().forEach(show); showClosed();
  });

__SEARCHCSV_JS__
__NAV_JS__

  // --- sorting (numeric vs text, click again to reverse) ---
  function key(r,k){
    const v=r.dataset[k];
    if(num(k)){ const f=parseFloat(v); return isNaN(f)?-Infinity:f; }
    return (v||'').toLowerCase();
  }
  document.querySelectorAll('th.sort').forEach(th=>th.onclick=()=>{
    const k=th.dataset.k;
    sortDir = (sortKey===k) ? -sortDir : 1;
    sortKey=k;
    document.querySelectorAll('th.sort').forEach(x=>{const a=x.querySelector('.ar'); if(a)a.remove();});
    th.insertAdjacentHTML('beforeend',' <span class="ar">'+(sortDir>0?'\u25b2':'\u25bc')+'</span>');
    const sorted=rows().sort((a,b)=>{const x=key(a,k),y=key(b,k);
      if(typeof x==='number'){ if(x===-Infinity&&y!==-Infinity)return 1; if(y===-Infinity&&x!==-Infinity)return -1; }
      return x<y?-sortDir:x>y?sortDir:0;});
    sorted.forEach(r=>tb.appendChild(r));
  });

  // --- drilldown: click a row for the rule, the falsifier, and the last trades ---
  function esc(s){return String(s===null||s===undefined?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
  function panel(d){
    const k=(label,val)=>'<div><span class="k">'+label+'</span>'+esc(val)+'</div>';
    let h='<div class="dl"><span class="dclose">[close]</span><b>'+esc(d.name)+'</b> ('+esc(d.id)+') &middot; '+esc(d.class)+' &middot; '+esc(d.agent)+'<br>';
    h+=k('status',d.status+' / '+(d.tier||'tier unstated'))+k('rule',d.rule)+k('falsifier',d.falsifier);
    if(d.notes){h+=k('notes',d.notes);}
    if(d.gross_mean_pct!=null){h+=k('gross vs net',d.gross_mean_pct+'% gross -> '+d.net_mean_pct+'% net per closed trade (cost '+d.cost_drag_bps+'bps)'+(d.gross_mean_pct<0?' - the rule already loses money GROSS, so slippage is not the cause of the loss':(d.net_mean_pct<0?' - positive gross, negative net: cost alone kills it':'')));}
    if(d.ladder){h+=k('ladder (recomputed)',d.status==='RETIRED'?'ladder would say '+d.ladder+'; RETIRED overrides it because the ledger stopped over 2 years ago':(d.ladder===d.status?d.ladder+' - agrees with the status column':d.ladder+' - differs from the status column ('+d.status+')'));}
    h+=k('last closed trade',d.last_trade?d.last_trade+' ('+d.staleness_days+'d ago)'+(d.staleness_days>365?' - the ledger does not cover the year since':''):'no dated ledger');
    h+=k('hold',d.hold)+k('cost_bps_rt',d.cost_bps_rt)+k('required_n',d.required_n);
<<<<<<< HEAD
    if(d.n_clusters){var _ti=(d.t_iid==null?(d.t_iid_suppressed?'withheld':\'n/a'):d.t_iid+' trade-level');h+=k('clusters',d.n_clusters+' entry dates for '+d.n+' trades (design effect '+d.design_effect+'), t '+(d.t==null?'n/a':d.t)+' clustered vs '+_ti);}
=======
    if(d.n_clusters){h+=k('clusters',d.n_clusters+' entry dates for '+d.n+' trades (design effect '+d.design_effect+'), t '+d.t+' clustered vs '+d.t_iid+' trade-level');}
    if(d.dsr&&d.dsr.dsr!=null){
      var _at=d.dsr.dsr_at_n||{}, _g=d.dsr.dsr_gate;
      var _t='probability the edge survives deflation for '+d.dsr.dsr_trials+' trials: '+d.dsr.dsr+' (hurdle 0.95'+(d.dsr.dsr_basis?', '+d.dsr.dsr_basis:'')+(d.dsr.dsr_n!=null?', n '+d.dsr.dsr_n:'')+')';
      if(_at['296']!=null){_t+='; at the promotion gate denominator N=296 it reads '+_at['296'];}
      if(_at['110']!=null){_t+=' (N=110: '+_at['110']+')';}
      h+='<div><span class="k">DSR</span>'+esc(_t)+(_g?(' <span class="stale">GATE FAIL at N='+esc(_g.n)+': '+esc(_g.dsr)+' below '+esc(_g.hurdle)+'</span>'):'')+'</div>';
      if(_g&&_g.note){h+='<div><span class="k">DSR gate</span>'+esc(_g.note)+'</div>';}
    }
>>>>>>> origin/main
    if(d.winrate_pct!=null){h+=k('win rate',d.winrate_pct+'% of '+d.n+' ledger trades win net of cost'+(d.headline_winrate_pct!=null?(' - the submitted '+d.headline_winrate_pct+'% is withdrawn: '+d.winrate_note):''));}
    if(d.leverage_note){h+='<div><span class="k">leverage</span><span class="stale">'+esc(d.leverage_note)+'</span></div>';}
    if(d.falsifier_state){h+=k('falsifier',d.falsifier_state);}
    if(d.falsifier_source){h+='<div><span class="k">falsifier source</span><span class="stale">'+esc(d.falsifier_source)+'</span></div>';}
    if(d.falsifier_caveat){h+=k('falsifier caveat',d.falsifier_caveat);}
    h+=k('data',d.data_source)+k('window',d.window)+k('universe',Array.isArray(d.universe)?d.universe.join(', '):d.universe);
    if(d.window_note){h+='<div><span class="k">window check</span><span class="stale">'+esc(d.window_note)+'</span></div>';}
    else if(d.window_ledger){h+=k('ledger span',d.window_ledger);}
    h+=k('symbols',(d.symbols||[]).join(', '));
    h+='<div><span class="k">code</span>'+(d.code_path
      ?(d.code_ok?('<a href="https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/blob/main/'+esc(d.code_path)+'" target="_blank">'+esc(d.code_path)+'</a>')
        :'<span class="ext">no implementation file in this repo</span>')
      :'<span class="ext">no implementation file supplied</span>')+'</div>';
    h+=k('submitted in',d.source_file||'not recorded')+k('status source',d.status_source||'not recorded')+k('tier',d.tier||'tier unstated');
    h+=k('horizon',(d.horizon&&d.horizon.label?d.horizon.label+' ('+(d.horizon.median_hold_days!=null?d.horizon.median_hold_days+'d':'n/a')+', '+d.horizon.source+')':'undeclared'));
    if(d.open_pick){const p=d.open_pick;const tp=(p.tp!=null?p.tp:(p.tp_pct!=null?p.tp_pct+'%':'not supplied'));const sl=(p.sl!=null?p.sl:(p.sl_pct!=null?p.sl_pct+'%':'not supplied'));
      h+=k('open pick',p.symbol+' '+p.side+' @ '+p.entry_px+' ('+p.entry_ts+')')+k('TP',tp)+k('SL',sl);}
    else { h+=k('open pick','none recorded')+k('TP / SL','no open pick, so no bracket to show'); }
    const sp=d.span||{};
    if(sp.n){ h+=k('what the % is', d.horizon&&d.horizon.source==='trades'
      ? 'net % per CLOSED TRADE (not hourly, not annualised): n='+sp.n+' round trips over '+sp.days+' days '+esc(sp.first)+' to '+esc(sp.last)+' ('+sp.trades_per_year+'/yr), median hold '+sp.median_hold_days+'d'
      : 'net % per closed trade; window '+esc(sp.first)+' to '+esc(sp.last)); }
    const smix=d.stamp_mix||null;
    if(smix){h+=k('closed-trade stamps','intraday clock '+smix.intraday+' / date-only daily bars '+smix.date_only+(smix.unknown?' / unparsed '+smix.unknown:''));}
    const bs=d.by_symbol||[];
    if(bs.length){
      h+='<div style="margin-top:6px"><b>per-symbol breakdown</b> (the pooled mean is not spread evenly)</div>';
      h+='<table class="dtab"><tr><th>symbol</th><th title="closed round trips after cost">n</th><th title="average return per closed trade after cost">mean %</th><th title="mean / standard error; below ~2 is noise">t</th><th>win %</th><th>median hold d</th><th>L/S</th><th>first</th><th>last</th></tr>';
      bs.forEach(x=>{
        const sy=x.symbol||'';
        const sycell=(sy==='n/a')?'<td title="symbol not recorded for this trade">n/a</td>':'<td>'+esc(sy)+'</td>';
        h+='<tr>'+sycell+'<td>'+esc(x.n)+'</td><td>'+esc(x.mean_pct)+'</td><td>'+esc(x.t)+'</td><td>'+esc(x.win_pct)+'</td><td>'+esc(x.med_hold_d)+'</td><td>'+esc(x.long+'/'+x.short)+'</td><td>'+esc(x.first)+'</td><td>'+esc(x.last)+'</td></tr>';
      });
      h+='</table>';
    }
    const tr=d.last_trades||[];
    if(tr.length){
      h+='<table class="dtab"><tr><th>symbol</th><th title="direction + symbol, e.g. LONG ETH">side</th><th>entry (UTC)</th><th>entry (ET)</th><th>exit (UTC)</th><th>exit (ET)</th><th>hold d</th><th>net %</th><th title="how the timestamp was recorded: intraday clock vs daily close bar">stamp</th><th>reason</th></tr>';
      tr.forEach(x=>{
        const sym=x.symbol||'';
        const symcell=(sym==='n/a')?'<td title="symbol not recorded for this trade">n/a</td>':'<td>'+esc(sym)+'</td>';
        let sd=String(x.side||'').trim().replace(/_/g,' ');
        if(sym && sd.toUpperCase().indexOf(String(sym).toUpperCase())===-1){ sd += ' '+sym; }
        const st=x.stamp_kind||'';
        const stt=st==='intraday'?'stamped on a real intraday clock':st==='date_only'?'stamped on the daily close bar':'stamp kind not recorded';
        const stlab=st==='intraday'?'intraday clock':st==='date_only'?'daily close bar':st;
        h+='<tr>'+symcell+'<td>'+esc(sd)+'</td><td>'+esc(x.entry_utc)+'</td><td>'+esc(x.entry_et)+'</td><td>'+esc(x.exit_utc)+'</td><td>'+esc(x.exit_et)+'</td><td>'+esc(x.hold_days)+'</td><td>'+esc(x.net_pct)+'</td><td title="'+stt+'">'+esc(stlab)+'</td><td>'+esc(x.exit_reason)+'</td></tr>';
      });
      h+='</table><div style="color:#8b949e;font-size:.74rem;margin-top:4px">last '+(tr.length)+' of this row&#39;s closed trades; the bucket holds all of them.</div>';
    } else { h+='<div style="color:#8b949e;margin-top:6px">No per-trade rows for this strategy.</div>'; }
    return h+'</div>';
  }
  rows().forEach(r=>{
    r.addEventListener('click',ev=>{
      if(ev.target.tagName==='A') return;
      const next=r.nextElementSibling;
      if(next && next.classList.contains('drow')){ next.remove(); return; }
      let d={}; try{ d=JSON.parse(r.dataset.detail||'{}'); }catch(e){ d={name:r.dataset.name}; }
      const tr=document.createElement('tr'); tr.className='drow';
      const td=document.createElement('td'); td.colSpan=18; td.innerHTML=panel(d);
      tr.appendChild(td); r.after(tr);
      const c=tr.querySelector('.dclose'); if(c)c.onclick=()=>tr.remove();
    });
  });
})();
</script>
<script>
(function(){
  var nav=document.getElementById('tabs'); if(!nav) return;
  var map={overview:['tp-overview'],library:['tp-library'],forward:['tp-forward','tp-forward2'],livesig:['tp-livesig'],gates:['tp-gates'],audit:['tp-audit'],method:['tp-method']};
  function show(id,push,scroll){
    Object.keys(map).forEach(function(t){
      var on=(t===id);
      map[t].forEach(function(pid){var el=document.getElementById(pid); if(el) el.hidden=!on;});
    });
    Array.prototype.forEach.call(nav.querySelectorAll('button'),function(b){ b.classList.toggle('on', b.getAttribute('data-t')===id); });
    try{ localStorage.setItem('hubtab',id); }catch(e){}
    if(push){ try{ history.replaceState(null,'','#'+id); }catch(e){} }
    // Land on the section heading. Each tab key is also its h2 id, so the button
    // word and the heading word are literally the same string.
    if(scroll){ var h=document.getElementById(id);
      if(h){ try{ h.scrollIntoView({block:'start',behavior:'smooth'}); }catch(e){ h.scrollIntoView(); } } }
  }
  Array.prototype.forEach.call(nav.querySelectorAll('button'),function(b){ b.onclick=function(){ show(b.getAttribute('data-t'),true,true); }; });
  window.addEventListener('hashchange',function(){
    var hid=(location.hash||'').replace('#',''); if(map[hid]) show(hid,false,true);
  });
  var _hashTab=(location.hash||'').replace('#','');
  var id=_hashTab;
  if(!map[id]){ try{ id=localStorage.getItem('hubtab')||'overview'; }catch(e){ id='overview'; } }
  if(!map[id]) id='overview';
  // A shared link such as #library must land on that heading. At parse time the
  // section sits inside a hidden tab, so the browser's own anchor jump is a no-op.
  show(id,false,!!map[_hashTab]);
})();
(function(){
  var btn=document.getElementById('exptoggle'), tb=document.getElementById('hub');
  if(!btn || !tb) return;
  var adv=[].slice.call(tb.querySelectorAll('thead th[data-adv]'));
  var idx=adv.map(function(th){ return [].slice.call(th.parentNode.children).indexOf(th); });
  function apply(){
    var on=btn.classList.contains('on');
    adv.forEach(function(th){ th.style.display = on ? '' : 'none'; });
    tb.querySelectorAll('tbody tr.row').forEach(function(r){
      idx.forEach(function(i){ var c=r.children[i]; if(c) c.style.display = on ? '' : 'none'; });
    });
  }
  btn.onclick=function(){ btn.classList.toggle('on'); apply(); };
  apply();
})();
</script></body></html>"""
    page = (page.replace("__COUNT__", str(len(rows)))
                .replace("__NAGENTS__", str(len(agents)))
                .replace("__GEN__", payload["generated_at"])
                .replace("__ERR__", err_html)
                .replace("__SUMMARY__", summary)
                .replace("__VERDICT__", verdict_html)
                .replace("__TLDR__", tldr)
                .replace("__AUDITKPI__", audit_kpi_strip(_closed_total))
                .replace("__TLDR_OV__", _tl_ov)
                .replace("__TLDR_LIB__", _tl_lib)
                .replace("__TLDR_FWD__", _tl_fwd)
                .replace("__TLDR_LIVE__", _tl_live)
                .replace("__TLDR_GATE__", _tl_gate)
                .replace("__TLDR_AUD__", _tl_aud)
                .replace("__TLDR_METH__", _tl_meth)
                .replace("__READGUIDE__", readguide_html)
                .replace("__PICKS__", picks_html)
                .replace("__STRIP__", strip_html)
                .replace("__EXCL__", excl_html)
                .replace("__CLASSPILLS__", class_pills)
                .replace("__SEARCHCSV_JS__", _load_qol_searchcsv_js())
                .replace("__NAV_JS__", _load_qol_navigator_js())
                .replace("__HZPILLS__", hz_pills)
                .replace("__BHLB__", lb_html)
                .replace("__MONEY__", money_html)
                .replace("__REGCOV__", registry_coverage_panel(rows))
                .replace("__SHAPE__", trade_shape_panel(rows))
                .replace("__VARIATIONS__", variation_panel())
                .replace("__GLOSSARY__", glossary_panel())
                .replace("__PREREG__", prereg_panel())
                .replace("__PROGRESS__", forward_progress_panel())
                # Counts are computed here, never typed into the prose. The
                # static text said "14 with closed-trade evidence" while 39 rows
                # carried a ledger (14 was the not-lagging subset), "6,580"
                # against 6,608 closed trades, and "no row is at the gate" two
                # lines above two rows marked "at the gate".
                .replace("__GATE__", gate_html)
                .replace("__GATE2__", "<div class='fresh'><b>The numeric gate &mdash; and "
                       "its honesty cap.</b> " + gate_html + " Clearing the gate on backtest "
                       "evidence is a shortlist, not a result: the BACKTEST tier can never be "
                       "promoted past CANDIDATE, so every row above must still earn forward "
                       "paper trades to move.</div>")
                .replace("__DATABANK__", data_trust_panel(rows))
                .replace("__AUDITISSUES__", audit_issues_panel(rows))
                .replace("__HERMESBOOK__", hermes_forward_panel())
                .replace("__LIVESIG__", live_signals_panel())
                .replace("__CAPSIM_FWD__", capital_sim_panel("forward"))
                .replace("__CAPSIM_LIVE__", capital_sim_panel("livesig"))
                .replace("__GATEAUDIT__", gate_audit_panel())
                .replace("__NT__", str(len(_recs)))
                .replace("__CLOSED__", str(len(_recs)))
                .replace("__WITHEV__", str(len([1 for s in rows if has_ledger(s)
                                               and ((s.get("evidence") or {}).get("n") or 0) > 0])))
                .replace("__FORW__", str(_tier_counts["PAPER_FORWARD"]
                                        + _tier_counts["LIVE_PAPER"]))
                .replace("__BT__", str(_tier_counts["BACKTEST"]))
                .replace("__PFN__", str(_tier_counts["PAPER_FORWARD"]))
                .replace("__LPN__", str(_tier_counts["LIVE_PAPER"]))
                .replace("__NROWS__", str(len(rows)))
                .replace("__ROWS__", "".join(trs)))
    _write_atomic(os.path.join(HUB, "strategies.html"), page)
    _write_drilldown_v4(rows)
    write_units_summary(payload)
    return payload


def _write_drilldown_v4(rows):
    """Drilldown v4 page: one card per strategy linked from strategies.html's
    Drilldown column. Presentation only — same rows, no data/verdict change."""
    cards = []
    for s in sorted(rows, key=lambda r: (CLASSES.index(r["asset_class"]), r["name"])):
        sid = html.escape(str(s.get("id") or s.get("name") or ""), quote=True)
        cp = str(s.get("code_path") or "")
        owner = html.escape(str(s.get("agent") or ""))
        if linkable(cp):
            code_html = ("<a href='%s%s' target='_blank'>%s</a>" % (
                CODE_BLOB, html.escape(cp), html.escape(os.path.basename(cp))))
        elif cp:
            code_html = "<span class='meta'>%s (not in this repo)</span>" % html.escape(cp)
        else:
            code_html = "<span class='meta'>none supplied</span>"
<<<<<<< HEAD
=======
        _ev = s.get("evidence") or {}
        _dsr = _ev.get("dsr")
        dsr_html = ""
        if _dsr is not None:
            _at = _ev.get("dsr_at_n") or {}
            _gate = _ev.get("dsr_gate")
            _parts = ["DSR <b>%s</b> at %s trials (hurdle 0.95)"
                      % (_dsr, _ev.get("dsr_trials") or "?")]
            if _at.get("296") is not None:
                _parts.append("N=296 reads <b>%s</b>" % _at["296"])
            if _gate:
                _parts.append("<b style='color:#f85149'>GATE FAIL</b> at N=%s: %s "
                              "below %s" % (_gate.get("n"), _gate.get("dsr"),
                                            _gate.get("hurdle")))
            dsr_html = "<div class='meta'>%s</div>" % "; ".join(_parts)
>>>>>>> origin/main
        cards.append(
            "<div class='card' id='%s'><h3>%s <span class='cls'>%s</span></h3>"
            "<div class='kpis2'>"
            "<div>id <b>%s</b></div><div>agent / code_path owner <b>%s</b></div>"
            "<div>status <b>%s</b></div><div>side <b>%s</b></div>"
            "<div>data <b>%s</b></div><div>asset class <b>%s</b></div>"
            "</div><div class='meta' style='margin:6px 0'>code_path: %s</div>"
<<<<<<< HEAD
            "<div class='meta'>rule: %s</div>"
=======
            "<div class='meta'>rule: %s</div>%s"
>>>>>>> origin/main
            "<div class='meta' style='margin-top:8px'>drilldown v4 &mdash; generated by tools/strategy_hub.py; same data as strategies.html, presentation only.</div>"
            "</div>"
            % (sid, html.escape(str(s.get("name") or "?")),
               html.escape(str(s.get("asset_class") or "")),
               sid, owner, html.escape(str(s.get("status") or "")),
               html.escape(str(s.get("side") or "")),
               html.escape(str(s.get("data_source") or "")),
               html.escape(str(s.get("asset_class") or "")),
<<<<<<< HEAD
               code_html, html.escape(str(s.get("rule") or ""))[:300]))
=======
               code_html, html.escape(str(s.get("rule") or ""))[:300], dsr_html))
>>>>>>> origin/main
    page = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<title>Strategy Hub — Drilldown v4</title>
<style>
body{font-family:ui-sans-serif,system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:20px}
.wrap{max-width:1200px;margin:0 auto}
h1{font-size:1.3rem}h2{font-size:1rem;color:#8b949e;font-weight:400}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:12px}
.card{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:14px}
.card h3{margin:0 0 8px;font-size:.95rem}
.cls{font-size:.68rem;color:#d2a8ff;border:1px solid #30363d;padding:1px 8px;border-radius:99px;margin-left:6px}
.kpis2{display:grid;grid-template-columns:1fr 1fr;gap:4px 14px;font-size:.76rem;color:#8b949e}
.kpis2 b{color:#e6edf3;font-variant-numeric:tabular-nums}
.meta{font-size:.76rem;color:#8b949e;line-height:1.5}
a{color:#58a6ff}
</style></head><body><div class="wrap">
<h1>Strategy Hub — Drilldown v4</h1>
<h2>Per-strategy detail: code_path owner, status, rule. Linked from every row of strategies.html. Presentation only — same data as the hub page.</h2>
<div class="cards">__CARDS__</div>
</div></body></html>"""
    page = page.replace("__CARDS__", "\n".join(cards))
    _write_atomic(os.path.join(HUB, "drilldown_v4.html"), page)


<<<<<<< HEAD
=======
def _class_performance_summary(payload):
    """payload["class_performance"] with the per-class benchmark identity attached.

    The class block is where a reader looks for "measured against what", and it
    used to publish only pooled statistics while the series lived in
    strategies_hub.json. The pool keeps owning the class numbers; the identity
    and the stated annualised basis come from class_benchmark_descriptors().
    """
    descs = class_benchmark_descriptors(payload.get("strategies") or [])
    out = {}
    for cls, rec in (payload.get("class_performance") or {}).items():
        rec = dict(rec)
        desc = descs.get(cls)
        if desc is None:
            desc = {"series": None, "label": "no class benchmark available",
                    "reason": ("class %s has no entry in tools/class_benchmarks.json "
                               "- declare its benchmark before publishing it" % cls),
                    "rows_with_verdict": 0, "rows_suppressed": 0,
                    "rows_without_window": 0}
        rec["benchmark"] = desc
        out[cls] = rec
    return out


>>>>>>> origin/main
def write_units_summary(payload):
    """A machine-readable summary that carries the unit of every field.

    Outside summaries keep quoting a per-trade mean as an annual edge. Prose
    cannot stop that; a payload that states the unit beside the value can, and it
    gives anything consuming this board a field to read instead of a sentence to
    interpret.
    """
    rows = []
    for s in payload["strategies"]:
        ev = s.get("evidence") or {}
        b = s.get("benchmark") or {}
        _, det = row_split(ev.get("trades") or [])
        _last = last_closed_trade(s)
        row = {
            "id": s.get("id"), "name": s.get("name"),
            "asset_class": s.get("asset_class"), "agent": s.get("agent"),
            "status": s.get("status"), "status_source": s.get("status_source"),
            "ladder_recomputed": ladder_of(s),
            "n_closed_trades": ev.get("n") or 0,
            "mean_net_pct_per_trade": ev.get("mean_net_pct"),
            "t": ev.get("t"), "t_source": ev.get("t_source"),
            "pf": ev.get("pf"),
            "winrate_pct": ev.get("winrate_pct"),
            "winrate_claim_pct": ev.get("winrate_claim_pct"),
            "ann_pct_per_year": b.get("strat_ann_pct"),
            "benchmark_ann_pct_per_year": b.get("bench_ann_pct"),
            "excess_ann_pct_per_year": b.get("excess_ann_pct"),
            "benchmark": b.get("benchmark"),
            "window": ev.get("window"),
            "window_ledger": ev.get("window_ledger"),
            "declared_window": ev.get("declared_window"),
            "window_note": ev.get("window_note"),
            "last_closed_trade": _last.date().isoformat() if _last else None,
            "staleness_days": staleness_days(s),
            "is_n": ((det or {}).get("is") or {}).get("n"),
            "is_mean_net_pct_per_trade": ((det or {}).get("is") or {}).get("mean"),
            "oos_n": ((det or {}).get("oos") or {}).get("n"),
            "oos_mean_net_pct_per_trade": ((det or {}).get("oos") or {}).get("mean"),
            # The gated holdout: last 40% of trades by entry date, boundary trades
            # dropped from the in-sample side, significance read on entry-date
            # clusters. Distinct from the fixed-date is_/oos_ pair above.
            "holdout_cutoff": (s.get("oos") or {}).get("cutoff"),
            "holdout_n_trades": (s.get("oos") or {}).get("n"),
            "holdout_mean_net_pct_per_trade": (s.get("oos") or {}).get("mean_net_pct"),
            "holdout_cluster_t": (s.get("oos") or {}).get("cluster_t"),
            "holdout_pf": (s.get("oos") or {}).get("pf"),
            "holdout_verdict": (s.get("oos") or {}).get("verdict"),
            "holdout_source": (s.get("oos") or {}).get("source"),
            "oos_skipped_reason": s.get("oos_skipped_reason"),
            "holdout_contradicts_insample": s.get("oos_contradicts"),
            "cost_bps_round_trip": s.get("cost_bps_rt"),
            # The adjudication of what that cost means: the basis the statistics
            # below were measured at, and the before/after where it moved.
            "cost_basis": ev.get("cost_basis"),
            "horizon": (s.get("horizon") or {}).get("label"),
            "evidence_tier": s.get("tier"),
        }
        # The quarantine fields travel with the row into the export. Only a
        # quarantined row carries them: writing nulls on every other row would
        # turn each mirror into a whitespace diff for no information.
        if s.get("quarantined"):
            row["quarantined"] = True
            row["counts_as_evidence"] = s.get("counts_as_evidence", False)
            row["status_before_quarantine"] = s.get("status_before_quarantine")
            row["quarantine_reason"] = s.get("quarantine_reason")
            row["quarantined_at"] = s.get("quarantined_at")
        rows.append(row)
    out = {
        "protocol": "strategy-summary/v1",
        "generated_at": payload["generated_at"],
        "source_page": "strategies.html",
        "source_payload": "strategies_hub.json",
        "disclaimer": payload["disclaimer"],
        "units": {
            "n_closed_trades": {"unit": "count",
                "meaning": "closed round-trip trades; open picks excluded"},
            "mean_net_pct_per_trade": {"unit": "percent per closed trade",
                "meaning": "average net return of ONE round trip after cost_bps_round_trip; NOT annual, NOT per hour, NOT a portfolio return"},
            "t": {"unit": "t-statistic",
                "meaning": "mean / standard error, entry-date clustered when trades share a date; below ~2 is indistinguishable from noise"},
            "pf": {"unit": "ratio", "meaning": "gross winning percent / gross losing percent"},
            "ann_pct_per_year": {"unit": "percent per year",
                "meaning": "the row's per-trade returns compounded over window then annualised; the only figure comparable to an index return"},
            "benchmark_ann_pct_per_year": {"unit": "percent per year",
                "meaning": "the same compounding applied to the benchmark over the same window"},
            "excess_ann_pct_per_year": {"unit": "percent per year",
                "meaning": "ann_pct_per_year minus benchmark_ann_pct_per_year"},
            "is_mean_net_pct_per_trade": {"unit": "percent per closed trade",
                "meaning": "mean of trades entered on or before 2018-12-31"},
            "oos_mean_net_pct_per_trade": {"unit": "percent per closed trade",
                "meaning": "mean of trades entered on or after 2019-01-01; COMPUTED here, not a submitted holdout; an n under 30 is not confirmation"},
            "holdout_verdict": {"unit": "enum",
                "meaning": "OOS_HOLDS / OOS_WEAK / OOS_FAILS from the 60/40 chronological holdout with boundary embargo; OOS_HOLDS needs n>=100, mean>0, entry-date cluster t>=2, PF>=1.2 on the out-of-sample side"},
            "holdout_mean_net_pct_per_trade": {"unit": "percent per closed trade",
                "meaning": "out-of-sample mean only, on trades entered after holdout_cutoff; NOT the row's headline mean"},
            "holdout_cluster_t": {"unit": "t-statistic",
                "meaning": "the out-of-sample mean divided by its entry-date clustered standard error; the number that decides holdout_verdict"},
            "staleness_days": {"unit": "days", "meaning": "days since the row's last closed trade"},
            "cost_bps_round_trip": {"unit": "basis points",
                "meaning": "round-trip cost already deducted from mean_net_pct_per_trade"},
            "ladder_recomputed": {"unit": "status",
                "meaning": "the published ladder re-applied to this row's own evidence"},
<<<<<<< HEAD
=======
            "class_performance.benchmark": {"unit": "object",
                "meaning": "the buy-and-hold series this class is judged against: series/label from tools/class_benchmarks.json; series is null with a reason when the class has no defensible series"},
            "class_performance.benchmark.ann_pct": {"unit": "percent per year",
                "meaning": "annualised return of the class's buy-and-hold panel over benchmark.ann_window; this is the BENCHMARK's return, not the class's own (see class_performance.capital_ann_return_pct); null when no honest basis exists"},
            "class_performance.benchmark.ann_window": {"unit": "date span",
                "meaning": "the prices benchmark.ann_pct was computed from; it can differ from benchmark.window when the panel starts later or ends earlier"},
            "class_performance.benchmark.rows_with_verdict": {"unit": "count",
                "meaning": "rows in this class that carry a benchmark verdict"},
            "class_performance.benchmark.rows_suppressed": {"unit": "count",
                "meaning": "rows whose class has no buy-and-hold series, so the verdict is suppressed"},
>>>>>>> origin/main
            "quarantined": {"unit": "boolean",
                "meaning": "true when the row failed price identity; retained for audit, never as evidence"},
            "counts_as_evidence": {"unit": "boolean",
                "meaning": "false on a quarantined row: its trades, t and DSR are not evidence of edge"},
            "status_before_quarantine": {"unit": "status",
                "meaning": "the status the row held when the quarantine was decided"},
            "quarantine_reason": {"unit": "text",
                "meaning": "why the row's stated return is not derivable from its quoted prices"},
            "quarantined_at": {"unit": "ISO-8601 UTC timestamp",
                "meaning": "when the quarantine was decided"},
        },
        "counts": payload["status_counts"],
<<<<<<< HEAD
        "class_performance": payload["class_performance"],
=======
        "class_performance": _class_performance_summary(payload),
>>>>>>> origin/main
        "rows": rows,
    }
    _write_atomic(os.path.join(HUB, "strategies.json"),
                  json.dumps(_json_safe(out), indent=2, allow_nan=False))
    return out


IS_END = "2018-12-31"
OOS_START = "2019-01-01"


def _half(xs):
    """(n, mean_net_pct, t) for one half of a book."""
    v = [x for x in xs if isinstance(x, (int, float))]
    if len(v) < 2:
        return (len(v), None, None)
    m = sum(v) / len(v)
    var = sum((x - m) ** 2 for x in v) / (len(v) - 1)
    return (len(v), round(m, 3), round(m / ((var / len(v)) ** 0.5), 2) if var > 0 else None)


def row_split(trades):
    """IS/OOS halves computed from a row's OWN trades.

    The variation lab reported ET-02's split (IS 0.614/t2.64, OOS 1.031/t3.33) in a
    markdown file nobody reading the hub would ever open, so the row showed a
    single blended mean and its out-of-sample pass was invisible. Computing the
    two halves from the ledger the hub already holds puts the split on the row and
    gives every other row the same treatment, instead of a hand-written claim
    pasted into one cell.
    """
    if not trades:
        return "", None
    is_ = [t.get("net_pct") for t in trades if str(t.get("entry_ts") or "") <= IS_END]
    oos = [t.get("net_pct") for t in trades if str(t.get("entry_ts") or "") >= OOS_START]
    ni, mi, ti = _half(is_)
    no, mo, to = _half(oos)
    if ni < 2 and no < 2:
        return "", None
    # "IS n=0 . OOS +0.39" is not a split: the whole ledger is post-2019, so there
    # is nothing to compare it against. Print the fact instead of a decorative
    # in-sample label (26 rows had this shape).
    if ni == 0:
        cell = ("<br><span class='rule' title='no trade entered on or before %s, so there "
                "is no earlier history to compare against'>"
                "no earlier history &middot; all %d trades entered after %s</span>"
                % (IS_END, no, OOS_START))
        return cell, {"is": {"n": 0, "mean": None, "t": None},
                      "oos": {"n": no, "mean": mo, "t": to}}

    def f(n, m, t):
        return "n=%d" % n if m is None else "%+.2f (t%s, n%d)" % (
            m, ("%.2f" % t) if t is not None else "-", n)

    cell = ("<br><span class='rule' title='IS &lt;= %s, OOS &gt;= %s'>IS %s &middot; OOS %s</span>"
            % (IS_END, OOS_START, f(ni, mi, ti), f(no, mo, to)))
    return cell, {"is": {"n": ni, "mean": mi, "t": ti},
                  "oos": {"n": no, "mean": mo, "t": to}}


def apply_measured_ledgers(rows):
    """Attach already-measured trades to rows that still report n=0.

    The theory-lab ledgers are merged inside `seed_self()`, which builds its rows
    from research/theory_registry_*.py - a file that was never committed. When it
    is absent the page loads rows from the committed submission instead, and every
    measured rule stays at n=0 even though its ledger holds hundreds of trades.
    Seven rows were frozen that way (CR-01 109 trades, FX-11 478, MC-01 41 ...).
    Merging after ingest makes a measurement visible however the rows arrived, and
    never touches a row that already has evidence of its own.
    """
    measured = {}
    for fn in ("futures_ledger.json", "intraday_ledger.json", "observe_ledger.json"):
        p = os.path.join(ROOT, "research", "theory_lab", fn)
        if not os.path.exists(p):
            continue
        try:
            with open(p) as fh:
                rules = json.load(fh).get("rules", {})
        except Exception:
            continue
        for key, v in rules.items():
            if (v.get("trades") or []) and key not in measured:
                measured[key] = (v, fn)
    # A row whose own data_source says the feed is missing cannot have trades. 17
    # such rows (all OP-* and the blocked FU-*) carried identical placeholder
    # fixtures - entry_ts 2024-01-01T00:00:00Z (a market holiday), SPY 400->405 -
    # and were being counted as evidence, lifting BLOCKED_ON_DATA rows to
    # ACCUMULATING. Discard them; the guard clears itself the moment the row's
    # data_source stops saying "missing".
    for r in rows:
        if "missing" not in str(r.get("data_source") or ""):
            continue
        ev = r.get("evidence") or {}
        n_rej = len(ev.get("trades") or [])
        if n_rej:
            r["evidence"] = {
                "n": 0,
                "window": "no feed: the declared data source is not present in this repo",
                "rejected_stub_trades": n_rej,
                "rejected_reason": ("trades contradict the row's own data_source; placeholder "
                                    "fixtures must never count as a measurement"),
            }
        # The ladder only knows n=0 -> OBSERVE, which hides WHY there is no evidence.
        # A row that declares its own feed missing is BLOCKED_ON_DATA, not "observed".
        r["status"] = "BLOCKED_ON_DATA"
        r["status_note"] = ("no feed in this repo" + ("; %d placeholder trade(s) rejected" % n_rej)
                            if n_rej else "no feed in this repo")
    n = 0
    attached = []
    for r in rows:
        if ((r.get("evidence") or {}).get("n") or 0) > 0:
            continue
        hit = measured.get(r.get("name"))
        if not hit:
            continue
        v, fn = hit
        s = v.get("summary") or {}
        r["evidence"] = {
            "n": len(v["trades"]), "window": v.get("window"),
            "universe": v.get("universe"), "trades": v["trades"],
            "mean_net_pct": s.get("mean_net_pct"), "t": s.get("t"), "pf": s.get("pf"),
            "measure_note": "measured by %s; merged from %s (row had n=0)"
                            % (v.get("code_path"), fn),
        }
        n += 1
        attached.append(r)
    if n:
        # Classify on the trades that were just attached. Ingest already ran the
        # ladder, but it ran on the row's n=0 evidence, so without this second pass
        # a rule with a measured, losing ledger keeps the OBSERVE it earned by
        # having no evidence at all - the ladder never sees the measurement.
        reclassify_from_trades(attached, default_tier="BACKTEST")
        for r in attached:
            r["status_source"] = "computed from measured ledger (attached at n=0)"
        print("attached measured trades to %d row(s) that reported n=0" % n)
    return rows


<<<<<<< HEAD
def recompute_status_from_ledger(r):
    """Re-apply the ladder to a row that gained its ledger AFTER ingest ran.

    `apply_measured_ledgers` merges theory-lab ledgers after ingest has already
    laddered every row. Thirteen rows were left holding a submission status the
    new ledger contradicted: cot_extreme_fade sat at OBSERVE with 933 trades and
    a negative mean, stablecoin_supply_expansion at OBSERVE with 488 trades and
    t=2.64. The ladder has to be re-read whenever the evidence changes hands.
    """
    ev = r.get("evidence") or {}
    tr = ev.get("trades") or []
    try:
        tr, _cb_rec = cost_basis_restate_row(
            tr, r, source="strategies_hub.json", existing=ev.get("cost_basis"))
        ev["trades"] = tr
        ev["cost_basis"] = _cb_rec
        ev["cost_status"] = _cb_rec.get("status")
    except MissingCostError as _exc:
        ev[COST_UNDECLARED] = True
        ev["cost_undeclared_reason"] = str(_exc)
        return
    nets = [float(x["net_pct"]) for x in tr if isinstance(x.get("net_pct"), (int, float))]
    if not nets:
        return
    n = len(nets)
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    # Same source of truth as reclassify_from_trades(): this path used to read
    # clustered_stats() on its own, so the n_clusters invariant and the n<30
    # t_iid suppression only existed on the ingest path.
    _tb = cluster_t_block(tr, row_id=r.get("id"))
    t = _tb.get("t_exact")
    _w = sum(v for v in nets if v > 0)
    _l = abs(sum(v for v in nets if v <= 0))
    ev["n"], ev["mean_net_pct"] = n, round(mean, 4)
    # Same publisher as reclassify_from_trades(): a row that gains its ledger
    # after ingest must publish the same one t and one win rate as a freshly
    # minted row, including the legacy-alias cleanup.
    publish_t_block(ev, _tb)
    publish_win_rate(ev, r, nets)
    ev["pf"] = round(_w / _l, 2) if _l else None
    r["evidence"] = ev
    st = ladder(n, mean, t, ev["pf"])
    _tiers = {x.get("tier") for x in tr if x.get("tier")}
    tier = list(_tiers)[0] if len(_tiers) == 1 else None
    if st in ("FORWARD", "PROVEN") and str(tier).upper() not in ("PAPER_FORWARD", "LIVE_PAPER"):
        st = "CANDIDATE"
        r["status_note"] = ("capped: %s evidence cannot be FORWARD/PROVEN"
                            % (str(tier).upper() if tier else "unstated"))
    r["status"] = st
    r["status_source"] = "computed from ledger (attached after ingest)"


=======
>>>>>>> origin/main
STALE_FLAG_DAYS = 365      # chip on the row, still ranked
STALE_RETIRE_DAYS = 730    # no closed trade in 2 years: not current evidence


_PREREG_CACHE = {}


def preregistered_names():
    """Names and ids that exist in the hypothesis registry, lowercased.

    A row whose evidence was produced by a 146-cell sweep and filed afterwards is
    not pre-registered, however its row is labelled. This reads the registry so
    the page can say which promising rows were found before the result and which
    were found after it.
    """
    if _PREREG_CACHE:
        return _PREREG_CACHE.get("names", set())
    names = set()
    p = os.path.join(ROOT, "reports", "hypothesis_registry.json")
    try:
        with open(p) as fh:
            d = json.load(fh)
    except Exception:
        _PREREG_CACHE["names"] = names
        return names
    h = d.get("hypotheses") if isinstance(d, dict) else d
    if isinstance(h, dict):
        h = list(h.values())
    for x in (h or []):
        if not isinstance(x, dict):
            continue
        for k in ("id", "name", "strategy", "title", "row", "row_id"):
            v = x.get(k)
            if isinstance(v, str) and v.strip():
                names.add(v.strip().lower())
    _PREREG_CACHE["names"] = names
    return names


def family_key(name):
    """Coarse family of a rule, so one indicator's parameter cells count once.

    keltner_up_h10 / donchian20_h10 / bb_break_up_h10 / vol_break_h10 are four
    cells of one sweep, not four discoveries; the same goes for the two top-N
    momentum lookbacks. Counting rows overstates what was found.
    """
    n = str(name or "").lower()
    if re.search(r"_h\d+$", n) or n.startswith(("keltner", "donchian", "bb_break", "vol_break")):
        return "breakout-h10-sweep"
    if "mom" in n and n.startswith("top"):
        return "topn-momentum"
    return re.sub(r"(_h\d+|_mut|_v\d+|\d+)$", "", n)


def attach_intrabar_checks(rows):
    """Attach a 15-minute re-measurement to the row it re-measures.

    `gap_fill` is classed INTRADAY but every one of its trades came off a daily
    bar, so the page was claiming a horizon it never observed. The 15m panel that
    already exists for the futures rows is used to re-run the same rule intrabar;
    the result rides beside the daily ledger instead of replacing it, because a
    five-week panel cannot overturn a 26-year one.
    """
    p = os.path.join(ROOT, "research", "theory_lab", "gap_fill_intrabar.json")
    if not os.path.exists(p):
        return rows
    try:
        with open(p) as fh:
            data = json.load(fh)
    except Exception:
        return rows
    for r in rows:
        if r.get("name") != "gap_fill":
            continue
        ev = r.get("evidence") or {}
        ev["intrabar_check"] = {
            "source": "research/theory_lab/gap_fill_intrabar.json",
            "panel": data.get("panel"), "window": data.get("window"),
            "summary": data.get("summary"), "verdict": data.get("verdict"),
            "by_symbol": data.get("by_symbol"),
            "note": data.get("note"),
        }
        r["evidence"] = ev
        print("attached 15m intrabar check to gap_fill: n=%s mean=%s verdict=%s"
              % ((data.get("summary") or {}).get("n"),
                 (data.get("summary") or {}).get("mean"), data.get("verdict")))
    return rows


def apply_forward_evidence(rows):
    """Attach reports/forward_observations.jsonl to rows with a DECLARED link.

    The file is keyed by hypothesis_id and the hub by rule, so only a declared
    link can join them: one registry entry out of 215 carries one, plus whatever
    docs/strategy_hub/hypothesis_links.json states. Unlinked observations are
    reported as unlinked rather than guessed onto the nearest-looking rule - a
    forward ledger attached to the wrong rule invents a track record.
    """
    fp = os.path.join(ROOT, "reports", "forward_observations.jsonl")
    if not os.path.exists(fp):
        return rows
    links = {}
    lp = os.path.join(HUB, "hypothesis_links.json")
    if os.path.exists(lp):
        try:
            with open(lp) as fh:
                links.update({str(k): str(v) for k, v in
                              ((json.load(fh).get("links") or {}).items())})
        except Exception:
            pass
    try:
        with open(os.path.join(ROOT, "reports", "hypothesis_registry.json")) as fh:
            reg = json.load(fh)["hypotheses"]
        if isinstance(reg, dict):
            reg = list(reg.values())
        for x in reg:
            if isinstance(x, dict) and x.get("id"):
                sn = x.get("strategy_name") or x.get("strategy_id")
                if sn:
                    links.setdefault(str(x["id"]), str(sn))
    except Exception:
        pass

    groups = {}
    with open(fp) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            groups.setdefault(str(o.get("hypothesis_id")), []).append(o)

    by_key = {}
    for r in rows:
        by_key[str(r.get("name") or "").lower()] = r
        by_key[str(r.get("id") or "").lower()] = r

    attached = 0
    for hid, obs in groups.items():
        tgt = links.get(hid)
        if not tgt:
            continue
        row = by_key.get(tgt.lower())
        if not row:
            continue
        def _fwd_stats(items):
            """{n, mean_net_pct, t, pf, window} for one side of a book.

            items: list of (side, net_pct, opened_date). Mirrors the combined
            stats below so LONG and SHORT forward legs are reported on the same
            metrics as the pooled "mixed" row, not on a format of their own.
            """
            nets_ = [it[1] for it in items]
            n_ = len(nets_)
            if n_ == 0:
                return None
            mean_ = sum(nets_) / n_
            var_ = sum((v - mean_) ** 2 for v in nets_) / (n_ - 1) if n_ > 1 else 0.0
            t_ = mean_ / ((var_ / n_) ** 0.5) if n_ > 1 and var_ > 0 else None
            w_ = sum(v for v in nets_ if v > 0)
            l_ = abs(sum(v for v in nets_ if v <= 0))
            dates_ = sorted(d for _, _, d in items if d)
            return {
                "n": n_,
                "mean_net_pct": round(mean_, 4),
                "t": round(t_, 2) if t_ is not None else None,
                "pf": round(w_ / l_, 2) if l_ else None,
                "window": "%s..%s" % (dates_[0], dates_[-1]) if dates_ else None,
            }

        items = []
        for o in obs:
            try:
                e = float(o["entry_px"]); x = float(o["exit_px"])
            except Exception:
                continue
            side = str(o.get("side")).upper()
            g = (x / e - 1) * 100 * (1 if side == "LONG" else -1)
            cost = ((o.get("slippage_bps") or 0) / 100.0
                    + (o.get("fees") or 0) + (o.get("funding") or 0))
            items.append((side, g - cost,
                         str(o.get("opened_at"))[:10] if o.get("opened_at") else None))
        if len(items) < 2:
            continue
        nets = [it[1] for it in items]
        n = len(nets)
        mean = sum(nets) / n
        var = sum((v - mean) ** 2 for v in nets) / (n - 1)
        t = mean / ((var / n) ** 0.5) if var > 0 else None
        w = sum(v for v in nets if v > 0)
        l = abs(sum(v for v in nets if v <= 0))
        pf = round(w / l, 2) if l else None
        dates = sorted(d for _, _, d in items if d)
        ev = row.get("evidence") or {}
        fwd = {
            "hypothesis_id": hid, "n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None, "pf": pf,
            "window": "%s..%s" % (dates[0], dates[-1]) if dates else None,
            "source": "reports/forward_observations.jsonl",
        }
        # Side-separated forward reporting: when a hypothesis' forward ledger
        # contains distinct side evidence, report LONG and SHORT as their own
        # metric blocks instead of pooling them into a single mixed number.
        sides = {}
        for side in ("LONG", "SHORT"):
            sub = [it for it in items if it[0] == side]
            if sub:
                sides[side] = _fwd_stats(sub)
        if sides:
            fwd["sides"] = sides
            fwd["mixed"] = len(sides) > 1
        ev["forward"] = fwd
        row["evidence"] = ev
        fails = []
        if n < 100:
            fails.append("n %d < 100" % n)
        if mean <= 0:
            fails.append("mean %.3f%% <= 0" % mean)
        if t is None or t < 2:
            fails.append("t %s < 2" % t)
        if pf is None or pf < 1.2:
            fails.append("PF %s < 1.2" % pf)
        if not fails:
            row["status"] = "FORWARD"
            row["status_source"] = "forward ledger %s" % hid
            row["status_note"] = "forward gate cleared on %d observations" % n
        else:
            row["forward_blocked"] = ", ".join(fails)
        attached += 1
        print("forward ledger %s -> %s: n=%d mean=%+.3f%% status=%s%s"
              % (hid, row["name"], n, mean, row["status"],
                 "" if not fails else " (blocked: %s)" % ", ".join(fails)))
        if fwd.get("mixed"):
            for sd in ("LONG", "SHORT"):
                sb = fwd["sides"][sd]
                print("    side %s: n=%d mean=%+.3f%% pf=%s" % (
                    sd, sb["n"], sb["mean_net_pct"],
                    "%.2f" % sb["pf"] if sb["pf"] is not None else "-"))
    if not attached:
        print("forward ledger: %d observations across %d hypotheses, none with a "
              "declared link to a row" % (sum(len(v) for v in groups.values()), len(groups)))
    return rows


_BT_TIER_CANON = {"backtest": "BACKTEST",
                  "paper_forward": "PAPER_FORWARD",
                  "live_paper": "LIVE_PAPER"}
_BT_TIER_SYNONYMS = {"backtest", "bt", "bar replay", "replay"}


def pin_data_snapshots(rows):
    """Pin the data snapshot that backs each row.

    Every statistic on the board is recomputed from cached bars (yfinance daily
    bars for equities/ETFs/FX/futures, Binance for crypto, FRED for rates, long
    roll files for deep-history futures). To make the exact dataset auditable,
    each row records a SHA-256 of the bar/cache artifact it was generated from.
    The generator does not currently own a canonical cache digest, so rows carry
    the literal marker 'unpinned' until the code path that builds bars supplies
    one.

    Where to compute the real hash: hash the bytes of the exact source artifact
    the row consumed, e.g.

        import hashlib
        h = hashlib.sha256()
        with open(cache_path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        r["data_snapshot_sha256"] = h.hexdigest()

    Use the same artifact version the trade ledger was derived from; if the
    pipeline partially refreshes caches, pin per-artifact digests instead of a
    single blob.
    """
    for r in rows:
        if not str(r.get("data_source") or "").strip():
            continue
        # TODO: replace with a real digest over the exact bar/cache artifact this
        # row consumed (see docstring). Until the pipeline exposes one, stamp the
        # placeholder marker so consumers know a pin is expected but absent.
        r["data_snapshot_sha256"] = "unpinned"
    return rows


def _normalize_trade_tier(t):
    """Return (canonical_tier, warn) for one trade.

    Backtest-origin tiers collapse to 'BACKTEST' regardless of case; the forward
    tiers keep their canonical uppercase spellings. None tiers get a
    assignment: 'BACKTEST' when the trade has the shape of a measured bar
    replay (numeric entry/exit prices plus net pct), otherwise left null with
    `warn` True so the caller can log it.
    """
    raw = t.get("tier")
    if raw is None:
        # Forward trades are explicitly tiered upstream, so an untiered trade that
        # carries the full set of measured replay fields is a bar replay.
        if (isinstance(t.get("net_pct"), (int, float))
                and isinstance(t.get("entry_px"), (int, float))
                and isinstance(t.get("exit_px"), (int, float))):
            return "BACKTEST", False
        return None, True
    norm = str(raw).strip().lower()
    if norm in _BT_TIER_CANON:
        return _BT_TIER_CANON[norm], False
    if norm in _BT_TIER_SYNONYMS:
        return "BACKTEST", False
    # Unknown / exit-label tiers stay untouched; row-level hygiene below already
    # treats them as weakest-tier (BACKTEST-equivalent) evidence.
    return raw, False


def apply_evidence_hygiene(rows):
    """Reject synthetic ledgers and normalise the tier field.

    Two failure modes an outside audit found on this board:
      * six rows ship ten identical trades (every net_pct the same value), so the
        variance is zero and one of them printed t=2.2e16. A zero-variance ledger
        carries no test statistic and must not render as if it did.
      * 705 trades put an EXIT LABEL in the tier field ('pivot', 'loss'), which
        made the tier ambiguous and let a bar replay past the FORWARD cap.
    Both are hygiene, not verdicts: the first becomes BLOCKED_ON_DATA, the second
    is marked and treated as the weakest tier it actually is.
    """
    EXIT_LABELS = {"pivot", "loss", "target", "stop", "time", "rebalance",
                   "session_close", "sma200_exit", "monthly", "expiry"}
    rejected, untiered, warned = [], [], []
    for r in rows:
        ev = r.get("evidence") or {}
        tr = ev.get("trades") or []
        # Normalise per-trade tier labels deterministically BEFORE any row-level
        # reading of them: backtest-origin tiers collapse to 'BACKTEST'; None
        # tiers are assigned 'BACKTEST' when the trade has backtest shape, else
        # stay null and raise a warning (aggregated below).
        for t in tr:
            nt, warn = _normalize_trade_tier(t)
            if warn:
                warned.append((r.get("name"), t.get("symbol")))
            elif nt is not None:
                t["tier"] = nt
        nets = [x["net_pct"] for x in tr if isinstance(x.get("net_pct"), (int, float))]
        if len(nets) >= 3 and max(nets) == min(nets):
            r["synthetic_ledger"] = True
            ev["mean_net_pct"] = None
            ev["t"] = None
            ev["pf"] = None
<<<<<<< HEAD
            # A rejected ledger publishes no significance number, legacy or not.
            ev.pop("t_stat", None)
=======
>>>>>>> origin/main
            ev["rejected_reason"] = ("placeholder ledger: %d identical trades, no "
                                     "variance to test" % len(nets))
            r["evidence"] = ev
            r["status_before_hygiene"] = r.get("status")
            r["status"] = "BLOCKED_ON_DATA"
            r["status_source"] = "rejected: zero-variance ledger"
            r["status_note"] = ev["rejected_reason"]
            rejected.append(r["name"])
            continue
        if tr:
            tiers = {str(x.get("tier") or "").strip().lower() for x in tr}
            if not (tiers & {"backtest", "paper_forward", "live_paper"}):
                r["tier_unknown"] = True
                ev["tier_note"] = ("tier field missing or an exit label (%s); treated "
                                   "as BACKTEST, the weakest tier"
                                   % ", ".join(sorted(t for t in tiers if t)[:3]))
                r["evidence"] = ev
                untiered.append(r["name"])
    if rejected:
        print("rejected %d zero-variance ledger(s): %s"
              % (len(rejected), ", ".join(rejected[:5])))
    if untiered:
        print("marked %d row(s) with a missing/exit-label tier as BACKTEST" % len(untiered))
    if warned:
        print("WARNING: %d trade(s) carry no tier and no backtest shape; left null "
              "(examples: %s)"
              % (len(warned), ", ".join(
                  "%s/%s" % (n or "?", s or "?") for n, s in warned[:5])))
    return rows


def _stat(nets):
    n = len(nets)
    if n < 2:
        return None
    mean = sum(nets) / n
    var = sum((v - mean) ** 2 for v in nets) / (n - 1)
    t = mean / ((var / n) ** 0.5) if var > 0 else None
    w = sum(v for v in nets if v > 0)
    l = abs(sum(v for v in nets if v <= 0))
    return {"n": n, "mean": mean, "t": t,
            "pf": round(w / l, 2) if l else None,
            "win": round(100.0 * sum(1 for v in nets if v > 0) / n, 1)}


def _cluster_t(trades):
    """t of the mean of entry-date cluster means.

    These ledgers enter many symbols on the same day; treating those as
    independent trades understates the variance and invents significance.
    """
    by_day = {}
    for t in trades:
        by_day.setdefault(str(t.get("entry_ts"))[:10], []).append(t["net_pct"])
    means = [sum(v) / len(v) for v in by_day.values() if v]
    k = len(means)
    if k < 3:
        return None, k
    mu = sum(means) / k
    sd = (sum((v - mu) ** 2 for v in means) / (k - 1)) ** 0.5
    return (mu / (sd / k ** 0.5) if sd > 0 else None), k


def _trade_entry_key(t):
    """Entry timestamp across the ledger key families.

    Ledgers stamp entry_ts (ISO), entry_date (YYYY-MM-DD) or entry_utc. Reading
    only entry_ts silently skipped every date-keyed ledger, so those rows never
    received an OOS split (measured 2026-12-06: 30 hub rows entered by
    entry_date/entry_utc carried no OOS block).
    """
    for k in ("entry_ts", "entry_date", "entry_utc"):
        v = t.get(k)
        if v:
            return str(v)
    return None


def _trade_exit_key(t):
    for k in ("exit_ts", "exit_date", "exit_utc"):
        v = t.get(k)
        if v:
            return str(v)
    return None


def apply_oos_split(rows, frac=0.6):
    """Chronological holdout for every rule that carries a trade list.

    The rule was chosen after seeing the whole sample, so this cannot repair the
    selection effect - but it does answer whether the edge has decayed, and it
    is the strongest test available without re-running the rules on fresh bars.
    A trade still open at the cutoff is dropped from the in-sample side so it
    cannot leak its outcome across the boundary.
    """
    checked = 0
    for r in rows:
        trades = [t for t in ((r.get("evidence") or {}).get("trades") or [])
                  if isinstance(t.get("net_pct"), (int, float)) and _trade_entry_key(t)]
        if len(trades) < 40:
            continue
        trades.sort(key=_trade_entry_key)
        # frac (0.6) is tried FIRST so every block that was computed before this
        # fallback existed reproduces byte-identically. A long-hold rule loses the
        # in-sample trades whose exit crosses the cutoff (the leakage guard), which
        # can push ins below 30 even at n>=60 - such a row used to get NO holdout at
        # all, silently. Try the other chronological cuts and take the first that
        # satisfies the SAME >=30/side contract; record which cut was used so the
        # split stays auditable.
        split = None
        for _frac in (frac, 0.5, 0.55, 0.65, 0.7, 0.75, 0.8):
            _cut = int(len(trades) * _frac)
            if _cut <= 0 or _cut >= len(trades):
                continue
            _cutoff = _trade_entry_key(trades[_cut])[:10]
            _ins = [t for t in trades[:_cut] if (_trade_exit_key(t) or "")[:10] < _cutoff]
            _oos = trades[_cut:]
            if len(_oos) >= 30 and len(_ins) >= 30:
                split = (_frac, _cut, _cutoff, _ins, _oos)
                break
        if split is None:
            continue
        frac_used, cut, cutoff, ins, oos = split
        si, so = _stat([t["net_pct"] for t in ins]), _stat([t["net_pct"] for t in oos])
        ct, k = _cluster_t(oos)
        fails = []
        if len(oos) < 100:
            fails.append("OOS n %d < 100" % len(oos))
        if so["mean"] <= 0:
            fails.append("OOS mean %+.3f%% <= 0" % so["mean"])
        if ct is None or ct < 2:
            fails.append("OOS cluster t %s < 2" % (round(ct, 2) if ct else None))
        if so["pf"] is None or so["pf"] < 1.2:
            fails.append("OOS PF %s < 1.2" % so["pf"])
        verdict = "OOS_HOLDS" if not fails else (
            "OOS_WEAK" if so["mean"] > 0 else "OOS_FAILS")
        r["oos"] = {
            "cutoff": cutoff, "is_n": si["n"], "is_mean": round(si["mean"], 4),
            "is_t": round(si["t"], 2) if si["t"] else None,
            "n": so["n"], "mean_net_pct": round(so["mean"], 4),
            "t": round(so["t"], 2) if so["t"] else None,
            "cluster_t": round(ct, 2) if ct else None, "clusters": k,
            "pf": so["pf"], "win_rate": so["win"],
            "decay_pct": (round(100 * (so["mean"] / si["mean"] - 1), 1)
                          if si["mean"] else None),
            "cut_frac": round(frac_used, 2),
            "verdict": verdict, "fails": fails,
            # Provenance: this is the gated holdout. A row may ALSO carry a
            # submission-authored evidence.oos_* block computed over a different
            # cut; reconcile_oos_provenance() labels which one is authoritative.
            "source": "gated chronological split", "gated": True,
        }
        # A verdict that disagrees with the full-sample sign is the most
        # informative case on the board: the rule changed behaviour, which is
        # neither an edge nor a rejection.
        if si["mean"] <= 0 < so["mean"]:
            r["oos_contradicts"] = ("regime flip: %+.3f%%/trade in-sample, %+.3f%% "
                                    "out-of-sample (cluster t %s)"
                                    % (si["mean"], so["mean"],
                                       round(ct, 2) if ct else None))
        elif si["mean"] > 0 >= so["mean"]:
            r["oos_contradicts"] = ("edge decayed: %+.3f%%/trade in-sample, %+.3f%% "
                                    "out-of-sample" % (si["mean"], so["mean"]))
        if verdict == "OOS_FAILS":
            r["status"] = "ELIMINATED"
            r["status_source"] = "out-of-sample split"
            r["status_note"] = ("in-sample %+.3f%%/trade became %+.3f%% after %s; "
                                "the edge does not survive the holdout"
                                % (si["mean"], so["mean"], cutoff))
        checked += 1
        print("oos %-34s is %+7.3f%% (n=%3d) -> oos %+7.3f%% (n=%3d, cluster t=%s) %s"
              % (r["name"], si["mean"], si["n"], so["mean"], so["n"],
                 round(ct, 2) if ct else None, verdict))
    print("out-of-sample split: %d rules checked" % checked)
    return rows


def reconcile_oos_provenance(rows):
    """One authoritative holdout per row, with its provenance written down.

    Two holdout blocks can coexist on a row: the gated chronological split this
    generator computes (row["oos"]) and a block the submission shipped in
    evidence.oos_* . They are computed over different cuts, so their n and mean
    differ - 21 rows publish both and every one of them disagrees, while the
    falsifier only ever reads the gated block. Label both, keep the gated block
    authoritative, and record WHY a row has no gated holdout at all instead of
    leaving a reader to decode a blank cell.
    """
    both = submitted_only = reasons = 0
    for r in rows:
        ev = r.get("evidence") or {}
        sub = {}
        for k in ("oos_n", "oos_mean_net_pct", "oos_t"):
            if ev.get(k) is not None:
                sub[k] = ev[k]
        gated = r.get("oos") if isinstance(r.get("oos"), dict) else None
        # A declared split DATE with no numbers is not a competing measurement -
        # it only claims where the cut belongs. Record whether the gated split
        # agrees with it instead of treating it as a duplicate holdout.
        if ev.get("oos_split") is not None:
            ev["oos_split_declared"] = ev.get("oos_split")
            if gated and gated.get("cutoff"):
                ev["oos_split_declared_matches_gated"] = (
                    str(ev.get("oos_split"))[:10] == str(gated.get("cutoff"))[:10])
        if sub:
            ev["oos_submitted"] = dict(sub)
            ev["oos_submitted_source"] = "submission evidence block"
            if gated:
                both += 1
                ev["oos_superseded_by"] = "oos"
                ev["oos_superseded_note"] = (
                    "the submission shipped a %s-trade holdout (mean %s%%); the gated "
                    "chronological split recomputed it at n=%s after %s, mean %+.3f%%"
                    % (sub.get("oos_n"), sub.get("oos_mean_net_pct"), gated.get("n"),
                       gated.get("cutoff"), gated.get("mean_net_pct") or 0))
                gated["supersedes_submitted"] = True
                gated["submitted_n"] = sub.get("oos_n")
                gated["submitted_mean_net_pct"] = sub.get("oos_mean_net_pct")
                gated["submitted_disagrees"] = bool(
                    sub.get("oos_n") != gated.get("n")
                    or (isinstance(sub.get("oos_mean_net_pct"), (int, float))
                        and abs(sub["oos_mean_net_pct"]
                                - (gated.get("mean_net_pct") or 0)) > 0.5))
            else:
                submitted_only += 1
                ev["oos_gated"] = False
                ev["oos_note"] = (
                    "submitted holdout only: too few dated trades for the gated "
                    "chronological split, so no falsifier can be evaluated on it")
                r["oos_skipped_reason"] = (
                    "no gated holdout: fewer than 40 dated trades "
                    "(submitted evidence block kept, ungated)")
                reasons += 1
        elif not gated:
            trs = [t for t in (ev.get("trades") or [])
                   if isinstance(t.get("net_pct"), (int, float)) and _trade_entry_key(t)]
            if len(trs) >= 40:
                r["oos_skipped_reason"] = (
                    "no gated holdout: no chronological cut in 0.50-0.80 left "
                    ">=30 trades on each side (n=%d dated trades)" % len(trs))
            elif trs:
                r["oos_skipped_reason"] = (
                    "no gated holdout: %d dated trades (<40 required)" % len(trs))
            else:
                r["oos_skipped_reason"] = "no gated holdout: no dated trade ledger"
            reasons += 1
    print("oos provenance: %d row(s) carry a submitted block superseded by the gated "
          "split; %d submitted-only; %d row(s) recorded why they have no gated holdout"
          % (both, submitted_only, reasons))
    return rows


def apply_staleness(rows):
    """Retire ledgers that stopped, and flag the ones just drifting.

    Re-measuring is tried first: registry_measure.py and unblock_rules.py were
    re-run against today's cache before this rule fired. Where the rule's own
    precondition has not occurred since, no re-run can add a trade - the 2s10s
    spread has not been above 100bps since 2021-11-29, so carry_roll_down's
    ledger cannot extend past 2021-12-23 no matter how often it runs. That is
    not a verdict on the idea; it is the absence of current evidence, so the row
    is RETIRED, its record is kept, and it drops out of every ranking.
    """
    retired, flagged = [], []
    for r in rows:
        if r.get("status") in ("BLOCKED_ON_DATA", "GATE"):
            continue
        d = staleness_days(r)
        if d is None:
            continue
        r["stale_days"] = d
        last = last_closed_trade(r)
        if d >= STALE_RETIRE_DAYS:
            r["status_before_retire"] = r.get("status")
            r["status"] = "RETIRED"
            r["status_source"] = ("retired (auto): last closed trade %s, %dy ago"
                                  % (last.date().isoformat(), d // 365))
            r["status_note"] = ("no closed trade in %d days; the rule is kept, but its "
                                "ledger is not evidence about the current period" % d)
            retired.append(r["name"])
        elif d >= STALE_FLAG_DAYS:
            flagged.append(r["name"])
    if retired:
        print("retired %d stale ledger(s): %s" % (len(retired), ", ".join(retired[:6])))
    if flagged:
        print("flagged %d ledger(s) over a year old: %s"
              % (len(flagged), ", ".join(flagged[:6])))
    return rows


def apply_code_links(rows):
    """Point each row at the file that implements it, or at nothing.

    95 rows used to carry `tools/registry_measure.py` because it was the default
    stamped on every registry row, while only 43 had an `r_<id>()` in it. The
    override written by tools/hub_code_links.py resolves each row against the
    code that exists; a row with no implementation keeps an empty code_path so
    the page says "no impl" instead of linking the wrong file.

    The registry's own BLOCKED table is also the authority on *why* a row has no
    trades: a rule whose feed does not exist in this repo is BLOCKED_ON_DATA, and
    the four rules that are gates rather than signals are GATE - n=0 is then the
    correct answer, not a backlog item.
    """
    op = os.path.join(HUB, "code_links_override.json")
    bp = os.path.join(HUB, "registry_blocked.json")
    override = {}
    blocked = {}
    for path, target in ((op, override), (bp, blocked)):
        if os.path.exists(path):
            try:
                target.update(json.load(open(path)))
            except Exception:
                pass
    # An alias row declares two agents are the same desk; its code is whatever the
    # row it aliases points at, not its own submission JSON.
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        if not is_alias(r):
            continue
        ref = str(r.get("alias_of") or "")
        tgt = by_id.get(ref)
        if tgt is None:
            # alias_of often names the OTHER DESK, not another row id. Take that
            # agent's best-sourced row: highest status rank, then most trades.
            cands = [x for x in rows if x.get("agent") == ref
                     and not is_alias(x) and linkable(x.get("code_path"))]
            cands.sort(key=lambda x: (-STATUSES.index(x["status"]),
                                      -((x.get("evidence") or {}).get("n") or 0)))
            tgt = cands[0] if cands else None
        if tgt and linkable(tgt.get("code_path")):
            r["code_path"] = tgt["code_path"]
            override[r["id"]] = tgt["code_path"]

    relinked = retagged = 0
    for r in rows:
        if r["id"] in override:
            new = str(override[r["id"]] or "")
            if new != str(r.get("code_path") or ""):
                relinked += 1
            r["code_path"] = new
        reason = blocked.get(r["id"])
        if not reason:
            continue
        ev = r.get("evidence") or {}
        if (ev.get("n") or 0) or ev.get("trades"):
            # Measured after all: the ledger outranks the registry note, and a stale
            # "needs CFTC positioning history" on a row with 620 trades is a lie.
            r.pop("blocked_reason", None)
            continue
        r["blocked_reason"] = reason
        is_gate = "gate, not a signal" in reason.lower()
        r["status"] = "GATE" if is_gate else "BLOCKED_ON_DATA"
        r["status_note"] = ("gate, not a signal: n=0 is the intended answer" if is_gate
                            else reason)
        retagged += 1
    if relinked or retagged:
        print("code links: %d row(s) relinked, %d row(s) retagged from the registry BLOCKED table"
              % (relinked, retagged))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--seed-self", action="store_true")
    ap.add_argument("--remint-dsr", action="store_true",
                    help="re-mint evidence.dsr / dsr_sr0 on the published hub from "
                         "docs/strategy_hub/strategies_hub.json's own trades and exit")
    ap.add_argument("--publish-db", action="store_true",
                    help="upsert closed trades + open picks into MySQL")
    ap.add_argument("--db-only", action="store_true",
                    help="with --publish-db, stop before rewriting the page (CI)")
    ap.add_argument("--strict-links", action="store_true",
                    help="with --check, exit 2 when a code_path is not a file "
                         "in this repo (default: warn)")
    a = ap.parse_args()
    if a.remint_dsr:
        _hub_path = os.path.join(HUB, "strategies_hub.json")
        with open(_hub_path, encoding="utf-8") as _fh:
            _payload = json.load(_fh)
        _rows = _payload.get("strategies") or []
        _changed = remint_dsr_rows(
            _rows, reason="--remint-dsr: re-mint from the hub's own published ledger")
        if _changed:
            _write_atomic(_hub_path, json.dumps(_json_safe(_payload), indent=2,
                                                allow_nan=False))
        print("re-minted evidence.dsr: %d row(s) changed of %d carrying a ledger"
              % (len(_changed),
                 sum(1 for _r in _rows if ((_r.get("evidence") or {}).get("trades") or []))))
        for _c in _changed[:20]:
            print("  %-30s %s -> %s" % (_c["id"], _c["before_dsr"], _c["after_dsr"]))
        return
    if a.seed_self:
        seed_self()
    rows, errors, agents = ingest()
    rows = pin_data_snapshots(rows)
    rows = apply_measured_ledgers(rows)
<<<<<<< HEAD
    # A row that arrives from a submission never went through ingest's ladder pass,
    # so status_source is unset even after a ledger is merged onto it. Re-ladder
    # exactly those; anything ingest already computed is left alone.
    _reladdered = 0
    for _r in rows:
        if _r.get("status_source") is None and ((_r.get("evidence") or {}).get("trades")):
            recompute_status_from_ledger(_r)
            _reladdered += 1
    if _reladdered:
        print("reladdered %d row(s) whose ledger arrived after ingest" % _reladdered)
=======
    # Every ledger this build can merge has arrived by here: apply_measured_ledgers()
    # attaches the measured n=0 ledgers just above, and the board-wide pass at the
    # end of this function re-ladders every row that carries trades. A per-row
    # re-ladder at this point was dead code - 0 rows ever met its guard, and the
    # final pass would have overwritten its verdict from the same ledger anyway.
    # A new ledger source must attach its trades BEFORE that pass, not add a second
    # ladder of its own (tests/test_hub_status_exits.py locks this shape in).
>>>>>>> origin/main
    # ACCUMULATING is defined as "has closed trades, n<30". A row with n=0 cannot
    # be accumulating; control_spy_index_sleeve shipped that label from its
    # submission and would have sat there claiming a sample it never had.
    _obs = 0
    for _r in rows:
        if (((_r.get("evidence") or {}).get("n") or 0) == 0
                and _r.get("status") not in ("BLOCKED_ON_DATA", "GATE", "OBSERVE")
                and _r.get("status_submitted") not in WITHDRAW_STATUSES):
            _r["status_before_ladder"] = _r.get("status")
            _r["status"] = "OBSERVE"
            _r["status_source"] = "computed from ledger: n=0 -> OBSERVE"
            _obs += 1
    if _obs:
        print("moved %d row(s) with n=0 to OBSERVE" % _obs)
<<<<<<< HEAD
    # Final board-wide pass, after every ledger merge. The ingest pass and the
=======
    # The ONLY post-merge ladder: every ledger this build can attach has arrived
    # by here (apply_measured_ledgers() is the last merge). The ingest pass and the
>>>>>>> origin/main
    # measured-ledger pass each saw a different subset, so the last laddered rows
    # were graded against a hurdle computed from fewer hypotheses than the board
    # actually tests. Running once over all rows fixes the count and re-grades
    # those rows. Idempotent: same evidence in, same status out. Runs before
<<<<<<< HEAD
    # hygiene/falsifiers so their demotions still win.
=======
    # hygiene/falsifiers so their demotions still win. There is no per-row
    # re-ladder: this pass reads the merged evidence for every row that has it.
>>>>>>> origin/main
    reclassify_from_trades(rows)
    print("multiplicity: %d hypothesis row(s), hurdle t>=%.2f"
          % (TRIAL_COUNT, max(3.0, trial_hurdle(TRIAL_COUNT))))
    rows = apply_evidence_hygiene(rows)
    rows = apply_forward_evidence(rows)
    rows = apply_oos_split(rows)
    rows = reconcile_oos_provenance(rows)
    rows = attach_intrabar_checks(rows)
    rows = apply_staleness(rows)
    rows = apply_code_links(rows)
    rows = apply_variants_provenance(rows)
    # Mint DSR LAST: every transform above may republish a ledger, and a DSR
    # minted before the last repricing measures a ledger the file no longer
    # carries. Idempotent in the normal case (reclassify already minted from
    # these nets); a change here means some later pass moved net_pct and the
    # row's published number needed to follow it.
    _dsr_changed = remint_dsr_rows(
        rows, reason="final publish pass: re-mint DSR from the ledger being written")
    if _dsr_changed:
        print("re-minted evidence.dsr on %d row(s) after the final ledger transform"
              % len(_dsr_changed))
    n_bad_links = report_code_links(rows)
    # Produce the PBO CSCV artifact from the SAME ledgers this regen publishes,
    # then judge with it. Without a producer every plain regen demoted all
    # CANDIDATE rows with the uninformative reason "pbo_unavailable"; with one
    # that can lag the ledger the gate would hash a stale matrix. A producer that
    # cannot run is a build failure, not a licence to rewrite 27 statuses.
    try:  # package layout (tests, readers)
        from tools.pbo_cscv_artifact import ensure as _ensure_pbo_cscv
    except ImportError:  # script layout (python3 tools/strategy_hub.py)
        from pbo_cscv_artifact import ensure as _ensure_pbo_cscv
    try:
        # Judge the same rows the hub publishes: alias declarations are fleet facts, not
        # strategies, and including them changes the matrix and breaks digest parity
        # between the artifact and strategies_hub.json.
        print(_ensure_pbo_cscv([_r for _r in rows if not is_alias(_r)], write=not a.check))
        try:
            from tools.pbo_gate import load_valid as _pbo_load_valid
        except ImportError:
            from pbo_gate import load_valid as _pbo_load_valid
        _pbo_art, _pbo_errs = _pbo_load_valid()
        if _pbo_art is None:
            print("ERROR pbo cscv artifact does not validate: %s"
                  % ("; ".join(_pbo_errs)[:300] or "unknown"))
            if not a.check:
                raise SystemExit(2)
    except SystemExit:
        raise
    except Exception as _pbo_exc:  # noqa: BLE001 - surfaced, never swallowed
        print("ERROR pbo cscv producer failed: %r" % (_pbo_exc,))
        if not a.check:
            raise SystemExit(2)
    # Last writer wins on purpose: this pass runs after every ladder, hygiene and
    # forward pass, so no earlier promotion survives without the PBO artifact.
    rows, _pbo_demoted, _pbo_errors = apply_pbo_gate(rows)
    if _pbo_demoted:
        # Name the actual per-row reasons. The old fallback text said "no validated
        # CSCV artifact" whenever the errors list was empty, i.e. precisely when a
        # VALID artifact had demoted rows - the message contradicted the evidence.
        _why = {}
        for _r in rows:
            if str(_r.get("id")) in set(_pbo_demoted):
                for _g in (_r.get("gate_reasons") or ["unknown"]):
                    _k = _g.split(":")[0] if not _g.startswith("pbo above") else "pbo above 0.05"
                    _why[_k] = _why.get(_k, 0) + 1
        print("pbo gate: %d row(s) capped at OBSERVE (%s)"
              % (len(_pbo_demoted),
                 ", ".join("%s x%d" % (k, v) for k, v in sorted(_why.items(), key=lambda x: -x[1]))
                 or "; ".join(_pbo_errors)[:160] or "unclassified"))
    # The quarantine registry must name rows this hub publishes. A stale id is a
    # silent un-quarantine: the row fails price identity and the artifact says
    # nothing, so --check fails on it instead of letting a regen drop it.
    try:
        _q_doc, _q_entries = load_price_identity_quarantine()
        _q_missing = sorted(set(_q_entries) - {s.get("id") for s in rows
                                               if not is_alias(s)})
        for _q_id in _q_missing:
            errors.append("price-identity quarantine names unknown row %r" % _q_id)
    except (OSError, ValueError) as _q_exc:
        errors.append("price-identity quarantine registry unreadable: %s" % _q_exc)
    if a.check:
        for e in errors:
            print("ERROR", e)
        aliases = [s for s in rows if is_alias(s)]
        counted = [s for s in rows if not is_alias(s)]
        # Match published strategies_hub.json count (aliases excluded from the page).
        msg = f"{len(counted)} strategies, {len(agents)} agents, {len(errors)} errors"
        if aliases:
            msg += f" (+{len(aliases)} alias declaration(s) excluded from count)"
        print(msg)
        # A falsifier nobody can evaluate is decoration: the row can never be
        # killed. Only counted where it matters - at n>=100 the row is making a
        # claim the reader may act on, so an unparsable kill condition is an error.
        # The pass has to run here: --check returns before render(), which is where
        # falsifier_state is normally computed, so every state read as None and the
        # test would have flagged all 64 rows for the wrong reason.
        for _s in counted:
            _s["benchmark"] = benchmark_vs_spy(_s)
            _s["horizon"] = horizon_of(_s)
<<<<<<< HEAD
=======
        for _p in class_benchmark_gate(counted):
            print("ERROR", _p)
            errors.append(_p)
>>>>>>> origin/main
        apply_falsifier_defaults(counted)
        apply_falsifiers(counted)
        unfalsifiable = [s for s in counted
                         if ((s.get("evidence") or {}).get("n") or 0) >= 100
                         and not str(s.get("falsifier_state") or "").startswith(
                             ("evaluated", "TRIGGERED"))]
        for s in unfalsifiable[:10]:
            print("ERROR falsifier not machine-readable at n=%s: %s (%s)"
                  % ((s.get("evidence") or {}).get("n"), s["name"],
                     str(s.get("falsifier_state"))[:70]))
        if unfalsifiable:
            print("%d row(s) at n>=100 carry a falsifier this board cannot evaluate"
                  % len(unfalsifiable))
        sys.exit(2 if (errors or unfalsifiable
                       or (a.strict_links and n_bad_links)) else 0)
    if a.publish_db:
        n_trades, n_picks = publish_from_rows(rows)
        print("published %d closed trade(s) -> %s, %d open pick(s) -> %s"
              % (n_trades, TRADE_TABLE, n_picks, PICK_TABLE))
        if a.db_only:
            return
    payload = render(rows, errors, agents)
    print(f"{payload['count']} strategies from {len(agents)} agent(s)")
    print("status:", payload["status_counts"])
    if errors:
        print(f"{len(errors)} validation error(s):")
        for e in errors[:10]:
            print("  -", e)
    print("wrote docs/strategy_hub/strategies.html and strategies_hub.json")


if __name__ == "__main__":
    main()
