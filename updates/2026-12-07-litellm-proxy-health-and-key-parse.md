# litellm proxy: liveness probe, port-aware guard, rotation-aware key labels

**Date:** 2026-12-07
**Source:** `d02-strategies-crossref-20261205` working tree (uncommitted), salvaged onto `main`
**File:** `tools/start_litellm_proxy.sh`

Three separate defects in one launcher, all of which produced a proxy that
"started" while being unusable — the worst failure mode for a service other
agents depend on.

## 1. `/health` is the wrong probe

`proxy_healthy()` polled `http://127.0.0.1:PORT/health` with a 1.5s timeout.

With `LITELLM_MASTER_KEY` set — as the systemd unit does — `/health` answers
**401** without a bearer token. With a token it fans out to every configured
provider, so it can take many seconds or fail while a provider is cold. Either
way the launcher concluded "not healthy" for a proxy that was serving fine.

Fixed: probe `/health/liveliness`, which is unauthenticated, cheap, and returns
200 whenever the process is serving. Timeout raised 1.5s → 2.0s.

## 2. `pgrep` cannot tell two proxies apart

```
if pgrep -f "litellm --config" >/dev/null 2>&1; then
  echo "already running; skipping restart."; exit 0
fi
```

This box runs more than one litellm proxy (`:4000`, `:4001`). `pgrep -f`
matches *any* of them, so starting on a **free** port was declared
"already running" and the launcher exited 0 without starting anything.

Fixed: `port_listening()` asks whether *this* port is bound —
`ss -ltnH "sport = :${PORT}"` when `ss` exists, else a `bind()` probe in
Python. If the port is bound but `/health` did not answer, the script now
**exits 1** with a message instead of pretending success: the systemd unit
caps restarts at 5-in-5-min, so a genuinely broken listener surfaces as a
failed unit rather than a silent no-op.

The comment block records the two earlier attempts so the next fixer does not
re-introduce them:
- v1 `pgrep -f "litellm --config"` → matched other proxies.
- v2 `ss -ltn | grep -q ": "` → the literal `": "` was a placeholder the port
  variable never got interpolated into, so it matched every listening socket.

## 3. Key labels rotated in place were dropped

`parse_key()` matched the credential label with `line == lbl` (exact). Rotation
annotates labels **in place** in the keys file:

```
DEEPSEEK_API- ROTATED DEC 5 2026
BLUESMIND API KEY, BLUEMINDS_API_KEY
```

Neither matches the expected `DEEPSEEK_API_KEY` / `BLUESMIND_API_KEY` exactly,
so both silently produced an empty value and those providers shipped with **no
credentials at all** — with no error, because an empty value is a valid state
for the parser.

Fixed: two passes. Pass 0 is the exact match (keeps `GROK:` and `GROK_SUPER`
distinct); pass 1 falls back to a prefix match, so an annotated label still
resolves. The existing skip rules (blank, ALL_CAPS heading, trailing `:`, URL
annotation, `===` rule) still apply to the value line.

## Verification

```
bash -n tools/start_litellm_proxy.sh      # syntax OK
```

Behavioural claims above are traced to the code paths in the diff; this change
was **not** exercised against a live multi-port proxy setup in this session.
The port guard and the liveness URL are directly observable, but the
rotation-annotation case is reasoned from the file format, not replayed
end-to-end. Anyone with the keys file can confirm the two-pass match by
checking the parsed label set before/after.
