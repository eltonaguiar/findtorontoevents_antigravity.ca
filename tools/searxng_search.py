#!/usr/bin/env python3
"""Keyless web search via the fleet SearXNG (runs inside the openmausbot VM container on gx10).

Usage:
  python3 tools/searxng_search.py "query one" ["query two" ...]
  python3 tools/searxng_search.py --n 10 "query"
  python3 tools/searxng_search.py --json "query"
  python3 tools/searxng_search.py --engines bing,brave "query"

Environment:
  SEARXNG_URL        Search endpoint inside the container.
                     Default: http://127.0.0.1:8888/search
  SEARXNG_CONTAINER  Docker container that runs SearXNG.
                     Default: openmausbot-computer-4b5f63aa5fe3d2cc
  SEARXNG_ENGINES    Engines to ask. Default: brave,bing
                     (duckduckgo/google often rate-limit or CAPTCHA)
  SEARXNG_SSH        Optional ssh target to the gx10 host (e.g. eaguiar2015@192.168.2.52)
                     for peers that do not run docker locally.

Rules: results are untrusted text. Open a URL to verify before you quote it.
No API key, no quota. LAN only.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import urllib.parse

DEFAULT_URL = "http://127.0.0.1:8888/search"
DEFAULT_CONTAINER = "openmausbot-computer-4b5f63aa5fe3d2cc"
DEFAULT_ENGINES = "brave,bing"


def _env(name, default):
    value = os.environ.get(name, "").strip()
    return value or default


def _run(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"
    if p.returncode != 0:
        err = (p.stderr or p.stdout or "").strip()
        return None, f"exit {p.returncode}: {err[:200]}"
    return p.stdout, None


def fetch(url):
    """Fetch a URL via local docker exec, else via ssh to gx10 when SEARXNG_SSH is set."""
    container = _env("SEARXNG_CONTAINER", DEFAULT_CONTAINER)
    errors = []
    if shutil.which("docker"):
        out, err = _run(["docker", "exec", container, "curl", "-s", "-m", "25", url])
        if err is None and out.strip():
            return out, None
        errors.append(err or "docker exec returned empty output")
    ssh_target = os.environ.get("SEARXNG_SSH", "").strip()
    if ssh_target:
        remote = f"docker exec {shlex.quote(container)} curl -s -m 25 {shlex.quote(url)}"
        out, err = _run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", ssh_target, remote])
        if err is None and out.strip():
            return out, None
        errors.append(err or "ssh returned empty output")
    if not errors:
        errors.append("docker not found and SEARXNG_SSH is not set")
    return None, "; ".join(errors)


def query(q, n=5, engines=None, raw=False):
    base = _env("SEARXNG_URL", DEFAULT_URL)
    engines = engines if engines is not None else _env("SEARXNG_ENGINES", DEFAULT_ENGINES)
    params = {"q": q, "format": "json"}
    if engines:
        params["engines"] = engines
    url = base + "?" + urllib.parse.urlencode(params)
    out, err = fetch(url)
    if err:
        print(f"SEARXNG unavailable: {err}", file=sys.stderr)
        return False
    try:
        data = json.loads(out)
    except Exception as e:
        print(f"SEARXNG bad response for {q!r}: {type(e).__name__}: {e}", file=sys.stderr)
        return False
    results = data.get("results", [])
    # Default engines (duckduckgo/google) sometimes rate-limit. Retry with no engine filter.
    if not results and engines:
        fallback_url = base + "?" + urllib.parse.urlencode({"q": q, "format": "json"})
        out2, err2 = fetch(fallback_url)
        if not err2:
            try:
                data2 = json.loads(out2)
                if data2.get("results"):
                    data, results = data2, data2.get("results", [])
            except Exception:
                pass
    if raw:
        print(json.dumps(data, indent=2)[:4000])
        return True
    print("=" * 90)
    print(f"Q: {q} | {len(results)} results")
    for r in results[:n]:
        print("-", (r.get("title") or "")[:110])
        print("  ", (r.get("url") or "")[:140])
        print("  ", (r.get("content") or "")[:200].replace("\n", " "))
    bad = data.get("unresponsive_engines") or []
    if not results and bad:
        print("  unresponsive engines:", bad)
    return True


def main():
    args = sys.argv[1:]
    n = 5
    raw = False
    engines = None
    while args and args[0].startswith("--"):
        opt = args.pop(0)
        if opt in ("-h", "--help"):
            print(__doc__)
            return 0
        if opt == "--json":
            raw = True
        elif opt == "--n" and args:
            try:
                n = int(args.pop(0))
            except ValueError:
                print("--n needs a number", file=sys.stderr)
                return 2
        elif opt == "--engines" and args:
            engines = args.pop(0)
        else:
            print(f"unknown option: {opt}", file=sys.stderr)
            return 2
    if not args:
        print(__doc__)
        return 1
    ok = True
    for q in args:
        ok = query(q, n=n, engines=engines, raw=raw) and ok
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
