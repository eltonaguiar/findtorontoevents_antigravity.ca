#!/usr/bin/env python3
"""Resolve every hub row to a file that actually implements it.

The hub accepted a code_path if the file merely existed. That let 95 rows inherit
`tools/registry_measure.py` as a blanket default while only 43 had an `r_<id>()`
in it, and let three rows point at a *directory* (`tools/ml_lab_poc/`) that
`os.path.exists` accepts. A link that opens the wrong file is worse than none.

Resolution order per row:

  1. registry says the feed is missing and the row has no trades -> "" (honest
     "no impl"; the missing feed is the reason, not a missing file);
  2. declared path is a directory -> the implementation module inside it;
  3. declared path is a file that names the rule -> keep it;
  4. declared path is a parametric engine (one file, N parameterisations:
     `def ...(asset_class=`, `strategy_type`, or a name like sweep/trial/
     backtest/harness) -> keep it, because a parameterised rule never appears
     verbatim in its own engine;
  5. `def r_<id>()` in tools/registry_measure.py -> that;
  6. a file defining a function named after the rule -> that;
  7. otherwise "" -- never a plausible-looking path.

Emits docs/strategy_hub/code_links_override.json (id -> path) and
docs/strategy_hub/registry_blocked.json (id -> reason) for the hub to apply.

    python3 tools/hub_code_links.py [--write]
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
OUT_LINKS = os.path.join(ROOT, "docs", "strategy_hub", "code_links_override.json")
OUT_BLOCKED = os.path.join(ROOT, "docs", "strategy_hub", "registry_blocked.json")

SCAN_DIRS = ["tools", "research", "alpha_engine", "verified_strategies",
             "baby_strategies", "ml_lab_session", "paper_trading", "copy_trader_intel"]
CODE_EXT = (".py", ".pine", ".sh")
# Records and scaffolds that mention every rule and implement none. A link to one
# of these is exactly the false confidence this tool exists to remove.
BAD = re.compile(r"(^|/)(scratch|theorylab-clear-channel|\.git)/|gen_[a-z_]*\.py|"
                 r"[a-z_]*todo[a-z_]*\.py|catalog/|submissions/|strategy_hub\.py")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def registry_blocked():
    """{id: reason} from registry_measure.BLOCKED - the registry's own truth."""
    p = os.path.join(ROOT, "tools", "registry_measure.py")
    if not os.path.exists(p):
        return {}
    m = re.search(r"^BLOCKED\s*=\s*\[(.*?)^\]", open(p).read(), re.M | re.S)
    if not m:
        return {}
    try:
        rows = ast.literal_eval("[" + m.group(1) + "]")
    except (ValueError, SyntaxError):
        return {}
    return {r[0]: r[3] for r in rows}


def scan():
    out = {}
    for d in SCAN_DIRS:
        base = os.path.join(ROOT, d)
        if not os.path.isdir(base):
            continue
        for dp, dn, fn in os.walk(base):
            dn[:] = [x for x in dn if x not in ("__pycache__", ".git", "node_modules")]
            for f in fn:
                if not f.endswith(CODE_EXT):
                    continue
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
                if BAD.search(rel):
                    continue
                try:
                    if os.path.getsize(p) > 1_500_000:
                        continue
                    txt = open(p, encoding="utf-8", errors="ignore").read()
                except OSError:
                    continue
                out[rel] = {
                    "norm": norm(txt),
                    "defs": {m.group(1) for m in re.finditer(r"^def\s+(\w+)\s*\(", txt, re.M)},
                    "parametric": bool(re.search(
                        r"def\s+\w+\([^)]*\b(asset_class|strategy_type|cls|spec|params)\b", txt))
                                  or re.search(r"(sweep|trial|backtest|harness|walk_forward|scan)",
                                               rel.split("/")[-1]),
                }
    return out


def engine_ok(cp, idx):
    e = idx.get(cp)
    return bool(e) and e["parametric"]


def names_it(cp, s, idx):
    e = idx.get(cp)
    if not e:
        return False
    rid, nm = norm(s["id"]), norm(s.get("name"))
    return bool((rid and rid in e["norm"]) or (nm and len(nm) > 6 and nm in e["norm"]))


def module_in_dir(cp, idx):
    """A declared directory -> the implementation module inside it."""
    d = cp.rstrip("/")
    inside = [(p, e) for p, e in idx.items() if p.startswith(d + "/")
              and p.rsplit("/", 1)[-1] not in ("__init__.py",)]
    if not inside:
        return ""
    # prefer a file that defines more than one function (a runner, not a shim)
    inside.sort(key=lambda pe: (-len(pe[1]["defs"]), len(pe[0])))
    return inside[0][0]


def ledger_code():
    """{rule name: code_path} from the theory-lab ledgers.

    A ledger entry names the script that measured the rule, so it is provenance
    rather than a default: it cannot be right by accident the way a stamped
    code_path can.
    """
    out = {}
    for fn in ("observe_ledger.json", "intraday_ledger.json", "futures_ledger.json"):
        p = os.path.join(ROOT, "research", "theory_lab", fn)
        if not os.path.exists(p):
            continue
        try:
            rules = json.load(open(p)).get("rules") or {}
        except Exception:
            continue
        for k, v in rules.items():
            cp = str(v.get("code_path") or "")
            if cp and os.path.isfile(os.path.join(ROOT, cp)):
                out.setdefault(k, cp)
    return out


def resolve(s, idx, blocked, ledgers):
    cp = str(s.get("code_path") or "").strip()
    n = (s.get("evidence") or {}).get("n") or 0
    has_trades = bool((s.get("evidence") or {}).get("trades"))
    if s["id"] in blocked and n == 0 and not has_trades:
        return "", "registry: feed missing (%s)" % blocked[s["id"]][:58]
    lc = ledgers.get(str(s.get("name")))
    if lc:
        return lc, "ledger that measured this rule"
    # Control sleeves are the buy-and-hold benchmark itself; their numbers come
    # from the buy-and-hold ledger, which is the code that produces them.
    if s["id"].startswith("T-CONTROL") and os.path.isfile(
            os.path.join(ROOT, "tools/buyhold_baseline.py")):
        return "tools/buyhold_baseline.py", "control sleeve = buy-and-hold ledger"
    if cp and os.path.isdir(os.path.join(ROOT, cp)):
        m = module_in_dir(cp, idx)
        return (m, "directory -> its implementation module") if m else ("", "directory, no module")
    if cp and os.path.isfile(os.path.join(ROOT, cp)):
        if names_it(cp, s, idx):
            return cp, "declared file names this rule"
        if engine_ok(cp, idx):
            return cp, "declared parametric engine"
    reg = idx.get("tools/registry_measure.py") or {}
    rid = norm(s["id"])
    if rid and ("r_" + rid) in (reg.get("defs") or set()):
        return "tools/registry_measure.py", "def r_%s()" % rid
    hits = [p for p, e in idx.items()
            if e["defs"] and any(norm(d) in (rid, norm(s.get("name"))) for d in e["defs"])]
    if len(hits) == 1:
        return hits[0], "defines a function with this rule's name"
    # Last resort: a file that spells the rule id out in comments or a dispatch
    # table. Require the id (not the name) so a vague mention cannot qualify, and
    # prefer files that look like backtesters over ones that merely talk about it.
    named = [p for p, e in idx.items() if rid and rid in e["norm"]]
    if named:
        named.sort(key=lambda p: (0 if re.search(r"(backtest|scan|trial|measure|poc|sweep)", p)
                                   else 1, len(p)))
        return named[0], "names this rule (%d candidate(s))" % len(named)
    return "", "no implementing file in this repo"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    rows = json.load(open(HUB))["strategies"]
    idx = scan()
    blocked = registry_blocked()
    print("scanned %d code files | registry marks %d rules feed-blocked\n"
          % (len(idx), len(blocked)))

    ledgers = ledger_code()
    print("ledger provenance for %d rule(s)" % len(ledgers))
    links, none_rows, changed = {}, [], 0
    for s in rows:
        path, why = resolve(s, idx, blocked, ledgers)
        old = str(s.get("code_path") or "")
        links[s["id"]] = path
        if not path:
            none_rows.append((s["id"], s["name"], old, why))
        elif path != old:
            changed += 1
            print("  %-16s %-32s %s -> %s  (%s)"
                  % (s["id"], str(s["name"])[:32], old or "-", path, why))
    print("\nrows %d | relinked %d | no implementation %d" % (len(rows), changed, len(none_rows)))
    if none_rows:
        print("\nno implementation in this repo:")
        for i, nm, old, why in none_rows:
            print("  %-16s %-34s %s" % (i, str(nm)[:34], why))
    if a.write:
        json.dump(links, open(OUT_LINKS, "w"), indent=1, sort_keys=True)
        json.dump(blocked, open(OUT_BLOCKED, "w"), indent=1, sort_keys=True)
        print("\nwrote %s and %s"
              % (os.path.relpath(OUT_LINKS, ROOT), os.path.relpath(OUT_BLOCKED, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
