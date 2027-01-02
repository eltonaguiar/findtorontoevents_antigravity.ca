import json, sys, tempfile, unittest
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from alpha_engine.active_picks_store import merge_write, infer_owner
from alpha_engine.feed_hygiene import sanitize_active_picks
# --- audit3 denylist isolation (2026-11-19 pattern, same as
# tests/test_feed_hygiene_additional_fixes.py) ---------------------------------
# These tests exercise owner selection on synthetic CRYPTO fixtures. When the
# live audit3 ledger marks CRYPTO a KILL class, the class gate rejects the
# fixtures before the rule under test is reached. The denylist has its own
# tests in tests/test_audit3_enforcement.py; disable it here and restore the
# environment when the module finishes.
import os as _os


def setUpModule():
    _os.environ["AUDIT3_DENYLIST_DISABLED"] = "1"


def tearDownModule():
    _os.environ.pop("AUDIT3_DENYLIST_DISABLED", None)



def ct_pick(i): return {'symbol': 'AAA%d' % i, 'strategy': 'copy_test_%d' % i,
    'source_system': 'copy_trader_intel', 'direction': 'LONG', 'entry_price': 101.0 + i,
    'timestamp': '2026-12-24T18:00:00Z', 'status': 'OPEN', 'confidence': 0.7}

def foreign_pick(): return {'symbol': 'ZZZ', 'strategy': 'other_prod',
    'source_system': 'alpha_engine_live', 'direction': 'LONG', 'entry_price': 50.0,
    'timestamp': '2026-12-24T18:00:00Z', 'status': 'OPEN'}

class T(unittest.TestCase):
    def test_owner_selection_keeps_ct_rows_after_copying(self):
        ct_all = [ct_pick(i) for i in range(5)]
        ae_picks = [foreign_pick()] + list(ct_all)
        ae_picks = sanitize_active_picks(ae_picks, 'alpha_engine_merge_gate')
        allowed = {id(p) for p in ae_picks}
        old_style = [p for p in ct_all if id(p) in allowed]
        self.assertEqual(len(old_style), 0, 'premise: id() filter drops copies')
        kept = [p for p in ct_all if infer_owner(p) == 'copy_trader_intel']
        self.assertEqual(len(kept), 5, 'owner selection must keep all CT rows')
        self.assertEqual(len(ae_picks), 6, 'sanitized book keeps foreign + CT rows')

    def test_merge_write_preserves_ct_slice_with_owner_selected_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'active_picks.json'
            path.write_text(json.dumps([foreign_pick()]), encoding='utf-8')
            incoming = [ct_pick(i) for i in range(5)]
            selected = [p for p in incoming if infer_owner(p) == 'copy_trader_intel']
            stats = merge_write(owner='copy_trader_intel', incoming=selected,
                                path=path, prune_expired=False)
            rows = json.loads(path.read_text())
            ct = [r for r in rows if r.get('source_system') == 'copy_trader_intel']
            self.assertGreaterEqual(len(ct), 1, 'CT slice must not be empty')
            self.assertEqual(stats['foreign_preserved'], 1)

# Also cover the module-level runner below when the file is run directly.
_os.environ["AUDIT3_DENYLIST_DISABLED"] = "1"
suite = unittest.TestLoader().loadTestsFromTestCase(T)
unittest.TextTestRunner(verbosity=2).run(suite)