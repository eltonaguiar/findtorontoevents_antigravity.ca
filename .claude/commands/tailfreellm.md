---
description: Tail the FreeLLM (:4001) proxy log (journald for freellm-proxy.service).
---

Show recent FreeLLM proxy activity. Default lines = 50 (override with $ARGUMENTS).

1. `journalctl --user -u freellm-proxy.service --no-pager -n ${ARGUMENTS:-50}`
2. Then a filtered re-pass to surface interesting events:
   `journalctl --user -u freellm-proxy.service --no-pager -n 500 | grep -iE '429|RateLimit|cooldown|AuthenticationError|TimeoutError|InternalServerError|fallback|api\\.[a-z]+\\.(com|net|cloud|ai|xyz)'`
3. Summarize: which upstreams are cooling, recurring errors, request volume.

Note: unlike :4000 (which logs to /tmp/litellm_proxy.log), :4001 logs via journald.