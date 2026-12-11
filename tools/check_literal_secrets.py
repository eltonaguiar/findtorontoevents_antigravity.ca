#!/usr/bin/env python3
"""Ratchet: no NEW literal credentials in workflow files.

`livetrader2026` is committed 158 times across 58 files in a PUBLIC repo and is printed unmasked in
Actions logs (GitHub masks `${{ secrets.* }}`, never literals). `updates/2026-04-29-...-rotation-plan.md`
has tracked rotating it since April and is still "awaiting user approval". Rotation needs the server;
stopping the leak from growing does not.

This gate freezes today's set and fails on anything added later. It reports entries that disappeared so
the baseline can be tightened by deleting them - a ratchet that only ever holds a ceiling would let a
"fixed" file silently regress.

Usage:
  python tools/check_literal_secrets.py            # exit 1 on any new literal
  python tools/check_literal_secrets.py --tighten  # print baseline entries no longer present
  python tools/check_literal_secrets.py --self-test
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASELINE = os.path.join(ROOT, "fixes", "literal_secrets_baseline.json")
WF = os.path.join(ROOT, ".github", "workflows")

# env: NAME: literal   (skip ${{ ... }}, empty, and short values)
ENV_LINE = re.compile(r"^\s*([A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASS|ADMIN|WEBHOOK)[A-Z0-9_]*)\s*:\s*(.+?)\s*$")
# ?key=literal  or  &token=literal  inside run blocks / urls
URL_KEY = re.compile(r"[?&](key|token|password|secret|api_key)=([A-Za-z0-9_\-]{6,})")


def _value_part(val):
    """The credential value, with any YAML comment removed but quoted text preserved.

    A `#` starts a comment only when it is outside quotes and preceded by whitespace.
    Stripping on `\s+#` alone was a false negative: `REAL_SECRET: "abc #def"` lost
    everything from ` #` onward, leaving a 3-character "value" that fell under the
    length threshold and was never reported.
    """
    v = val.strip()
    if v[:1] in ('"', "'"):
        end = v.find(v[0], 1)
        return v[1:end] if end != -1 else v[1:]
    m = re.search(r"\s+#", v)
    return v[:m.start()] if m else v


def scan(root):
    """Return {(file, kind, name): count} for every literal credential found."""
    found = {}
    wf = os.path.join(root, ".github", "workflows")
    if not os.path.isdir(wf):
        return found
    for fn in sorted(os.listdir(wf)):
        if not fn.endswith((".yml", ".yaml")):
            continue
        with open(os.path.join(wf, fn), encoding="utf-8", errors="replace") as fh:
            body = fh.read()
        for line in body.splitlines():
            m = ENV_LINE.match(line)
            if m:
                name, val = m.group(1), m.group(2)
                # Strip an inline YAML comment before judging the value: without this,
                # `DISCORD_WEBHOOK: ""  # delivery disabled` reads as a literal, because the
                # quote-strip leaves the comment text (>= 6 chars) behind an EMPTY value.
                val = _value_part(val)
                v = val.strip().strip("\"'")
                if "${{" not in val and len(v) >= 6:
                    k = (fn, "env", name)
                    found[k] = found.get(k, 0) + 1
            for m2 in URL_KEY.finditer(line):
                k = (fn, "url", m2.group(1))
                found[k] = found.get(k, 0) + 1
    return found


def compare(found, baseline):
    """Return (new, grown, gone). `new` and `grown` fail; `gone` is reported for tightening."""
    allowed = {(e["file"], e["kind"], e["name"]): e["count"] for e in baseline.get("entries", [])}
    new = [(k, c) for k, c in found.items() if k not in allowed]
    grown = [(k, c, allowed[k]) for k, c in found.items() if k in allowed and c > allowed[k]]
    gone = [k for k in allowed if k not in found]
    return new, grown, gone


def self_test():
    """A new literal must fail; a baselined one must pass; a deletion must be reported."""
    import tempfile
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, ".github", "workflows"))
    wf = os.path.join(root, ".github", "workflows", "a.yml")

    def write(txt):
        with open(wf, "w", encoding="utf-8") as fh:
            fh.write(txt)

    baseline = {"entries": [{"file": "a.yml", "kind": "env", "name": "SM_ADMIN_KEY", "count": 1}]}
    write("env:\n  SM_ADMIN_KEY: knownvalue\n")
    new, grown, gone = compare(scan(root), baseline)
    problems = []
    if new or grown:
        problems.append(f"baselined literal should pass, got new={new} grown={grown}")
    if gone:
        problems.append(f"nothing should be gone yet, got {gone}")

    write("env:\n  SM_ADMIN_KEY: knownvalue\n  OTHER_TOKEN: brandnewvalue\n")
    new, grown, gone = compare(scan(root), baseline)
    if not new:
        problems.append("a NEW literal was not flagged")

    write("env:\n  SM_ADMIN_KEY: knownvalue\n  SM_ADMIN_KEY: knownvalue\n")
    new, grown, gone = compare(scan(root), baseline)
    if not grown:
        problems.append("a grown count was not flagged")

    # Comment handling: a '#' inside a quoted value is part of the credential, not a comment.
    # Stripping on \s+# alone made `REAL_SECRET: "abc #def"` invisible (2026-12-10 regression).
    write('env:\n  REAL_SECRET: "abc #def"\n')
    new, grown, gone = compare(scan(root), {})
    if not [k for k, _ in new if k[2] == "REAL_SECRET"]:
        problems.append("a credential containing ' #' inside quotes was not flagged")

    write("env:\n  EMPTY_HOOK: \"\"  # delivery disabled 2026-12-10\n")
    new, grown, gone = compare(scan(root), {})
    if new:
        problems.append(f"an EMPTY value followed by a comment was flagged: {new}")

    write("env:\n  REAL_SECRET: supersecret123  # prod note\n")
    new, grown, gone = compare(scan(root), {})
    if not [k for k, _ in new if k[2] == "REAL_SECRET"]:
        problems.append("a literal followed by a trailing comment was not flagged")

    write("env:\n  UNRELATED: x\n")
    new, grown, gone = compare(scan(root), baseline)
    if not gone:
        problems.append("a removed literal was not reported for tightening")

    write('run: curl "https://x/api?key=abcdef123"\n')
    new, grown, gone = compare(scan(root), baseline)
    if not [k for k, _ in new if k[1] == "url"]:
        problems.append("a literal key in a URL was not flagged")

    if problems:
        for p in problems:
            print(f"::error::self-test: {p}")
        return 1
    print("self-test OK: baseline passes, new/grown/url literals fail, removals reported")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--tighten", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not os.path.exists(BASELINE):
        print(f"::error::baseline not found: {BASELINE}")
        return 2
    with open(BASELINE, encoding="utf-8") as fh:
        baseline = json.load(fh)
    found = scan(a.root)
    new, grown, gone = compare(found, baseline)
    if a.tighten:
        print(f"baseline entries no longer present ({len(gone)}): delete them from {os.path.basename(BASELINE)}")
        for k in sorted(gone):
            print(f"  {k[0]}  {k[1]}:{k[2]}")
        return 0
    total = sum(found.values())
    print(f"literal credentials in workflows: {total} (baseline {sum(e['count'] for e in baseline.get('entries', []))})")
    if gone:
        print(f"::warning::{len(gone)} baseline entr(ies) no longer present - run --tighten and delete them")
    if new or grown:
        for (f, kind, name), c in new:
            print(f"::error title=new literal credential::{f} {kind}:{name} is new and not in the baseline - "
                  f"use ${{{{ secrets.{name} }}}} instead (and note GitHub only masks secrets.* values)")
        for (f, kind, name), c, was in grown:
            print(f"::error title=literal credential grew::{f} {kind}:{name} now {c} occurrences, baseline {was}")
        return 1
    print("no new literal credentials")
    return 0


if __name__ == "__main__":
    sys.exit(main())
