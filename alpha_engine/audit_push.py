"""Alpha Engine -- Audit Trail Push (SQLite + MySQL dual-write)."""
import json, logging, os, sys

log = logging.getLogger("alpha.audit_push")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

SOURCE = "AlphaEngine"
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
    """Normalize a pick stamp to ISO 8601.

    audit_trail.recorder.compute_dedup_hash parses with datetime.fromisoformat
    (Z -> +00:00 only), so a trailing " UTC" fails and the hash rounds to epoch 0
    - every pick of that symbol|direction|entry_price would share one hash and
    collide on at_raw_picks' UNIQUE dedup_hash.
    """
    s = str(raw or "").strip()
    if not s:
        return ""
    for suffix, offset in ((" UTC", "+00:00"), (" EST", "-05:00"), (" EDT", "-04:00")):
        if s.endswith(suffix):
            return s[: -len(suffix)].replace(" ", "T", 1) + offset
    return s


def normalize(p):
    return {
        "symbol": p.get("symbol", ""),
        "direction": p.get("direction", p.get("signal_type", "BUY")),
        "entry_price": p.get("entry_price", 0),
        "take_profit": p.get("take_profit", p.get("tp_price", 0)),
        "stop_loss": p.get("stop_loss", p.get("sl_price", 0)),
        "confidence": p.get("confidence", p.get("ml_score", 0.5)),
        "strategy": p.get("strategy", p.get("id", "alpha_engine")),
        # 2026-12-30: some integrations stamp only emitted_at (crypto_funding_carry_winner)
        # or entry_time/created_at (prediction_market_consensus); an empty stamp hashes
        # to epoch 0 and collides on at_raw_picks' UNIQUE dedup_hash under INSERT IGNORE.
        "timestamp": _iso_timestamp(
            p.get("timestamp") or p.get("signal_time") or p.get("emitted_at")
            or p.get("entry_time") or p.get("created_at") or ""
        ),
    }


def main():
    try:
        from audit_trail import start_run, finish_run, record_raw_pick, record_event
    except ImportError as e:
        log.error("audit_trail not available: %s", e)
        return

    picks = [p for p in load_picks() if p.get("status", "").upper() != "CLOSED"]
    if not picks:
        log.info("No Alpha Engine picks to push")
        return

    run_id = start_run(regime_data={"source": SOURCE})
    ok = 0
    for p in picks:
        if record_raw_pick(SOURCE, normalize(p), run_id):
            ok += 1

    finish_run(run_id, consensus_count=ok, systems_loaded=1, raw_count=len(picks))
    record_event("ALPHA_AUDIT_PUSH", run_id=run_id,
                 payload={"recorded": ok, "total": len(picks)}, origin=SOURCE)

    try:
        from audit_trail.db import get_connection, close as audit_close
        get_connection().execute("PRAGMA wal_checkpoint(TRUNCATE)")
        audit_close()
    except Exception:
        pass

    log.info("AlphaEngine: %d/%d picks pushed to audit trail", ok, len(picks))


if __name__ == "__main__":
    main()
