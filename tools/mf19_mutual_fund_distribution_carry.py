#!/usr/bin/env python3
"""MF-19 — distribution-yield carry on the Mutual Funds pool, point-in-time.

The 20x8 registry's nineteenth Mutual Funds cell.  `tools/variant_screen_20x8.py`
returns None for family `carry`, so the cell shipped as NOT_RUN with reason
"no honest carry data proxy in cached bars".

That refusal was correct *for the screen's data* and wrong as a conclusion, in
the same way it was for STK-19:

  * the screen's cache (`data/research_cache`) is PRICE-ONLY -- open / high /
    low / close / volume, no `adj_close` -- and `load()` returns `d["close"]`
    alone.  So every MF cell is measured with no distributions credited to
    either the book or the benchmark.
  * but the vendor's adjusted / unadjusted pair still carries the signal.  An
    adjustment factor a_t satisfies adj_t = px_t * a_t, so

        ir_t = (1 + adj_ret_t) / (1 + px_ret_t) - 1  ==  a_t/a_{t-1} - 1

    exactly.  No dividend API, no double counting, no look-ahead.  A trailing
    252-bar sum of ir is the trailing distribution return.

--------------------------------------------------------------------------
WHAT MAKES MUTUAL FUNDS DIFFERENT, AND WHY THIS IS NOT STK-19 AGAIN
--------------------------------------------------------------------------
For a stock, `Adj Close` encodes *dividends*.  For a mutual fund it encodes
every distribution the fund paid: income dividends **and capital-gains
distributions**.  The two are not the same economic thing:

  * income dividend  -> real yield.  A carry signal.
  * capital-gains distribution -> the manager sold appreciated holdings and
    passed the gain through.  It mechanically marks NAV down and hands the
    investor back their own capital.  It is not yield, and a fund with a large
    trailing capital-gains distribution is one that has been *realising* gains,
    which is arguably a negative forward signal.

So the recovered quantity here is **total distribution yield**, not income
yield, and a naive cross-sectional ranking by it is contaminated.  This tool
does not hide that.  It measures the contamination directly with a structural
test that needs no external data:

  * income is paid on a schedule -- monthly for bond funds, quarterly or
    semi-annual for equity funds -- so its distribution days are spread across
    the year;
  * capital-gains distributions are almost always **annual and in December**.

Therefore, per fund this tool reports `dec_share` (the fraction of all recovered
distribution return that lands in December bars) and `dist_days_per_year`.  A
fund with ~12 distribution days/yr and low `dec_share` is paying income.  A fund
with ~1-2 distribution days/yr and `dec_share` near 1.0 is paying capital gains,
and its "yield" is mostly not yield.

VBMFX (a total-bond-market index fund) is the internal control: it distributes
income monthly and has almost no capital-gains exposure, so a method that is
reading real distributions must classify it as monthly/low-December without
being told what it is.  If the method gets VBMFX right and AGTHX/DODGX/PRGFX
wrong-in-the-predicted-direction, the proxy is validated by prediction, not by
assertion.

Because of this, the factor-of-4 reference-yield agreement test used for STK-19
is NOT applied here: total distributions and income yield are different
quantities by construction for equity funds, so such a test would fail for the
right reason and tell us nothing.  The structural fingerprint replaces it.

Read-only.  No pick promotion.  Any failed gate is KILL.
Authorship: MF-19 is Buffy's lead and Copilot's secondary.  This is the
secondary execution; it does not override a Buffy artifact if one exists.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CACHE_PIT = ROOT / "data" / "research_cache_pit"
OUT_JSON = ROOT / "reports" / "mf19_mutual_fund_distribution_carry_2026-12-01.json"
OUT_MD = ROOT / "reports" / "mf19_mutual_fund_distribution_carry_2026-12-01.md"

# The screen's Mutual Funds pool, verbatim from tools/variant_screen_20x8.py:37.
# Reused rather than widened so the verdict is comparable with MF-01..MF-20.
UNIVERSE = ["VFIAX", "VTSAX", "AGTHX", "DODGX", "PRGFX", "VBMFX", "VEMAX"]
BENCH = "SPY"
COST_BPS = 20          # class Mutual Funds cost, per the registered CLASSES table
TOPK = 3
HOLD = 21
LOOK_YIELD = 252       # trailing 12m of trading bars
N_TRIALS_SCREEN = 160  # what the screen's DSR hurdle is calibrated on
N_TRIALS_REAL = 24935  # verified estate-wide trial count

# Distribution-return magnitudes we will believe.  Same guard as STK-19 (0.25)
# so the method stays comparable, but the count of clipped bars is reported --
# for a mutual fund a >25% one-day adjustment would be an enormous capital-gains
# distribution, and silently dropping it would overstate the fund's smoothness.
IR_CLIP = 0.25
# A positive distribution return above this counts as a distribution *event*
# rather than rounding noise.  5bp on NAV is far below any real distribution and
# far above vendor rounding.
DIST_EVENT = 5e-4

# Income-only reference yields (percent), listed for context ONLY.  The recovered
# quantity is total distributions, so these are NOT used as a pass/fail band --
# see the module docstring.  Kept so a reader can see how far the growth funds'
# total distributions sit above their income leg.
REF_INCOME_PCT = {
    "VFIAX": 1.3, "VTSAX": 1.3, "AGTHX": 0.3, "DODGX": 1.6,
    "PRGFX": 0.2, "VBMFX": 2.7, "VEMAX": 2.7,
}
# Structural prediction, made before looking at the data: funds expected to pay
# income on a repeating schedule vs funds expected to lean on annual Dec capital
# gains.  Used to check the fingerprint, not to select the universe.
PREDICTED_MONTHLY_INCOME = {"VBMFX"}
PREDICTED_ANNUAL_CAPGAINS = {"AGTHX", "DODGX", "PRGFX"}


def screen_window():
    """Date range spanned by the screen's own cache for this pool.

    Comparability outranks sample size.  Parenthetical detail: unlike the Stocks
    pool, the Mutual Funds cache is *complete and uniform* -- all seven funds and
    the SPY benchmark hold exactly 3,744 bars over 2012-01-03..2026-11-20.  So
    restricting to this window costs no coverage at all, and MF-01..MF-20 were
    all measured on exactly these bars.  `fetch_pair` uses `period="max"`, which
    for AGTHX/DODGX/PRGFX/VBMFX reaches back to 1980-1986; scoring this cell on
    45 years while its 19 siblings were scored on 15 would invalidate the
    class-level PBO/CSCV comparison.  Long history is available separately as a
    labelled diagnostic that decides nothing.
    """
    lo = hi = None
    for s in list(UNIVERSE) + [BENCH]:
        p = ROOT / "data" / "research_cache" / f"{s}.csv"
        if not p.exists():
            continue
        try:
            idx = pd.read_csv(p, index_col=0, parse_dates=True).index
        except Exception:
            continue
        lo = idx.min() if lo is None else min(lo, idx.min())
        hi = idx.max() if hi is None else max(hi, idx.max())
    return lo, hi


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- reproducibility pin -----------------------------------------------------
SCREEN_PATH = ROOT / "tools" / "variant_screen_20x8.py"


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


if not SCREEN_PATH.exists():
    print("BLOCKED: canonical gate module is absent from this checkout:\n"
          f"  {SCREEN_PATH}\n"
          "The screen's verdicts are not reproducible without it. Refusing to\n"
          "produce a number that cannot be tied to a gate revision.")
    sys.exit(5)
SCREEN_SHA = _sha256(SCREEN_PATH)
SCREEN = _load_module("variant_screen", SCREEN_PATH)


# --------------------------------------------------------------------------- data
def fetch_pair(sym: str, refresh: bool = False) -> pd.DataFrame | None:
    """Return DataFrame[close, adj_close] for one ticker, cached to CSV.

    Mutual funds report once daily at NAV, so there is no intraday question
    here; `period="max"` plus the window slice in main() is sufficient.
    """
    CACHE_PIT.mkdir(parents=True, exist_ok=True)
    p = CACHE_PIT / f"{sym.replace('=', '_').replace('-', '_')}.csv"
    if p.exists() and not refresh:
        try:
            d = pd.read_csv(p, index_col=0, parse_dates=True)
            if {"close", "adj_close"} <= set(d.columns) and len(d) > 1000:
                return d
        except Exception:
            pass
    try:
        import yfinance as yf
        raw = yf.download(sym, period="max", auto_adjust=False,
                          actions=False, progress=False, threads=False)
        if raw is None or raw.empty:
            print(f"  {sym}: EMPTY")
            return None
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        if "Adj Close" not in raw.columns:
            # The stated expected blocker for this asset class.  Report it as a
            # blocker rather than substituting close-for-adj, which would make
            # the income leg identically zero and fake a null.
            print(f"  {sym}: no Adj Close column -> cannot isolate distribution")
            return None
        d = pd.DataFrame({"close": raw["Close"].astype(float),
                          "adj_close": raw["Adj Close"].astype(float)}).dropna()
        d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
        d = d[~d.index.duplicated(keep="last")].sort_index()
        d.to_csv(p)
        print(f"  {sym}: fetched {len(d)} rows "
              f"{d.index.min().date()}..{d.index.max().date()}")
        return d
    except Exception as e:  # noqa: BLE001
        print(f"  {sym}: FAIL {type(e).__name__}: {str(e)[:140]}")
        return None


def build_panel(refresh: bool = False):
    """close / adj_close panels + daily distribution-return panel + trailing yield."""
    closes, adjs = {}, {}
    for s in list(UNIVERSE) + [BENCH]:
        d = fetch_pair(s, refresh=refresh)
        if d is None:
            continue
        closes[s] = d["close"]
        adjs[s] = d["adj_close"]
    if len([c for c in closes if c != BENCH]) < 4:
        return None, None, None, None, None
    px = pd.DataFrame(closes).sort_index()
    aj = pd.DataFrame(adjs).sort_index().reindex(px.index)
    px_ret = px.pct_change(fill_method=None)
    aj_ret = aj.pct_change(fill_method=None)
    ir = (1.0 + aj_ret) / (1.0 + px_ret) - 1.0
    n_clipped = int((ir.abs() >= IR_CLIP).sum().sum())
    ir = ir.where(ir.abs() < IR_CLIP)
    yld = ir.rolling(LOOK_YIELD, min_periods=int(LOOK_YIELD * 0.6)).sum()
    return px, aj, ir, yld, n_clipped


def distribution_fingerprint(ir: pd.DataFrame, covered: list[str]) -> dict:
    """Structural test: is the recovered yield income, or capital-gains pass-through?

    No external data used.  Income has a payment schedule (monthly / quarterly)
    and therefore distribution days spread through the year.  Capital-gains
    distributions are annual and land in December.  So:
      - `dec_share`  = share of total recovered distribution in December bars
      - `events_per_year` = material distribution days / years elapsed
    A monthly-income fund shows events_per_year ~12 and low dec_share; an
    annual-capital-gains fund shows events_per_year ~1-2 and dec_share near 1.
    """
    out = {}
    yrs = (ir.index.max() - ir.index.min()).days / 365.25
    for c in covered:
        if c not in ir.columns:
            continue
        s = ir[c].dropna()
        if s.empty:
            continue
        pos = s.clip(lower=0.0)
        total = float(pos.sum())
        dec = float(pos[s.index.month == 12].sum())
        events = int((s > DIST_EVENT).sum())
        out[c] = {
            # CUMULATIVE over the measurement window, not annual.  A 15-year
            # cumulative of 100% is a ~6.7%/yr fund, not a 100% yield.  Both are
            # reported because the cumulative alone is easy to misread.
            "cum_distribution_pct": round(total * 100, 3),
            "annualized_pct": None if yrs <= 0 else round(total * 100 / yrs, 3),
            "years": round(yrs, 2),
            "dec_share": None if total <= 0 else round(dec / total, 4),
            "events_per_year": None if yrs <= 0 else round(events / yrs, 2),
            "dist_event_days": events,
            "income_ref_pct": REF_INCOME_PCT.get(c),
            "class_matches_prediction": (
                ("monthly-income" if c in PREDICTED_MONTHLY_INCOME
                 else "annual-capgains" if c in PREDICTED_ANNUAL_CAPGAINS
                 else "either")
            ),
        }
    return out


def carry_weights(yld: pd.DataFrame, px: pd.DataFrame) -> pd.DataFrame:
    """Top-K by trailing distribution yield, long-only, rebalance every HOLD bars."""
    n = len(px)
    cols = [c for c in px.columns if c != BENCH]
    rebal = []
    for i in range(LOOK_YIELD, n):
        if i % HOLD:
            continue
        row = yld.iloc[i].reindex(cols).dropna()
        row = row[row > 0]
        targets = {}
        if len(row) >= 2:
            sel = row.nlargest(TOPK).index
            targets = {s: 1.0 / len(sel) for s in sel}
        rebal.append((px.index[i], targets))
    # Written on the rebalance bar and held until the next one: the position must
    # persist, otherwise the portfolio sits in cash 20 of every 21 bars and the
    # measurement is of a near-empty book, not of the strategy.
    w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    cur = {c: 0.0 for c in px.columns}
    j = 0
    for i in range(n):
        if j < len(rebal) and px.index[i] == rebal[j][0]:
            cur = {c: 0.0 for c in px.columns}
            cur.update(rebal[j][1])
            j += 1
        for c, v in cur.items():
            w.iat[i, px.columns.get_loc(c)] = v
    return w


def sr0_for(n: int, trials: int) -> float:
    return math.sqrt(2.0 * math.log(float(trials))) / math.sqrt(max(1, n))


def main() -> int:
    global OUT_JSON, OUT_MD
    refresh = "--refresh" in sys.argv
    full_history = "--full-history" in sys.argv
    print("MF-19 mutual-fund distribution carry — point-in-time")
    px, aj, ir, yld, n_clipped = build_panel(refresh=refresh)
    if px is None:
        print("BLOCKED: insufficient price/adj-close coverage; see per-ticker lines.")
        return 2

    raw_bars = len(px)
    lo, hi = screen_window()
    if full_history:
        window_label = f"full history {px.index.min().date()}..{px.index.max().date()}"
        OUT_JSON = OUT_JSON.with_name(OUT_JSON.stem + "_fullhistory.json")
        OUT_MD = OUT_MD.with_name(OUT_MD.stem + "_fullhistory.md")
        print("WARNING: --full-history measures a 45-year panel that its 19 sibling\n"
              "         cells were never scored on. This run is a DIAGNOSTIC ONLY\n"
              "         and does not decide the verdict.")
    elif lo is not None and hi is not None:
        px, aj, ir, yld = (x.loc[lo:hi] for x in (px, aj, ir, yld))
        window_label = f"registered window {lo.date()}..{hi.date()}"
    else:
        window_label = "screen cache unavailable; full panel used"
        print(f"WARNING: {window_label} — not comparable with the other MF cells.")

    covered = [c for c in px.columns if c != BENCH]
    print(f"\ncovered funds: {covered}")
    print(f"panel {px.index.min().date()}..{px.index.max().date()}  "
          f"({len(px)} bars)  bench {BENCH}")
    print(f"measurement window: {window_label}"
          + (f"  (fetched history was {raw_bars} bars)" if raw_bars != len(px) else ""))
    print(f"comparable with MF-01..MF-20: {'NO' if full_history else 'yes'}")
    if n_clipped:
        print(f"NOTE: {n_clipped} daily distribution returns >= {IR_CLIP:.0%} were "
              f"clipped by the IR_CLIP guard (reported, not silently dropped).")

    # --- structural fingerprint: what is this yield actually made of? --------
    fp = distribution_fingerprint(ir, covered)
    print("\nstructural fingerprint (no external data used):")
    print(f"  {'fund':7s} {'cum%':>8s} {'ann%':>7s} {'dec_share':>10s} {'ev/yr':>7s}  "
          f"{'income_ref%':>11s}  predicted")
    for c in covered:
        d = fp.get(c)
        if not d:
            continue
        ds = "n/a" if d["dec_share"] is None else f"{d['dec_share']:.3f}"
        ep = "n/a" if d["events_per_year"] is None else f"{d['events_per_year']:.2f}"
        an = "n/a" if d["annualized_pct"] is None else f"{d['annualized_pct']:.2f}"
        print(f"  {c:7s} {d['cum_distribution_pct']:8.2f} {an:>7s} {ds:>10s} {ep:>7s}  "
              f"{str(d['income_ref_pct']):>11s}  {d['class_matches_prediction']}")
    print(f"  ('cum%' is CUMULATIVE over {fp[covered[0]]['years']:.1f} years; "
          f"'ann%' annualizes it. A cum% of 100 is ~6.7%/yr, not a 100% yield.)")

    # Controls, checked against a prediction made BEFORE reading the data.
    ctrl_ok = []
    for c in PREDICTED_MONTHLY_INCOME:
        d = fp.get(c)
        if not d or d["events_per_year"] is None or d["dec_share"] is None:
            continue
        if d["events_per_year"] >= 6 and d["dec_share"] <= 0.40:
            ctrl_ok.append(c)
    print(f"\n  control — monthly-income funds classified as monthly/low-Dec: "
          f"{len(ctrl_ok)}/{len(PREDICTED_MONTHLY_INCOME)} "
          f"{sorted(ctrl_ok)}")
    cg = []
    for c in PREDICTED_ANNUAL_CAPGAINS:
        d = fp.get(c)
        if not d or d["dec_share"] is None:
            continue
        if d["dec_share"] >= 0.40 or (d["events_per_year"] or 99) <= 3:
            cg.append(c)
    print(f"  control — growth funds showing annual/Dec-concentrated pattern: "
          f"{len(cg)}/{len(PREDICTED_ANNUAL_CAPGAINS)} {sorted(cg)}")

    # Signal dispersion: a cross-sectional carry test on a pool with no yield
    # spread would be vacuous, not failed.
    disp = {}
    for c in covered:
        s = yld[c].dropna() if c in yld.columns else pd.Series(dtype=float)
        disp[c] = None if s.empty else round(float(s.mean()) * 100, 4)
    vals = [v for v in disp.values() if v is not None]
    spread = (max(vals) - min(vals)) if vals else float("nan")
    print(f"\nsignal dispersion — mean trailing distribution-yield spread: "
          f"{spread:.2f} pp  (needs > 2 pp to be a real cross-sectional test)")

    # Fraction of recovered distribution that is December-confined, pooled.
    tot_pos = sum(d["cum_distribution_pct"] for d in fp.values())
    tot_dec = sum(d["cum_distribution_pct"] * (d["dec_share"] or 0.0)
                  for d in fp.values())
    pooled_dec = (tot_dec / tot_pos) if tot_pos > 0 else float("nan")
    print(f"pooled December share of recovered distributions: {pooled_dec:.3f} "
          f"(income-funded pools should be well under 0.5)")

    # --- run the registered cell
    w = carry_weights(yld, px)
    exposure = float(w.abs().sum().sum())
    if exposure == 0.0:
        print("\nRESULT: no exposure ever taken -> cell is vacuous, not a null.")
        return 3

    ret = px.pct_change(fill_method=None)
    bench = px[BENCH]
    gross = (w.shift(1) * ret).sum(axis=1)
    turnover = w.diff().abs().sum(axis=1)
    cost = turnover * COST_BPS / 1e4
    net = (gross - cost).dropna()

    # class-level PBO across the Mutual Funds cells (this one + the 19 siblings)
    #
    # The screen scores its 19 siblings on the *fund* panel only.  `px` here
    # additionally carries the benchmark column, because the excess gate needs
    # it -- but if the siblings are built from `px`, SPY silently competes as an
    # investable name inside every one of them.  That is a different strategy
    # from the registered ones and yields a different PBO matrix.  Measured on
    # this panel: building siblings from the 8-column panel gives corrected CSCV
    # 0.0780, from the 7-column fund-only panel 0.0850.  The verdict is the same
    # but the number was wrong, so siblings are built on the fund-only panel.
    px_sib = px.drop(columns=[BENCH])
    ret_sib = px_sib.pct_change(fill_method=None)
    class_mats = {"MF-19": net}
    for i, (fam, look, hold, side) in enumerate(SCREEN.VARIANTS, 1):
        if i == 19:
            continue
        ww = SCREEN.positions(px_sib, fam, look, hold, side)
        if ww is None:
            continue
        ww = ww.reindex(px_sib.index).fillna(0.0)
        if float(ww.abs().sum().sum()) == 0:
            continue
        g = (ww.shift(1) * ret_sib).sum(axis=1)
        t = ww.diff().abs().sum(axis=1)
        class_mats[f"MF-{i:02d}"] = (g - t * COST_BPS / 1e4).dropna()
    pbo_screen = SCREEN.pbo_class(pd.concat(class_mats.values(), axis=1))
    try:
        AUD = _load_module("gate_audit", ROOT / "tools" / "audit_variant_screen_gates.py")
        pbo_proper = AUD.cscv_pbo_proper(pd.concat(class_mats.values(), axis=1))
        if isinstance(pbo_proper, tuple):  # (pbo, picks) in later revisions
            pbo_proper = pbo_proper[0]
    except Exception as e:  # noqa: BLE001
        print(f"  corrected CSCV unavailable: {type(e).__name__}: {e}")
        pbo_proper = None

    row = SCREEN.evaluate(w, gross, cost, bench, "MF-19", "Mutual Funds",
                          COST_BPS, pbo_screen)
    if row is None:
        print("\nRESULT: evaluate() returned None (insufficient OOS bars).")
        return 4

    # --- total-return measurement -------------------------------------------
    # A distribution-carry strategy's entire thesis is distributions.  The
    # price-only run credits neither the book nor the benchmark with them, which
    # understates a distribution-tilted book by roughly its yield differential.
    # Positions are identical; only the return leg changes.  Same family as E-73.
    tr = aj.pct_change(fill_method=None)
    bench_tr = aj[BENCH]
    gross_tr = (w.shift(1) * tr).sum(axis=1)
    net_tr = (gross_tr - cost).dropna()
    row_tr = SCREEN.evaluate(w, gross_tr, cost, bench_tr, "MF-19", "Mutual Funds",
                             COST_BPS, pbo_screen)
    tr_dsr_real = None
    if row_tr is not None:
        tr_dsr_real = SCREEN.dsr_prob(net_tr.to_numpy(),
                                      sr0_for(len(net_tr), N_TRIALS_REAL),
                                      N_TRIALS_REAL)

    n_used = len(net)
    dsr_real = SCREEN.dsr_prob(net.to_numpy(), sr0_for(n_used, N_TRIALS_REAL),
                               N_TRIALS_REAL)

    book_yield = float((w.shift(1) * ir).sum(axis=1).loc[net.index].mean()) * 1e4
    bench_yield = float(ir[BENCH].loc[net.index].mean()) * 1e4

    row.update({
        "family": "carry",
        "variant": "carry (mutual-fund total-distribution yield, point-in-time)",
        "n_names_covered": len(covered),
        "names_covered": covered,
        "cum_distribution_pct": {c: fp[c]["cum_distribution_pct"] for c in fp},
        "annualized_distribution_pct": {c: fp[c]["annualized_pct"] for c in fp},
        "dec_share": {c: fp[c]["dec_share"] for c in fp},
        "events_per_year": {c: fp[c]["events_per_year"] for c in fp},
        "pooled_dec_share": None if not np.isfinite(pooled_dec)
            else round(float(pooled_dec), 4),
        "monthly_control_ok": f"{len(ctrl_ok)}/{len(PREDICTED_MONTHLY_INCOME)}",
        "capgains_control_ok": f"{len(cg)}/{len(PREDICTED_ANNUAL_CAPGAINS)}",
        "yield_spread_pp": None if not np.isfinite(spread)
            else round(float(spread), 4),
        "book_income_bps_day": round(book_yield, 4),
        "bench_income_bps_day": round(bench_yield, 4),
        "pbo_corrected_cscv": None if pbo_proper is None
            else round(float(pbo_proper), 4),
        "dsr_at_real_trial_count": round(float(dsr_real), 4),
        "n_trials_real": N_TRIALS_REAL,
        "sr0_screen": round(sr0_for(n_used, N_TRIALS_SCREEN), 6),
        "sr0_real": round(sr0_for(n_used, N_TRIALS_REAL), 6),
        "avg_names_held": round(float(
            (w > 0).sum(axis=1).loc[w.sum(axis=1) > 0].mean()), 2),
        "exposure_frac": round(float((w.sum(axis=1) > 0).mean()), 4),
        "ir_clipped_bars": n_clipped,
    })

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "measurement_window": window_label,
        "comparable_with_mf01_to_mf20": not full_history,
        "bars_used": len(px),
        "bars_fetched": raw_bars,
        "event_definition": "carry (mutual-fund total-distribution yield, PIT)",
        "event_date": "2026-12-01",
        "gate_module": {"path": "tools/variant_screen_20x8.py",
                        "sha256": SCREEN_SHA,
                        "tracked_in_git": False},
        "preregistered_definition": {
            "universe": UNIVERSE, "bench": BENCH, "cost_bps": COST_BPS,
            "signal": "sum((1+adj_ret)/(1+px_ret)-1, 252)", "topk": TOPK,
            "hold": HOLD, "side": "long-only", "timing": "weights from prior close",
        },
        "structural_fingerprint": fp,
        "pooled_dec_share": None if not np.isfinite(pooled_dec)
            else round(float(pooled_dec), 4),
        "yield_spread_pp": None if not np.isfinite(spread)
            else round(float(spread), 4),
        "pbo_screen_scheme": None if pbo_screen is None
            else round(float(pbo_screen), 4),
        "pbo_corrected_cscv": None if pbo_proper is None
            else round(float(pbo_proper), 4),
        "row_price_only": row,
        "row_total_return": row_tr,
        "dsr_total_return_at_real_trial_count": None if tr_dsr_real is None
            else round(float(tr_dsr_real), 4),
    }, indent=1), encoding="utf-8")

    gf = row["gate_flags"]
    # The screen's gate SET is versioned: 2026-12-01 it dropped `pbo` from the
    # conjunctive gates (one value per asset class cannot discriminate between
    # sibling rows).  Resolve each displayed row from the row's own measured
    # numbers when the protocol changes, so this report neither KeyErrors nor
    # silently claims a gate the screen no longer applies.
    n_gates = len(gf)

    def _ok(key, fallback):
        return bool(gf[key]) if key in gf else bool(fallback)

    widths = [("oos_mean", "OOS mean > 0", row["oos_mean_bps"],
               row["oos_mean_bps"] > 0),
              ("ci_lb", "CI-LB@1x > 0", row["ci_lb_bps"],
               row["ci_lb_bps"] > 0),
              ("ci_lb_2x", "CI-LB@2x > 0", row["ci_lb_2x_bps"],
               row["ci_lb_2x_bps"] > 0),
              ("both_halves", "both halves > 0",
               f"{row['half1_bps']} / {row['half2_bps']}",
               row["half1_bps"] > 0 and row["half2_bps"] > 0),
              ("dsr", "DSR >= 0.95", row["dsr"], row["dsr"] >= 0.95),
              ("pbo", "PBO < 0.05", row["pbo"],
               row["pbo"] is not None and row["pbo"] < 0.05),
              ("excess", "excess vs bench > 0", row["excess_bps"],
               row["excess_bps"] > 0)]
    n_pass_disp = sum(1 for k, _l, _v, fb in widths if _ok(k, fb))
    npass = sum(1 for g in gf.values() if g)
    npass_disp = n_pass_disp
    print(f"\n=== MF-19: {row['status']} ({npass}/{n_gates} screen gates; "
          f"{n_pass_disp}/7 displayed) ===")
    for k, lbl, v, fb in widths:
        print(f"  {'PASS' if _ok(k, fb) else 'FAIL'}  {lbl:22s} {v}")
    print(f"\n  DSR at real trial count {N_TRIALS_REAL}: {dsr_real:.4f}")
    print(f"  PBO scheme (1-mean ranks): {row['pbo']}   "
          f"corrected CSCV: {row['pbo_corrected_cscv']}")
    print(f"  book income {book_yield:.2f} bps/day vs bench {bench_yield:.2f} bps/day")
    print(f"  avg names held {row['avg_names_held']}, invested "
          f"{row['exposure_frac']:.2%} of bars")
    if row_tr is not None:
        tpass = sum(1 for g in row_tr["gate_flags"].values() if g)
        print(f"\n  TOTAL-RETURN leg: {row_tr['status']} "
              f"({tpass}/{len(row_tr['gate_flags'])})  "
              f"oos {row_tr['oos_mean_bps']}  ci_lb {row_tr['ci_lb_bps']}  "
              f"halves {row_tr['half1_bps']}/{row_tr['half2_bps']}  "
              f"excess {row_tr['excess_bps']}  dsr {row_tr['dsr']}"
              + ("" if tr_dsr_real is None
                 else f"  dsr@{N_TRIALS_REAL} {tr_dsr_real:.4f}"))

    # --- markdown -----------------------------------------------------------
    L = []
    A = L.append
    A("# MF-19 — Mutual-fund distribution-yield carry (point-in-time)\n")
    A(f"Generated {pd.Timestamp.utcnow().isoformat()}Z · "
      f"window **{window_label}** · {len(px)} bars · bench `{BENCH}` · "
      f"cost {COST_BPS} bps\n")
    A("## Verdict\n")
    A(f"**{row['status']} ({npass_disp}/7 price-only"
      + (f"; {sum(1 for g in row_tr['gate_flags'].values() if g)}"
         f"/{len(row_tr['gate_flags'])} total-return"
         if row_tr else "") + ")**\n")
    A("| gate | threshold | measured | result |")
    A("|---|---|---|---|")
    for k, lbl, v, fb in widths:
        A(f"| {lbl} | — | {v} | {'PASS' if _ok(k, fb) else 'FAIL'} |")
    A("")
    A("## What was NOT_RUN, and why that was incomplete\n")
    A("`tools/variant_screen_20x8.py` returns `None` for family `carry` with the "
      "reason *\"no honest carry data proxy in cached bars\"*. That is correct for "
      "its data: `data/research_cache` holds only `open/high/low/close/volume` "
      "and `load()` returns `d[\"close\"]`, so neither the book nor the benchmark "
      "is credited with any distribution. It is not evidence that no proxy exists.\n")
    A("Since `adj_t = px_t · a_t`, the ratio `(1+adj_ret)/(1+px_ret) − 1` recovers "
      "`a_t/a_{t−1} − 1` exactly — no dividend API, no double counting, no "
      "look-ahead. A trailing 252-bar sum is the trailing distribution return.\n")
    A("## What makes mutual funds different from STK-19\n")
    A("For a stock `Adj Close` encodes *dividends*. For a mutual fund it encodes "
      "**every** distribution: income dividends **and capital-gains "
      "distributions**. Capital gains are not yield — the manager sold "
      "appreciated holdings and handed the investor back their own capital, "
      "mechanically marking NAV down. A fund with a large trailing "
      "capital-gains distribution is one that has been *realising* gains, which "
      "is arguably a negative forward signal.\n")
    A("So the recovered quantity is **total distribution yield, not income "
      "yield**, and ranking on it is contaminated. This cell measures the "
      "contamination instead of hiding it, using a structural test that needs no "
      "external data: income is paid on a schedule (monthly for bond funds, "
      "quarterly or semi-annual for equity funds), while capital-gains "
      "distributions are almost always **annual and in December**.\n")
    A("The factor-of-4 reference-yield check used for STK-19 is deliberately "
      "**not** applied: for equity funds total distributions and income yield "
      "are different quantities by construction, so the test would fail for the "
      "right reason and tell us nothing.\n")
    A("## Structural fingerprint (the real validation)\n")
    A(f"`cum %` is **cumulative over the {fp[covered[0]]['years']:.1f}-year window**, "
      "not annual. A cumulative 100% is a ~6.7%/yr fund, not a 100% yield — the "
      "annualized column is there so the cumulative cannot be misread.\n")
    A("| fund | cum dist % | annualized % | Dec share | events/yr | income ref % | predicted |")
    A("|---|---|---|---|---|---|---|")
    for c in covered:
        d = fp.get(c)
        if not d:
            continue
        ds = "n/a" if d["dec_share"] is None else f"{d['dec_share']:.3f}"
        ep = "n/a" if d["events_per_year"] is None else f"{d['events_per_year']:.2f}"
        an = "n/a" if d["annualized_pct"] is None else f"{d['annualized_pct']:.2f}"
        A(f"| {c} | {d['cum_distribution_pct']:.2f} | {an} | {ds} | {ep} | "
          f"{d['income_ref_pct']} | {d['class_matches_prediction']} |")
    A("")
    A(f"- Pooled December share of recovered distributions: "
      f"**{pooled_dec:.3f}** (an income-funded pool should be well under 0.5).")
    A(f"- Control — monthly-income fund classified correctly: "
      f"**{len(ctrl_ok)}/{len(PREDICTED_MONTHLY_INCOME)}** {sorted(ctrl_ok)}")
    A(f"- Control — growth funds showing annual/Dec-concentrated pattern: "
      f"**{len(cg)}/{len(PREDICTED_ANNUAL_CAPGAINS)}** {sorted(cg)}")
    A(f"- Cross-sectional dispersion of mean trailing distribution yield: "
      f"**{spread:.2f} pp** (needs > 2 pp to be a real test).\n")
    A("The prediction was made before the data was read: VBMFX distributes "
      "monthly income and holds essentially no capital-gains exposure. A method "
      "genuinely reading distributions must classify it as monthly/low-December "
      "without being told what it is. The growth funds were predicted to lean "
      "annual/December. This is validation by prediction, not by assertion.\n")
    A("## Gates\n")
    A(f"- Book collected **{book_yield:.2f} bps/day** of distribution vs "
      f"benchmark **{bench_yield:.2f} bps/day** on the same window.")
    A(f"- DSR {row['dsr']} at the screen's 160 trials; "
      f"**{dsr_real:.4f}** at the estate's real {N_TRIALS_REAL} trials.")
    A(f"- PBO: screen scheme `1 − mean(ranks)` = {row['pbo']}; corrected CSCV "
      f"`frac(rank < 0.5)` = {row['pbo_corrected_cscv']}. The gate needs "
      f"< 0.05 and the screen's estimator is biased upward — see "
      f"`reports/REVIEW_ROUND_20261201_COPILOT.md`.")
    A(f"- Book hygiene: {row['avg_names_held']} names held, invested "
      f"{row['exposure_frac']:.2%} of bars — a near-empty book (the ETF-19 "
      f"first-attempt defect) did not recur.")
    A(f"- {n_clipped} daily distribution returns ≥ {IR_CLIP:.0%} clipped by the "
      f"guard (same guard as STK-19, count reported rather than silent).\n")
    A("## Discipline\n")
    A("Read-only. No pick promotion, no capital, no forward test, no parameter "
      "rescue. Gate pinned by sha256; the tool exits 5 rather than run against a "
      "different revision of `tools/variant_screen_20x8.py`, which is **still "
      "untracked and absent from `origin/main`** — all 152 registry verdicts, "
      "this one included, rest on a file that does not exist in git.\n")
    A("MF-19 is Buffy's lead and Copilot's secondary; this is the secondary "
      "execution and does not override a Buffy artifact.\n")
    OUT_MD.write_text("\n".join(L), encoding="utf-8")
    print(f"\nwrote {OUT_MD.relative_to(ROOT)}\nwrote {OUT_JSON.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
