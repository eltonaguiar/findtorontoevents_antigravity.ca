"""Unit tests: sync_all_picks_to_mysql DB env resolution.

Regression guard for the silent credential bug: .github/workflows/alpha-engine-live.yml
exports DB_HOST/DB_USER/DB_PASS/DB_NAME for the "Full MySQL sync (all sources)"
step, but the script only read AUDIT_DB_* and baked in a literal placeholder
password while the step ran with continue-on-error: true. A wrong password made
pymysql authenticate as the wrong account (or fail 1045) invisibly.

Contract pinned here:
  * DB_* is honoured when AUDIT_DB_* is unset.
  * AUDIT_DB_* wins over DB_* when both are set.
  * No literal password fallback: nothing resolvable -> DbConfigError, message
    names the variables but never a credential value.
"""
import pytest

from sync_all_picks_to_mysql import DbConfigError, resolve_db_config

# Obviously-fake credentials only. Never real secrets in tests.
FAKE_DB_ENV = {
    "DB_HOST": "db.test.invalid",
    "DB_USER": "test_user",
    "DB_PASS": "fake-password-db",
    "DB_NAME": "test_db",
    "DB_PORT": "3307",
}


def test_db_env_is_honored():
    """The workflow exports DB_*; the resolver must use them verbatim."""
    config = resolve_db_config(env=dict(FAKE_DB_ENV), allow_canonical=False)

    assert config["host"] == "db.test.invalid"
    assert config["user"] == "test_user"
    assert config["password"] == "fake-password-db"
    assert config["database"] == "test_db"
    assert config["port"] == 3307


def test_audit_db_env_wins_over_db_env():
    """Explicit AUDIT_DB_* takes precedence, as before, when both are set."""
    env = dict(FAKE_DB_ENV)
    env.update({
        "AUDIT_DB_HOST": "audit.test.invalid",
        "AUDIT_DB_USER": "audit_user",
        "AUDIT_DB_PASS": "fake-password-audit",
        "AUDIT_DB_NAME": "audit_db",
        "AUDIT_DB_PORT": "3308",
    })

    config = resolve_db_config(env=env, allow_canonical=False)

    assert config == {
        "host": "audit.test.invalid",
        "port": 3308,
        "user": "audit_user",
        "password": "fake-password-audit",
        "database": "audit_db",
    }


def test_audit_password_alone_with_db_fields_still_resolves():
    """Mixed env (audit password + DB_* fields) must not degrade to a placeholder."""
    env = dict(FAKE_DB_ENV)
    del env["DB_PASS"]
    env["AUDIT_DB_PASS"] = "fake-password-audit"

    config = resolve_db_config(env=env, allow_canonical=False)

    assert config["password"] == "fake-password-audit"
    assert config["host"] == "db.test.invalid"
    assert config["user"] == "test_user"


def test_missing_password_raises_loudly():
    """No password anywhere -> hard error, not a literal 'stocks' fallback."""
    env = {
        "DB_HOST": "db.test.invalid",
        "DB_USER": "test_user",
        "DB_NAME": "test_db",
    }

    with pytest.raises(DbConfigError) as excinfo:
        resolve_db_config(env=env, allow_canonical=False)

    message = str(excinfo.value)
    assert "DB_PASS" in message and "AUDIT_DB_PASS" in message
    # The old placeholder must never be offered as a default.
    assert "stocks" not in message.lower()


def test_empty_password_is_treated_as_missing():
    """An empty/whitespace DB_PASS must not be passed through as a credential."""
    env = dict(FAKE_DB_ENV)
    env["DB_PASS"] = "   "

    with pytest.raises(DbConfigError):
        resolve_db_config(env=env, allow_canonical=False)


def test_non_secret_defaults_are_safe():
    """host/user/db keep their historical defaults; the password does not."""
    config_env = {"DB_PASS": "fake-password-db"}

    config = resolve_db_config(env=config_env, allow_canonical=False)

    assert config["host"] == "mysql.50webs.com"
    assert config["user"] == "ejaguiar1_stocks"
    assert config["database"] == "ejaguiar1_stocks"
    assert config["port"] == 3306
    assert config["password"] == "fake-password-db"


def test_invalid_port_raises_config_error():
    env = dict(FAKE_DB_ENV)
    env["DB_PORT"] = "not-a-port"

    with pytest.raises(DbConfigError):
        resolve_db_config(env=env, allow_canonical=False)


def test_connect_fails_loudly_without_password(monkeypatch):
    """Integration point: PickSyncer.connect() surfaces DbConfigError, not a 1045."""
    import sys
    import types

    import sync_all_picks_to_mysql as sync_mod

    for name in ("AUDIT_DB_HOST", "AUDIT_DB_USER", "AUDIT_DB_PASS", "AUDIT_DB_NAME",
                 "AUDIT_DB_PORT", "DB_HOST", "DB_USER", "DB_PASS", "DB_NAME"):
        monkeypatch.delenv(name, raising=False)
    # Isolate from any developer-shell canonical creds (e.g. DB_PASS_STOCKS).
    monkeypatch.setattr(sync_mod, "_canonical_db_password", lambda: None)
    # The error must fire before any socket work; a bare stub proves that.
    monkeypatch.setitem(sys.modules, "pymysql", types.ModuleType("pymysql"))

    syncer = sync_mod.PickSyncer(dry_run=False)
    with pytest.raises(DbConfigError):
        syncer.connect()
