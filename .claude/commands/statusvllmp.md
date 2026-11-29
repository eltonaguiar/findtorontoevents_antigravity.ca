---
description: Show LiteLLM proxy status for BOTH proxies (:4000 and :4001) — process, health, key-load count, registered model groups, recent log tail.
---

Report status of both LiteLLM proxies. Run these in parallel and summarize:

For :4000 (repo proxy, /tmp/litellm_proxy.log):
1. `pgrep -af 'litellm.*--port 4000'` — PID(s) and command line
2. `curl -s -m 3 http://localhost:4000/health/liveliness` — liveness
3. `curl -s -m 3 http://localhost:4000/health/readiness` — readiness JSON
4. `curl -s -m 3 http://localhost:4000/v1/models | python3 -c "import sys,json;d=json.load(sys.stdin);print('\\n'.join(sorted({m['id'] for m in d['data']})))"` — registered model group names
5. `tail -5 /tmp/litellm_proxy.log`

For :4001 (freellm proxy, journald):
6. `pgrep -af 'litellm.*--port 4001'` — PID(s) and command line
7. `curl -s -m 3 http://localhost:4001/health/liveliness` — liveness
8. `curl -s -m 3 http://localhost:4001/health/readiness` — readiness JSON
9. `curl -s -m 3 http://localhost:4001/v1/models | python3 -c "import sys,json;d=json.load(sys.stdin);print('\\n'.join(sorted({m['id'] for m in d['data']})))"` — registered model group names
10. `journalctl --user -u freellm-proxy.service --no-pager -n 5`

Format the summary as two blocks: ":4000 — RUNNING/DOWN · PID · health · model-group list" and ":4001 — RUNNING/DOWN · PID · health · model-group list". Surface any port that is DOWN and suggest the matching start command (`/startvllmp` for :4000, `/startfreellm` for :4001).
