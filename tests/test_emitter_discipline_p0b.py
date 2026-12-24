"""P0-B emitter discipline — is_emission_allowed kill list."""
from alpha_engine.emitter_discipline import is_emission_allowed


def test_hard_kill_futures_momentum():
    ok, reason = is_emission_allowed("futures_momentum", "")
    assert ok is False
    assert "HARD_KILL" in reason


def test_hard_kill_fear_greed():
    ok, _ = is_emission_allowed("st_fear_greed_contrarian", "")
    assert ok is False


def test_allowed_luxalgo_short():
    ok, reason = is_emission_allowed("luxalgo_confluence", "june2026_research")
    assert ok is True
    assert reason == "allowed"


def test_blocked_source_covers_every_spelling():
    """`quan_engine/audit_push.py:35` emits `source_system="QuanEngine"` while
    BLOCKED_SOURCE_SYSTEMS keys `quan_engine`. An exact-match lookup let the
    live spelling through the kill gate and banned only the dormant one."""
    for spelling in ("QuanEngine", "quan_engine", "QUAN_ENGINE", "quan-engine"):
        ok, reason = is_emission_allowed("", spelling)
        assert ok is False, spelling
        assert "BLOCKED_SOURCE_SYSTEMS" in reason


def test_strategy_spelling_folds_too():
    ok, reason = is_emission_allowed("Quan_Engine_Scalp", "")
    assert ok is False
    assert "HARD_KILL" in reason


def test_distinct_names_stay_distinct():
    """Folding must not block a source that only resembles a banned one."""
    ok, _ = is_emission_allowed("", "quan_engine_scalp")
    assert ok is False  # it is a HARD_KILL strategy name, matched as source
    ok, reason = is_emission_allowed("", "quan_engine_v2")
    assert ok is True
    assert reason == "allowed"
