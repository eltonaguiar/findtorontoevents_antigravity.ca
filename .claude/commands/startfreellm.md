---
description: Start the FreeLLM proxy on :4001 (systemd unit freellm-proxy.service).
---

Start the FreeLLM rotating proxy on port 4001.

1. `systemctl --user is-active freellm-proxy.service` — if active, report "already running" and stop.
2. Otherwise `systemctl --user start freellm-proxy.service`.
3. Wait 3s, then `curl -s -m 5 http://localhost:4001/health/liveliness` — expect `"I'm alive!"`.
4. `curl -s -m 5 http://localhost:4001/v1/models | python3 -c "import sys,json;d=json.load(sys.stdin);print(len(d['data']),'models')"`.
5. Report: PID, health, model count, log location (`journalctl --user -u freellm-proxy.service`).

Do NOT run `tools/start_freellm_proxy.sh` directly unless systemd is unavailable — prefer the unit. Never use broad `pkill -f litellm` (it can kill the :4000 proxy).