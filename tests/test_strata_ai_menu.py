import json
import os
import socket
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AI_MENU = ROOT / "tools" / "ai_menu.sh"
if not AI_MENU.is_file():
    # Flat backup layout (github.com/eltonaguiar/AI_MENU keeps ai_menu.sh at root).
    AI_MENU = ROOT / "ai_menu.sh"


def _fake_strata(tmp_path, models, profile_port=None):
    log_path = tmp_path / "strata-calls.jsonl"
    executable = tmp_path / "strata"
    executable.write_text(
        """#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
with open(os.environ["STRATA_TEST_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")

if args[:3] == ["models", "list", "--json"] and "--installed" in args:
    print(json.dumps(json.loads(os.environ["STRATA_TEST_MODELS"])))
elif args and args[0] == "status":
    print('{"state":"ready"}')
elif args and args[0] == "serve":
    print("fake server started")
elif args[:2] == ["launch", "--status"]:
    print("No managed Strata launch")
else:
    print("unexpected fake Strata arguments: " + repr(args), file=sys.stderr)
    sys.exit(2)
""",
        encoding="utf-8",
    )
    executable.chmod(0o755)
    env = os.environ.copy()
    env["STRATA_BIN"] = str(executable)
    env["STRATA_QWEN4_ROOT"] = str(tmp_path / "qwen4-isolated")
    env["STRATA_TEST_LOG"] = str(log_path)
    env["STRATA_TEST_MODELS"] = json.dumps(
        {
            "ok": True,
            "models": [
                {
                    "id": model_id,
                    "name": name,
                    "source_config": str(tmp_path / f"{model_id}.json"),
                    "component_status": "present",
                    "missing": [],
                    "context_tokens": 32768,
                    "execution_compatibility": "unverified",
                }
                for model_id, name in models
            ],
        }
    )
    for model_id, _ in models:
        config = {"port": profile_port} if profile_port is not None else {}
        (tmp_path / f"{model_id}.json").write_text(
            json.dumps(config), encoding="utf-8"
        )
    return env, log_path


def _run_ai_menu(env, *args, input_text=""):
    return subprocess.run(
        ["bash", str(AI_MENU), *args],
        input=input_text,
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
        check=False,
    )


def _calls(log_path):
    if not log_path.exists():
        return []
    return [json.loads(line) for line in log_path.read_text().splitlines()]


def test_single_installed_model_requires_confirmation_and_launches_exact_profile(tmp_path):
    env, log_path = _fake_strata(tmp_path, [("iq3_s", "qwen3.8-flash-next-iq3_s")])

    result = _run_ai_menu(env, "strata", "--port", "19001", input_text="yes\nyes\n")

    assert result.returncode == 0, result.stderr
    assert "Only one installed model" in result.stdout
    assert _calls(log_path)[-1] == [
        "serve",
        "--profile",
        str(tmp_path / "iq3_s.json"),
        "--port",
        "19001",
    ]


def test_declining_single_model_does_not_start_a_server(tmp_path):
    env, log_path = _fake_strata(tmp_path, [("iq3_s", "qwen3.8-flash-next-iq3_s")])

    result = _run_ai_menu(env, "strata", input_text="n\n")

    assert result.returncode == 0
    assert all(call[0] != "serve" for call in _calls(log_path))


def test_plan_reports_planning_instead_of_starting(tmp_path):
    env, log_path = _fake_strata(tmp_path, [("iq3_s", "qwen3.8-flash-next-iq3_s")])

    for option in ("--plan", "--json"):
        result = _run_ai_menu(env, "strata", "--port", "19001", option, input_text="yes\nyes\n")

        assert result.returncode == 0, result.stderr
        assert "Planning qwen3.8-flash-next-iq3_s" in result.stdout
        assert "Starting qwen3.8-flash-next-iq3_s" not in result.stdout
        assert _calls(log_path)[-1][-1] == option


def test_multiple_models_can_be_selected_by_number(tmp_path):
    env, log_path = _fake_strata(
        tmp_path,
        [("gyro-gyro-s", "Gyro-S"), ("iq3_s", "qwen3.8-flash-next-iq3_s")],
    )

    result = _run_ai_menu(env, "strata", "--port", "19002", input_text="2\ny\nyes\n")

    assert result.returncode == 0, result.stderr
    assert "1) Gyro-S" in result.stdout
    assert "2) qwen3.8-flash-next-iq3_s" in result.stdout
    assert _calls(log_path)[-1] == [
        "serve",
        "--profile",
        str(tmp_path / "iq3_s.json"),
        "--port",
        "19002",
    ]


def test_busy_profile_port_is_replaced_with_an_available_port(tmp_path):
    busy_socket = socket.socket()
    busy_socket.bind(("127.0.0.1", 0))
    busy_socket.listen(1)
    busy_port = busy_socket.getsockname()[1]
    env, log_path = _fake_strata(
        tmp_path, [("iq3_s", "qwen3.8-flash-next-iq3_s")], busy_port
    )

    try:
        result = _run_ai_menu(env, "strata", input_text="yes\nyes\n")
    finally:
        busy_socket.close()

    assert result.returncode == 0, result.stderr
    assert f"Port {busy_port} is occupied" in result.stdout
    serve_call = _calls(log_path)[-1]
    assert serve_call[:4] == [
        "serve",
        "--profile",
        str(tmp_path / "iq3_s.json"),
        "--port",
    ]
    assert int(serve_call[4]) != busy_port


def test_ai_menu_status_entry_forwards_explicit_url(tmp_path):
    env, log_path = _fake_strata(tmp_path, [])

    result = _run_ai_menu(
        env, "strata-status", "--url", "http://127.0.0.1:19003"
    )

    assert result.returncode == 0, result.stderr
    assert '{"state":"ready"}' in result.stdout
    assert _calls(log_path)[-1] == [
        "status",
        "--url",
        "http://127.0.0.1:19003",
    ]


def test_status_finds_installed_server_entrypoint(tmp_path):
    env, log_path = _fake_strata(tmp_path, [])
    process = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)",
         "/installed/strata/control/serve/server.py", "--engine", "strata",
         "--config", "/installed/strata-iq3_s.json", "--port", "19123"],
    )
    try:
        result = _run_ai_menu(env, "strata-status")
    finally:
        process.terminate()
        process.wait(timeout=5)

    assert result.returncode == 0, result.stderr
    assert _calls(log_path)[-1] == [
        "status", "--url", "http://127.0.0.1:19123", "--json"
    ]


def test_existing_installed_server_requires_confirmation_before_another_launch(tmp_path):
    env, log_path = _fake_strata(tmp_path, [("iq3_s", "qwen3.8-flash-next-iq3_s")])
    process = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)",
         "/installed/strata/control/serve/server.py", "--engine", "strata",
         "--port", "19123"],
    )
    try:
        result = _run_ai_menu(env, "strata", input_text="yes\nno\n")
    finally:
        process.terminate()
        process.wait(timeout=5)

    assert result.returncode == 0, result.stderr
    assert "19123" in result.stdout
    assert all(call[0] != "serve" for call in _calls(log_path))


def test_qwen4_menu_reports_unavailable_without_starting_or_using_old_strata(tmp_path):
    env, log_path = _fake_strata(tmp_path, [])

    result = _run_ai_menu(env, "strata-qwen4")

    assert result.returncode != 0
    assert "unavailable" in result.stderr.lower()
    assert "isolated" in result.stderr.lower()
    assert _calls(log_path) == []


def test_discovered_qwen4_profile_cannot_launch_with_unverified_old_control(tmp_path):
    env, log_path = _fake_strata(tmp_path, [("qwen4-ultra", "Qwen4 Ultra")])

    result = _run_ai_menu(env, "strata", input_text="yes\nyes\n")

    assert result.returncode != 0
    assert "unavailable" in result.stdout.lower()
    assert all(call[0] != "serve" for call in _calls(log_path))


def test_qwen4_in_multi_model_list_is_not_launched(tmp_path):
    env, log_path = _fake_strata(
        tmp_path, [("iq3_s", "Qwen3.8"), ("qwen4-ultra", "Qwen4 Ultra")]
    )

    result = _run_ai_menu(env, "strata", input_text="2\nyes\nyes\n")

    assert result.returncode != 0
    assert "unavailable" in result.stdout.lower()
    assert all(call[0] != "serve" for call in _calls(log_path))


def test_qwen4_inventory_reports_blocked_execution(tmp_path):
    env, _ = _fake_strata(tmp_path, [("qwen4-ultra", "Qwen4 Ultra")])

    result = _run_ai_menu(env, "strata-models")

    assert result.returncode == 0
    assert "unavailable (isolated Qwen4 execution not validated)" in result.stdout


def _fake_isolated_qwen4(tmp_path, env, doctor_ok=True):
    root = Path(env["STRATA_QWEN4_ROOT"])
    tokenizer = root / "data" / "tokenizer"
    tokenizer.mkdir(parents=True)
    for name in ("vocab.json", "merges.txt", "tokenizer.json", "chat_template.jinja"):
        (tokenizer / name).touch()
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    for name, size in (
        ("Qwen4-35B-A3B-Ultra.strata", 28078309376),
        ("Qwen4-35B-A3B-PLE-Q8_0.gguf", 21760423792),
    ):
        with (model_dir / name).open("wb") as file:
            file.truncate(size)
    (root / "control" / "bin").mkdir(parents=True)
    (root / "install").mkdir()
    profile = root / "install" / "strata-qwen4-ultra.json"
    profile.write_text(json.dumps({
        "exe": "component:strata-q4-lite/strata-q4-lite",
        "arch": "qwen4exp_q4_lite",
        "args": ["--model", str(model_dir / "Qwen4-35B-A3B-Ultra.strata"),
                 "--ple-gguf", str(model_dir / "Qwen4-35B-A3B-PLE-Q8_0.gguf"),
                 "--max-ctx", "131072"],
        "cwd": str(root / "control"),
        "log": str(root / "install" / "qwen4.log"),
        "tokenizer": str(tokenizer),
    }))
    log = tmp_path / "qwen4-calls.jsonl"
    control = root / "control" / "bin" / "strata"
    control.write_text(f"""#!/usr/bin/env python3
import json, os, sys
with open({str(log)!r}, "a") as f:
    f.write(json.dumps({{"args": sys.argv[1:], "components": os.environ.get("STRATA_COMPONENTS_DIR"),
                         "shared_override": os.environ.get("STRATA_ENGINE")}}) + "\\n")
if sys.argv[1] == "--version":
    print("strata 0.2.28")
elif sys.argv[1] == "doctor":
    print(json.dumps({{"ok": {doctor_ok!r}, "report": {{"ok": {doctor_ok!r},
        "components": [{{"name": "engine", "status": "ok",
                        "path": {str(root / 'components' / 'shapes' / 'strata-q4-lite')!r}}}]}}}}))
else:
    print("fake isolated serve")
""")
    control.chmod(0o755)
    return root, profile, log


def test_isolated_qwen4_inventory_uses_profile_context(tmp_path):
    env, _ = _fake_strata(tmp_path, [])
    _, profile, _ = _fake_isolated_qwen4(tmp_path, env)

    for context in ("131072", "65536"):
        config = json.loads(profile.read_text())
        config["args"][config["args"].index("--max-ctx") + 1] = context
        profile.write_text(json.dumps(config))
        result = _run_ai_menu(env, "strata-models")
        assert result.returncode == 0, result.stderr
        assert f"context {context}" in result.stdout


def test_isolated_qwen4_plan_uses_separate_environment_and_profile(tmp_path):
    env, _ = _fake_strata(tmp_path, [])
    root, profile, log = _fake_isolated_qwen4(tmp_path, env)
    env["STRATA_ENGINE"] = "/shared/engine"

    result = _run_ai_menu(env, "strata-qwen4", "--plan", "--port", "19125")

    assert result.returncode == 0, result.stderr
    calls = _calls(log)
    assert calls[-1]["args"] == ["serve", "--profile", str(profile), "--offline",
                                  "--port", "19125", "--plan", "--output", "json"]
    assert calls[-1]["components"] == str(root / "components")
    assert calls[-1]["shared_override"] is None


def test_isolated_qwen4_missing_diagnostic_never_starts(tmp_path):
    env, _ = _fake_strata(tmp_path, [])
    _, _, log = _fake_isolated_qwen4(tmp_path, env, doctor_ok=False)

    result = _run_ai_menu(env, "strata-qwen4", input_text="yes\n")

    assert result.returncode != 0
    assert "diagnostics failed" in result.stderr
    assert all(call["args"][0] != "serve" for call in _calls(log))


def test_selecting_isolated_qwen4_requires_resource_confirmation(tmp_path):
    env, _ = _fake_strata(tmp_path, [("iq3_s", "Qwen3.8")])
    _, _, log = _fake_isolated_qwen4(tmp_path, env)

    result = _run_ai_menu(env, "strata", "--port", "19126", input_text="2\nno\n")

    assert result.returncode == 0, result.stderr
    assert "shared server" in result.stdout
    assert all(call["args"][0] != "serve" for call in _calls(log))


def test_isolated_qwen4_rejects_profile_override(tmp_path):
    env, _ = _fake_strata(tmp_path, [])
    _, _, log = _fake_isolated_qwen4(tmp_path, env)

    result = _run_ai_menu(env, "strata-qwen4", "--profile", "/shared/profile")

    assert result.returncode != 0
    assert not log.exists()
