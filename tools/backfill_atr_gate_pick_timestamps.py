#!/usr/bin/env python3
"""One-time backfill: stamp the 26 atr_percentile_gate_scanner picks that reached
alpha_engine/data/active_picks.json with no timestamp on 2026-12-24.

Why this exists
---------------
forward_trade_executor_v2._parse_timestamp reads only timestamp / created_at /
entry_time / entryDate. A pick with all of them None gets signal_ts=None and
check_signal_resolution leaves it open forever; the 72h expiry keyed on created_at
books it EXPIRED — never a win, never a loss. #2670 fixed the emit path for new
picks but contains no migration, so the rows already on disk stay unstamped.

The dating evidence
-------------------
All 26 rows date from ONE emission: the ATR gate fired at
2026-12-24T18:54:29.4332373Z (UTC) inside alpha-engine-live run 51643887796.
That run's output was committed as 0f0c8b6a5b at 19:38:01Z, and the current
active_picks.json carries the same 26 rows with byte-identical
(symbol, direction, entry_price) fingerprints (verified 2026-12-24 against the
live file).

Earlier atr_percentile_gate_scanner emissions (16:59Z UNIUSDT 4.492 /
PENDLEUSDT 0.957; 17:30Z SEIUSDT 0.03116; 10:43Z ARBUSDT 0.1072) carried
different entry prices, were replaced by the 18:54Z generation, and are not the
rows in the current file.

What this tool does
-------------------
* Stamps timestamp=2026-12-24T18:54:29.433237+00:00 ONLY on rows whose
  (symbol, direction, entry_price) matches the evidence fingerprint below.
* Refuses to guess: any row that does not match the fingerprint is skipped and
  the reason is printed.
* Idempotent: a row that already carries any of timestamp / signal_timestamp /
  created_at / entry_date is never touched.
* Read-only against production data: it never rewrites active_picks.json in
  place. The stamped copy goes to --out (default
  alpha_engine/data/active_picks.json.backfilled). The owner reviews and
  replaces the file when they accept the backfill.

Usage:
    python tools/backfill_atr_gate_pick_timestamps.py [--path alpha_engine/data/active_picks.json] [--out PATH]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = REPO_ROOT / "alpha_engine" / "data" / "active_picks.json"
DEFAULT_OUT = REPO_ROOT / "alpha_engine" / "data" / "active_picks.json.backfilled"

# The single emission that produced every unstamped row, from the run log of
# alpha-engine-live run 51643887796 (committed 0f0c8b6a5b, 2026-12-24 19:38:01Z).
SIGNAL_TIME = "2026-12-24T18:54:29.433237+00:00"

STRATEGY = "atr_percentile_gate_scanner"
SOURCE_SYSTEM = "proven_edge"

# (symbol, direction) -> entry_price at the evidence emission. Verified equal in
# the 19:38Z commit and in the live file read when this tool was written.
EVIDENCE_FINGERPRINTS: dict[tuple[str, str], float] = {
    ("ETHUSDT", "BUY"): 1543.59,
    ("SOLUSDT", "BUY"): 60.01,
    ("BNBUSDT", "BUY"): 460.4,
    ("XRPUSDT", "BUY"): 0.8011,
    ("DOGEUSDT", "BUY"): 0.04964,
    ("ARBUSDT", "BUY"): 0.1074,
    ("AVAXUSDT", "BUY"): 5.92,
    ("LINKUSDT", "BUY"): 7.825,
    ("ADAUSDT", "BUY"): 0.1298,
    ("DOTUSDT", "BUY"): 0.559,
    ("NEARUSDT", "BUY"): 2.196,
    ("UNIUSDT", "BUY"): 4.42,
    ("APTUSDT", "BUY"): 0.3516,
    ("SUIUSDT", "BUY"): 0.575,
    ("SEIUSDT", "BUY"): 0.0304,
    ("RENDERUSDT", "BUY"): 1.043,
    ("OPUSDT", "BUY"): 0.0654,
    ("INJUSDT", "BUY"): 5.139,
    ("FILUSDT", "BUY"): 0.4405,
    ("TIAUSDT", "BUY"): 0.2403,
    ("PENDLEUSDT", "BUY"): 0.929,
    ("TAOUSDT", "BUY"): 167.2,
    ("WIFUSDT", "BUY"): 0.1157,
    ("JUPUSDT", "BUY"): 0.1949,
    ("ALGOUSDT", "BUY"): 0.1116,
    ("ETCUSDT", "BUY"): 4.98,
}

CLOCK_KEYS = ("timestamp", "signal_timestamp", "created_at", "entry_date")


def _has_any_clock(pick: dict) -> bool:
    return any(pick.get(key) not in (None, "") for key in CLOCK_KEYS)


def backfill(rows: list[dict]) -> tuple[list[dict], int, list[str]]:
    """Stamp the dated rows; return (stamped_rows, n_newly_stamped, skipped_reasons).

    A row is stamped only when ALL hold:
      * strategy/source_system match the ATR gate,
      * no clock field is already present (idempotent),
      * (symbol, direction, entry_price) matches the evidence fingerprint.
    Everything else is returned unchanged with a printed reason.
    """
    stamped: list[dict] = []
    n_newly_stamped = 0
    skipped: list[str] = []

    for pick in rows:
        symbol = str(pick.get("symbol") or "")
        direction = str(pick.get("direction") or "").upper()
        entry = pick.get("entry_price")
        key = (symbol, direction)

        if pick.get("strategy") != STRATEGY or pick.get("source_system") != SOURCE_SYSTEM:
            skipped.append(
                f"{symbol} {direction}: not {STRATEGY}/{SOURCE_SYSTEM} "
                f"(strategy={pick.get('strategy')!r}, source_system={pick.get('source_system')!r}) — skipped"
            )
            stamped.append(pick)
            continue

        if _has_any_clock(pick):
            skipped.append(f"{symbol} {direction}: already carries a clock field — left untouched")
            stamped.append(pick)
            continue

        if key not in EVIDENCE_FINGERPRINTS:
            skipped.append(
                f"{symbol} {direction}: no evidence fingerprint for this row — refusing to guess"
            )
            stamped.append(pick)
            continue

        if entry != EVIDENCE_FINGERPRINTS[key]:
            skipped.append(
                f"{symbol} {direction}: entry_price {entry!r} != evidence {EVIDENCE_FINGERPRINTS[key]!r} "
                f"— a different generation, refusing to guess"
            )
            stamped.append(pick)
            continue

        stamped_pick = dict(pick)
        stamped_pick["timestamp"] = SIGNAL_TIME
        stamped.append(stamped_pick)
        n_newly_stamped += 1
        skipped.append(f"{symbol} {direction}: stamped {SIGNAL_TIME}")

    return stamped, n_newly_stamped, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--path",
        type=Path,
        default=DEFAULT_SOURCE,
        help="active_picks.json to read (default: alpha_engine/data/active_picks.json)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="where to write the stamped copy (never the input path)",
    )
    args = parser.parse_args()

    source = args.path.resolve()
    out = args.out.resolve()
    if out == source:
        parser.error("--out must differ from the source: this tool never rewrites the input in place")

    rows = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise SystemExit(f"{source} is not a JSON list — expected the active_picks bare-list shape")

    stamped, n_stamped, skipped = backfill(rows)
    print(f"rows read: {len(rows)}")
    print(f"newly stamped: {n_stamped}")
    for line in skipped:
        print(f"  {line}")

    if n_stamped:
        payload = json.dumps(stamped, indent=2, ensure_ascii=False)
        out.write_text(payload, encoding="utf-8")
        print(f"wrote {out} (stamped copy; review before replacing the live file)")
    else:
        print("nothing to stamp — no output written")


if __name__ == "__main__":
    main()
