"""sports_edge_finder must resolve the sportsbet password like its sibling does.

Issue #1917: the module only read SPORTS_DB_PASSWORD, which no workflow exports, so it
fell through to the legacy hardcoded password and every scan logged
1045 ... 'ejaguiar1_sportsbet'@'<runner-ip>' while the job stayed green.
"""
from __future__ import annotations

import importlib

import pytest

from alpha_engine import sports_edge_finder


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("SPORTS_DB_PASSWORD", raising=False)
    monkeypatch.delenv("DB_PASSWORDS_JSON", raising=False)


def test_dedicated_env_var_wins(monkeypatch):
    monkeypatch.setenv("SPORTS_DB_PASSWORD", "from-env")
    monkeypatch.setenv("DB_PASSWORDS_JSON", '{"sportsbet": "from-json"}')
    assert sports_edge_finder._resolve_sports_db_password() == "from-env"


def test_consolidated_json_is_used_when_the_env_var_is_absent(monkeypatch):
    monkeypatch.setenv("DB_PASSWORDS_JSON", '{"sportsbet": "from-json", "stocks": "x"}')
    assert sports_edge_finder._resolve_sports_db_password() == "from-json"


def test_legacy_default_when_nothing_is_configured():
    assert sports_edge_finder._resolve_sports_db_password() == "eltonsportsbets"


def test_malformed_json_falls_back_instead_of_raising(monkeypatch):
    monkeypatch.setenv("DB_PASSWORDS_JSON", "{not json")
    assert sports_edge_finder._resolve_sports_db_password() == "eltonsportsbets"


def test_json_without_a_sportsbet_key_falls_back(monkeypatch):
    monkeypatch.setenv("DB_PASSWORDS_JSON", '{"stocks": "x"}')
    assert sports_edge_finder._resolve_sports_db_password() == "eltonsportsbets"


def test_db_defaults_uses_the_resolver(monkeypatch):
    monkeypatch.setenv("DB_PASSWORDS_JSON", '{"sportsbet": "reload-me"}')
    reloaded = importlib.reload(sports_edge_finder)
    try:
        assert reloaded.DB_DEFAULTS["password"] == "reload-me"
        assert reloaded.DB_DEFAULTS["user"] == "ejaguiar1_sportsbet"
    finally:
        monkeypatch.delenv("DB_PASSWORDS_JSON", raising=False)
        importlib.reload(sports_edge_finder)
