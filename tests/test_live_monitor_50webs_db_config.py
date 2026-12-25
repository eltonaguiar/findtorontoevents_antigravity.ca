"""Guard the 50webs db_config.php credential resolution in torontoevent-deploy-live-monitor.yml.

Why this exists
-----------------
Run 51720931777 (2026-12-25, Home-149) failed in "Deploy live-monitor/api/ to
findtorontoevents.ca (50webs)" with::

    Traceback (most recent call last):
      File "<stdin>", line 2, in <module>
    json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)

The step read ONLY ``secrets.DB_PASSWORDS_JSON`` and called ``json.loads`` on it.
That secret is not among the repository's secrets, so the env value is the empty
string and the step died before writing anything. The 50webs credential sources
that DO exist are the ones the other 50webs deploys use: the
``FINDTORONTOEVENTS_DB_CREDENTIALS`` map ``{db: [user, password]}``
(``db-sync-to-mirror.yml``, ``db-sync-bidirectional.yml``, ``deploy-fc-api-hotfix.yml``)
and the per-database secrets ``DB_PASS_STOCKS`` / ``SPORTS_DB_PASS``.

These tests execute the workflow's own embedded python block (not a paraphrase of
it) against dummy credentials, so a later edit that goes back to a single optional
secret fails here instead of in a red deploy run.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "torontoevent-deploy-live-monitor.yml"
STEP_NAME = "Deploy live-monitor/api/ to findtorontoevents.ca (50webs)"


def _doc():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _step():
    for job in _doc()["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == STEP_NAME:
                return step
    raise AssertionError(f"{STEP_NAME!r} is missing from {WORKFLOW.name}")


def _build_block() -> str:
    step = _step()
    run = step["run"]
    m = re.search(r"python3 - <<'PYEOF'\n(.*?)\n[ \t]*PYEOF", run, re.S)
    assert m, "the 50webs step no longer runs a <<'PYEOF' python block"
    return textwrap.dedent(m.group(1))


def _run_build(tmp_path: Path, extra_env: dict[str, str]):
    """Run the workflow's block in an isolated dir; returns (rc, stdout, config or None)."""
    (tmp_path / "live-monitor" / "api").mkdir(parents=True, exist_ok=True)
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "PYTHONIOENCODING": "utf-8",
    }
    env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, "-"],
        input=_build_block(),
        text=True,
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        timeout=60,
    )
    cfg = tmp_path / "live-monitor" / "api" / "db_config.php"
    return proc.returncode, proc.stdout + proc.stderr, (cfg.read_text(encoding="utf-8") if cfg.exists() else None)


def test_step_reads_the_existing_50webs_credential_secrets():
    env = _step().get("env") or {}
    assert env.get("DB_CREDENTIALS_JSON") == "${{ secrets.FINDTORONTOEVENTS_DB_CREDENTIALS }}"
    assert "secrets.DB_PASS_STOCKS" in env.get("DB_PASS_STOCKS", "")
    assert env.get("SPORTS_DB_PASS") == "${{ secrets.SPORTS_DB_PASS }}"


def test_never_json_loads_db_passwords_json_unconditionally():
    """The exact defect: json.loads(os.environ['DB_PASSWORDS_JSON']) with an empty secret."""
    run = _step()["run"]
    assert "json.loads(os.environ['DB_PASSWORDS_JSON'])" not in run


def test_credentials_come_from_the_50webs_map(tmp_path):
    creds = json.dumps({
        "ejaguiar1_stocks": ["ejaguiar1_stocks", "dummy-stocks-from-map"],
        "ejaguiar1_sportsbet": ["ejaguiar1_sportsbet", "dummy-sports-from-map"],
    })
    rc, out, cfg = _run_build(tmp_path, {"DB_CREDENTIALS_JSON": creds})
    assert rc == 0, out
    assert cfg is not None, out
    assert "$password   = 'dummy-stocks-from-map';" in cfg
    assert "$sports_password   = 'dummy-sports-from-map';" in cfg


def test_credentials_fall_back_to_per_database_secrets(tmp_path):
    rc, out, cfg = _run_build(
        tmp_path, {"DB_PASS_STOCKS": "dummy-stocks-secret", "SPORTS_DB_PASS": "dummy-sports-secret"}
    )
    assert rc == 0, out
    assert cfg is not None, out
    assert "$password   = 'dummy-stocks-secret';" in cfg
    assert "$sports_password   = 'dummy-sports-secret';" in cfg


def test_legacy_flat_json_still_works(tmp_path):
    rc, out, cfg = _run_build(
        tmp_path, {"DB_PASSWORDS_JSON": json.dumps({"stocks": "flat-s", "sportsbet": "flat-b"})}
    )
    assert rc == 0, out
    assert cfg is not None and "$password   = 'flat-s';" in cfg
    assert "$sports_password   = 'flat-b';" in cfg


def test_malformed_db_passwords_json_falls_back_with_a_warning(tmp_path):
    rc, out, cfg = _run_build(
        tmp_path,
        {"DB_PASSWORDS_JSON": "{not json", "DB_PASS_STOCKS": "s1", "SPORTS_DB_PASS": "s2"},
    )
    assert rc == 0, out
    assert "not valid JSON" in out
    assert cfg is not None and "$password   = 's1';" in cfg


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"DB_CREDENTIALS_JSON": json.dumps({"ejaguiar1_stocks": ["ejaguiar1_stocks", "only-stocks"]})},
        {"DB_PASS_STOCKS": "only-stocks"},
    ],
)
def test_missing_credentials_fail_loud_and_write_nothing(tmp_path, env):
    rc, out, cfg = _run_build(tmp_path, env)
    assert rc != 0, out
    assert "::error title=50webs " in out, out
    assert "Traceback" not in out and "JSONDecodeError" not in out, out
    assert cfg is None, "an unusable db_config.php must never be written"


def test_password_quotes_are_escaped_for_php_single_quotes(tmp_path):
    rc, out, cfg = _run_build(
        tmp_path, {"DB_PASS_STOCKS": "p'w\\x", "SPORTS_DB_PASS": "sports"}
    )
    assert rc == 0, out
    assert cfg is not None
    assert "$password   = 'p\\'w\\\\x';" in cfg
