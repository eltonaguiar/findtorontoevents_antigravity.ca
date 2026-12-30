"""Crypto Signal Engine — Audit Trail Push (SQLite + MySQL dual-write)."""
import json, logging, os, sys

log = logging.getLogger("signal_engine.audit_push")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

SOURCE = "SignalEngine"
DATA = os.path.join(os.path.dirname(__file__), "data", "active_picks.json")


def load_picks():
    if not os.path.exists(DATA):
        return []
    with open(DATA) as f:
        data = json.load(f)
    if isinstance(data, list):
        return data
    return data.get("picks", data.get("active_picks", []))


def _iso_timestamp(raw) -> str:
    """Normalize the engine's "YYYY-MM-DD HH:MM:SS UTC" stamp to ISO 8601.

    audit_trail.recorder.compute_dedup_hash parses with datetime.fromisoformat
    (Z -> +00:00 only), so a trailing " UTC" fails and the hash rounds to epoch 0
    - every SignalEngine pick would share one symbol|direction|entry_price|0
    hash and collide on at_raw_picks' UNIQUE dedup_hash.
    """
    s = str(raw or "").strip()
    if not s:
        return ""
    for suffix, offset in ((" UTC", "+00:00"), (" EST", "-05:00"), (" EDT", "-04:00")):
        if s.endswith(suffix):
            return s[: -len(suffix)].replace(" ", "T", 1) + offset
    return s


def normalize(p):
    # 2026-12-30: the engine (risk_engine.evaluate_pick) writes entry/tp/sl and
    # opened_at/opened_utc, not entry_price/take_profit/stop_loss/timestamp - so
    # every pick was rejected as "entry_price must be > 0, got 0.0" and the
    # audit push recorded 0/2 on every run (52841042499: "SignalEngine: 0/2
    # picks pushed to audit trail", swallowed by `|| echo ... non-fatal`).
    return {
        "symbol": p.get("symbol", ""),
        "direction": p.get("direction", p.get("signal_type", "BUY")),
        "entry_price": p.get("entry_price", p.get("entry", 0)),
        "take_profit": p.get("take_profit", p.get("tp_price", p.get("tp", 0))),
        "stop_loss": p.get("stop_loss", p.get("sl_price", p.get("sl", 0))),
        "confidence": p.get("confidence", p.get("ml_score", 0.5)),
        "strategy": p.get("strategy", "signal_engine"),
        "timestamp": _iso_timestamp(
            p.get("timestamp") or p.get("generated_at")
            or p.get("opened_utc") or p.get("opened_at") or ""
        ),
    }


def main():
    try:
        from audit_trail import start_run, finish_run, record_raw_pick, record_event
    except ImportError as e:
        log.error("audit_trail not available: %s", e)
        return

    picks = load_picks()
    if not picks:
        log.info("No Signal Engine picks to push")
        return

    run_id = start_run(regime_data={"source": SOURCE})
    ok = 0
    for p in picks:
        if record_raw_pick(SOURCE, normalize(p), run_id):
            ok += 1

    finish_run(run_id, consensus_count=ok, systems_loaded=1, raw_count=len(picks))
    record_event("SIGNAL_ENGINE_AUDIT_PUSH", run_id=run_id,
                 payload={"recorded": ok, "total": len(picks)}, origin=SOURCE)

    try:
        from audit_trail.db import get_connection, close as audit_close
        get_connection().execute("PRAGMA wal_checkpoint(TRUNCATE)")
        audit_close()
    except Exception:
        pass

    log.info("SignalEngine: %d/%d picks pushed to audit trail", ok, len(picks))


if __name__ == "__main__":
    main()
