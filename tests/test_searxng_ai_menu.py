import json
import os
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AI_MENU = ROOT / "tools" / "ai_menu.sh"
if not AI_MENU.is_file():
    # Flat backup layout (github.com/eltonaguiar/AI_MENU keeps ai_menu.sh at root).
    AI_MENU = ROOT / "ai_menu.sh"
SEARCH = ROOT / "tools" / "searxng_search.py"


def _fake_docker(tmp_path, responder):
    """Create a fake `docker` that logs argv and prints responder(url)."""
    log_path = tmp_path / "docker-calls.jsonl"
    script = tmp_path / "docker"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "args = sys.argv[1:]\n"
        "url = next((a for a in args if a.startswith('http')), '')\n"
        "with open(os.environ['SEARX_TEST_LOG'], 'a', encoding='utf-8') as f:\n"
        "    f.write(json.dumps({'args': args, 'url': url}) + '\\n')\n"
        "print(responder(url))\n",
        encoding="utf-8",
    )
    # Write the responder body inline through a python prelude instead of exec.
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "args = sys.argv[1:]\n"
        "url = next((a for a in args if a.startswith('http')), '')\n"
        "with open(os.environ['SEARX_TEST_LOG'], 'a', encoding='utf-8') as f:\n"
        "    f.write(json.dumps({'args': args, 'url': url}) + '\\n')\n"
        + responder
        + "\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{tmp_path}:{env.get('PATH', '')}"
    env["SEARX_TEST_LOG"] = str(log_path)
    return env, log_path


def _calls(log_path):
    if not log_path.exists():
        return []
    return [json.loads(line) for line in log_path.read_text().splitlines()]


def _body(results):
    payload = {
        "query": "q",
        "results": results,
        "unresponsive_engines": [["duckduckgo", "CAPTCHA"]],
    }
    return f"print({json.dumps(json.dumps(payload))})"


def test_search_prints_results_and_uses_docker_exec(tmp_path):
    env, log_path = _fake_docker(
        tmp_path,
        _body([
            {"title": "Python", "url": "https://python.org", "content": "Fast language"},
            {"title": "Docs", "url": "https://docs.python.org", "content": "Docs here"},
        ]),
    )
    result = subprocess.run(
        ["python3", str(SEARCH), "--n", "1", "python lang"],
        capture_output=True, text=True, env=env, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    assert "Q: python lang | 2 results" in result.stdout
    assert "Python" in result.stdout
    assert "https://python.org" in result.stdout
    assert "Docs" not in result.stdout  # --n 1 limits output
    call = _calls(log_path)[0]
    assert call["args"][:2] == ["exec", "openmausbot-computer-4b5f63aa5fe3d2cc"]
    assert "engines=brave%2Cbing" in call["url"]
    assert "format=json" in call["url"]


def test_json_flag_prints_raw_payload(tmp_path):
    env, _ = _fake_docker(
        tmp_path,
        _body([{"title": "T", "url": "https://e.com", "content": "C"}]),
    )
    result = subprocess.run(
        ["python3", str(SEARCH), "--json", "hello"],
        capture_output=True, text=True, env=env, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["results"][0]["title"] == "T"


def test_zero_results_retries_without_engine_filter(tmp_path):
    responder = (
        "if 'engines=' in url:\n"
        "    print(" + json.dumps(json.dumps({"results": [], "unresponsive_engines": [["brave", "too many requests"]]})) + ")\n"
        "else:\n"
        "    print(" + json.dumps(json.dumps({"results": [{"title": "Fallback", "url": "https://fb.com", "content": "ok"}]})) + ")\n"
    )
    env, log_path = _fake_docker(tmp_path, responder)
    result = subprocess.run(
        ["python3", str(SEARCH), "fallback me"],
        capture_output=True, text=True, env=env, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    assert "Fallback" in result.stdout
    calls = _calls(log_path)
    assert len(calls) == 2
    assert "engines=" in calls[0]["url"]
    assert "engines=" not in calls[1]["url"]


def test_missing_query_prints_usage_and_fails(tmp_path):
    env, _ = _fake_docker(tmp_path, _body([]))
    result = subprocess.run(
        ["python3", str(SEARCH)], capture_output=True, text=True, env=env, timeout=20,
    )
    assert result.returncode == 1
    assert "Usage:" in result.stdout


def test_no_docker_and_no_ssh_reports_unavailable(tmp_path):
    env = os.environ.copy()
    env["PATH"] = str(tmp_path)  # no docker, no ssh
    env.pop("SEARXNG_SSH", None)
    result = subprocess.run(
        [sys.executable, str(SEARCH), "anything"],
        capture_output=True, text=True, env=env, timeout=20,
    )
    assert result.returncode == 2
    assert "SEARXNG unavailable" in result.stderr


def test_ai_menu_list_shows_searxng_entry(tmp_path):
    result = subprocess.run(
        ["bash", str(AI_MENU), "--list"],
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    lines = [ln for ln in result.stdout.splitlines() if "searxng" in ln]
    assert len(lines) == 1
    assert "available" in lines[0]
    assert "tools/searxng_search.py" in lines[0]


def test_ai_menu_launches_searxng_by_key(tmp_path):
    env, log_path = _fake_docker(
        tmp_path,
        _body([{"title": "Key Launch", "url": "https://k.com", "content": "x"}]),
    )
    result = subprocess.run(
        ["bash", str(AI_MENU), "searxng", "hello"],
        capture_output=True, text=True, env=env, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    assert "Key Launch" in result.stdout
    assert _calls(log_path), "menu did not run the search helper"
