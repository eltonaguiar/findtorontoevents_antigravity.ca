#!/usr/bin/env python3
"""Regenerable census of `secrets.X` names referenced by workflows but absent
from the repo secret store (issue #2116). Read-only; prints names/counts only.

Usage: python scripts/check_missing_secrets.py [--ref origin/main] [--repo OWNER/REPO]
"""
import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict

REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
PAT = re.compile(r"\$\{\{\s*secrets\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def run(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="origin/main")
    ap.add_argument("--repo", default=REPO)
    a = ap.parse_args()

    files = sorted(f for f in run("git", "ls-tree", "--name-only", a.ref,
                                  ".github/workflows/").split("\n")
                   if f.endswith(".yml"))
    refs = defaultdict(int)
    sample = {}
    for f in files:
        for line in run("git", "show", f"{a.ref}:{f}").splitlines():
            if line.lstrip().startswith("#"):
                continue
            for n in PAT.findall(line):
                if n == "GITHUB_TOKEN":
                    continue
                refs[n] += 1
                sample.setdefault(n, f)

    store = {s["name"] for s in json.loads(
        run("gh", "secret", "list", "--repo", a.repo, "--json", "name"))}
    absent = sorted((n for n in refs if n not in store),
                    key=lambda n: (-refs[n], n))

    print(f"ref: {a.ref} ({run('git', 'rev-parse', '--short', a.ref).strip()})")
    print(f"workflow files scanned: {len(files)}")
    print(f"secrets in store: {len(store)}")
    print(f"distinct secrets referenced: {len(refs)}")
    print(f"absent from store: {len(absent)}")
    print(f"total reference sites to absent names: {sum(refs[n] for n in absent)}")
    print()
    print("| name | refs | sample file |")
    print("|---|---|---|")
    for n in absent:
        print(f"| `{n}` | {refs[n]} | `{sample[n]}` |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
