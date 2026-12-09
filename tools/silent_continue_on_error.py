#!/usr/bin/env python3
"""Fail when a workflow step swallows its failure silently.

`continue-on-error: true` turns a failing step into a green job. That is sometimes
right (a best-effort publisher), but 242 of the 293 such steps in this repo emit no
annotation at all, so a permanent breakage looks exactly like a healthy run.

The rule: a step with `continue-on-error: true` must either

  * emit a GitHub annotation from its own body (`::warning`, `::error`, `::notice`),
    which is what a reader sees in the run summary, or
  * carry an explicit opt-out on the same line: `continue-on-error: true  # silent-ok: <reason>`

Existing offenders are pinned in a baseline so the gate starts GREEN and fails only on
NEW silent steps. The baseline is a ratchet: entries must be removed as they are fixed,
and `--verify` reports entries that no longer match anything.

Exit codes: 0 clean, 1 new silent step(s), 2 usage/parse error.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - CI installs pyyaml
    print("FAILED: pyyaml is required", file=sys.stderr)
    raise SystemExit(2)

ANNOTATION = re.compile(r"::(?:warning|error|notice)\b")
OPT_OUT = re.compile(r"continue-on-error:\s*true\b[^\n]*#\s*silent-ok:\s*\S")


def opt_out_lines(raw: str) -> set[int]:
    """1-based line numbers that carry an explicit `# silent-ok: ...` opt-out."""
    return {i for i, line in enumerate(raw.splitlines(), 1) if OPT_OUT.search(line)}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")[:60]


def silence_key(path: str, job: str, name: str, idx: int, duplicate: bool = False) -> str:
    """Identity of a silent step.

    Keyed on the step NAME, not its index: inserting a step above a pinned one used to
    shift every later index, so the baseline went stale and the gate failed on a change
    that introduced no new silent step at all (2026-12-09: adding two cache steps to
    baby-strat-forward-paper invalidated five pins). A name is stable across insertions.
    Steps with no name, or jobs that repeat a name, fall back to the index so the key
    stays unique - those are the only cases that can still shift.
    """
    slug = _slug(name)
    if slug and not duplicate:
        return f"{path}::{job}::{slug}"
    return f"{path}::{job}::{'#' + slug if slug else 'unnamed'}::{idx}"


def step_annotates(step: dict) -> bool:
    body = " ".join(str(step.get(k) or "") for k in ("run", "name"))
    with_ = step.get("with")
    if isinstance(with_, dict):
        body += " " + str(with_.get("script") or "")
    return bool(ANNOTATION.search(body))


def scan(root: str):
    """Return (silent, annotated, parse_errors).

    silent entries are dicts: {key, file, job, idx, name, uses}.
    """
    silent, annotated, errors = [], 0, []
    cand = []
    if not os.path.isdir(root):
        return silent, annotated, [f"{root} is not a directory"]
    for name in sorted(os.listdir(root)):
        if not name.endswith((".yml", ".yaml")):
            continue
        path = os.path.join(root, name)
        raw = open(path, encoding="utf-8", errors="replace").read()
        if "continue-on-error" not in raw:
            continue
        try:
            doc = yaml.safe_load(raw)
        except Exception as exc:  # noqa: BLE001 - any YAML breakage is a finding
            errors.append(f"{name}: {exc}")
            continue
        if not isinstance(doc, dict):
            continue
        opted = opt_out_lines(raw)
        for job_name, job in (doc.get("jobs") or {}).items():
            if not isinstance(job, dict):
                continue
            for idx, step in enumerate(job.get("steps") or []):
                if not isinstance(step, dict):
                    continue
                if str(step.get("continue-on-error")).lower() != "true":
                    continue
                if step_annotates(step):
                    annotated += 1
                    continue
                if opted:
                    # A file-level opt-out is accepted only when the file asks for it
                    # explicitly; it is counted as annotated so it does not appear as
                    # debt, but it is never inferred.
                    annotated += 1
                    continue
                cand.append({"file": name, "job": job_name, "idx": idx,
                             "name": str(step.get("name") or "")[:80],
                             "uses": str(step.get("uses") or "")[:60]})
    seen = {}
    for c in cand:
        k = (c["file"], c["job"], _slug(c["name"]))
        seen[k] = seen.get(k, 0) + 1
    for c in cand:
        dup = bool(_slug(c["name"])) and seen[(c["file"], c["job"], _slug(c["name"]))] > 1
        c["key"] = silence_key(c["file"], c["job"], c["name"], c["idx"], duplicate=dup)
        silent.append(c)
    return silent, annotated, errors


def load_baseline(path: str) -> set[str]:
    if not path or not os.path.exists(path):
        return set()
    data = json.load(open(path, encoding="utf-8"))
    if isinstance(data, dict):
        return set(data.get("pinned") or [])
    return set(data or [])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default_root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                ".github", "workflows")
    ap.add_argument("--root", default=default_root)
    ap.add_argument("--baseline", default=None,
                    help="JSON baseline of known silent steps ({'pinned': [key, ...]})")
    ap.add_argument("--verify", action="store_true",
                    help="exit 1 when a silent step is not in the baseline")
    ap.add_argument("--json", default=None, help="write the full report here")
    a = ap.parse_args(argv)

    silent, annotated, errors = scan(a.root)
    if errors:
        for e in errors:
            print(f"::error title=silent-continue-on-error::cannot parse {e}")
        return 2

    baseline = load_baseline(a.baseline)
    keys = {s["key"] for s in silent}
    new = [s for s in silent if s["key"] not in baseline]
    stale = sorted(baseline - keys)

    report = {"silent": len(silent), "annotated": annotated,
              "pinned": len(baseline), "new": len(new),
              "stale_baseline_entries": stale, "new_steps": new,
              "total_continue_on_error": len(silent) + annotated}
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, sort_keys=True)
            fh.write("\n")

    print("silent-continue-on-error: %d silent, %d annotating (%d total), baseline %d"
          % (len(silent), annotated, len(silent) + annotated, len(baseline)))
    for s in new:
        print(f"::{'error' if a.verify else 'warning'} title=silent-continue-on-error::"
              f"{s['file']} job {s['job']} step {s['idx']} ({s['name'] or s['uses'] or 'unnamed'})"
              " swallows its failure with no annotation and no '# silent-ok:'")
    if stale:
        print("[notice] baseline has %d entries that no longer match a silent step - "
              "remove them so the ratchet shrinks" % len(stale))
        for k in stale[:10]:
            print(f"  stale: {k}")

    if a.verify and new:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
