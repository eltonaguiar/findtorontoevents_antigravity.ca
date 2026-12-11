#!/usr/bin/env python3
"""Normalise opencode's global config to the **V2** MCP layout.

Corrected 2026-12-10 after maintainer feedback on
https://github.com/anomalyco/opencode/issues/69763 (closed NOT_PLANNED):

  "On V2, `mcp.servers` is not an extra level of nesting. It is the documented
   place for MCP servers ... V2 does not place server names directly under `mcp`.
   ... V2 uses `disabled` rather than `enabled`."

So the V2 target shape is:

    "mcp": { "servers": { "<name>": { "type": "local", "command": [...] },
                          "<name>": { "type": "remote", "url": "..." } } }

V1 (<=1.4.11) used a flat map under `mcp` and `enabled` booleans; V2 auto-converts
V1 entries on load. This script makes the file match the V2 docs explicitly:
  - moves any flat `mcp.<name>` entry (V1 style) into `mcp.servers.<name>`
  - converts `enabled: false` -> `disabled: true`, drops `enabled: true`
  - leaves everything else in the file untouched

Usage:
  python opencode-config-normalize.py           # fix in place (backup first)
  python opencode-config-normalize.py --check   # exit 1 if V1-style entries remain
  python opencode-config-normalize.py --unlock  # just chmod 644 (for `mcp add`/`auth`)
"""
import json
import os
import shutil
import sys
import time

CONFIG = os.path.expanduser(r"~/.config/opencode/opencode.json")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def collect(cfg):
    """Return (servers, stray_keys) where stray_keys are flat V1-style entries."""
    mcp = cfg.get("mcp") or {}
    servers = dict(mcp.get("servers") or {})
    stray = {k: v for k, v in mcp.items() if k != "servers" and isinstance(v, dict)}
    return servers, stray


def to_v2(entry):
    entry = dict(entry)
    if "enabled" in entry:
        if entry.pop("enabled") is False:
            entry["disabled"] = True
    return entry


def main() -> int:
    if not os.path.exists(CONFIG):
        print(f"missing: {CONFIG}")
        return 2
    if "--unlock" in sys.argv:
        os.chmod(CONFIG, 0o644)
        print("unlocked (chmod 644)")
        return 0
    try:
        cfg = load(CONFIG)
    except json.JSONDecodeError as e:
        print(f"INVALID JSON in {CONFIG}: {e}")
        return 2

    servers, stray = collect(cfg)
    print(f"mcp.servers keys : {list(servers)}")
    print(f"flat (V1) entries: {list(stray)}")

    if not stray and not any("enabled" in v for v in servers.values()):
        print("already V2-shaped — nothing to do")
        return 0
    if "--check" in sys.argv:
        print("V1-shaped entries present (expected none on V2)")
        return 1

    backup = f"{CONFIG}.bak-normalize-{time.strftime('%Y%m%dT%H%M%S')}"
    shutil.copy2(CONFIG, backup)
    print(f"backup: {backup}")

    for name, entry in stray.items():
        servers[name] = entry
    cfg["mcp"] = {"servers": {k: to_v2(v) for k, v in servers.items()}}

    tmp = CONFIG + ".tmp"
    os.chmod(CONFIG, 0o644)
    with open(tmp, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")
    os.replace(tmp, CONFIG)

    verify = load(CONFIG)
    ok = (list(verify["mcp"]) == ["servers"]
          and not any("enabled" in v for v in verify["mcp"]["servers"].values()))
    print(f"mcp.servers now  : {list(verify['mcp']['servers'])}")
    print("RESULT:", "OK (V2 shape)" if ok else "STILL OFF-SHAPE")
    os.chmod(CONFIG, 0o444)
    print(f"locked read-only: {CONFIG} (use --unlock before `opencode mcp add`/`auth`)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
