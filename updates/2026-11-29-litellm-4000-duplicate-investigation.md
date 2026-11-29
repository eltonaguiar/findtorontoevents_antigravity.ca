# LiteLLM `:4000` duplicate-process investigation + resolution (2026-11-29)

## Symptom (as reported)

> "Two litellm processes are both configured for port 4000 on that box — that's a second problem alongside the health probes."

## Root cause

Two **independent systemd user services** were each live a LiteLLM proxy, both originally configured for `:4000`:

| Unit | Config | Port (before) | Port (now) |
|---|---|---|---|
| `litellm-4000.service` | `./litellm_config.nospillover.generated.yaml` (repo `.venv`) | 4000 | 4000 |
| `freellm-proxy.service` | `~/freellm/litellm_config.runtime.yaml` (`~/freellm/.venv`) | 4000 | 4001 |

- Both units are `enabled` and parented to `systemd --user` (PID 3702244).
- `journalctl --user -u freellm-proxy.service` shows an **all-morning crash-restart loop on `:4000`** (restart counters 7→12) while `litellm-4000.service` held the socket.
- The `freellm-proxy.service` unit file was edited at **13:29** to run on `:4001` and restarted cleanly at 13:29:27. A retained COMS note confirms the resolution.

### Classification vs hypotheses
- **H2 (supervisor): confirmed** — the mechanism is two systemd user units, not a manual launcher race.
- **H5 (config divergence): confirmed** — two different config files; both previously targeted 4000.
- **H1 (manual launcher race):** not the active mechanism right now, but worth noting `tools/start_litellm_proxy.sh` and `tools/freellm.py cmd_start` each carry their own (different) double-start guards.

## Current live state (verified 13:39 UTC)

- `:4000` → PID 3702675 (`litellm-4000.service`, repo venv, `--num_workers 1`).
- `:4001` → PID 3839423 (`freellm-proxy.service`, `~/freellm` venv).
- Both healthy: `/health/liveliness` → 200 on both ports.

## Second problem: health probes (still open)

The `/health` contract is inconsistent across tools, and LiteLLM does **not** serve a bare `/health` route:

| Endpoint | `:4000` | `:4001` |
|---|---|---|
| `/health` | `HTTP 000` (timeout >5s) | `HTTP 000` (timeout >5s) |
| `/health/liveliness` | `200` `"I'm alive!"` | `200` |
| `/health/readiness` | `200` `{"status":"healthy","db":"Not connected"}` | `200` |
| `/v1/models` | `200` | `200` |

- `GET /health?model=<alias>` → `200` (per-model health works).
- `GET /health/latest` → `500`.

**Impact:** any monitor that probes `/health` (e.g. `tools/freellm.py _proxy_alive`, gateway `/health` checks in `tools/protocol_bootstrap.py`, `tools/chatbible-gateway-start.sh`, COMS/peer reachability scripts) sees a timeout and falsely reports the proxy "down" even though liveness/readiness/v1/models all answer 200. This is the confusion behind the health-probe symptom.

### Recommended follow-up (not yet implemented)
1. Standardise: liveness = `/health/liveliness`, readiness = `/health/readiness`. Drop bare `/health` probes or update them to `?model=` / `/health/liveliness`.
2. Optionally add a trivial `/health` alias in the LiteLLM config to stop the 5s timeout cost.
3. Consider removing the `db: Not connected` discrepancy if a DB-backed readiness gate is desired.

## Verification
- `ss -ltnp 'sport = :4000'` / `:4001` → each owned by exactly one PID.
- `systemctl --user status` → both units `active (running)`, `enabled`.
- `journalctl --user -u freellm-proxy.service` → post-move start on `:4001` with no bind errors.

## Follow-up: archival backup (2026-11-29, later)
- Backed up `litellm-4000.service` (the port-4000 proxy) to `https://github.com/eltonaguiar/LITELLM-4000` (main). Contents: `start_litellm_proxy.sh`, `litellm_config.yaml`, `tools/(litellm_smart_cooldown.py, sync_ollama_cloud_models.py, verify_all_keys.py)`, `systemd/litellm-4000.service`, `README.md`, `.gitignore`, `dbpasses.txt.example`.
- Secret scan (sk-/AKIA/ghp_/gho_/AIza/xai-/sk-ant-) on the pushed tree: clean. No `dbpasses.txt`, no `.env`, no generated runtime configs, no `.venv`.
- `dbpasses.txt.example` added: 60 `parse_key` labels with lowercase placeholder `your-key-here-replace-me` (parser-compatible; lowercase so it is not skipped by the all-caps skip rule).
- Cross-check: `~/freellm` is in sync with `github.com/eltonaguiar/freellm` (0 ahead/behind).
- No services disabled — both `:4000` and `:4001` remain running; consumers on `:4000` unaffected.
- COMS updated (retained) with each step.

## Applied fixes (later same day)

Applied the dual-proxy startup/menu changes (previously drafted in
`updates/proposed/2026-11-29-litellm-dual-startup/`):

- `tools/ai_menu.sh` — PROJECT_CMDS now lists `litellm`/`litellm4000` (:4000, repo) and `litellm4001` (:4001, freellm, via new wrapper).
- `tools/start_freellm_proxy.sh` (new) — delegates to `~/freellm/tools/start_litellm_proxy.sh --port 4001` with `ALLOW_PAID_SPILLOVER=0` to match `freellm-proxy.service`.
- `tools/agent_run.sh` — `litellm`/`litellm4000` and `litellm4001`/`freellmproxy` cases; updated Available-cmds/help text.
- `tools/freellm.py` — `_proxy_alive` now probes `/health/liveliness` + `/health/readiness` (no more TCP-only / bare `/health` false positives); `cmd_stop` is port-specific (pgrep `--port N` + matching systemd unit) instead of broad `pkill -f 'litellm'` (which could kill the other proxy).
- `.claude/commands/statusvllmp.md` — now reports both proxies (:4000 + :4001) using liveliness/readiness.
- `.claude/commands/stopvllmp.md` — port-specific stop (`--port 4000` / unit), never broad pkill.
- `.claude/commands/startfreellm.md`, `stopfreellm.md`, `tailfreellm.md` (new) — manage :4001 via systemd unit / journald.

Rationale: prevent the cross-proxy kill hazard, fix false "down" health reports, and give operators a way to start/stop/inspect :4001 from the same menus.
