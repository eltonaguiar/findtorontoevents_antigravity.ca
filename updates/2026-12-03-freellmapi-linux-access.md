# FreeLLMAPI access from Linux hosts (2026-12-03)

## What was broken

The documented access path was the one from the Windows box:

```
npx freellmapi setup-opencode --url http://127.0.0.1:31415
```

That is correct **only on the machine running the router**. On a Linux host it fails
with exactly this, because nothing listens on port 31415 locally:

```
freellmapi: Could not reach the FreeLLMAPI gateway at http://127.0.0.1:31415
            (connect ECONNREFUSED 127.0.0.1:31415)
```

The stale note in `research/FREELLMAPI_ACCESS_2026-11-30.md` ("LAN IP/port is
firewalled from Linux, curl returns 000") is no longer true and is what made SSH look
necessary. Corrected in that file with a dated section.

## What the router actually exposes

- On the Windows box: `netstat -ano | findstr :31415` shows **`0.0.0.0:31415 LISTENING`**
  (not loopback-only), so the LAN route is open.
- From Linux, over the LAN IP:
  - `GET http://192.168.2.32:31415/v1/models` -> **HTTP 200**
  - `POST /v1/chat/completions` `{"model":"auto"}` -> **HTTP 200**, routed to
    `agnes-3.0-flash`, content `391`, 0.59 s
- Hostname `win081g9oh` does **not** resolve on Linux (SSH alias only).

## What was changed on this Linux host

1. **Key + URL in a 600-permission env file** (not in the world-readable `~/.bashrc`
   body of a secret, and not repeated per shell):

   ```
   ~/.config/freellmapi/env        # chmod 600
   export FREELLMAPI_URL="http://192.168.2.32:31415"
   export FREELLMAPI_API_KEY="<unified key>"
   ```

2. **Sourced from both shell profiles**, guarded so re-runs do not duplicate:

   ```
   # ~/.bashrc  and  ~/.profile
   # >>> freellmapi router >>>
   [ -f "$HOME/.config/freellmapi/env" ] && . "$HOME/.config/freellmapi/env"
   # <<< freellmapi router <<<
   ```

   `~/.profile` matters: `bash -lc` (login shells, cron-style `bash -lc`, CI wrappers)
   does **not** read `~/.bashrc`, so the block in `.bashrc` alone left `FREELLMAPI_URL`
   empty in login shells. Verified after the fix: `bash -lc` prints the URL and a
   59-char key.

3. **`setup-opencode` run for real** against the LAN URL:

   ```
   npx freellmapi setup-opencode --url http://192.168.2.32:31415
   ```

   Result: `~/.config/opencode/opencode.json` with
   `model: freellmapi/auto`, provider `freellmapi` (`baseURL
   http://192.168.2.32:31415/v1`, 1,606 models) and the key also in `auth.json`.
   A backup of the previous config was taken to `/tmp/opencode-backup/` first.

4. **Persistent tunnel for hosts that cannot reach the LAN IP** — `autossh` is not
   installed here, so a user systemd unit wraps `ssh` with keepalives:

   `~/.config/systemd/user/freellmapi-tunnel.service`

   ```
   [Unit]
   Description=SSH tunnel to the FreeLLMAPI router on win081g9oh (127.0.0.1:31415)
   After=network-online.target
   Wants=network-online.target
   StartLimitIntervalSec=300
   StartLimitBurst=10

   [Service]
   Type=simple
   ExecStart=/usr/bin/ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes \
     -o ConnectTimeout=20 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
     -L 31415:127.0.0.1:31415 win081g9oh
   Restart=always
   RestartSec=15

   [Install]
   WantedBy=default.target
   ```

   Note: `StartLimitIntervalSec` / `StartLimitBurst` belong in `[Unit]`, not
   `[Service]` — systemd logged `Unknown key name` until moved.

5. **`/etc/hosts` entry**, so the hostname works on Linux too (done):

   ```
   192.168.2.32 win081g9oh
   ```

   Verified: `getent hosts win081g9oh` -> `192.168.2.32 win081g9oh`, and
   `http://win081g9oh:31415/v1/models` -> **HTTP 200**. The CLI dry run now writes
   `baseURL: http://win081g9oh:31415/v1`, i.e. `--url http://win081g9oh:31415` is
   accepted. The tunnel never needed it (`ssh` resolves the name from `~/.ssh/config`).

## Verification performed

- `systemd-analyze --user verify` -> exit 0.
- `systemctl --user is-enabled` -> `enabled`; `is-active` -> `active`;
  `WantedBy=default.target`; `Linger=yes`.
- `ss -ltn` shows `127.0.0.1:31415` and `[::1]:31415`; `GET /v1/models` through
  the tunnel -> **HTTP 200**.
- **Restart resilience:** `kill -9` on the unit's `MainPID` -> systemd logged
  `Scheduled restart job, restart counter is at 1`, new PID, port listening again,
  `HTTP 200`.
- **Reboot survival:** not actually rebooted (that would disrupt the machine).
  Verified by the enablement wiring instead: the `default.target.wants` symlink exists
  and `Linger=yes` is set, so the unit starts at boot without a login session.

## OpenCode config: is there a conflict?

`opencode debug config` shows OpenCode loading **both** global documents and
merging them:

| Source | Provides |
|---|---|
| `~/.config/opencode/opencode.json` (CLI-written) | `model: freellmapi/auto`, provider `freellmapi` -> `192.168.2.32:31415/v1` |
| `~/.config/opencode/opencode.jsonc` (hand-written) | providers `eltonsvllm-free`, `eltonsvllm-paid` -> `localhost:4000/v1` |

There are **no duplicate provider IDs** and no `model` key in the `.jsonc`, so
nothing is overwritten: `freellmapi/auto` stays the default and all three providers
stay selectable. LiteLLM on `localhost:4000` is still up (`/v1/models` -> 200).

Why this must be left alone: `setup-opencode` owns `opencode.json` and rewrites it
on each run. Do **not** add a `freellmapi` block to `opencode.jsonc` — that would
create a real duplicate/conflicting definition, and `.jsonc` merges later (it wins on
shared keys). The CLI also warns to remove any *project-level*
`opencode.json` with a `freellmapi` entry; there is none in this repo (checked root
and `.opencode/`).

## Security notes

- The `/etc/hosts` line `192.168.2.32 win081g9oh` is a **static alias**: it goes stale if
  the Windows box gets a different DHCP lease. A static reservation on the router is the
  durable fix for both the name and the IP.
- The unified key is stored in plaintext in `~/.config/freellmapi/env` (mode 600) and
  in `~/.config/opencode/opencode.json` + `auth.json` by the CLI's own design.
- Once the tunnel is up, `127.0.0.1:31415` on a Linux host reaches the router, so the
  Windows command works verbatim on machines running the unit.
