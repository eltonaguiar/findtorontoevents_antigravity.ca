#!/usr/bin/env python3
"""Read-only, local option snapshot diagnostics; not a refresh or trading gate."""

import argparse
import json
import math
from datetime import date, datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRECTORY = ROOT / "docs" / "strategy_hub" / "option-chain" / "intraday"
COUNT_KEYS = (
    "real_files", "synthetic_files", "real_rows", "synthetic_rows",
    "valid_quote_oi_rows", "expired_rows", "usable_rows", "real_usable_rows",
)


def aware_datetime(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed
    except (ValueError, OverflowError):
        return None


def positive_number(value):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value) and value > 0)


def inspect_snapshot(data, now, max_age_hours):
    if not isinstance(data, dict):
        raise ValueError("snapshot must be a JSON object")
    if not isinstance(data.get("symbol"), str) or not data["symbol"].strip():
        raise ValueError("missing or invalid symbol")
    try:
        expiry = date.fromisoformat(data["expiry"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("missing or invalid expiry date") from None
    rows = []
    for side in ("calls", "puts"):
        if not isinstance(data.get(side), list):
            raise ValueError(f"{side} must be an array")
        if not all(isinstance(row, dict) for row in data[side]):
            raise ValueError(f"{side} contains a non-object row")
        rows.extend(data[side])

    note = data.get("note", "")
    synthetic = data.get("synthetic") is True or (
        isinstance(note, str) and "synthetic" in note.lower()
    )
    valid = sum(
        positive_number(row.get("bid")) and positive_number(row.get("ask"))
        and positive_number(row.get("openInterest"))
        and row["bid"] <= row["ask"] for row in rows
    )
    expired = expiry < now.astimezone(timezone.utc).date()
    usable = 0 if expired else valid
    raw = data.get("source_as_of")
    if not isinstance(raw, str):
        raw = None
    source_time = aware_datetime(raw)
    age = (now - source_time).total_seconds() / 3600 if source_time else None
    if age is not None and age < 0:
        source_time, age = None, None
    if source_time is None:
        state = "UNKNOWN"
    elif age > max_age_hours:
        state = "STALE"
    elif usable == 0:
        state = "CURRENT_EMPTY"
    else:
        state = "CURRENT_NONEMPTY"
    return {
        "symbol": data["symbol"], "classification": "synthetic" if synthetic else "real",
        "state": state, "source_timestamp_raw": raw,
        "source_timezone": str(source_time.tzinfo) if source_time else None,
        "source_age_hours": age, "expiry": expiry.isoformat(),
        "counts": {
            "real_files": int(not synthetic), "synthetic_files": int(synthetic),
            "real_rows": len(rows) if not synthetic else 0,
            "synthetic_rows": len(rows) if synthetic else 0,
            "valid_quote_oi_rows": valid, "expired_rows": len(rows) if expired else 0,
            "usable_rows": usable, "real_usable_rows": usable if not synthetic else 0,
        },
        "error": None,
    }


def check_directory(directory, now, max_age_hours, expected=()):
    report = {
        "source": "local_options_snapshots", "state": "FAILED",
        "checked_at_utc": now.astimezone(timezone.utc).isoformat(),
        "directory": str(directory), "max_age_hours": max_age_hours,
        "counts": dict.fromkeys(COUNT_KEYS, 0), "files": [], "error": None,
        "scope": "Snapshot diagnostics only; not history depth, trading readiness, or trading edge.",
    }
    try:
        if not directory.is_dir():
            raise OSError("directory missing, unreadable, or not a directory")
        paths = sorted(p for p in directory.iterdir() if p.suffix.lower() == ".json")
    except OSError as exc:
        report["error"] = str(exc)
        return report
    names = {path.name for path in paths}
    for name in expected:
        if not isinstance(name, str) or Path(name).name != name or not name.endswith(".json"):
            report["error"] = "expected names must be plain .json filenames"
            return report
        if name not in names:
            report["files"].append({
                "file": name, "state": "FAILED", "classification": "unknown",
                "error": "expected file missing",
            })
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            item = inspect_snapshot(data, now, max_age_hours)
            for key, value in item["counts"].items():
                report["counts"][key] += value
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError, OverflowError) as exc:
            item = {"state": "FAILED", "classification": "unknown", "error": str(exc)}
        report["files"].append({"file": path.name, **item})
    report["files"].sort(key=lambda item: item["file"])
    real_states = [f["state"] for f in report["files"] if f["classification"] == "real"]
    if any(f["state"] == "FAILED" for f in report["files"]):
        report["state"] = "FAILED"
    elif not real_states:
        report["state"] = "UNKNOWN"
    else:
        report["state"] = next(
            state for state in ("UNKNOWN", "STALE", "CURRENT_EMPTY", "CURRENT_NONEMPTY")
            if state in real_states
        )
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY,
                        help="snapshot directory (default: repository docs/strategy_hub/option-chain/intraday)")
    parser.add_argument("--as-of", help="evaluation time, ISO 8601 with timezone (default: current UTC)")
    parser.add_argument("--expect", action="append", default=[], metavar="FILE.json",
                        help="require a named snapshot (repeatable)")
    parser.add_argument("--max-age-hours", type=float, default=24,
                        help="maximum source age in hours (default: 24; select appropriate source cadence)")
    args = parser.parse_args(argv)
    now = aware_datetime(args.as_of) if args.as_of is not None else datetime.now(timezone.utc)
    if now is None or not math.isfinite(args.max_age_hours) or args.max_age_hours <= 0:
        report = {"state": "FAILED", "error": "--as-of must include a timezone and --max-age-hours must be finite and positive"}
    else:
        report = check_directory(args.directory, now, args.max_age_hours, args.expect)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["state"] == "CURRENT_NONEMPTY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
