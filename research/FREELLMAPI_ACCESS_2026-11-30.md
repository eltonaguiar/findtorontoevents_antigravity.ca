# freellmapi access (2026-11-30)

- Service: FreeLLMAPI desktop app on the Windows box (win081g9oh, 192.168.2.32).
- Bind: **127.0.0.1:31415 only** — the LAN IP/port is firewalled from Linux (curl returns 000).
- Working access: run the request **on Windows over SSH**, no new port forwards:
  `ssh win081g9oh "curl -s http://127.0.0.1:31415/v1/chat/completions -H 'Authorization: Bearer <key>' -H 'Content-Type: application/json' -d @C:/Users/zerou/prompt.json"`
- Key: unified key supplied by the operator; stored outside the repo. Never commit it.
- Models: `GET /v1/models` returned **740** entries; `auto` routes (observed `qwen3-8-27b`, `qwen3.8-flash`,
  `agnes-3.0-flash`); `fusion` (panel + judge) exists; `claude-opus-4-5` was reported disabled.
- Endpoints: `/v1/chat/completions`, `/v1/responses`, `/v1/messages` (Anthropic-style), `/v1/embeddings`.
- Verified: models HTTP 200; chat HTTP 200 with exact content `WINDOWS_OK`.

## Update 2026-12-03: the LAN bind IS reachable from Linux now

The 2026-11-30 note above is stale. Re-checked 2026-12-03:

- `netstat -ano | findstr :31415` on Windows shows **`0.0.0.0:31415` LISTENING** — the app is no
  longer loopback-only.
- From Linux: `curl http://192.168.2.32:31415/v1/models` -> **HTTP 200**, and
  `POST /v1/chat/completions` -> **HTTP 200** (`auto` routed to `agnes-3.0-flash`).
- So **no SSH tunnel is needed** for host-to-host use:
  `npx freellmapi setup-opencode --url http://192.168.2.32:31415`
  writes `~/.config/opencode/opencode.json` with `baseURL: http://192.168.2.32:31415/v1`.
- `127.0.0.1:31415` is still correct **only on the Windows box**. From Linux it fails with
  `connect ECONNREFUSED 127.0.0.1:31415` (`nothing listening on 31415` locally), which is the
  usual symptom of copying the Windows command verbatim.
- The hostname `win081g9oh` did **not** resolve on Linux (SSH alias only). Fixed 2026-12-03
  with `192.168.2.32 win081g9oh` in `/etc/hosts`; `http://win081g9oh:31415/v1/models` now
  returns HTTP 200. It is still a static alias, so a router DHCP reservation is the durable fix.
- Env-var form (no `--url` needed): `FREELLMAPI_URL`, `FREELLMAPI_API_KEY`,
  `FREELLMAPI_DASHBOARD_TOKEN` (keys command only).
- The CLI writes the API key **in plaintext** into `opencode.json`; note that an unrelated
  `~/.config/opencode/opencode.jsonc` already exists on this host, so check precedence between
  the two files before relying on the generated one.
