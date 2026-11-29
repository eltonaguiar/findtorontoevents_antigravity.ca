---
description: Stop the FreeLLM proxy on :4001 (systemd unit freellm-proxy.service) without touching :4000.
---

Stop the FreeLLM proxy on port 4001 only.

1. `pgrep -af 'litellm.*--port 4001'` — capture PID(s) for reporting.
2. `systemctl --user stop freellm-proxy.service`.
3. Wait 2s, then re-`pgrep` to confirm the :4001 process is gone.
4. `curl -s -m 3 http://localhost:4001/health/readiness` — should now fail (connection refused). If it still responds, flag that something else is bound to :4001.
5. Report: killed PID(s), confirmation port is free.

Do NOT use `pkill -f 'litellm'` — it is over-broad and can kill the :4000 proxy. Prefer the systemd unit or a port-specific kill.