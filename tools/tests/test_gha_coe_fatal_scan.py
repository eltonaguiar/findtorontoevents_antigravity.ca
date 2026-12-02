"""Tests for tools/gha_coe_fatal_scan.py.

The scanner exists to find scripts that die silently behind `continue-on-error`.
Its failure mode is crying wolf, so every rule that suppresses a false positive
is pinned here: env writes, `del os.environ[...]`, a normal `sys.exit(0)`, and a
script whose absence the workflow already guards.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import gha_coe_fatal_scan as scan  # noqa: E402


def test_env_write_is_not_a_missing_credential(tmp_path):
    path = tmp_path / "writes_env.py"
    path.write_text(
        "import os\n"
        "os.environ['FEATURE_FLAG'] = '1'\n"
        "print(open('reports/out.json', 'w'))\n"
    )
    result = scan.classify(str(path))
    assert "no_default_env" not in " ".join(result["signals"])
    assert result["class"] != "FATAL_WHILE_GREEN"


def test_del_env_is_not_a_missing_credential(tmp_path):
    path = tmp_path / "dels_env.py"
    path.write_text(
        "import os\n"
        "if 'FLAG' in os.environ:\n"
        "    del os.environ['FLAG']\n"
        "open('reports/out.json', 'w').close()\n"
    )
    result = scan.classify(str(path))
    assert "no_default_env" not in " ".join(result["signals"])


def test_env_read_without_default_is_flagged(tmp_path):
    path = tmp_path / "reads_env.py"
    path.write_text(
        "import os\n"
        "key = os.environ['DB_PASS']\n"
        "open('reports/out.json', 'w').close()\n"
    )
    result = scan.classify(str(path))
    assert result["class"] == "FATAL_WHILE_GREEN"
    assert any("DB_PASS" in s for s in result["signals"])


def test_normal_success_exit_is_not_an_empty_success(tmp_path):
    path = tmp_path / "ok_exit.py"
    path.write_text(
        "import sys\n"
        "def run():\n"
        "    return 1\n"
        "run()\n"
        "sys.exit(0)\n"
        "open('reports/out.json', 'w').close()\n"
    )
    result = scan.classify(str(path))
    assert "exit0_on_empty" not in " ".join(result["signals"])


def test_exit_after_empty_check_is_flagged(tmp_path):
    path = tmp_path / "empty_exit.py"
    path.write_text(
        "import sys\n"
        "picks = []\n"
        "if not picks:\n"
        "    sys.exit(0)\n"
        "open('reports/out.json', 'w').close()\n"
    )
    result = scan.classify(str(path))
    assert result["class"] == "FATAL_WHILE_GREEN"


def test_unchecked_http_is_flagged_only_when_counted(tmp_path):
    path = tmp_path / "http.py"
    path.write_text(
        "import requests\n"
        "r = requests.get('https://example.com')\n"
        "open('reports/out.json', 'w').close()\n"
    )
    assert scan.classify(str(path))["class"] == "FATAL_WHILE_GREEN"

    checked = tmp_path / "http_ok.py"
    checked.write_text(
        "import requests\n"
        "r = requests.get('https://example.com')\n"
        "r.raise_for_status()\n"
        "open('reports/out.json', 'w').close()\n"
    )
    assert "unchecked_http" not in " ".join(scan.classify(str(checked))["signals"])


def test_swallow_alone_is_only_a_suspect(tmp_path):
    path = tmp_path / "swallow.py"
    path.write_text(
        "try:\n"
        "    x = 1\n"
        "except Exception:\n"
        "    pass\n"
        "open('reports/out.json', 'w').close()\n"
    )
    result = scan.classify(str(path))
    assert result["class"] == "SUSPECT"


def test_no_signals_is_safe(tmp_path):
    path = tmp_path / "clean.py"
    path.write_text("print('hello')\n")
    assert scan.classify(str(path))["class"] == "SAFE"


def test_coe_scripts_only_reads_continue_on_error_steps(tmp_path):
    wf = tmp_path / "w.yml"
    wf.write_text(
        "on: [push]\n"
        "jobs:\n"
        "  j:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - name: hidden\n"
        "        continue-on-error: true\n"
        "        run: python3 tools/hidden.py\n"
        "      - name: loud\n"
        "        run: python3 tools/loud.py\n"
    )
    found = scan.coe_scripts(str(tmp_path))
    assert "tools/hidden.py" in found
    assert "tools/loud.py" not in found
