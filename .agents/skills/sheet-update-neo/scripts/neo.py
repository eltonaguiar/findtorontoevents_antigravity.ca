#!/usr/bin/env python3
"""neo MCP driver (BrowserOS neo via SSH tunnel 127.0.0.1:9010).
Usage:
   neo.py list
   neo.py call <tool> '<json-args>'
Tested 2026-12-15 (mimo seat). Requires tunnel:
   ssh -f -N -L 9010:127.0.0.1:9010 win081g9oh
"""
import json, sys, urllib.request, re

URL = "http://127.0.0.1:9010/mcp"
HEADERS = {"Content-Type": "application/json",
           "Accept": "application/json, text/event-stream"}
SESSION = [None]

def post(payload, timeout=60):
    data = json.dumps(payload).encode()
    headers = dict(HEADERS)
    if SESSION[0]:
        headers["Mcp-Session-Id"] = SESSION[0]
    req = urllib.request.Request(URL, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        sid = r.headers.get("Mcp-Session-Id")
        if sid:
            SESSION[0] = sid
        body = r.read().decode()
    for m in re.finditer(r'data:\s*(\{.*?\})\s*(?=\n|$)', body, re.S):
        try:
            obj = json.loads(m.group(1))
            if "id" in obj or "result" in obj:
                return obj
        except Exception:
            pass
    m2 = re.search(r'(\{.*\})\s*$', body, re.S)
    if m2:
        return json.loads(m2.group(1))
    raise ValueError(f"No JSON in body: {body[:400]}")

def init():
    res = post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                           "clientInfo": {"name": "agy-sheet-writer", "version": "0.1"}}})
    info = res.get("result", {}).get("serverInfo", {})
    try:
        post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
    except Exception:
        pass
    return info

def call(tool, args, timeout=90):
    res = post({"jsonrpc": "2.0", "id": 99, "method": "tools/call",
                "params": {"name": tool, "arguments": args}}, timeout=timeout)
    return res

def text_of(res):
    try:
        parts = res["result"]["content"]
        return "\n".join(p.get("text", "") for p in parts)
    except Exception:
        return json.dumps(res)[:2000]

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    info = init()
    print("SERVER:", info)
    if cmd == "list":
        res = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = res.get("result", {}).get("tools", [])
        print(f"{len(tools)} tools:")
        for t in tools:
            print(f"  - {t.get('name')}: {(t.get('description') or '')[:100]}")
    elif cmd == "call":
        tool = sys.argv[2]
        args = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
        print(text_of(call(tool, args))[:4000])
