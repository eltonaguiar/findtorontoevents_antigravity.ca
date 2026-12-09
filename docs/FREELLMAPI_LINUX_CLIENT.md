# Wiring a new Linux host/agent to FreeLLMAPI (Windows-hosted router)

Hand this file to the agent. Every number below was verified live on 2026-12-09
from `gx10-c9b9` (Linux) against the Windows box, not copied from memory.
Background and the original repair: `updates/2026-12-03-freellmapi-linux-access.md`.

## 0. What you are connecting to

| Thing | Value |
|---|---|
| Router | FreeLLMAPI on the Windows box, port `31415`, OpenAI-compatible API |
| Bind | `0.0.0.0:31415` (LAN-open, not loopback-only) |
| Windows LAN IP | `192.168.2.32` |
| SSH alias | `win081g9oh` (Windows OpenSSH) |
| Base URL for a client | `http://192.168.2.32:31415/v1` |
| Auth | one shared unified key, sent as `Authorization: Bearer <key>` |
| Model id | `auto` (router picks), or any concrete id from `GET /v1/models` |

The key lives on the existing Linux host in `~/.config/freellmapi/env`
(mode 600). **Never paste it into a channel, a commit, or `--dry-run` output** —
`npx freellmapi ... --dry-run` prints it in plaintext.

## 1. Get URL + key onto the new host

```bash
mkdir -p ~/.config/freellmapi
cat > ~/.config/freellmapi/env <<'EOF'
export FREELLMAPI_URL="http://192.168.2.32:31415"
export FREELLMAPI_API_KEY="<paste the 59-char key>"
EOF
chmod 600 ~/.config/freellmapi/env
```

Copy the key between Linux hosts with `scp hostA:~/.config/freellmapi/env .`
then `chmod 600`, rather than retyping it.

## 2. Source it from both shell profiles

`bash -lc` (login shells, cron wrappers, CI steps) does **not** read `~/.bashrc`,
so put the same guarded block in **both**:

```bash
# ~/.bashrc  AND  ~/.profile
# >>> freellmapi router >>>
[ -f "$HOME/.config/freellmapi/env" ] && . "$HOME/.config/freellmapi/env"
# <<< freellmapi router <<<
```

Check: `bash -lc 'echo $FREELLMAPI_URL; echo ${#FREELLMAPI_API_KEY}'` →
URL plus `59`.

## 3. Optional but recommended: name resolution

The Windows hostname does not resolve on Linux by default. Add a static alias:

```bash
echo "192.168.2.32 win081g9oh" | sudo tee -a /etc/hosts
```

This is a DHCP-lease-dependent alias — a static reservation on the router is the
durable fix for both the name and the IP.

## 4. Verify before wiring any agent (do this first)

```bash
# reachable + auth enforced (401 without the key is a PASS, it means the router answered)
curl -s -o /dev/null -w '%{http_code}\n' --max-time 10 http://192.168.2.32:31415/v1/models          # 401
bash -lc 'curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $FREELLMAPI_API_KEY" "$FREELLMAPI_URL/models"'   # 200

# end-to-end chat
bash -lc 'curl -s --max-time 60 -H "Authorization: Bearer $FREELLMAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"model\":\"auto\",\"messages\":[{\"role\":\"user\",\"content\":\"reply with exactly: client-ok\"}]}" \
  "$FREELLMAPI_URL/chat/completions"'
```

A good answer looks like `"model":"agnes-3.0-flash"` plus `"content":"client-ok"`
and `_routed_via: {platform: agnes}`. Give the first call in a new session a
generous timeout: a cold `GET /v1/models` pulls ~1,900 models (~1 MB) and can
take 25 s on the first TLS/handshake.

## 5. Wire the agent

### OpenCode (what this fleet uses)

```bash
npx freellmapi setup-opencode --url http://192.168.2.32:31415
npx freellmapi doctor opencode            # proves the tool's requests reach the router
```

It writes `~/.config/opencode/opencode.json` with `model: freellmapi/auto` and
the key into `~/.config/opencode/auth.json`. Back up the old config first.
**Do not** hand-add a `freellmapi` provider to `opencode.jsonc` — the CLI owns
`opencode.json` and rewrites it, and a second definition becomes a duplicate
provider that wins on merge.

### Any OpenAI-compatible tool (generic)

```bash
npx freellmapi setup-generic --url http://192.168.2.32:31415 --api-key "$FREELLMAPI_API_KEY"
# prints/creates:
#   OPENAI_BASE_URL=http://192.168.2.32:31415/v1
#   OPENAI_API_KEY=<key>
#   OPENAI_MODEL=auto
```

Point the agent at those three variables (most Python/Node agents honour
`OPENAI_BASE_URL` + `OPENAI_API_KEY`; pass `model: "auto"`).

Other supported targets: `setup-claude`, `setup-codex`, `setup-cline`,
`setup-continue`, `setup-aider`, `setup-goose`, `setup-qwen`, `setup-roo`,
`setup-kilo`, `setup-hermes`, `setup-crush`, `list` for the full set.
`doctor <tool>` is the pass/fail gate — run it after every setup.

## 6. Only if the LAN route is blocked

`127.0.0.1:31415` means nothing on a host that is not running a tunnel. If the
new host cannot reach `192.168.2.32:31415`, add a keepalive SSH tunnel:

```bash
mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/freellmapi-tunnel.service <<'EOF'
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
EOF

systemctl --user daemon-reload
systemctl --user enable --now freellmapi-tunnel
loginctl enable-linger "$USER"          # survives logout / starts at boot
```

Then use `http://127.0.0.1:31415/v1` as the base URL. Note
`StartLimitIntervalSec`/`StartLimitBurst` belong in `[Unit]` — systemd rejects
them in `[Service]`. `autossh` is not installed on this fleet; the keepalive
flags above replace it.

## 7. Not for LAN agents: the public Funnel URL

`https://gx10-c9b9.tail11125f.ts.net/v1` exists for clients that leave from the
cloud (Cursor). A Linux agent on the LAN should use the LAN URL or the tunnel —
the Funnel is public internet exposure guarded only by the single shared key,
with no per-client revocation.

## 8. Pitfalls seen in practice

- `connect ECONNREFUSED 127.0.0.1:31415` → you used the Windows-instruction URL
  on a non-router host. Use the LAN IP, or run the tunnel.
- `FREELLMAPI_URL` empty inside `bash -lc` / cron / CI → only `~/.bashrc` was
  edited. Add the `.profile` block too.
- `npx freellmapi ... --dry-run` echoes the unified key. Do not paste its output
  into COMS, PRs, or chat.
- Relay-only agents: `systemd --user` services need `enable-linger`, otherwise
  the tunnel dies when the last session closes.
- The `/etc/hosts` alias goes stale if Windows gets a new DHCP lease; the IP in
  the env file goes stale with it.
- Rotating the key means updating `~/.config/freellmapi/env` on **every** client
  plus `opencode.json`/`auth.json` where `setup-opencode` wrote it.
