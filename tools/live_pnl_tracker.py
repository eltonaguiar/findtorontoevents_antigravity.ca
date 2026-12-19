#!/usr/bin/env python3
"""live_pnl_tracker.py — mark-to-market PnL for unresolved picks-now entries.

Reads all unresolved picks from picks_now_tracker (exit_pnl_pct IS NULL), fetches
current prices via yfinance (equities/ETFs/commodities) and Binance (crypto),
computes unrealized PnL from entry_price to current close, and writes a JSON
snapshot to audit_dashboard/data/picks_now_live_pnl.json for the /audit/picks-now.html
"Live PnL" panel.

Also updates picks_now_tracker.current_price + current_pnl_pct so the DB keeps
a running mark-to-market trail (idempotent — safe to re-run).

Usage:
    python3 tools/live_pnl_tracker.py                 # dry-run (print summary)
    python3 tools/live_pnl_tracker.py --apply         # write DB + JSON
    python3 tools/live_pnl_tracker.py --summary       # print only (no writes)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("live_pnl")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

try:
    import pymysql
    import yfinance as yf
except ImportError as e:
    print(f"Missing dependency: {e}", file=sys.stderr)
    sys.exit(1)

from tools.db_env import get_stocks_creds  # noqa: E402

OUT_JSON = REPO / "audit_dashboard" / "data" / "picks_now_live_pnl.json"
_KEEP = ("host", "user", "password", "database", "port", "connect_timeout")

# Mark-to-market writes are shared with every other picks_now_tracker writer.
# Until 2026-12-11 the whole run held ONE transaction open across ~188 network
# quote fetches (~3 min) and committed once at the end; InnoDB's default 50 s
# lock wait is shorter than that window, so a concurrent caller died with
# (1205, 'Lock wait timeout exceeded') — Model Picks Emission run 48691022676.
# Bound the wait, write in small batches after pricing is done, retry transient
# lock errors.
UPDATE_LOCK_WAIT_S = 60
UPDATE_BATCH_SIZE = 25
UPDATE_RETRIES = 4

# A split is not a 75% loss. The 4:1 MTUM and QUAL splits on 2026-12-04 printed
# -77.68% / -75.81% because only BOND moves >100% were guarded. A blanket 50%
# guard would hide PANW +75.48%, a real five-month move, so first ask yfinance
# whether the name split after entry; only then quarantine. Crypto/memecoin keep
# their move - a 50% token move is plausible and is not evidence of a split.
MAX_PLAUSIBLE_MOVE_PCT = 50.0
HARD_QUARANTINE_MOVE_PCT = 200.0
_NO_SPLIT_QUARANTINE_CLASSES = ("CRYPTO", "MEMECOIN")


def _split_factor(events, entry_at: datetime, now: datetime | None = None) -> float:
    """Product of split ratios strictly after entry_at and at/before now."""
    if not isinstance(entry_at, datetime):
        return None
    if entry_at.tzinfo is None:
        entry_at = entry_at.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    factor = 1.0
    for ts, ratio in events or []:
        if not isinstance(ts, datetime):
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if entry_at < ts <= now:
            factor *= float(ratio)
    return factor


def _parse_entry_at(value) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except Exception:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def split_factor_after(symbol: str, entry_at, now: datetime | None = None) -> float | None:
    """Split ratio product since entry, or None when history is unavailable."""
    dt = _parse_entry_at(entry_at)
    if dt is None or (now or datetime.now(timezone.utc)) <= dt:
        return None
    try:
        splits = yf.Ticker(symbol).splits
        if splits is None:
            return None
        return _split_factor(list(splits.items()), dt, now)
    except Exception as exc:  # noqa: BLE001
        log.warning("[live_pnl] split history failed for %s: %s", symbol, exc)
        return None


def _apply_split_adjustment(entry: float, tp: float | None, sl: float | None,
                            split_factor: float | None):
    """Restate entry/TP/SL in post-split terms. Percentages are unchanged."""
    try:
        f = float(split_factor)
    except (TypeError, ValueError):
        return entry, tp, sl
    if abs(f - 1.0) <= 1e-9:
        return entry, tp, sl
    return (entry / f,
            tp / f if tp is not None else None,
            sl / f if sl is not None else None)


def _should_quarantine(asset_class: str, pnl_pct: float,
                       split_factor: float | None,
                       split_adjusted: bool = False) -> bool:
    """True when a large non-crypto move lacks a legitimate split explanation."""
    ac = str(asset_class or "").upper()
    if ac in _NO_SPLIT_QUARANTINE_CLASSES:
        return False
    move = abs(float(pnl_pct))
    if move <= MAX_PLAUSIBLE_MOVE_PCT:
        return False
    if move > HARD_QUARANTINE_MOVE_PCT:
        return True
    if split_adjusted:
        # The entry was restated; a residual move beyond 50% is a real move
        # (up to the hard cap), not a split artefact.
        return False
    # No history = do not trust the number. A known split (4.0, or 0.25 for a
    # reverse split) means the move is a corporate action, not a return.
    return split_factor is None or abs(float(split_factor) - 1.0) > 1e-9


def _connect():
    creds = {k: v for k, v in get_stocks_creds().items() if k in _KEEP}
    conn = pymysql.connect(**creds, cursorclass=pymysql.cursors.DictCursor)
    try:
        with conn.cursor() as cur:
            cur.execute("SET SESSION innodb_lock_wait_timeout=%s",
                        (UPDATE_LOCK_WAIT_S,))
        conn.commit()
    except Exception as exc:  # noqa: BLE001 — never fail the run over a session hint
        log.warning("[live_pnl] could not set innodb_lock_wait_timeout: %s", exc)
    return conn


def _apply_updates(conn, updates: list[tuple], connect=None) -> int:
    """Write (price, pnl, id) rows in short transactions, retrying transient errors.

    Fetching a quote is a network call; doing it inside the write transaction
    kept row locks (and the transaction) open for minutes. Prices are collected
    first, then applied in UPDATE_BATCH_SIZE batches so each transaction lasts
    milliseconds and a 1205/1213 from another writer is retried instead of
    killing the run.

    The pricing loop can also outlive the server's idle timeout: run
    48706558023 died at the first UPDATE with (2013, 'Lost connection to MySQL
    server during query') after ~10 minutes of quote fetches, and the rollback
    in the handler raised InterfaceError(0, '') and masked the real error. A
    lost connection is now retried with a fresh connection (``connect``), and a
    rollback that itself fails never replaces the original exception.
    """
    written = 0
    for start in range(0, len(updates), UPDATE_BATCH_SIZE):
        batch = updates[start:start + UPDATE_BATCH_SIZE]
        for attempt in range(1, UPDATE_RETRIES + 1):
            try:
                with conn.cursor() as cur:
                    for price, pnl, row_id in batch:
                        cur.execute(
                            "UPDATE picks_now_tracker SET current_price=%s, "
                            "current_pnl_pct=%s WHERE id=%s",
                            (price, pnl, row_id))
                conn.commit()
                written += len(batch)
                break
            except pymysql.err.OperationalError as exc:
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001 — a dead connection cannot roll back
                    pass
                code = exc.args[0] if exc.args else None
                lost = code in (2006, 2013)
                if lost and connect is not None and attempt < UPDATE_RETRIES:
                    log.warning(
                        "[live_pnl] update batch %d lost the connection (%s); reconnecting",
                        start // UPDATE_BATCH_SIZE + 1, code)
                    try:
                        conn.close()
                    except Exception:  # noqa: BLE001
                        pass
                    conn = connect()
                    continue
                if code not in (1205, 1213, 2006, 2013) or attempt == UPDATE_RETRIES:
                    raise
                backoff = 5 * attempt
                log.warning(
                    "[live_pnl] update batch %d retry %d/%d after %s (sleep %ss)",
                    start // UPDATE_BATCH_SIZE + 1, attempt, UPDATE_RETRIES,
                    exc, backoff)
                time.sleep(backoff)
    return written


def ensure_columns(conn):
    """Add current_price + current_pnl_pct columns if missing (idempotent)."""
    cur = conn.cursor()
    for col, dtype in [("current_price", "DECIMAL(12,4)"),
                        ("current_pnl_pct", "DECIMAL(8,4)")]:
        try:
            cur.execute(
                f"ALTER TABLE picks_now_tracker ADD COLUMN {col} {dtype} NULL")
            print(f"[live_pnl] added column {col}")
        except Exception:
            pass  # already exists
    conn.commit()


def fetch_price(symbol: str, asset_class: str) -> tuple[float | None, str]:
    """Return (price, source) or (None, error_reason)."""
    ac = (asset_class or "").upper()
    sym = symbol.strip()

    # ── Crypto: Binance first, CoinGecko fallback ──
    if ac in ("CRYPTO",):
        import requests
        last_err = "binance unreachable"
        for attempt in range(2):
            try:
                resp = requests.get(
                    f"https://api3.binance.com/api/v3/ticker/price?symbol={sym}",
                    timeout=8)
                if resp.status_code == 200:
                    px = float(resp.json()["price"])
                    if px > 0:
                        return (px, "binance")
                    last_err = "binance returned zero price"
                else:
                    last_err = f"binance HTTP {resp.status_code}"
                    log.warning("[live_pnl] %s for %s (attempt %d)", last_err, sym, attempt + 1)
            except Exception as exc:
                last_err = f"binance exception: {exc}"
                log.warning("[live_pnl] %s for %s (attempt %d)", last_err, sym, attempt + 1)
            if attempt == 0:
                time.sleep(0.5)

        # CoinGecko fallback
        try:
            cg_id = sym.lower().replace("usdt", "").replace("usd", "")
            if cg_id:
                cg_resp = requests.get(
                    f"https://api.coingecko.com/api/v3/simple/price?ids={cg_id}&vs_currencies=usd",
                    timeout=8)
                if cg_resp.status_code == 200:
                    data = cg_resp.json()
                    price_data = data.get(cg_id, {})
                    px = price_data.get("usd")
                    if px and float(px) > 0:
                        return (float(px), "coingecko")
        except Exception as exc:
            log.warning("[live_pnl] coingecko fallback failed for %s: %s", sym, exc)

        return (None, last_err)

    # ── Forex: yfinance, cross-checked against the forex failover feed ──
    # 2026-11-21: yfinance's fast_info served a stale JPY leg (USDJPY pinned at
    # 159.707 for two hours while every non-JPY pair kept moving), putting 11 of 23
    # crosses >0.5pp from the independent feed and keeping the hourly QA ledger
    # red. When the two sources disagree beyond 0.25%, the failover feed wins and
    # the disagreement is logged, so a frozen tick is never silently published.
    failover_px = None
    if ac == "FOREX":
        try:
            from alpha_engine.forex_price_failover import fetch_forex_rate
            fx = fetch_forex_rate(sym, use_cache=False) or {}
            raw = fx.get("price")
            failover_px = float(raw) if raw and float(raw) > 0 else None
        except Exception as exc:            # noqa: BLE001
            log.warning("[live_pnl] forex failover failed for %s: %s", sym, exc)

    # Equity/ETF: cross-checked against the equity failover feed.
    # 2026-12-09: yfinance on GHA ubuntu runners intermittently returns
    # None/0 or a previousClose-stale tick for equities/ETFs (the forex leg
    # got the same treatment 2026-11-21). Mirror that bounded cross-check:
    # failover wins only for staleness-sized gaps or when yfinance has no
    # usable price; implausible gaps keep yfinance for QA to report.
    eq_failover_px = None
    eq_failover_src = None
    if ac in ("EQUITY", "ETF", "STOCK", "STOCKS"):
        try:
            from alpha_engine.equity_price_failover import fetch_quote
            q = fetch_quote(sym, use_cache=False) or {}
            raw = q.get("price")
            if raw and float(raw) > 0:
                eq_failover_px = float(raw)
                eq_failover_src = q.get("source") or "equity_failover"
        except Exception as exc:            # noqa: BLE001
            log.warning("[live_pnl] equity failover failed for %s: %s", sym, exc)

    # ── Equities / ETFs / Commodities / Forex: yfinance ──
    yf_sym = sym
    if ac == "FOREX":
        yf_sym = f"{sym}=X" if not sym.endswith("=X") else sym
    px = None
    try:
        tkr = yf.Ticker(yf_sym)
        # fast_info works when .history() returns NaN (common for today's date).
        px = (tkr.fast_info.get("lastPrice")
              or tkr.fast_info.get("regularMarketPrice")
              or tkr.fast_info.get("previousClose"))
        if not (px and float(px) > 0):
            # Fallback: info dict (slower but more complete).
            info = tkr.info or {}
            px = (info.get("currentPrice")
                  or info.get("regularMarketPrice")
                  or info.get("previousClose")
                  or info.get("regularMarketPreviousClose"))
        px = float(px) if px and float(px) > 0 else None
    except Exception:
        px = None

    if ac == "FOREX":
        if px and failover_px:
            drift = abs(px - failover_px) / failover_px
            if drift > 0.05:
                # A gap this wide is not a stale tick: an intraday FX move of
                # >5% is implausible, while an inverted or differently-mapped
                # failover quote produces exactly this. Publishing it would put a
                # ~-99% PnL on the dashboard, so keep the primary and let the QA
                # ledger's MISMATCH check report the disagreement.
                log.warning(
                    "[live_pnl] %s: yfinance %.5f vs failover %.5f (%.1f%% apart, "
                    "ratio %.4f) -- too wide to be staleness; keeping yfinance",
                    sym, px, failover_px, drift * 100.0, failover_px / px)
                return (px, "yfinance")
            if drift > 0.0025:
                log.warning(
                    "[live_pnl] %s: yfinance %.5f vs failover %.5f (%.2f%% apart) "
                    "-- using failover", sym, px, failover_px, drift * 100.0)
                return (failover_px, "forex_failover")
            return (px, "yfinance")
        if failover_px:
            return (failover_px, "forex_failover")
        if px:
            return (px, "yfinance")
        return (None, "yfinance failed")
    if ac in ("EQUITY", "ETF", "STOCK", "STOCKS"):
        if px and eq_failover_px:
            drift = abs(px - eq_failover_px) / eq_failover_px
            if drift > 0.05:
                log.warning(
                    "[live_pnl] %s: yfinance %.4f vs equity_failover %.4f (%.1f%% apart) "
                    "-- too wide to be staleness; keeping yfinance",
                    sym, px, eq_failover_px, drift * 100.0)
                return (px, "yfinance")
            if drift > 0.0025:
                log.warning(
                    "[live_pnl] %s: yfinance %.4f vs equity_failover %.4f (%.2f%% apart) "
                    "-- using equity_failover", sym, px, eq_failover_px, drift * 100.0)
                return (eq_failover_px, f"equity_failover:{eq_failover_src}")
            return (px, "yfinance")
        if eq_failover_px:
            return (eq_failover_px, f"equity_failover:{eq_failover_src}")
        if px:
            return (px, "yfinance")
        return (None, "yfinance+equity_failover failed")
    if px:
        return (px, "yfinance")
    return (None, "yfinance failed")


def compute_pnl(entry: float, current: float, direction: str) -> float:
    """Point-to-point PnL in %."""
    if not entry or not current or entry <= 0:
        return 0.0
    raw = (current - entry) / entry * 100.0
    d = str(direction or "LONG").upper()
    if d in ("SHORT", "SELL", "STRONG_SELL"):
        return -raw
    return raw


def _pick_timestamp(value) -> str | None:
    """ISO-8601 UTC timestamp for a pick's source ``generated_at`` value.

    ``picks_now_tracker.generated_at`` is the real per-pick creation time
    (the SELECT in ``build`` reads it verbatim). Normalise naive datetimes
    to UTC and keep aware ones in UTC so the page helper
    (``computePickAge`` in funds.html, which appends ``Z`` to naive
    strings) parses the value unambiguously. Returns ``None`` when the
    source value is missing/empty — callers must not invent a timestamp.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    text = str(value).strip()
    return text or None


def dedupe_open_rows(rows) -> list:
    """Keep ONE row per (symbol, direction) — the first occurrence.

    Rows arrive ordered generated_at DESC (newest first), so the first
    occurrence of each key is the newest open entry for that
    (symbol, direction). Direction values are compared exactly as stored
    (LONG/SHORT/STRONG_BUY/STRONG_SELL/BUY/SELL) — no normalization.
    """
    seen = set()
    out = []
    for r in rows:
        key = (r.get("symbol"), r.get("direction"))
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def build(apply_db: bool = False) -> dict:
    conn = _connect()
    cur = conn.cursor()

    if apply_db:
        ensure_columns(conn)

    # Get unresolved picks with valid entry_price
    cur.execute(
        "SELECT id, symbol, asset_class, direction, entry_price, generated_at, "
        "suggested_tp, suggested_sl, score "
        "FROM picks_now_tracker "
        "WHERE exit_pnl_pct IS NULL AND entry_price > 0 "
        "ORDER BY generated_at DESC")
    picks = cur.fetchall()
    n_rows_raw = len(picks)
    picks = dedupe_open_rows(picks)  # one row per (symbol, direction), newest kept

    # End the read snapshot: the SELECT below starts a transaction, and the
    # pricing loop that follows is mostly network I/O. Holding it open for
    # minutes is what turned a slow write into a lock-wait timeout.
    conn.commit()
    # Do not carry this connection through the pricing loop either: ~10 minutes
    # of idle time is long enough for the server to drop it, which is exactly
    # how run 48706558023 died (2013 at the first UPDATE). Writes reopen below.
    conn.close()

    print(f"[live_pnl] {len(picks)} unresolved picks to mark "
          f"({n_rows_raw} raw rows, deduped by symbol+direction)")
    if not picks:
        return {"generated_at": datetime.now(timezone.utc).isoformat(),
                "n_rows_raw": n_rows_raw,
                "n_open": 0, "n_priced": 0, "picks": [],
                "by_class": [], "summary": {"avg_pnl_pct": None, "n_positive": 0, "n_negative": 0}}

    results = []
    priced = 0
    updates: list[tuple] = []  # (price, pnl_pct, row_id), applied after pricing
    for i, p in enumerate(picks):
        if i > 0 and i % 20 == 0:
            time.sleep(0.3)  # rate-limit yfinance
        price, source = fetch_price(p["symbol"], p["asset_class"])
        if price is None:
            results.append({
                "symbol": p["symbol"],
                "asset_class": p["asset_class"],
                "direction": p["direction"],
                "entry_price": float(p["entry_price"]) if p["entry_price"] else None,
                "generated_at": str(p["generated_at"]),
                "opened_at": _pick_timestamp(p["generated_at"]),
                "current_price": None,
                "pnl_pct": None,
                "tp_pct": (float(p["suggested_tp"]) / float(p["entry_price"]) - 1) * 100
                    if p["entry_price"] and p["suggested_tp"] else None,
                "sl_pct": (float(p["suggested_sl"]) / float(p["entry_price"]) - 1) * 100
                    if p["entry_price"] and p["suggested_sl"] else None,
                "score": float(p["score"]) if p["score"] else None,
                "error": source,
            })
            continue

        raw_entry = float(p["entry_price"])
        entry = raw_entry
        tp = float(p["suggested_tp"]) if p["suggested_tp"] else None
        sl = float(p["suggested_sl"]) if p["suggested_sl"] else None
        raw_pnl = round(compute_pnl(raw_entry, price, p["direction"]), 2)
        pnl = raw_pnl
        sf = None
        split_adjusted = False

        # A >50% move on a non-crypto asset needs a split check. MTUM/QUAL (4:1
        # splits) printed -77.68% / -75.81% under the old BOND-only >100% guard;
        # PANW +75.48% had no split and is a real move. Restate the entry and
        # TP/SL in post-split terms, then quarantine only an unexplained or
        # still-implausible move.
        if (str(p["asset_class"]).upper() not in _NO_SPLIT_QUARANTINE_CLASSES
                and abs(raw_pnl) > MAX_PLAUSIBLE_MOVE_PCT):
            sf = split_factor_after(p["symbol"], p["generated_at"])
            if sf is not None and abs(float(sf) - 1.0) > 1e-9:
                entry, tp, sl = _apply_split_adjustment(entry, tp, sl, sf)
                pnl = round(compute_pnl(entry, price, p["direction"]), 2)
                split_adjusted = True
                log.info("[live_pnl] split-adjusted %s x%.4f: entry %.4f -> %.4f, "
                         "pnl %+.1f%% -> %+.1f%%", p["symbol"], float(sf),
                         raw_entry, entry, raw_pnl, pnl)
        if _should_quarantine(p["asset_class"], pnl, sf,
                              split_adjusted=split_adjusted):
            log.warning("[live_pnl] quarantined %s (%s): move %+.1f%% "
                        "(entry %.4f -> %.4f, split factor %s, threshold %.0f%%)",
                        p["symbol"], p["asset_class"], pnl, raw_entry, price,
                        sf, MAX_PLAUSIBLE_MOVE_PCT)
            results.append({
                "symbol": p["symbol"],
                "asset_class": p["asset_class"],
                "direction": p["direction"],
                "entry_price": entry,
                "entry_price_original": raw_entry if split_adjusted else None,
                "generated_at": str(p["generated_at"]),
                "opened_at": _pick_timestamp(p["generated_at"]),
                "current_price": None,
                "pnl_pct": None,
                "tp_pct": round((tp / entry - 1) * 100, 1) if tp else None,
                "sl_pct": round((sl / entry - 1) * 100, 1) if sl else None,
                "score": float(p["score"]) if p["score"] else None,
                "price_source": ("quarantined:implausible_move"
                                 if sf is None or split_adjusted
                                 else "quarantined:split_suspected"),
                "split_factor": round(float(sf), 4) if sf is not None else None,
                "split_adjusted": split_adjusted,
                "quarantined": True,
            })
            continue

        priced += 1

        results.append({
            "symbol": p["symbol"],
            "asset_class": p["asset_class"],
            "direction": p["direction"],
            "entry_price": entry,
            "entry_price_original": raw_entry if split_adjusted else None,
            "generated_at": str(p["generated_at"]),
            "opened_at": _pick_timestamp(p["generated_at"]),
            "current_price": round(price, 4),
            "pnl_pct": pnl,
            "tp_pct": round((tp / entry - 1) * 100, 1) if tp else None,
            "sl_pct": round((sl / entry - 1) * 100, 1) if sl else None,
            "score": float(p["score"]) if p["score"] else None,
            "price_source": (f"{source} (split-adjusted x{sf:g})"
                             if split_adjusted else source),
            "split_factor": round(float(sf), 4) if sf is not None else None,
            "split_adjusted": split_adjusted,
        })

        if apply_db:
            updates.append((round(price, 4), pnl, p["id"]))

    if apply_db:
        # Fresh connection: the one used for the SELECT has been idle for the
        # whole pricing loop and may already be dead.
        conn = _connect()
        written = _apply_updates(conn, updates, connect=_connect)
        print(f"[live_pnl] wrote {written} current_price/current_pnl_pct rows to DB")

    try:
        conn.close()
    except Exception:  # noqa: BLE001 — closing an already-dead connection must not fail the run
        pass

    # Summary stats
    pnls = [r["pnl_pct"] for r in results if r["pnl_pct"] is not None]
    n_pos = sum(1 for x in pnls if x > 0)
    n_neg = sum(1 for x in pnls if x < 0)
    avg = round(sum(pnls) / len(pnls), 2) if pnls else None

    # Per-class
    by_class: dict = {}
    for r in results:
        ac = r["asset_class"]
        if ac not in by_class:
            by_class[ac] = {"n": 0, "n_priced": 0, "pnls": []}
        by_class[ac]["n"] += 1
        if r["pnl_pct"] is not None:
            by_class[ac]["n_priced"] += 1
            by_class[ac]["pnls"].append(r["pnl_pct"])
    by_class_out = []
    for ac, d in sorted(by_class.items()):
        avg_ac = round(sum(d["pnls"]) / len(d["pnls"]), 2) if d["pnls"] else None
        by_class_out.append({
            "asset_class": ac, "n": d["n"], "n_priced": d["n_priced"],
            "avg_pnl_pct": avg_ac,
            "n_pos": sum(1 for x in d["pnls"] if x > 0),
            "n_neg": sum(1 for x in d["pnls"] if x < 0),
        })

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "picks_now_tracker (ejaguiar1_stocks), prices via yfinance/Binance",
        "n_rows_raw": n_rows_raw,
        "n_open": len(picks),
        "n_priced": priced,
        "summary": {
            "avg_pnl_pct": avg,
            "n_positive": n_pos,
            "n_negative": n_neg,
            "n_no_price": len(picks) - priced,
        },
        "by_class": by_class_out,
        "picks": results,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Mark-to-market PnL for picks_now_tracker")
    ap.add_argument("--apply", action="store_true", help="write to DB + JSON")
    ap.add_argument("--summary", action="store_true", help="print summary only, no writes")
    ap.add_argument("--out", default=str(OUT_JSON))
    args = ap.parse_args()

    payload = build(apply_db=args.apply)

    if args.summary:
        s = payload["summary"]
        print(f"\n=== LIVE PNL SUMMARY ===")
        print(f"  Open picks: {payload['n_open']}")
        print(f"  Priced: {payload['n_priced']}")
        print(f"  Avg PnL: {s['avg_pnl_pct']}%")
        print(f"  Positive: {s['n_positive']}  Negative: {s['n_negative']}")
        print(f"\n  By class:")
        for c in payload["by_class"]:
            print(f"    {c['asset_class']:12s} n={c['n']} avg={c['avg_pnl_pct']}% "
                  f"(+{c['n_pos']}/-{c['n_neg']})")
        return 0

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(payload, f, indent=2, default=str)

    s = payload["summary"]
    print(f"[live_pnl] wrote {out_path}: {payload['n_priced']} priced, "
          f"avg={s['avg_pnl_pct']}% (+{s['n_positive']}/-{s['n_negative']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
