# LiteLLM launcher: port guard + health probe, and the unit drop-in shrink

**Date:** 2026-12-07
**Files:** `tools/start_litellm_proxy.sh`, `~/.config/systemd/user/litellm-4000.service.d/20-box-local-aliases.conf` (host config, not in repo)

## What was broken

`tools/start_litellm_proxy.sh` had two independent defects on the "is a proxy already
running on this port?" path, both of which mis-reported the port state:

1. **Port guard was a no-op.** It read `ss -ltn | grep -q ": "`. The `": "` was a
   placeholder that the `${PORT}` interpolation never reached, and without the port
   the pattern matches *every* listening socket on the box. So the guard always
   fired and the script always exited "already running" — including on a free port.
   This was the second generation of the bug: the generation before it was
   `pgrep -f "litellm --config"`, which matched *other* LiteLLM proxies on this
   multi-agent box (e.g. one on :4001) and left the requested port dead.

2. **Health probe used the wrong endpoint.** `proxy_healthy()` called `/health`.
   With `LITELLM_MASTER_KEY` set (as in the systemd unit) that endpoint answers
   **401** without a bearer token, so a perfectly healthy proxy on the requested
   port was classified as unhealthy. With a token it also fans out to every
   configured provider, so a cold provider can stall it for many seconds.

Because of (1), the `litellm-4000` unit's `ExecStart` had been overridden to the
host-side stopgap `~/build/litellm_service_run.sh`. That stopgap skips the
`~/dbpasses.txt` key export that the repo launcher performs, so every cloud model
in the merged fleet config ran without provider credentials.

## What changed

- **Precise port check** — `port_listening()` now filters by service port:
  `ss -ltnH "sport = :${PORT}"`, with a Python bind-probe fallback when `ss` is
  absent. Only the requested port can satisfy it.
- **Honest failure** — a bound port whose `/health/liveliness` does not answer now
  exits **1** with a "refusing to double-bind" message instead of exiting 0 and
  disappearing into a successful no-op. The unit's `StartLimitBurst=5` caps the
  retries, so this ends as a visible failed unit rather than a silent success.
- **Correct probe** — `proxy_healthy()` now calls `/health/liveliness`, which is
  unauthenticated, cheap, and answers 200 whenever the proxy is serving.
- **Drop-in shrunk** — `20-box-local-aliases.conf` no longer overrides
  `ExecStart`. It only sets `CONFIG=/home/eaguiar2015/build/litellm_fleet_2026-12-07.yaml`,
  so the unit is back on its own `ExecStart` (the repo launcher, with key export).
  The stopgap `~/build/litellm_service_run.sh` is retained but no longer referenced.

## Verification

| Check | Command | Result |
|---|---|---|
| Syntax | `bash -n tools/start_litellm_proxy.sh` | OK |
| Guard on live port | `ss -ltnH 'sport = :4000' \| grep -q .` | exit 0 (bound) |
| Guard on free port | `ss -ltnH 'sport = :45123' \| grep -q .` | exit 1 (free) |
| Script vs healthy proxy | `bash tools/start_litellm_proxy.sh --port 4000` | `already running on port 4000`, exit 0 |
| Script vs foreign listener | `python3 -m http.server 45123` then script `--port 45123` | exit 1, refuses to double-bind |
| Unit restart | `systemctl --user restart litellm-4000` | `active`, `ExecStart=/bin/bash tools/start_litellm_proxy.sh` |
| Proxy liveness | `GET :4000/health/liveliness` | 200 |
| Fleet alias end-to-end | `python3 ~/build/check_local_alias.py` | `local-balanced-tuned: healthy`, `17 * 23 -> 391`, exit 0 |
| Provider keys | `[litellm-proxy] keys loaded: 32 / 51` in `/tmp/litellm_proxy.log` | non-zero (see log line) |

## Rollback

The previous drop-in is saved at `/tmp/20-box-local-aliases.conf.bak`. Restoring it
plus `systemctl --user daemon-reload && systemctl --user restart litellm-4000`
returns the unit to the stopgap launcher.

## Notes

- `--port` and `PORT=` both work; the guard reads the resolved `$PORT`, so the
  check follows whatever the caller asked for.
- The binary/alias shape of `tools/start_litellm_proxy.sh` is unchanged; existing
  callers (`bash tools/start_litellm_proxy.sh -b`, agent scripts) keep working.
