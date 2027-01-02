"""audit_push.py must not report success when nothing reached the audit trail.

Measured 2027-01-02 on deploy-riseoftheclaw run 53259127395: the log read
`KIMI: 0/18 picks pushed to audit trail` and the step still exited 0, so the
workflow guard never fired and the job stayed green while every MySQL write
was refused.
"""
import importlib.util
import json
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "KIMI_RISEOFTHECLAW" / "audit_push.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("kimi_audit_push", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_audit_trail(recorded):
    """Minimal stand-in for the audit_trail package; recorded(pick) decides the write."""
    mod = types.ModuleType("audit_trail")
    mod.start_run = lambda **kw: "run-1"
    mod.finish_run = lambda *a, **kw: None
    mod.record_event = lambda *a, **kw: None
    mod.record_raw_pick = lambda source, pick, run_id: recorded(pick)
    return mod


def _write_picks(tmp_path, n=2):
    picks = [{"symbol": f"AAA{i}-USD", "signal": "BUY", "entryPrice": 100 + i,
              "take_profit": 110, "stop_loss": 95} for i in range(n)]
    path = tmp_path / "live_signals_now.json"
    path.write_text(json.dumps({"crypto_signals": picks}))
    return str(path)


def test_exits_nonzero_when_no_pick_reaches_the_audit_trail(tmp_path, monkeypatch):
    mod = _load_module()
    monkeypatch.setattr(mod, "DATA", _write_picks(tmp_path))
    monkeypatch.setitem(sys.modules, "audit_trail", _fake_audit_trail(lambda pick: False))
    assert mod.main() == 1


def test_exits_zero_when_every_pick_is_recorded(tmp_path, monkeypatch):
    mod = _load_module()
    monkeypatch.setattr(mod, "DATA", _write_picks(tmp_path))
    monkeypatch.setitem(sys.modules, "audit_trail", _fake_audit_trail(lambda pick: True))
    assert mod.main() == 0
