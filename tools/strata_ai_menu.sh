#!/usr/bin/env bash
set -uo pipefail

resolve_strata() {
  local candidate
  if [[ -n "${STRATA_BIN:-}" ]]; then
    if [[ -x "$STRATA_BIN" ]]; then
      printf '%s\n' "$STRATA_BIN"
      return 0
    fi
    candidate="$(command -v "$STRATA_BIN" 2>/dev/null)" || {
      echo "STRATA_BIN is set but does not resolve to an executable: $STRATA_BIN" >&2
      return 1
    }
    printf '%s\n' "$candidate"
    return 0
  fi

  if [[ -x "$HOME/strata/control/bin/strata" ]]; then
    printf '%s\n' "$HOME/strata/control/bin/strata"
    return 0
  fi
  candidate="$(command -v strata 2>/dev/null)" || {
    echo "Strata CLI not found. Set STRATA_BIN or install ~/strata/control/bin/strata." >&2
    return 1
  }
  printf '%s\n' "$candidate"
}

read_installed_models() {
  local strata_bin="$1" inventory records
  if ! inventory="$("$strata_bin" models list --json --installed)"; then
    echo "Could not read Strata's installed-model inventory." >&2
    return 1
  fi
  if ! records="$(python3 -c '
import json
import pathlib
import sys

data = json.load(sys.stdin)
if data.get("ok") is not True or not isinstance(data.get("models"), list):
    raise SystemExit("Strata returned an unexpected installed-model response")
for model in data["models"]:
    config = model.get("source_config")
    if (
        model.get("component_status") == "present"
        and not model.get("missing")
        and config
        and pathlib.Path(config).is_file()
    ):
        print(json.dumps(model, separators=(",", ":")))
' <<< "$inventory")"; then
    echo "Could not parse Strata's installed-model inventory." >&2
    return 1
  fi
  mapfile -t installed_models <<< "$records"
  if [[ -z "${installed_models[0]:-}" ]]; then
    installed_models=()
  fi
  local qwen4_root="${STRATA_QWEN4_ROOT:-$HOME/strata-qwen4-isolated}"
  local qwen4_profile="$qwen4_root/install/strata-qwen4-ultra.json" qwen4_record
  if [[ -f "$qwen4_profile" ]]; then
    if ! qwen4_record="$(python3 -c '
import json, pathlib, sys
try:
    config = json.loads(pathlib.Path(sys.argv[1]).read_text())
    args = config["args"]
    context = int(args[args.index("--max-ctx") + 1])
    if context <= 0:
        raise ValueError("context must be positive")
except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
    raise SystemExit(f"Cannot read Qwen4 profile context: {error}")
print(json.dumps({"id": "qwen4-ultra-isolated", "name": "Qwen4 Ultra (isolated)",
                  "source_config": sys.argv[1], "context_tokens": context,
                  "menu_isolated": True}))
' "$qwen4_profile")"; then
      return 1
    fi
    installed_models+=("$qwen4_record")
  fi
}

model_field() {
  python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get(sys.argv[2], ""))' \
    "$1" "$2"
}

list_models() {
  local strata_bin="$1" record i=1 name model_id context compatibility
  read_installed_models "$strata_bin" || return 1
  if ((${#installed_models[@]} == 0)); then
    echo "No installed Strata models with present components and readable profiles were found."
    return 0
  fi
  echo "Installed Strata models (execution compatibility may be unverified):"
  for record in "${installed_models[@]}"; do
    name="$(model_field "$record" name)"
    model_id="$(model_field "$record" id)"
    context="$(model_field "$record" context_tokens)"
    compatibility="$(model_field "$record" execution_compatibility)"
    if [[ "$(model_field "$record" menu_isolated)" == "True" ]]; then
      compatibility="isolated profile; execution unverified"
    elif is_qwen4 "$record"; then
      compatibility="unavailable (isolated Qwen4 execution not validated)"
    fi
    printf '  %d) %s [%s] — context %s; compatibility %s\n' \
      "$i" "$name" "$model_id" "${context:-unknown}" "${compatibility:-unknown}"
    ((i++))
  done
}

qwen4_unavailable() {
  echo "Qwen4 Ultra unavailable: the selected profile is not the isolated Qwen4 profile."
  echo "Use strata-qwen4; do not update the shared Strata installation."
  return 1
}

launch_qwen4() {
  local root="${STRATA_QWEN4_ROOT:-$HOME/strata-qwen4-isolated}"
  local control="$root/control/bin/strata" profile="$root/install/strata-qwen4-ultra.json"
  local port=8082 plan=0
  if [[ "$root" != /* ]]; then
    echo "Qwen4 Ultra unavailable: STRATA_QWEN4_ROOT must be an absolute path." >&2
    return 1
  fi
  while (($#)); do
    case "$1" in
      --plan|--json) plan=1; shift ;;
      --port)
        if (($# < 2)); then echo "Missing Qwen4 port." >&2; return 2; fi
        port="$2"; shift 2 ;;
      --port=*) port="${1#--port=}"; shift ;;
      *) echo "Unsupported Qwen4 option: $1 (use --plan and/or --port)." >&2; return 2 ;;
    esac
  done
  if ! [[ "$port" =~ ^[0-9]+$ ]] || ((10#$port < 1 || 10#$port > 65535)); then
    echo "Invalid Qwen4 port: $port" >&2
    return 2
  fi
  if [[ ! -x "$control" || ! -f "$profile" ]]; then
    echo "Qwen4 Ultra unavailable: isolated control or profile missing under $root." >&2
    return 1
  fi
  if ! python3 -c '
import json, pathlib, sys
root = pathlib.Path(sys.argv[1]).resolve()
try:
    cfg = json.loads(pathlib.Path(sys.argv[2]).read_text())
    args = cfg["args"]
    model = pathlib.Path(args[args.index("--model") + 1])
    ple = pathlib.Path(args[args.index("--ple-gguf") + 1])
    tokenizer = pathlib.Path(cfg["tokenizer"]).resolve()
    assert all((root / p).resolve().is_relative_to(root)
               for p in ("control", "components", "install", "data", "config", "state", "cache", "runtime"))
    assert pathlib.Path(cfg["cwd"]).resolve() == (root / "control").resolve()
    assert pathlib.Path(cfg["log"]).resolve().is_relative_to(root)
    assert cfg["exe"] == "component:strata-q4-lite/strata-q4-lite"
    assert cfg["arch"] == "qwen4exp_q4_lite"
    assert model.name == "Qwen4-35B-A3B-Ultra.strata" and model.stat().st_size == 28078309376
    assert ple.name == "Qwen4-35B-A3B-PLE-Q8_0.gguf" and ple.stat().st_size == 21760423792
    assert tokenizer.is_relative_to(root) and all((tokenizer / n).is_file()
        for n in ("vocab.json", "merges.txt", "tokenizer.json", "chat_template.jinja"))
except (OSError, ValueError, KeyError, IndexError, AssertionError, TypeError):
    raise SystemExit("Qwen4 Ultra unavailable: incomplete model, tokenizer, or invalid isolated profile.")
' "$root" "$profile"; then
    return 1
  fi
  local -a isolated=(env -i "HOME=$HOME" "PATH=$PATH" "TERM=${TERM:-dumb}"
    "STRATA_HOME=$root" "STRATA_COMPONENTS_DIR=$root/components"
    "STRATA_INSTALL_DIR=$root/install" "STRATA_DATA_DIR=$root/data"
    "XDG_CONFIG_HOME=$root/config" "XDG_DATA_HOME=$root/data"
    "XDG_STATE_HOME=$root/state" "XDG_CACHE_HOME=$root/cache"
    "STRATA_REQUIRE_SIGNED_COMPONENTS=1" "PYTHONDONTWRITEBYTECODE=1"
    "TMPDIR=$root/runtime")
  local diagnostics version
  if ! version="$("${isolated[@]}" "$control" --version)" ||
     ! python3 -c '
import re,sys
m = re.search(r"\bstrata\s+(\d+)\.(\d+)\.(\d+)\b", sys.stdin.read())
raise SystemExit(0 if m and tuple(map(int, m.groups())) >= (0, 2, 26) else 1)
' <<< "$version"; then
    echo "Qwen4 Ultra unavailable: isolated Strata control must be version 0.2.26 or newer." >&2
    return 1
  fi
  if ! diagnostics="$("${isolated[@]}" "$control" doctor --profile "$profile" --components --output json)" ||
     ! python3 -c '
import json,pathlib,sys
try:
    report=json.load(sys.stdin)
    assert report.get("ok") is True and report["report"]["ok"] is True
    components = (pathlib.Path(sys.argv[1]) / "components").resolve()
    assert any(c.get("name") == "engine" and c.get("status") == "ok"
               and pathlib.Path(c.get("path", "")).resolve().is_relative_to(components)
               and pathlib.Path(c.get("path", "")).name == "strata-q4-lite"
               for c in report["report"]["components"])
except (ValueError, KeyError, TypeError, AssertionError):
    raise SystemExit(1)
' "$root" <<< "$diagnostics"; then
    echo "Qwen4 Ultra unavailable: isolated component diagnostics failed." >&2
    return 1
  fi
  if ((plan)); then
    exec "${isolated[@]}" "$control" serve --profile "$profile" --offline --port "$port" --plan --output json
  fi
  if ! port_is_available "$port"; then
    echo "Qwen4 port $port is occupied; choose a different --port." >&2
    return 1
  fi
  echo "Qwen4 Ultra is generation-tested here (~52 tok/s, 131072 ctx on :8082). The shared server may still be using the same RAM/GPU."
  confirm_start "Have resources and any impact on the existing server been coordinated?" || {
    echo "Launch cancelled."
    return 0
  }
  exec "${isolated[@]}" "$control" serve --profile "$profile" --offline --port "$port"
}

is_qwen4() {
  local name id
  name="$(model_field "$1" name)"
  id="$(model_field "$1" id)"
  [[ "${name,,}" == *qwen4* || "${id,,}" == *qwen4* ]]
}

discover_serve_ports() {
  python3 -c '
import glob
import os

ports = set()
for path in glob.glob("/proc/[0-9]*/cmdline"):
    try:
        args = open(path, "rb").read().decode(errors="replace").split("\0")
    except OSError:
        continue
    for i, arg in enumerate(args):
        name = os.path.basename(arg)
        rest = args[i + 1:]
        direct = name in ("strata", "strata.py") and rest[:1] == ["serve"]
        installed = name == "server.py" and ("--engine" in rest and
                    rest[rest.index("--engine") + 1:rest.index("--engine") + 2] == ["strata"])
        if not (direct or installed):
            continue
        port = "8080"
        for n, value in enumerate(rest):
            if value == "--port" and n + 1 < len(rest):
                port = rest[n + 1]
                break
            if value.startswith("--port="):
                port = value.split("=", 1)[1]
                break
        if port.isdigit() and 0 < int(port) < 65536:
            ports.add(int(port))
        break
for port in sorted(ports):
    print(port)
'
}

check_status() {
  local strata_bin="$1"; shift
  if (($# > 0)); then
    exec "$strata_bin" status "$@"
  fi

  local ports port failed=0
  ports="$(discover_serve_ports)"
  if [[ -z "$ports" ]]; then
    echo "No direct Strata server process found; checking Strata's managed launch status."
    "$strata_bin" launch --status
    return $?
  fi

  while IFS= read -r port; do
    [[ -n "$port" ]] || continue
    printf 'Strata status at http://127.0.0.1:%s:\n' "$port"
    "$strata_bin" status --url "http://127.0.0.1:$port" --json || failed=1
  done <<< "$ports"
  return "$failed"
}

port_is_available() {
  python3 -c '
import socket
import sys
s = socket.socket()
try:
    s.bind(("127.0.0.1", int(sys.argv[1])))
except OSError:
    raise SystemExit(1)
finally:
    s.close()
' "$1"
}

profile_default_port() {
  python3 -c '
import json
import sys
with open(sys.argv[1], encoding="utf-8") as f:
    config = json.load(f)
port = config.get("port")
if not isinstance(port, int):
    port = config.get("server", {}).get("port", 8080)
print(port if isinstance(port, int) else 8080)
' "$1"
}

choose_available_port() {
  local preferred="$1" port
  if port_is_available "$preferred"; then
    printf '%s\n' "$preferred"
    return 0
  fi
  for ((port = preferred + 1; port <= preferred + 100; port++)); do
    if port_is_available "$port"; then
      printf '%s\n' "$port"
      return 0
    fi
  done
  echo "No available TCP port found between $preferred and $((preferred + 100))." >&2
  return 1
}

confirm_start() {
  local prompt="$1" answer
  read -r -p "$prompt [y/N] " answer || return 1
  [[ "$answer" == "y" || "$answer" == "Y" || "$answer" == "yes" || "$answer" == "YES" ]]
}

launch_model() {
  local strata_bin="$1"; shift
  local record index=0 selected=0 name profile port explicit_port=0
  local running_ports

  read_installed_models "$strata_bin" || return 1
  if ((${#installed_models[@]} == 0)); then
    echo "No installed model profile is ready; opening Strata's guided launcher."
    exec "$strata_bin" launch "$@"
  fi

  if ((${#installed_models[@]} == 1)); then
    record="${installed_models[0]}"
    name="$(model_field "$record" name)"
    echo "Only one installed model: $name"
    if [[ "$(model_field "$record" menu_isolated)" == "True" ]]; then
      launch_qwen4 "$@"
      return $?
    fi
    if is_qwen4 "$record"; then
      qwen4_unavailable
      return 1
    fi
    confirm_start "Start this model?" || {
      echo "Launch cancelled."
      return 0
    }
  else
    echo "Select an installed Strata model:"
    for record in "${installed_models[@]}"; do
      name="$(model_field "$record" name)"
      printf '  %d) %s\n' "$((index + 1))" "$name"
      ((index++))
    done
    local choice
    read -r -p "Model number (or q to cancel): " choice || return 0
    case "$choice" in
      q|Q) echo "Launch cancelled."; return 0 ;;
    esac
    if ! [[ "$choice" =~ ^[0-9]+$ ]] || ((choice < 1 || choice > ${#installed_models[@]})); then
      echo "Invalid model selection: $choice" >&2
      return 2
    fi
    selected=$((choice - 1))
    record="${installed_models[$selected]}"
    name="$(model_field "$record" name)"
    if [[ "$(model_field "$record" menu_isolated)" == "True" ]]; then
      launch_qwen4 "$@"
      return $?
    fi
    if is_qwen4 "$record"; then
      qwen4_unavailable
      return 1
    fi
    confirm_start "Start $name?" || {
      echo "Launch cancelled."
      return 0
    }
  fi

  profile="$(model_field "$record" source_config)"
  running_ports="$(discover_serve_ports)"
  if [[ -n "$running_ports" ]]; then
    echo "An unmanaged Strata serve process is already detected on port(s): ${running_ports//$'\n'/, }"
    confirm_start "Start another Strata instance?" || {
      echo "Launch cancelled."
      return 0
    }
  fi

  for arg in "$@"; do
    if [[ "$arg" == "--port" || "$arg" == --port=* ]]; then
      explicit_port=1
      break
    fi
  done
  if ((explicit_port == 0)); then
    port="$(profile_default_port "$profile")" || {
      echo "Could not read the selected model's default port." >&2
      return 1
    }
    local available_port
    available_port="$(choose_available_port "$port")" || return 1
    if [[ "$available_port" != "$port" ]]; then
      echo "Port $port is occupied; using available port $available_port."
    fi
    set -- "$@" --port "$available_port"
  fi

  local action="Starting"
  for arg in "$@"; do
    if [[ "$arg" == "--plan" || "$arg" == "--json" ]]; then
      action="Planning"
      break
    fi
  done
  printf '%s %s with profile %s\n' "$action" "$name" "$profile"
  exec "$strata_bin" serve --profile "$profile" "$@"
}

main() {
  local mode="launch"
  case "${1:-}" in
    launch|models|list|status|qwen4)
      mode="$1"
      shift
      ;;
    ""|--*)
      ;;
    *)
      echo "Unknown Strata action: $1" >&2
      echo "Usage: $0 [launch [serve-options] | models | status [status-options]]" >&2
      return 2
      ;;
  esac
  if [[ "$mode" == "qwen4" ]]; then
    launch_qwen4 "$@"
    return $?
  fi
  local strata_bin
  strata_bin="$(resolve_strata)" || return 1

  case "$mode" in
    launch) launch_model "$strata_bin" "$@" ;;
    models|list) list_models "$strata_bin" ;;
    status) check_status "$strata_bin" "$@" ;;
    *)
      echo "Usage: $0 [launch [serve-options] | models | status [status-options]]" >&2
      return 2
      ;;
  esac
}

main "$@"
