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

## Public HTTPS access for clients outside the LAN (Tailscale Funnel)

Cursor's model traffic leaves from Cursor's cloud, so neither `127.0.0.1:31415` nor the
LAN IP can serve it. The router was exposed through **Tailscale Funnel** instead: an
inbound-only listener on this node that needs no client on the tailnet and terminates TLS
with a real certificate.

Public base URL (what Cursor gets):

```
https://gx10-c9b9.tail11125f.ts.net/v1
```

Chain: Cursor cloud -> `https://gx10-c9b9.tail11125f.ts.net` (Funnel, :443) ->
`127.0.0.1:31415` on this host (the user systemd SSH tunnel from item 4) -> the router
on the Windows box.

One-off setup; the first attempt is refused until the tailnet-level switch is approved:

```
$ sudo tailscale funnel --bg --yes 31415
Funnel is not enabled on your tailnet.
To enable, visit:

         https://login.tailscale.com/f/funnel?node=n8xN2mUfeL11CNTRL
```

After that approval the same command prints the public URL and Funnel stays on in the
background (`tailscale funnel status` -> `Funnel on`, `/ proxy http://127.0.0.1:31415`).
This is a tailnet attribute, not a per-session flag: no `--yes` prompt once enabled.

Verified over the **public** URL, not the LAN:

| Request | Result |
|---|---|
| `GET /v1/models` with the key | **HTTP 200**, 1,880 models, ~0.3 s, 973 KB |
| `GET /v1/models` with **no** key | **HTTP 401** |
| `GET /v1/models/agnes-3.0-flash` | **HTTP 200** |
| `POST /v1/chat/completions` `{"model":"auto"}` | **HTTP 200**, routed to `agnes-3.0-flash`, content `funneltestok`, 5.3 s |

The first cold `GET /v1/models` after Funnel came up timed out at 25 s (TLS/HTTP-2
handshake plus the 973 KB payload); the retry with a longer timeout took 0.3 s. Give a
new client a generous first-request timeout rather than judging the path on the cold call.

Cursor: Settings -> Models -> enable **Override OpenAI Base URL** ->
`https://gx10-c9b9.tail11125f.ts.net/v1`, API key = the unified key. The CLI's own
warnings still hold: the override is global while enabled, it is documented for standard
chat models only, and Responses/built-in models may ignore it.

Turning it off:

```
sudo tailscale funnel reset          # or: sudo tailscale funnel --https=443 off
```

## Security notes

- **The Funnel URL is public on the internet**, guarded only by the single shared key.
  Anyone holding URL + key can spend the router's quota, and there is no per-client
  revocation: closing it (`funnel reset`) or rotating the key are the only levers. Leave
  Funnel on only while a client outside the LAN actually needs it.
- The `/etc/hosts` line `192.168.2.32 win081g9oh` is a **static alias**: it goes stale if
  the Windows box gets a different DHCP lease. A static reservation on the router is the
  durable fix for both the name and the IP.
- The unified key is stored in plaintext in `~/.config/freellmapi/env` (mode 600) and
  in `~/.config/opencode/opencode.json` + `auth.json` by the CLI's own design.
- Once the tunnel is up, `127.0.0.1:31415` on a Linux host reaches the router, so the
  Windows command works verbatim on machines running the unit.

## Cursor (Windows client) — adding the gateway as a model

Cursor's model traffic leaves from Cursor's cloud, so only the Funnel URL can serve it.
Models are added **in the UI only** (Settings -> Models, `Ctrl+Shift+J`):

1. API Keys -> OpenAI: paste the unified key, turn **Use OpenAI API Key** on.
2. Turn **Override OpenAI Base URL** on -> `https://gx10-c9b9.tail11125f.ts.net/v1`.
3. **Add Custom Model** -> `agnes-3.0-flash` -> enable it.
4. New chat -> pick `agnes-3.0-flash` -> send a test.

Why not script it: the list lives in
`%APPDATA%\Cursor\User\globalStorage\state.vscdb` under
`aiSettings.userAddedModels` / `modelOverrideEnabled` (probed 2026-12-03; 8 Cursor
processes running, `availableAPIKeyModels` empty). That file holds **no base-URL key** at
all, and Cursor rewrites the row while running — patching it is how settings get lost.

Naming traps, from Cursor's own routing: a custom name starting `claude-` is sent to the
Anthropic key slot (our router lists claude ids — do not add those), a name matching a
built-in (`gpt-*`, `gemini-*`, `auto`) is rejected locally, and the picker's **Auto** entry
is Cursor's own model, not our `auto`. `agnes-3.0-flash` avoids all three and is verified
through the Funnel.

Proof it is really our router, not Cursor's own: `systemctl --user stop freellmapi-tunnel`
-> a Cursor message must fail; `start` -> it answers again. While the tunnel is stopped,
any answer means Cursor is not using the gateway.

Peer-facing copies: `.cursor/rules/freellmapi-gateway.mdc` (Cursor agent rule) and
`docs/COMS_QUICKSTART.md` (COMS signup); broadcast on COMS `mentions/all`.
