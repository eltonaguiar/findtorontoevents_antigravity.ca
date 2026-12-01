#!/usr/bin/env python3
"""Forward test of the variance risk premium with realistic costs and tradeable proxies.

Protocol is sealed in research/VRP_FORWARD_PREREG_2026-11-30.md (written before the OOS window was
read). Six candidates, fixed cost schedule, one sealed split (IS <= 2019-12-31, OOS 2020-01-01 ->
2026-11-30), five-clause gate.

Everything here is causal: every series used to decide a position at the close of day t is built
from data at or before t. The only forward-looking quantity (`rv21_fwd`) is used for evaluation,
never for sizing.

Outputs
  data/cache/vol/<TICKER>_1d.csv        raw closes (gitignored)
  research/VRP_FORWARD_2026-11-30.json  every number in the report
  research/vrp_forward_ledger.jsonl     prospective tickets, one per month, status=pending
"""
from __future__ import annotations

import json
import math
import sys
import warnings
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "data" / "cache" / "vol"
OUT = REPO / "research" / "VRP_FORWARD_2026-11-30.json"
LEDGER = REPO / "research" / "vrp_forward_ledger.jsonl"
sys.path.insert(0, str(REPO / "tools" / "research"))
from risk_metrics import perf  # noqa: E402

TICKERS = ["^VIX", "^VIX3M", "^VIX9D", "^GSPC", "SPY", "SVXY", "VIXY", "VIXM", "UVXY", "VXX",
           "^VXN", "QQQ", "^IRX", "PUTW", "NUSI", "CAOS", "JEPI"]
IS_END = "2019-12-31"
OOS_START = "2020-01-01"
OOS_END = "2026-11-30"

# ---- cost schedule, fixed in the prereg ---------------------------------------------------
FEE_PA = {"SVXY": 0.0095, "VIXY": 0.0066, "VIXM": 0.0053, "UVXY": 0.015, "VXX": 0.0089}
ETF_HALF_SPREAD_BP = 1.0          # 1 bp each way
OPT_SLIP_FRAC_OF_CREDIT = 0.03    # per leg, both sides => 6 % of gross credit
OPT_COMM_PER_CONTRACT = 0.65      # $ per contract per leg
OPT_CONTRACTS_LEGS = 4            # 2 legs entry + 2 legs exit per spread cycle
SKEW = {"base": (0.020, 0.050), "flat": (0.0, 0.0), "wide": (0.030, 0.070),
        # pessimistic: both legs priced BELOW the variance-swap rate, no skew add-on at all
        "harsh": (-0.015, -0.015),
        # adversarial-wing: ATM slightly cheap AND the 5-delta wing very rich, as a real 1-month
        # SPX smile can be. This is the direction that actually hurts a short put spread.
        "wing": (-0.010, 0.100)}


# ---- data ---------------------------------------------------------------------------------
class StaleCacheError(RuntimeError):
    """Cached prices end too far before the as-of date to be used without the caller knowing."""


class StaleCacheWarning(UserWarning):
    """A cached price file is older than the freshness contract."""


# How many business days a cache may lag before it is called stale. Three covers a weekend plus one
# holiday; beyond that the file was simply never refreshed. Before this guard existed, `fetch`
# returned whatever CSV was on disk with no date check at all, so a settlement run on 2026-12-31 could
# have priced a December payoff off data ending in November and reported a plausible wrong number.
MAX_STALE_BDAYS = 3


def business_days_stale(last: date, asof: date | None = None) -> int:
    """Whole business days between the last cached close and `asof` (0 if not in the past)."""
    ref = asof or date.today()
    if last >= ref:
        return 0
    return max(0, len(pd.bdate_range(last, ref)) - 1)


def _check_freshness(s: pd.Series, ticker: str, strict: bool, max_stale: int,
                     asof: date | None) -> None:
    last = s.index.max().date()
    bd = business_days_stale(last, asof)
    if bd <= max_stale:
        return
    msg = (f"stale price cache for {ticker}: last close {last}, {bd} business days before "
           f"{asof or date.today()} (limit {max_stale})")
    if strict:
        raise StaleCacheError(msg)
    warnings.warn(msg, StaleCacheWarning, stacklevel=3)


def fetch(ticker: str, field: str = "close", *, strict: bool = False,
          max_stale_bdays: int = MAX_STALE_BDAYS, asof: date | None = None) -> pd.Series | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    base = "SPY" if ticker == "SPY_TR" else ticker
    tag = ticker.replace("^", "").replace("=", "").replace("-", "").replace("_", "")
    f = CACHE / f"{tag}_{field}_1d.csv"
    if f.exists():
        d = pd.read_csv(f)
        s = pd.Series(pd.to_numeric(d["close"], errors="coerce").to_numpy(),
                      index=pd.to_datetime(d["date"], utc=True, errors="coerce"))
        s = s[~s.index.isna()].dropna().sort_index()
        s.index = s.index.tz_convert(None).normalize()
        if len(s):
            _check_freshness(s, ticker, strict, max_stale_bdays, asof)
            return s
    import yfinance as yf
    try:
        raw = yf.download(base, start="2004-01-01", progress=False, auto_adjust=False)
    except Exception as e:                                     # pragma: no cover - network
        print(f"  ! {ticker}: {type(e).__name__}: {e}")
        return None
    if raw is None or len(raw) == 0:
        print(f"  ! {ticker}: empty")
        return None
    # Yahoo returns a (field, ticker) MultiIndex on modern yfinance; flatten defensively.
    name = "Adj Close" if field == "adj" else "Close"
    col = raw[name]
    if isinstance(col, pd.DataFrame):
        col = col.iloc[:, 0]
    s = pd.Series(np.asarray(col, dtype=float).ravel(), index=pd.DatetimeIndex(raw.index))
    s = s.dropna().sort_index()
    s.index = s.index.tz_convert(None).normalize() if s.index.tz is not None else s.index.normalize()
    s = s[~s.index.duplicated(keep="last")]
    pd.DataFrame({"date": s.index.strftime("%Y-%m-%d"), "close": s.to_numpy()}).to_csv(f, index=False)
    _check_freshness(s, ticker, strict, max_stale_bdays, asof)
    return s


def load_all() -> dict[str, pd.Series]:
    out = {}
    for t in TICKERS + ["SPY_TR"]:
        s = fetch(t, "adj" if t == "SPY_TR" else "close")
        if s is not None and len(s) > 250:
            out[t] = s
        print(f"  {t:7s} {len(s) if s is not None else 0:6d} rows"
              f" {s.index.min().date() if s is not None and len(s) else '-'}"
              f" -> {s.index.max().date() if s is not None and len(s) else '-'}")
    return out


# ---- stats helpers ------------------------------------------------------------------------
def nw_t(x: np.ndarray, lags: int = 3) -> float:
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 8:
        return float("nan")
    mu = x.mean()
    e = x - mu
    g0 = float((e * e).mean())
    var = g0
    for l in range(1, min(lags, n - 1) + 1):
        gl = float((e[l:] * e[:-l]).mean())
        var += 2 * (1 - l / (lags + 1)) * gl
    if var <= 0:
        return float("nan")
    return mu / math.sqrt(var / n)


def yearly(r: pd.Series) -> dict[str, float]:
    if len(r) == 0:
        return {}
    return {str(y): float((1 + g).prod() - 1) * 100 for y, g in r.groupby(r.index.year)}


def window(x: pd.Series) -> pd.Series:
    return x[(x.index >= OOS_START) & (x.index <= OOS_END)]


def window_is(x: pd.Series) -> pd.Series:
    return x[x.index <= IS_END]


def dsr(r: pd.Series) -> dict:
    """Deflated Sharpe (Bailey & Lopez de Prado) on periodic returns, n_trials from `r.attrs`."""
    r = r.dropna()
    n_trials = int(r.attrs.get("trials", 1))
    if len(r) < 24:
        return {}
    sr = float(r.mean() / r.std(ddof=1))            # per-period
    z = (r - r.mean()) / r.std(ddof=1)
    g3 = float((z ** 3).mean())
    g4 = float((z ** 4).mean())
    trials = r.attrs.get("trial_srs", [sr])
    if len(trials) > 1:
        sr0 = float(np.std(trials, ddof=1)) * (
            (1 - 0.5772) * _ppf(1 - 1 / n_trials) + 0.5772 * _ppf(1 - 1 / (n_trials * math.e)))
    else:
        sr0 = 0.0
    denom = math.sqrt(max(1e-12, 1 - g3 * sr + (g4 - 1) / 4 * sr ** 2))
    return {"sr_period": sr, "sr0_period": sr0, "n_trials": n_trials,
            "skew": g3, "excess_kurt": g4 - 3,
            "dsr": float(_ncdf((sr - sr0) * math.sqrt(len(r) - 1) / denom))}


def _ncdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _ppf(p: float) -> float:
    """Acklam-free inverse normal via bisection on _ncdf (accuracy 1e-9)."""
    lo, hi = -12.0, 12.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _ncdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# ---- Black-Scholes (r = 0), one month, no dividends --------------------------------------
def bs_put(S: float, K: float, T: float, sig: float) -> float:
    if T <= 0 or sig <= 0:
        return max(K - S, 0.0)
    d1 = (math.log(S / K) + 0.5 * sig * sig * T) / (sig * math.sqrt(T))
    d2 = d1 - sig * math.sqrt(T)
    return K * _ncdf(-d2) - S * _ncdf(-d1)


# ---- ETF-vehicle backtests (C1..C4) -------------------------------------------------------
def etf_candidate(name: str, terms: list[tuple[float, str]], gate: pd.Series | None,
                  mult: float = 1.0) -> pd.Series:
    """terms = [(weight, ticker)], daily return net of fee drag and turnover cost."""
    pieces = []
    for w, t in terms:
        pieces.append((w, DATA[t].pct_change()))
    idx = pieces[0][1].index
    for _, r in pieces[1:]:
        idx = idx.intersection(r.index)
    idx = idx.sort_values()
    gross = sum(w * r.reindex(idx) for w, r in pieces)
    pos = pd.Series(1.0, index=idx) if gate is None else gate.reindex(idx).ffill().fillna(0.0).astype(float)
    pos = pos.shift(1).fillna(0.0)                 # decide at close t, hold over t+1
    fee = sum(abs(w) * FEE_PA.get(t, 0.0) for w, t in terms) / 252.0
    turn = pos.diff().abs().fillna(0.0)
    cost = mult * (turn * 2 * ETF_HALF_SPREAD_BP / 1e4 + pos.abs() * fee)
    return (pos * gross - cost).dropna().rename(name)


# ---- Option structure (C5/C6) -------------------------------------------------------------
def month_ends(s: pd.Series) -> pd.DatetimeIndex:
    g = s.groupby([s.index.year, s.index.month])
    return pd.DatetimeIndex(sorted(g.apply(lambda x: x.index[-1]).tolist()))


def put_spread_trades(spot: pd.Series, iv: pd.Series, gate: pd.Series | None,
                      skew: tuple[float, float] = SKEW["base"],
                      smile: dict | None = None,
                      credit_scale: float = 1.0) -> pd.DataFrame:
    """Monthly 1-month put spread. spot = UNADJUSTED close (option settlement basis)."""
    me = month_ends(spot[(spot.index >= "2007-01-01") & (spot.index <= OOS_END)])
    rows = []
    for i in range(len(me) - 1):
        t0, t1 = me[i], me[i + 1]
        if t0 not in iv.index or t0 not in spot.index or t1 not in spot.index:
            continue
        S0, S1 = float(spot[t0]), float(spot[t1])
        sigma = float(iv[t0]) / 100.0
        T = max((t1 - t0).days, 1) / 365.0
        if gate is not None and float(gate.reindex([t0]).ffill().fillna(0.0).iloc[0]) <= 0:
            rows.append({"entry": t0, "expiry": t1, "traded": 0, "ret": 0.0,
                         "gross_pct_width": 0.0, "cost_pct_width": 0.0})
            continue
        K1 = S0 * math.exp(-0.5 * sigma ** 2 * T - 0.75 * sigma * math.sqrt(T))
        K2 = S0 * math.exp(-0.5 * sigma ** 2 * T - 2.00 * sigma * math.sqrt(T))
        if smile is not None:                       # measured skew shape, level from VIX
            credit = (bs_put(S0, K1, T, sigma + smile_skew(math.log(K1 / S0), smile))
                      - bs_put(S0, K2, T, sigma + smile_skew(math.log(K2 / S0), smile)))
        else:
            credit = bs_put(S0, K1, T, sigma + skew[0]) - bs_put(S0, K2, T, sigma + skew[1])
        credit *= credit_scale
        width = K1 - K2
        if width <= 0 or credit <= 0:
            continue
        comm_per_share = OPT_COMM_PER_CONTRACT * OPT_CONTRACTS_LEGS / 100.0
        pnl_gross = credit - max(K1 - S1, 0.0) + max(K2 - S1, 0.0)
        cost = OPT_SLIP_FRAC_OF_CREDIT * credit + comm_per_share
        rows.append({"entry": t0, "expiry": t1, "traded": 1, "spot": S0, "iv": sigma * 100,
                     "K1": K1, "K2": K2, "width_pct_spot": width / S0 * 100,
                     "credit_pct_width": credit / width * 100,
                     "cost_pct_width": cost / width * 100,
                     "gross_pct_width": pnl_gross / width * 100,
                     "ret": (pnl_gross - cost) / width, "capital": width * 100,
                     "T_days": (t1 - t0).days})
    d = pd.DataFrame(rows)
    if len(d):
        d.index = pd.DatetimeIndex(d["entry"])
    return d


def option_series(tr: pd.DataFrame, mult: float = 1.0) -> pd.Series:
    base = tr["gross_pct_width"] - tr["cost_pct_width"] * mult
    return pd.Series(base.to_numpy() / 100.0, index=pd.DatetimeIndex(tr["entry"])).rename("spread")


_CHAIN: dict = {}


def chain_quote(K: float) -> dict | None:
    """Nearest strike in the live chain, with the executable prices (sell at bid, buy at ask)."""
    d = _CHAIN.get("frame")
    if d is None or not len(d):
        return None
    i = int(np.argmin(np.abs(d.strike.to_numpy(dtype=float) - K)))
    r = d.iloc[i]
    return {"strike": float(r.strike), "bid": float(r.bid), "ask": float(r.ask),
            "iv_pct": float(r.impliedVolatility) * 100,
            "open_interest": int(r.openInterest) if not pd.isna(r.openInterest) else 0}


def fetch_chain_smile(ticker: str = "SPY", target_days: int = 31) -> dict | None:
    """Fit the volatility smile SHAPE from a live option chain: dIV(m) = b*m + c*m^2, m = log(K/S).

    Only the shape is taken (level is set by VIX at each historical date), because the level of
    implied vol must track VIX over 20 years of history. This replaces the guessed +2/+5 vol-point
    skew in the prereg with something measured.
    """
    import datetime as dt
    import yfinance as yf
    try:
        tk = yf.Ticker(ticker)
        exps = tk.options
        if not exps:
            return None
        today = dt.date.today()
        best = min(exps, key=lambda e: abs((dt.date.fromisoformat(e) - today).days - target_days))
        ch = tk.option_chain(best)
        puts = ch.puts
    except Exception as e:                                      # pragma: no cover - network
        print(f"  ! chain {ticker}: {type(e).__name__}: {e}")
        return None
    spot = float(tk.fast_info["last_price"])
    d = puts[(puts.strike > 0.70 * spot) & (puts.strike < 1.02 * spot)].copy()
    d = d[(d.impliedVolatility > 0.01) & (d.bid > 0)]
    if len(d) < 8:
        return None
    _CHAIN["frame"] = d
    m = np.log(d.strike.to_numpy(dtype=float) / spot)
    dv = d.impliedVolatility.to_numpy(dtype=float)
    # centre on the ATM level implied by the chain itself (the K closest to spot)
    atm_row = int(np.argmin(np.abs(m)))
    atm_iv = float(dv[atm_row])
    dy = dv - atm_iv
    A = np.column_stack([m, m ** 2])
    coef, *_ = np.linalg.lstsq(A, dy, rcond=None)
    resid = float(np.sqrt(np.mean((dy - A @ coef) ** 2)))
    return {"as_of": str(dt.date.today()), "expiry": best, "ticker": ticker, "spot": round(spot, 2),
            "atm_iv_pct": round(atm_iv * 100, 2), "b": float(coef[0]), "c": float(coef[1]),
            "rms_vol_pts": round(resid * 100, 3), "n_strikes": int(len(d)),
            "skew_at_minus_5pct_vol_pts": round(float((coef[0] * math.log(0.95)
                                                       + coef[1] * math.log(0.95) ** 2) * 100), 2),
            "skew_at_minus_12pct_vol_pts": round(float((coef[0] * math.log(0.88)
                                                        + coef[1] * math.log(0.88) ** 2) * 100), 2)}


def smile_skew(m: float, smile: dict) -> float:
    return smile["b"] * m + smile["c"] * m ** 2


def atm_putwrite(spot: pd.Series, iv: pd.Series, rf: pd.Series | None = None) -> pd.DataFrame:
    """Short 1-month ATM put, CASH-SECURED (capital = spot). Validation vehicle for PUTW.

    PUTW holds 1-month ATM SPX puts against T-bill collateral, so the comparison is
    apples-to-apples only if the simulated book also earns the risk-free rate on collateral.
    """
    me = month_ends(spot[(spot.index >= "2016-01-01") & (spot.index <= OOS_END)])
    rows = []
    for i in range(len(me) - 1):
        t0, t1 = me[i], me[i + 1]
        if t0 not in iv.index or t1 not in spot.index:
            continue
        S0, S1 = float(spot[t0]), float(spot[t1])
        T = max((t1 - t0).days, 1) / 365.0
        sigma = float(iv[t0]) / 100.0
        credit = bs_put(S0, S0, T, sigma + 0.01)          # ATM put, +1 vol pt
        comm = OPT_COMM_PER_CONTRACT * 2 / 100.0
        pnl = credit - comm - max(S0 - S1, 0.0)
        r = 0.0
        if rf is not None and t0 in rf.index:
            r = (1 + float(rf[t0]) / 100) ** (T * 365 / 365) - 1
        rows.append({"entry": t0, "ret": (pnl + S0 * r) / S0, "credit_pct_spot": credit / S0 * 100})
    d = pd.DataFrame(rows)
    if len(d):
        d.index = pd.DatetimeIndex(d["entry"])
    return d


# ---- main ---------------------------------------------------------------------------------
DATA: dict[str, pd.Series] = {}


def main() -> int:
    global DATA
    print("fetching / loading …")
    DATA = load_all()
    for need in ("^VIX", "^GSPC", "SPY", "SPY_TR", "SVXY", "VIXY", "VIXM", "^VXN", "QQQ"):
        if need not in DATA:
            print(f"FATAL: {need} unavailable")
            return 2

    vix, vix3m, spx = DATA["^VIX"], DATA["^VIX3M"], DATA["^GSPC"]
    lr = np.log(spx).diff()
    rv20 = lr.rolling(20).std() * math.sqrt(252) * 100
    rv21_fwd = lr.rolling(21).std().shift(-21) * math.sqrt(252) * 100
    df = pd.concat([vix.rename("vix"), vix3m.rename("vix3m"), rv20.rename("rv20"),
                    rv21_fwd.rename("rv21f")], axis=1, sort=True).dropna(subset=["vix", "rv20"])
    df["vrp_past"] = df.vix - df.rv20
    df["vrp_pct"] = df.vrp_past.rolling(252, min_periods=120).rank(pct=True)

    # ---- statistical hit rate, with the phase of the monthly sampling exposed
    ev = df.dropna(subset=["rv21f"])
    phases = []
    for k in range(21):
        m = ev.iloc[k::21]
        if not len(m):
            continue
        b = m[(m.vix >= 20) & (m.vix < 30)]
        phases.append({"k": k, "n": int(len(m)), "hit_all": float((m.vix > m.rv21f).mean()),
                       "n_band": int(len(b)),
                       "hit_band": float((b.vix > b.rv21f).mean()) if len(b) >= 10 else float("nan")})
    ph = pd.DataFrame(phases)
    m = ev.iloc[::21]
    band = m[(m.vix >= 20) & (m.vix < 30)]
    stat = {
        "n_monthly": int(len(m)),
        "window": [str(m.index.min().date()), str(m.index.max().date())],
        "hit_rate_all": float((m.vix > m.rv21f).mean()),
        "hit_rate_all_phase_avg": float(ph.hit_all.mean()),
        "hit_rate_all_phase_min": float(ph.hit_all.min()),
        "hit_rate_all_phase_max": float(ph.hit_all.max()),
        "hit_rate_vix_20_30": float((band.vix > band.rv21f).mean()),
        "n_vix_20_30": int(len(band)),
        "hit_rate_band_phase_avg": float(ph.hit_band.mean()),
        "hit_rate_band_phase_min": float(ph.hit_band.min()),
        "hit_rate_band_phase_max": float(ph.hit_band.max()),
        "median_premium_all": float((m.vix - m.rv21f).median()),
        "median_premium_vix_20_30": float((band.vix - band.rv21f).median()),
        "hit_rate_is": float((window_is(m).vix > window_is(m).rv21f).mean()),
        "hit_rate_oos": float((window(m).vix > window(m).rv21f).mean()),
        "n_oos": int(len(window(m))),
        "phases": phases,
    }

    g_c2 = ((df.vrp_pct >= 0.8) & (df.vix < 30)).astype(float)
    g_c6 = ((df.vrp_pct >= 0.5) & (df.vix < 30)).astype(float)

    svxy_ret = DATA["SVXY"].pct_change().copy()
    split = pd.Timestamp("2018-02-27")
    svxy_ret[svxy_ret.index < split] = svxy_ret[svxy_ret.index < split] * 0.5
    DATA["SVXY05"] = (1 + svxy_ret.fillna(0)).cumprod() * 100   # synthetic constant -0.5x NAV

    cands: dict[str, pd.Series] = {}
    cands["C1_svxy_half_always"] = etf_candidate("C1", [(1.0, "SVXY05")], None)
    cands["C2_svxy_half_vrp80_vix30"] = etf_candidate("C2", [(1.0, "SVXY05")], g_c2)
    cands["C3_vixy_short_always"] = etf_candidate("C3", [(-1.0, "VIXY")], None)
    cands["C4_calendar_vixy_vixm"] = etf_candidate("C4", [(-1.0, "VIXY"), (1.0, "VIXM")], None)
    tr5 = put_spread_trades(DATA["SPY"], DATA["^VIX"], None)
    tr6 = put_spread_trades(DATA["SPY"], DATA["^VIX"], g_c6)
    cands["C5_putspread"] = option_series(tr5, 1.0)
    cands["C6_putspread_gated"] = option_series(tr6, 1.0)

    # the measured smile, fitted from today's real SPY chain, replaces the guessed +2/+5 skew
    smile = fetch_chain_smile()
    print(f"chain smile: {smile}")
    tr5s = put_spread_trades(DATA["SPY"], DATA["^VIX"], None, smile=smile) if smile else None
    tr6s = put_spread_trades(DATA["SPY"], DATA["^VIX"], g_c6, smile=smile) if smile else None
    if smile:
        cands["C5s_putspread_measured_smile"] = option_series(tr5s, 1.0)
        cands["C6s_putspread_measured_smile"] = option_series(tr6s, 1.0)
    # calibrate the model to TODAY's executable chain: scale the modelled credit by the observed
    # mid-to-mid ratio. This is the only defensible correction without a historical option chain.
    credit_scale = None
    if smile:
        S_now = float(DATA["SPY"].iloc[-1])
        s_now = float(vix.asof(DATA["SPY"].index[-1])) / 100.0
        K1n = S_now * math.exp(-0.75 * s_now * math.sqrt(31 / 365))
        K2n = S_now * math.exp(-2.00 * s_now * math.sqrt(31 / 365))
        qs, ql = chain_quote(K1n), chain_quote(K2n)
        if qs and ql:
            real_mid = (qs["bid"] + qs["ask"]) / 2 - (ql["bid"] + ql["ask"]) / 2
            model_mid = (bs_put(S_now, qs["strike"], 31 / 365,
                                s_now + smile_skew(math.log(qs["strike"] / S_now), smile))
                         - bs_put(S_now, ql["strike"], 31 / 365,
                                  s_now + smile_skew(math.log(ql["strike"] / S_now), smile)))
            if model_mid > 0:
                credit_scale = float(real_mid / model_mid)
    print(f"credit scale calibrated to live chain: {credit_scale}")
    if credit_scale:
        tr5c = put_spread_trades(DATA["SPY"], DATA["^VIX"], None, smile=smile,
                                 credit_scale=credit_scale)
        tr6c = put_spread_trades(DATA["SPY"], DATA["^VIX"], g_c6, smile=smile,
                                 credit_scale=credit_scale)
        cands["C5c_putspread_chain_calibrated"] = option_series(tr5c, 1.0)
        cands["C6c_putspread_chain_calibrated"] = option_series(tr6c, 1.0)

    bench_r = DATA["SPY_TR"].pct_change()
    bench = {"SPY_total_return": perf(window(bench_r), 252),
             "SPY_price_only": perf(window(DATA["SPY"].pct_change()), 252)}

    # trials for the deflated Sharpe: the six candidates, same OOS window, per-period Sharpe
    trial_srs = []
    for nm, r in cands.items():
        o = window(r)
        if len(o) > 12 and o.std() > 0:
            trial_srs.append(float(o.mean() / o.std(ddof=1)))

    res: dict[str, dict] = {}
    for name, r in cands.items():
        ppy = 12 if name.startswith(("C5", "C6")) else 252
        o, i = window(r), window_is(r)
        po = perf(o, ppy)
        yr = yearly(o) if ppy == 12 else yearly((1 + o).groupby(o.index.to_period("M")).prod() - 1)
        o2 = o.copy()
        o2.attrs = {"trials": len(trial_srs), "trial_srs": trial_srs}
        res[name] = {
            "periods_per_year": ppy, "oos": po, "is": perf(i, ppy), "oos_yearly_pct": yr,
            "oos_years_positive_share": float(np.mean([v > 0 for v in yr.values()])) if yr else float("nan"),
            "oos_nw_t": nw_t(o.to_numpy(), 3),
            "dsr": dsr(o2),
            "worst_periods": [{"date": str(d.date()), "ret_pct": round(float(v) * 100, 2)}
                              for d, v in o.nsmallest(3).items()],
        }

    # capital-allocation view: what the book looks like at 10 % / 25 % of a portfolio
    for name in [k for k in cands if k.startswith(("C5", "C6"))]:
        r = window(cands[name])
        cands[name].attrs["alloc"] = {
            f"{int(w*100)}pct_of_portfolio": perf(r * w, 12) for w in (0.10, 0.25)
        }
        res[name]["portfolio_allocation"] = cands[name].attrs["alloc"]

    # cost sensitivity
    for name in ("C1_svxy_half_always", "C2_svxy_half_vrp80_vix30"):
        for mult in (0.0, 1.0, 2.0, 4.0):
            gate = None if name.startswith("C1") else g_c2
            s = etf_candidate(name, [(1.0, "SVXY05")], gate, mult=mult)
            res[name].setdefault("cost_sensitivity", {})[f"{mult:g}x"] = perf(window(s), 252)
    for name in ("C3_vixy_short_always", "C4_calendar_vixy_vixm"):
        terms = [(-1.0, "VIXY")] if name.startswith("C3") else [(-1.0, "VIXY"), (1.0, "VIXM")]
        for mult in (0.0, 1.0, 2.0, 4.0):
            s = etf_candidate(name, terms, None, mult=mult)
            res[name].setdefault("cost_sensitivity", {})[f"{mult:g}x"] = perf(window(s), 252)
    opt_sets = [("C5_putspread", tr5), ("C6_putspread_gated", tr6)]
    if smile:
        opt_sets += [("C5s_putspread_measured_smile", tr5s), ("C6s_putspread_measured_smile", tr6s)]
    if credit_scale:
        opt_sets += [("C5c_putspread_chain_calibrated", tr5c),
                     ("C6c_putspread_chain_calibrated", tr6c)]
    for name, tr in opt_sets:
        for mult in (0.0, 1.0, 2.0, 4.0):
            s = option_series(tr, mult)
            res[name].setdefault("cost_sensitivity", {})[f"{mult:g}x"] = perf(window(s), 12)

    def breakeven(tr: pd.DataFrame) -> float:
        for mm in np.arange(0, 20.01, 0.05):
            if perf(window(option_series(tr, float(mm))), 12).get("ann_return_pct", -1) <= 0:
                return float(mm)
        return float("inf")

    for nm, tr in opt_sets:
        res[nm]["breakeven_cost_multiple"] = breakeven(tr)
        res[nm]["median_credit_pct_width"] = float(tr[tr.traded == 1].credit_pct_width.median())

    # skew sensitivity (is the result a pricing-input artifact?)
    skew_out = {}
    for lab, sk in SKEW.items():
        t5 = put_spread_trades(DATA["SPY"], DATA["^VIX"], None, sk)
        t6 = put_spread_trades(DATA["SPY"], DATA["^VIX"], g_c6, sk)
        traded = t5[t5.traded == 1]
        skew_out[lab] = {
            "skew_pts": [sk[0] * 100, sk[1] * 100],
            "C5": perf(window(option_series(t5, 1.0)), 12),
            "C6": perf(window(option_series(t6, 1.0)), 12),
            "median_credit_pct_width": float(traded.credit_pct_width.median()),
            "share_months_profitable": float((traded.ret > 0).mean()),
            "share_months_beyond_half_width": float((traded.ret < -0.5).mean()),
            "worst_month_pct_of_width": float(traded.ret.min() * 100),
        }

    # replication on a second index (QQQ with VXN) — same rules, different paper
    g_c6q = ((df.vrp_pct >= 0.5) & (df.vix < 30)).astype(float)
    trq = put_spread_trades(DATA["QQQ"], DATA["^VXN"], None)
    trq6 = put_spread_trades(DATA["QQQ"], DATA["^VXN"], g_c6q)
    repl = {"QQQ_C5": perf(window(option_series(trq, 1.0)), 12),
            "QQQ_C6": perf(window(option_series(trq6, 1.0)), 12),
            "QQQ_credit_pct_width_median": float(trq.credit_pct_width.median()) if len(trq) else float("nan"),
            "QQQ_n_trades": int(trq.traded.sum()) if len(trq) else 0}

    # ---- pricing-engine validation against REAL funds harvesting the same premium
    real = {}
    spy_tr = DATA["SPY_TR"].pct_change()
    for t in ("PUTW", "NUSI", "CAOS", "JEPI"):
        if t not in DATA:
            continue
        r = DATA[t].pct_change().dropna()
        # funds report NAV, not total return; use the price series and note the omission
        real[t] = {"window": [str(r.index.min().date()), str(r.index.max().date())],
                   "perf": perf(r, 252),
                   "spy_same_window": perf(spy_tr.reindex(r.index).dropna(), 252)}

    rf_m = None
    if "^IRX" in DATA:
        irx = DATA["^IRX"].reindex(DATA["SPY"].index).ffill().fillna(0.0)
        rf_m = (irx / 100.0) * 21.0 / 365.0        # approx one-month T-bill carry
    pw = atm_putwrite(DATA["SPY"], DATA["^VIX"], rf_m)
    if len(pw):
        real["sim_atm_putwrite"] = {
            "window": [str(pw.index.min().date()), str(pw.index.max().date())],
            "perf": perf(pw["ret"], 12),
            "median_credit_pct_spot": float(pw["credit_pct_spot"].median()),
            "note": "PUTW and NUSI are DELISTED (yfinance 404), so no real put-write fund exists "
                    "for a direct check; this row stands on the arithmetic only.",
        }
    # like-for-like against the one live put-spread fund: CAOS (2023-03 -> 2026-11)
    if "CAOS" in DATA:
        caos_r = DATA["CAOS"].pct_change().dropna()
        c5 = option_series(tr5, 1.0)
        common = c5.index.intersection(caos_r.index)
        if len(common) > 12:
            real["CAOS_like_for_like"] = {
                "window": [str(common.min().date()), str(common.max().date())],
                "n_months": int(len(common)),
                "sim_C5": perf(c5.loc[common], 12),
                "real_CAOS": perf(caos_r.loc[common], 12),
                "note": "CAOS = 1-month SPY/SPX put spreads + T-bill collateral, net of a 0.76 % fee. "
                        "Its price series excludes distributed income, so levels are not comparable; "
                        "the Sharpe comparison is the test of the pricing engine.",
            }
    real["sim_note"] = ("PUTW holds 1-month ATM S&P 500 puts against T-bill collateral; the simulated "
                        "book prices the same put off VIX+1 vol pt and earns the ^IRX carry, so the "
                        "two are directly comparable. Gap = frictions the model misses.")

    # ---- gate
    gate_out = {}
    spy_oos = bench["SPY_total_return"]
    for name, d in res.items():
        po = d["oos"]
        if "sharpe" not in po:
            continue
        clauses = {
            "net_return_positive": po["ann_return_pct"] > 0,
            "sharpe_beats_spy": po["sharpe"] > spy_oos["sharpe"],
            "mdd_within_1p5x_spy": po["max_drawdown_pct"] >= 1.5 * spy_oos["max_drawdown_pct"],
            "years_positive_ge_70pct": d["oos_years_positive_share"] >= 0.70,
            "nw_t_ge_2": d["oos_nw_t"] >= 2.0,
        }
        verdict = ("PASS" if all(clauses.values())
                   else "CANDIDATE" if sum(clauses.values()) >= 4 else "REFUTED")
        gate_out[name] = {"clauses": clauses, "verdict": verdict, "n_passed": int(sum(clauses.values()))}

    # ---- prospective ticket for this month
    me_all = month_ends(DATA["SPY"][DATA["SPY"].index <= OOS_END])
    t0, t1 = me_all[-1], pd.Timestamp("2026-12-31")
    S0, sig = float(DATA["SPY"][t0]), float(vix[t0]) / 100.0
    T = (t1 - t0).days / 365.0
    K1 = S0 * math.exp(-0.5 * sig ** 2 * T - 0.75 * sig * math.sqrt(T))
    K2 = S0 * math.exp(-0.5 * sig ** 2 * T - 2.00 * sig * math.sqrt(T))
    cred = bs_put(S0, K1, T, sig + SKEW["base"][0]) - bs_put(S0, K2, T, sig + SKEW["base"][1])
    width = K1 - K2
    ticket = {
        "as_of": str(t0.date()), "structure": "SPY 1-month put spread (C5)",
        "spot": round(S0, 2), "vix": round(float(vix[t0]), 2),
        "short_put_strike": round(K1, 2), "long_put_strike": round(K2, 2),
        "expiry": "2026-12-31", "T_days": (t1 - t0).days,
        "gross_credit_usd_per_spread": round(cred * 100, 2),
        "net_credit_usd_per_spread": round((cred * (1 - OPT_SLIP_FRAC_OF_CREDIT)
                                            - OPT_COMM_PER_CONTRACT * OPT_CONTRACTS_LEGS) * 100, 2),
        "capital_usd_per_spread": round(width * 100, 2),
        "max_loss_usd_per_spread": round((width - cred) * 100, 2),
        "vrp_past": round(float(df.vrp_past.loc[t0]), 2),
        "vrp_pct": round(float(df.vrp_pct.loc[t0]), 3),
        "gated_trade_c6": bool(g_c6.loc[t0] > 0),
        "status": "pending", "resolves_on": "2026-12-31 SPY close",
    }
    qs, ql = chain_quote(K1), chain_quote(K2)
    if qs and ql:
        real_credit = qs["bid"] - ql["ask"]          # executable: sell the short at its bid
        ticket["real_chain"] = {
            "short": qs, "long": ql,
            "credit_at_bid_ask_usd_per_share": round(real_credit, 2),
            "credit_at_bid_ask_pct_width": round(
                100 * real_credit / (qs["strike"] - ql["strike"]), 2),
            "modelled_credit_usd_per_share": round(cred, 2),
            "model_overstatement_pct": round(100 * (cred / real_credit - 1), 1),
        }
        ticket["gross_credit_usd_per_spread"] = round(real_credit * 100, 2)
        ticket["net_credit_usd_per_spread"] = round(
            (real_credit * (1 - OPT_SLIP_FRAC_OF_CREDIT)
             - OPT_COMM_PER_CONTRACT * OPT_CONTRACTS_LEGS) * 100, 2)
        ticket["capital_usd_per_spread"] = round((qs["strike"] - ql["strike"]) * 100, 2)
    if LEDGER.exists():
        seen = set()
        for line in LEDGER.read_text().splitlines():
            try:
                seen.add(json.loads(line).get("as_of"))
            except json.JSONDecodeError:
                continue
        if ticket["as_of"] in seen:
            ticket["status"] = "already_logged"
        else:
            with LEDGER.open("a") as fh:
                fh.write(json.dumps(ticket) + "\n")
    else:
        with LEDGER.open("a") as fh:
            fh.write(json.dumps(ticket) + "\n")

    out = {
        "protocol": "research/VRP_FORWARD_PREREG_2026-11-30.md",
        "split": {"is_end": IS_END, "oos": [OOS_START, OOS_END]},
        "costs": {"etf_fee_pa": FEE_PA, "etf_half_spread_bp": ETF_HALF_SPREAD_BP,
                  "opt_slip_frac_credit": OPT_SLIP_FRAC_OF_CREDIT,
                  "opt_comm_per_contract": OPT_COMM_PER_CONTRACT,
                  "skew_base_vol_pts": [SKEW["base"][0] * 100, SKEW["base"][1] * 100]},
        "statistical_hit_rate": stat, "benchmark": bench, "candidates": res,
        "skew_sensitivity": skew_out, "replication_QQQ": repl, "real_funds": real,
        "chain_smile": smile, "credit_scale_vs_live_chain": credit_scale, "gate": gate_out,
        "ticket": ticket,
    }
    OUT.write_text(json.dumps(out, indent=1, default=float))

    print(f"\nVRP hit rate, monthly non-overlapping (phase k=0): all "
          f"{stat['hit_rate_all']:.3f} (n={len(m)}); 20<=VIX<30 {stat['hit_rate_vix_20_30']:.3f} "
          f"(n={stat['n_vix_20_30']})")
    print(f"  phase-averaged over all 21 offsets: all {stat['hit_rate_all_phase_avg']:.3f} "
          f"[{stat['hit_rate_all_phase_min']:.3f},{stat['hit_rate_all_phase_max']:.3f}]; "
          f"band {stat['hit_rate_band_phase_avg']:.3f} "
          f"[{stat['hit_rate_band_phase_min']:.3f},{stat['hit_rate_band_phase_max']:.3f}]")
    print(f"  IS<=2019 {stat['hit_rate_is']:.3f}  OOS 2020+ {stat['hit_rate_oos']:.3f} (n={stat['n_oos']})")
    print(f"\nSPY total-return OOS: ann {bench['SPY_total_return']['ann_return_pct']:.2f}% "
          f"Sharpe {bench['SPY_total_return']['sharpe']:.2f} "
          f"MDD {bench['SPY_total_return']['max_drawdown_pct']:.1f}%")
    print(f"{'candidate':30s} {'ann%':>8s} {'vol%':>7s} {'Sharpe':>7s} {'MDD%':>8s} "
          f"{'yrs+':>5s} {'t':>6s} {'DSR':>5s}  verdict")
    for name, d in res.items():
        po = d["oos"]
        if "sharpe" not in po:
            continue
        print(f"{name:30s} {po['ann_return_pct']:8.2f} {po['ann_vol_pct']:7.2f} "
              f"{po['sharpe']:7.2f} {po['max_drawdown_pct']:8.2f} "
              f"{d['oos_years_positive_share']:5.2f} {d['oos_nw_t']:6.2f} "
              f"{d['dsr'].get('dsr', float('nan')):5.2f}  {gate_out[name]['verdict']}")
    print("\nskew sensitivity (OOS Sharpe):")
    for lab, v in skew_out.items():
        print(f"  {lab:6s} pts={v['skew_pts']} credit={v['median_credit_pct_width']:.1f}%w "
              f"C5 {v['C5'].get('sharpe', float('nan')):+.2f} / C6 {v['C6'].get('sharpe', float('nan')):+.2f}")
    print(f"\nQQQ replication (VXN pricing): {json.dumps({k: (round(v,3) if isinstance(v,float) else v) for k,v in repl.items()})}")
    print("\nreal-fund validation (daily, net of each fund's own fees):")
    for k, v in real.items():
        if not isinstance(v, dict) or "perf" not in v:
            continue
        p = v["perf"]
        print(f"  {k:20s} {v.get('window', ['-','-'])[0]}->{v.get('window', ['-','-'])[1]} "
              f"ann {p['ann_return_pct']:+6.2f}% SR {p['sharpe']:+.2f} MDD {p['max_drawdown_pct']:6.1f}%"
              + (f" | PUTW same months ann {v['real_PUTW_same_months']['ann_return_pct']:+.2f}% "
                 f"SR {v['real_PUTW_same_months']['sharpe']:+.2f}" if "real_PUTW_same_months" in v else ""))
    for name, tr in opt_sets:
        d = res[name]
        pa = d.get("portfolio_allocation", {}).get("10pct_of_portfolio", {})
        print(f"  {name}: breakeven {d['breakeven_cost_multiple']:.2f}x | trades="
              f"{int(tr.traded.sum())} credit={d['median_credit_pct_width']:.1f}%w "
              f"cost={tr.cost_pct_width.median():.2f}%w | at10% of portfolio: "
              f"Sharpe {pa.get('sharpe', float('nan')):.2f} "
              f"ann {pa.get('ann_return_pct', float('nan')):.1f}% "
              f"MDD {pa.get('max_drawdown_pct', float('nan')):.1f}%")
    lfl = real.get("CAOS_like_for_like")
    if lfl:
        print(f"\nCAOS like-for-like {lfl['window'][0]}->{lfl['window'][1]} (n={lfl['n_months']}): "
              f"sim C5 SR {lfl['sim_C5']['sharpe']:+.2f} (ann {lfl['sim_C5']['ann_return_pct']:+.1f}%, "
              f"MDD {lfl['sim_C5']['max_drawdown_pct']:.1f}%) vs real CAOS SR "
              f"{lfl['real_CAOS']['sharpe']:+.2f} (ann {lfl['real_CAOS']['ann_return_pct']:+.1f}%, "
              f"MDD {lfl['real_CAOS']['max_drawdown_pct']:.1f}%)")
    sp = real.get("sim_atm_putwrite")
    if sp:
        print(f"sim ATM put-write (cash-secured, PUTW-style) {sp['window'][0]}->{sp['window'][1]}: "
              f"SR {sp['perf']['sharpe']:+.2f} ann {sp['perf']['ann_return_pct']:+.1f}% "
              f"MDD {sp['perf']['max_drawdown_pct']:.1f}% | PUTW/NUSI delisted, no real check")
    print(f"\nticket: {json.dumps(ticket)}")
    print("wrote", OUT.relative_to(REPO), "and", LEDGER.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
