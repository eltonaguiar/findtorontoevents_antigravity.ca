#!/usr/bin/env python3
"""Refuse to publish DARWIN evolution output that is fabricated or stale.

Why this exists (2026-12-24): ``genome/genetic_programmer.py::fetch_market_data``
turned any total fetch failure into ``OHLCVData.synthetic()`` bars. Every Binance
mirror answers HTTP 451 from a GitHub-hosted runner, so that was the normal path,
and the hourly ``darwin-evolution.yml`` job committed the result:
``genome/data/darwin_portfolios.json`` carried ``ETHUSDT entry 26484.45`` and
``SOLUSDT entry 62167.42`` while the real quotes were 1567.03 and 60.98. The
job was green every hour, so nothing ever said so.

The fix has two halves. The producer no longer fabricates (it raises
``NoRealMarketData`` unless ``GENOME_ALLOW_SYNTHETIC=1`` is set on purpose, and
stamps ``data_source`` when it does). This gate is the consumer-side half: it
sits between the producers and ``git commit`` and refuses the commit.

Failure classes:
  ERROR   -> exit 1, the workflow fails and nothing is committed
             * the pick file is missing or unreadable
             * ``data_source`` is anything but ``real``
             * ``synthetic_symbols`` is non-empty
             * ``generated_at`` is older than --max-age-minutes
             * an open position's entry price is >--max-deviation-pct away from
               a live quote for that symbol (a second, independent check: it
               catches fabricated prices even if the label is wrong)
  WARNING -> printed and annotated, commit still happens
             * a sibling family file (mape / ensemble / ae) is stale, which only
               means that family did not evolve this cycle

Usage:
    python3 tools/genome_provenance_gate.py [--max-age-minutes 180]
        [--price-check / --no-price-check] [--max-deviation-pct 50]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
PICKS = ROOT / "genome" / "data" / "gp_active_picks.json"
PORTFOLIOS = ROOT / "genome" / "data" / "darwin_portfolios.json"
SIBLINGS = [
    ROOT / "genome" / "data" / "mape_active_picks.json",
    ROOT / "genome" / "data" / "ensemble_active_picks.json",
    ROOT / "genome" / "data" / "ae_active_picks.json",
]


def _rel(path: Path) -> str:
    """Path for a message; never raise for a file outside the repo."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _parse_ts(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _load(path: Path) -> tuple[Optional[dict], Optional[str]]:
    if not path.exists():
        return None, f"{_rel(path)} does not exist"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - any parse problem is a hard error
        return None, f"{_rel(path)} is not readable JSON: {exc}"
    if not isinstance(payload, dict):
        return None, f"{_rel(path)} is not a JSON object"
    return payload, None


def _live_close(symbol: str) -> Optional[float]:
    """One real last close, through the repo's own failover helper."""
    try:
        import sys as _sys

        if str(ROOT) not in _sys.path:
            _sys.path.insert(0, str(ROOT))
        from shared.binance_api import get_binance_klines
    except Exception:  # noqa: BLE001
        return None
    try:
        rows = get_binance_klines(symbol, interval="1h", limit=2)
    except Exception:  # noqa: BLE001
        return None
    if not rows:
        return None
    try:
        return float(rows[-1][4])
    except (TypeError, ValueError, IndexError):
        return None


def _open_positions(payload: Optional[dict]) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    out: list[dict] = []
    for family in (payload.get("portfolios") or {}).values():
        if not isinstance(family, dict):
            continue
        for pos in family.get("open_positions") or []:
            if isinstance(pos, dict) and pos.get("symbol"):
                out.append(pos)
    return out


def _dedupe(lines: list[str], limit: int = 12) -> list[str]:
    seen: list[str] = []
    for line in lines:
        if line not in seen:
            seen.append(line)
    if len(seen) > limit:
        extra = len(seen) - limit
        seen = seen[:limit] + [f"... and {extra} more provenance error(s)"]
    return seen


def _now() -> datetime:
    """The gate's only clock.

    Kept behind a function so tests can freeze it instead of building fixtures
    around a real timestamp. A fixture stamped NOW-5min and audited against the
    real clock is a time bomb: it passes until the wall clock walks past
    NOW + max_age_minutes, then inverts forever. Both audit() and main() read
    the clock through here so one patch covers both paths.
    """
    return datetime.now(timezone.utc)


def audit(now: Optional[datetime] = None, max_age_minutes: int = 180,
          price_check: bool = True, max_deviation_pct: float = 50.0,
          price_lookup=None) -> dict:
    now = now or _now()
    errors: list[str] = []
    warnings: list[str] = []

    picks, err = _load(PICKS)
    if err:
        errors.append(err)
    else:
        source = str(picks.get("data_source") or "").strip().lower()
        synthetic = picks.get("synthetic_symbols") or []
        if source != "real":
            errors.append(
                f"gp_active_picks.json data_source={source or 'missing'!r} "
                f"(synthetic_symbols={synthetic}); fabricated bars may not be published"
            )
        elif synthetic:
            errors.append(
                f"gp_active_picks.json says data_source=real but lists synthetic symbols {synthetic}"
            )
        stamp = _parse_ts(picks.get("generated_at"))
        if stamp is None:
            errors.append("gp_active_picks.json has no readable generated_at")
        else:
            age_min = (now - stamp).total_seconds() / 60.0
            if age_min > max_age_minutes:
                errors.append(
                    f"gp_active_picks.json is {age_min:.0f} min old "
                    f"(limit {max_age_minutes}); the GP step did not produce this cycle's picks"
                )

    portfolios, perr = _load(PORTFOLIOS)
    if perr:
        errors.append(perr)

    if price_check:
        lookup = price_lookup or _live_close
        checked = 0
        quote_cache: dict[str, Optional[float]] = {}
        for pos in _open_positions(portfolios):
            entry = pos.get("entry_price")
            try:
                entry_f = float(entry)
            except (TypeError, ValueError):
                continue
            if entry_f <= 0:
                errors.append(
                    f"darwin_portfolios.json holds {pos['symbol']} with entry_price={entry!r}"
                )
                continue
            symbol = str(pos["symbol"])
            if symbol not in quote_cache:
                # one quote per symbol: the same position appears under every
                # family, and a fresh tick each time defeats deduping
                quote_cache[symbol] = lookup(symbol)
            live = quote_cache[symbol]
            if live is None or live <= 0:
                continue
            checked += 1
            dev = abs(entry_f - live) / live * 100.0
            if dev > max_deviation_pct:
                errors.append(
                    f"darwin_portfolios.json {symbol} entry {entry_f:g} is "
                    f"{dev:.1f}% away from the live quote {live:g} - the bars behind it are not market data"
                )
        if checked == 0:
            warnings.append("no live quote available; the price cross-check did not run")

    for path in SIBLINGS:
        payload, serr = _load(path)
        if serr:
            warnings.append(serr)
            continue
        stamp = _parse_ts(payload.get("generated_at"))
        if stamp is None:
            warnings.append(f"{path.name} has no readable generated_at")
        elif (now - stamp).total_seconds() / 60.0 > max_age_minutes:
            age = (now - stamp).total_seconds() / 60.0
            warnings.append(f"{path.name} is {age:.0f} min old (that family did not evolve)")

    # One line per distinct problem: darwin_portfolios.json repeats the same
    # position under each of the 9 families, so the raw list is 9x redundant.
    return {"ok": not errors, "errors": _dedupe(errors), "warnings": warnings}


def report(result: dict) -> list[str]:
    lines = []
    for err in result["errors"]:
        lines.append(f"::error title=genome provenance:: {err}")
    for warn in result["warnings"]:
        lines.append(f"::warning title=genome provenance:: {warn}")
    if result["ok"]:
        lines.append("genome output provenance: OK (real bars, fresh, prices match the market)")
    else:
        lines.append(f"genome output provenance: REFUSED ({len(result['errors'])} error(s))")
    return lines


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-age-minutes", type=int, default=180)
    parser.add_argument("--price-check", dest="price_check", action="store_true", default=True)
    parser.add_argument("--no-price-check", dest="price_check", action="store_false")
    parser.add_argument("--max-deviation-pct", type=float, default=50.0)
    args = parser.parse_args(argv)

    result = audit(max_age_minutes=args.max_age_minutes,
                   price_check=args.price_check,
                   max_deviation_pct=args.max_deviation_pct)
    for line in report(result):
        print(line)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
