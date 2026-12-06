"""Tests for alpha_engine/pick_freshness.py and the pruner's field precedence.

The regression: copy_trader clone picks carry the SOURCE trader's entry time in
`timestamp` (e.g. 2026-03-19) with no `created_at`/`expires_at`. The pruner read
`timestamp`, applied a 48h CRYPTO hold window, and archived all 48 of them on the
next run (commit 635d89feaa28, 2026-12-06 02:56:44Z).
"""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alpha_engine.pick_freshness import (  # noqa: E402
    hold_hours,
    stamp_file,
    stamp_pick,
    stamp_picks,
)
from alpha_engine.prune_active_picks import is_expired  # noqa: E402

NOW = datetime(2026, 12, 6, 3, 0, 0, tzinfo=timezone.utc)


def real_clone_pick():
    """A record copied from the live failure, not invented."""
    return {
        "id": "clone_hl_copy_whale_433roi::RENDERUSDT::2026-03-19_1150",
        "symbol": "RENDERUSDT",
        "source_system": "copy_trader_intel",
        "status": "OPEN",
        "asset_class": "CRYPTO",
        "timestamp": "2026-03-19T11:50:50.918967+00:00",
        "entry_time": "2026-03-19T11:50:50.918967+00:00",
        "entry_date": "2026-03-19",
        "entry_price": "1.653",
    }


class StampingTests(unittest.TestCase):
    def test_stamps_created_and_expiry_without_touching_source_fields(self):
        pick = real_clone_pick()
        self.assertTrue(stamp_pick(pick, now=NOW))

        self.assertEqual(pick["created_at"], NOW.isoformat())
        self.assertEqual(pick["source_timestamp"], "2026-03-19T11:50:50.918967+00:00")
        # Provenance is preserved: the signal's own history must not be rewritten.
        self.assertEqual(pick["timestamp"], "2026-03-19T11:50:50.918967+00:00")
        self.assertEqual(pick["entry_time"], "2026-03-19T11:50:50.918967+00:00")
        self.assertEqual(pick["entry_date"], "2026-03-19")

    def test_expiry_uses_the_asset_class_window(self):
        pick = real_clone_pick()
        stamp_pick(pick, now=NOW)
        expires = datetime.fromisoformat(pick["expires_at"])
        self.assertEqual(expires, NOW + timedelta(hours=hold_hours("CRYPTO")))
        self.assertEqual(hold_hours("CRYPTO"), 48)

    def test_stamping_is_idempotent(self):
        pick = real_clone_pick()
        self.assertTrue(stamp_pick(pick, now=NOW))
        created = pick["created_at"]
        expires = pick["expires_at"]
        self.assertFalse(stamp_pick(pick, now=NOW + timedelta(hours=5)))
        self.assertEqual(pick["created_at"], created)
        self.assertEqual(pick["expires_at"], expires)

    def test_existing_created_at_is_respected(self):
        pick = real_clone_pick()
        pick["created_at"] = "2026-12-01T00:00:00+00:00"
        stamp_pick(pick, now=NOW)
        self.assertEqual(pick["created_at"], "2026-12-01T00:00:00+00:00")
        self.assertEqual(
            datetime.fromisoformat(pick["expires_at"]),
            datetime(2026, 12, 1, tzinfo=timezone.utc)
            + timedelta(hours=hold_hours("CRYPTO")),
        )

    def test_unknown_asset_class_falls_back_to_default(self):
        pick = real_clone_pick()
        pick.pop("asset_class")
        stamp_pick(pick, now=NOW)
        expires = datetime.fromisoformat(pick["expires_at"])
        self.assertEqual(expires, NOW + timedelta(hours=hold_hours("NOPE")))

    def test_non_dict_is_ignored(self):
        self.assertFalse(stamp_pick(None))
        self.assertFalse(stamp_pick("not a pick"))

    def test_batch_counts(self):
        picks = [real_clone_pick(), real_clone_pick(), "junk"]
        total, changed = stamp_picks(picks, now=NOW)
        self.assertEqual(total, 3)
        self.assertEqual(changed, 2)

    def test_stamp_file_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "picks.json"
            path.write_text(json.dumps([real_clone_pick()]), encoding="utf-8")
            total, changed = stamp_file(path, now=NOW)
            self.assertEqual((total, changed), (1, 1))
            written = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("created_at", written[0])
            self.assertIn("expires_at", written[0])

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "picks.json"
            original = json.dumps([real_clone_pick()])
            path.write_text(original, encoding="utf-8")
            total, changed = stamp_file(path, now=NOW, dry_run=True)
            self.assertEqual((total, changed), (1, 1))
            self.assertEqual(path.read_text(encoding="utf-8"), original)


class PrunerPrecedenceTests(unittest.TestCase):
    def test_the_real_failure_before_and_after_stamping(self):
        pick = real_clone_pick()
        # Before: the pruner treats the source entry time as the pick's age.
        self.assertTrue(is_expired(pick, NOW))
        # After: it is a brand-new pick.
        stamp_pick(pick, now=NOW)
        self.assertFalse(is_expired(pick, NOW))

    def test_created_at_wins_over_a_stale_timestamp(self):
        pick = real_clone_pick()
        pick["created_at"] = NOW.isoformat()
        self.assertFalse(is_expired(pick, NOW))

    def test_old_created_at_still_expires(self):
        pick = real_clone_pick()
        pick["created_at"] = (NOW - timedelta(days=30)).isoformat()
        self.assertTrue(is_expired(pick, NOW))

    def test_explicit_expires_at_still_wins(self):
        pick = real_clone_pick()
        pick["created_at"] = NOW.isoformat()
        pick["expires_at"] = (NOW - timedelta(minutes=1)).isoformat()
        self.assertTrue(is_expired(pick, NOW))

    def test_undated_pick_is_never_expired(self):
        pick = {"symbol": "X", "asset_class": "CRYPTO"}
        self.assertFalse(is_expired(pick, NOW))


if __name__ == "__main__":
    unittest.main(verbosity=2)
