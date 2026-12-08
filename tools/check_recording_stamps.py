#!/usr/bin/env python3
"""Fail a publish when a RECORDING-time stamp sits in the future.

Why this exists
---------------
The repo already rejects future timestamps in two places that are about *picks*
(``alpha_engine.feed_hygiene.validate_pick_schema`` and its 60 s clock-skew
tolerance, plus a client-side "more than 1h in the future" filter). Nothing
looked at the stamps a generator writes about ITSELF: ``generated_at``,
``regenerated_at``, ``provenance_stamped_at``, ``deployed_at``, a page's
"vintage ...Z". A hand-composed local clock with a literal ``Z`` appended
therefore published as UTC and nothing objected (kanban t_808df6f2: a page
pinned "vintage 2026-12-08T17:55Z" while real UTC was ~12:29Z).

The trap: a sweep for "any timestamp ahead of now" is wrong. Event times are
*legitimately* in the future - a pick's ``expires_ts`` (entry + 7 days), a
``stale_after``/``next_run`` schedule, maturity or hold-until. Failing those
would turn the gate red on every open position, so this tool judges ONLY the
recording-time allow-list below and ignores event fields entirely.

What is judged
--------------
recording fields (a generator's statement about when it ran):
    generated_at, generated_utc, regenerated_at, provenance_stamped_at,
    stamped_at, deployed_at, built_at, rendered_at, published_at,
    last_updated_at, computed_at, vintage
event fields (never judged here):
    expires_ts, stale_after, next_run, maturity, hold_until, entry_ts,
    ...

A value more than ``--tolerance-seconds`` (default 60, the pick gate's own
tolerance) ahead of now is a failure and the message names the field, the value
and the skew. A recording stamp that is not ISO-8601 at all (e.g. an aware
``...+00:00`` with a second ``Z`` stuck on the end) is reported as a warning -
that construction is the same bug family and should be fixed at the emitter,
but it cannot be judged as "future".

Page prose
----------
``--manifest`` adds the page-vs-manifest agreement check: the first recording
stamp rendered on the page (``vintage ...Z`` / ``generated ...Z``) must agree
with the manifest's ``generated_utc``/``generated_at`` within the tolerance, or
the page fails. ``--require-page-stamp`` makes a page with no stamp a failure
too (used for the hub, whose header always prints one).

Emitter lint
------------
``--scan-emitters`` greps the live source tree for the construction that causes
this class: a naive (local) ``datetime.now()`` formatted with a literal ``Z``,
an aware ``isoformat()`` with ``Z`` appended (produces ``+00:00Z``), and JS
``String(stamp).slice(0,16) + 'Z'`` (drops the offset). Add
``# recording-stamp-ok`` to a line that must keep the pattern.

Usage
-----
    python3 tools/check_recording_stamps.py            # hub + page + payload
    python3 tools/check_recording_stamps.py --json
    python3 tools/check_recording_stamps.py --payload audit_dashboard/data/dashboard_data.json
    python3 tools/check_recording_stamps.py --manifest window_manifest.json --html page.html
    python3 tools/check_recording_stamps.py --scan-emitters
    python3 tools/check_recording_stamps.py --now 2026-12-08T12:29:00Z   # test/demo

Exit 0 = every recording stamp is at or before now+tolerance and the page
agrees with its manifest. Exit 1 = a finding. Exit 2 = an artifact could not be
read (a gate that cannot read its input must never report green).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
DEFAULT_HTML = os.path.join(ROOT, "docs", "strategy_hub", "strategies.html")
DEFAULT_PAYLOAD = os.path.join(ROOT, "audit_dashboard", "data", "dashboard_data.json")

DEFAULT_TOLERANCE_SECONDS = 60.0
DEFAULT_MANIFEST_KEYS = ("generated_utc", "generated_at")

# The allow-list. Recording stamps describe when the artifact was produced and
# can never be in the future. Event stamps (expires_ts, stale_after, next_run,
# maturity, hold_until, ...) are deliberately absent: they ARE the future.
RECORDING_FIELDS = (
    "generated_at",
    "generated_utc",
    "regenerated_at",
    "provenance_stamped_at",
    "stamped_at",
    "deployed_at",
    "built_at",
    "rendered_at",
    "published_at",
    "last_updated_at",
    "computed_at",
    "vintage",
)
RECORDING_SET = frozenset(RECORDING_FIELDS)

TS_PATTERN = (
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}"
    r"(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"
)
PROSE_RE = re.compile(
    r"\b(vintage|generated|regenerated|provenance[ -]?stamped|stamped|"
    r"deployed|built|rendered|published)\b\s*(?:\u2026|\u2014|\u00b7|:|-)?\s*"
    r"(?P<ts>" + TS_PATTERN + r")",
    re.IGNORECASE,
)

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_UNVERIFIABLE = 2


def parse_iso(value: str) -> dt.datetime:
    """Parse an ISO-8601 stamp into an aware UTC datetime.

    ``Z`` is accepted; a naive value is treated as UTC (the convention every
    producer in this repo follows when it is correct). Raises ValueError on
    anything else - including a double suffix such as ``...+00:00Z``.
    """
    text = (value or "").strip()
    if not text:
        raise ValueError("empty timestamp")
    if text.endswith("Z"):
        if re.search(r"[+-]\d{2}:?\d{2}$", text[:-1]):
            raise ValueError("double timezone suffix: %r already carries an "
                             "offset before the trailing 'Z'" % value)
        text = text[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _skew_label(seconds: float) -> str:
    return "%+.2fh" % (seconds / 3600.0)


def _finding(severity, artifact, location, field, value, skew_seconds, detail):
    return {
        "severity": severity,
        "artifact": artifact,
        "location": location,
        "field": field,
        "value": value,
        "skew_seconds": skew_seconds,
        "skew": _skew_label(skew_seconds) if skew_seconds is not None else None,
        "detail": detail,
    }


def _judge_stamp(artifact, location, field, value, now, tolerance):
    """Judge one recording stamp. Returns (finding|None, judged: bool)."""
    try:
        parsed = parse_iso(value)
    except Exception as exc:  # noqa: BLE001 - any parse problem is "cannot judge"
        return _finding(
            "warning", artifact, location, field, value, None,
            "recording stamp is not ISO-8601 (%s); cannot judge it as future - "
            "fix the emitter, do not lower the value" % exc,
        ), False
    skew = (parsed - now).total_seconds()
    if skew > tolerance:
        return _finding(
            "error", artifact, location, field, value, skew,
            "recording stamp is %s ahead of now (%s > tolerance %.0fs): a "
            "recording stamp describes when the artifact was produced and can "
            "never be in the future - the likely cause is a local clock "
            "formatted with a literal 'Z'"
            % (_skew_label(skew), parsed.isoformat(), tolerance),
        ), True
    return None, True


def iter_json_recording_stamps(node, path=""):
    """Yield (location, field, value) for every recording field in a document."""
    if isinstance(node, dict):
        for key, value in node.items():
            here = "%s.%s" % (path, key) if path else str(key)
            if isinstance(key, str) and key.lower() in RECORDING_SET \
                    and isinstance(value, str) and value.strip():
                yield here, key, value.strip()
            yield from iter_json_recording_stamps(value, here)
    elif isinstance(node, list):
        for idx, value in enumerate(node):
            yield from iter_json_recording_stamps(value, "%s[%d]" % (path, idx))


def _prose_text(html: str) -> str:
    """Visible-ish text: drop script/style bodies and tags, keep the words."""
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html)
    return re.sub(r"<[^>]+>", " ", text)


def iter_prose_recording_stamps(html: str):
    """Yield (label, value, offset) for rendered recording stamps, in order."""
    text = _prose_text(html)
    for match in PROSE_RE.finditer(text):
        yield match.group(1), match.group("ts"), match.start()


def first_prose_stamp(html: str):
    for label, value, _offset in iter_prose_recording_stamps(html):
        return label, value
    return None


def check_document(artifact, document, now, tolerance):
    """Findings + summary for a parsed JSON artifact."""
    findings, judged = [], 0
    for location, field, value in iter_json_recording_stamps(document):
        found, ok = _judge_stamp(artifact, location, field, value, now, tolerance)
        judged += int(ok)
        if found:
            findings.append(found)
    return findings, {"artifact": artifact, "kind": "json",
                      "recording_stamps": judged}


def check_html(artifact, html, now, tolerance):
    """Findings + summary for a rendered page's recording prose."""
    findings, judged = [], 0
    for label, value, offset in iter_prose_recording_stamps(html):
        found, ok = _judge_stamp(
            artifact, "prose@%d" % offset, label, value, now, tolerance)
        judged += int(ok)
        if found:
            findings.append(found)
    return findings, {"artifact": artifact, "kind": "html",
                      "recording_stamps": judged}


def find_manifest_stamp(document, keys=DEFAULT_MANIFEST_KEYS):
    """Return (key, value) for the first manifest stamp, searching document order."""
    if isinstance(document, dict):
        for key in keys:
            value = document.get(key)
            if isinstance(value, str) and value.strip():
                return key, value.strip()
        for value in document.values():
            hit = find_manifest_stamp(value, keys)
            if hit:
                return hit
    elif isinstance(document, list):
        for value in document:
            hit = find_manifest_stamp(value, keys)
            if hit:
                return hit
    return None


def check_page_agreement(page_html, manifest_key, manifest_value, now, tolerance,
                         require_page_stamp=False):
    """The page's own recording stamp must agree with the manifest within tolerance."""
    first = first_prose_stamp(page_html)
    if first is None:
        if require_page_stamp:
            return [_finding(
                "error", "page", "prose", "vintage", None, None,
                "page renders no recording stamp, but --require-page-stamp was "
                "given and the manifest carries %s=%r - the page cannot be "
                "verified against the artifact it claims to describe"
                % (manifest_key, manifest_value))]
        return []
    label, page_value = first
    try:
        page_dt = parse_iso(page_value)
        man_dt = parse_iso(manifest_value)
    except Exception as exc:  # noqa: BLE001
        return [_finding(
            "warning", "page", "prose", label, page_value, None,
            "cannot compare the page stamp with the manifest: %s" % exc)]
    delta = (page_dt - man_dt).total_seconds()
    if abs(delta) > tolerance:
        return [_finding(
            "error", "page", "prose", label, page_value, delta,
            "the rendered %s %s disagrees with the manifest %s %s by %s "
            "(tolerance %.0fs) - the page and the artifact it claims to "
            "describe were not produced from the same clock"
            % (label, page_value, manifest_key, manifest_value,
               _skew_label(delta), tolerance))]
    return []


# ---------------------------------------------------------------------------
# Emitter lint: the construction that produces local-clock-plus-Z stamps.
# ---------------------------------------------------------------------------
EMITTER_NAIVE_NOW_RE = re.compile(
    r"(?:datetime|_dt|dt)\.(?:now|today)\(\s*(?:tz\s*=\s*None\s*)?\)")
EMITTER_Z_LITERAL_RE = re.compile(
    r"(?:strftime\([^)]*Z[^)]*\)|\+\s*[\"']Z[\"']|\{[^}]*:[^}]*%[^}]*Z[^}]*\})")
EMITTER_AWARE_ISO_Z_RE = re.compile(r"isoformat\(\)\s*\+\s*[\"']Z[\"']")
EMITTER_AWARE_HINT_RE = re.compile(
    r"timezone\.utc|tz\s*=\s*(?!None)|astimezone\(")
EMITTER_JS_SLICE_Z_RE = re.compile(
    r"\.slice\(\s*0\s*,\s*1[69]\s*\)[^\n]*\+\s*[\"']Z[\"']")

# Dated archives, review snapshots and test fixtures are not the live surface.
EMITTER_SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".worktrees", "WIRED_IN",
    "kimi_research_2026_05_20", "parallel_agent_worktree",
}
EMITTER_SKIP_DIR_RE = re.compile(
    r"^(?:20\d\d-\d\d-\d\d.*|final_20\d\d.*|_raw|review_20\d\d.*|"
    r"audit_review_20\d\d.*)$")
EMITTER_OK = "recording-stamp-ok"


def scan_emitters(root=ROOT):
    """Return [(relative_path, lineno, rule, line)] for unsafe stamp emitters."""
    problems = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if d not in EMITTER_SKIP_DIRS
            and not EMITTER_SKIP_DIR_RE.match(d)
            and d not in ("tests", "test")
        ]
        for name in filenames:
            if not name.endswith((".py", ".js", ".html")):
                continue
            if name.startswith("test_") or name.endswith(("_test.py",)):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace("\\", "/")
            try:
                lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
            except OSError:
                continue
            for lineno, line in enumerate(lines, 1):
                if EMITTER_OK in line:
                    continue
                rule = None
                if EMITTER_NAIVE_NOW_RE.search(line) and EMITTER_Z_LITERAL_RE.search(line):
                    rule = "local-clock-plus-Z"
                elif EMITTER_AWARE_ISO_Z_RE.search(line) \
                        and EMITTER_AWARE_HINT_RE.search(line):
                    rule = "aware-isoformat-plus-Z"
                elif name.endswith((".js", ".html")) \
                        and EMITTER_JS_SLICE_Z_RE.search(line) \
                        and "toISOString" not in line:
                    rule = "js-slice-drops-offset-plus-Z"
                if rule:
                    problems.append((rel, lineno, rule, line.strip()[:200]))
    return problems


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _load_json(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hub", help="published hub JSON (default %s)" % DEFAULT_HUB)
    ap.add_argument("--html", help="published page (default %s)" % DEFAULT_HTML)
    ap.add_argument("--payload", help="published audit payload (default %s)"
                    % DEFAULT_PAYLOAD)
    ap.add_argument("--manifest", help="artifact whose generated_utc/generated_at "
                                       "the page's rendered stamp must match")
    ap.add_argument("--manifest-key", default=",".join(DEFAULT_MANIFEST_KEYS),
                    help="comma-separated key preference (default: %(default)s)")
    ap.add_argument("--tolerance-seconds", type=float,
                    default=DEFAULT_TOLERANCE_SECONDS)
    ap.add_argument("--now", help="evaluate at this ISO instant (test/demo only)")
    ap.add_argument("--require-page-stamp", action="store_true")
    ap.add_argument("--scan-emitters", action="store_true",
                    help="also lint the live source tree for local-clock-plus-Z")
    ap.add_argument("--repo-root", default=ROOT)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    now = dt.datetime.now(dt.timezone.utc)
    if args.now:
        now = parse_iso(args.now)

    explicit = any([args.hub, args.html, args.payload])
    hub_path = args.hub or (None if explicit else DEFAULT_HUB)
    html_path = args.html or (None if explicit else DEFAULT_HTML)
    payload_path = args.payload or (None if explicit else DEFAULT_PAYLOAD)

    findings, summaries = [], []
    unreadable = []

    for artifact, path in (("hub", hub_path), ("payload", payload_path)):
        if not path:
            continue
        try:
            doc = _load_json(path)
        except Exception as exc:  # noqa: BLE001
            unreadable.append("%s artifact %s could not be read: %s"
                              % (artifact, path, exc))
            continue
        found, summary = check_document(artifact, doc, now, args.tolerance_seconds)
        findings += found
        summaries.append(summary)

    page_html = None
    if html_path:
        try:
            with open(html_path, encoding="utf-8", errors="replace") as fh:
                page_html = fh.read()
        except OSError as exc:
            unreadable.append("page artifact %s could not be read: %s"
                              % (html_path, exc))
        else:
            found, summary = check_html("page", page_html, now, args.tolerance_seconds)
            findings += found
            summaries.append(summary)

    if args.manifest:
        try:
            manifest_doc = _load_json(args.manifest)
        except Exception as exc:  # noqa: BLE001
            unreadable.append("manifest %s could not be read: %s"
                              % (args.manifest, exc))
        else:
            keys = tuple(k.strip() for k in args.manifest_key.split(",") if k.strip())
            hit = find_manifest_stamp(manifest_doc, keys)
            if not hit:
                unreadable.append(
                    "manifest %s carries none of %s - cannot judge the page"
                    % (args.manifest, ", ".join(keys)))
            elif page_html is None:
                unreadable.append("--manifest needs --html to compare against")
            else:
                findings += check_page_agreement(
                    page_html, hit[0], hit[1], now, args.tolerance_seconds,
                    require_page_stamp=args.require_page_stamp)
                summaries.append({"artifact": "page-vs-manifest", "kind": "agreement",
                                  "manifest_key": hit[0], "manifest_value": hit[1]})

    emitter_problems = scan_emitters(args.repo_root) if args.scan_emitters else []

    errors = [f for f in findings if f["severity"] == "error"]
    warnings = [f for f in findings if f["severity"] == "warning"]

    if args.json:
        print(json.dumps({
            "status": ("unverifiable" if unreadable else
                       "fail" if errors or emitter_problems else "pass"),
            "now": now.isoformat(),
            "tolerance_seconds": args.tolerance_seconds,
            "artifacts": summaries,
            "errors": errors,
            "warnings": warnings,
            "emitters": [{"file": f, "line": n, "rule": r, "text": t}
                         for f, n, r, t in emitter_problems],
            "unreadable": unreadable,
        }, indent=2))
    else:
        for summary in summaries:
            print("check %-9s %-46s recording_stamps=%s"
                  % (summary.get("kind", "?"), summary.get("artifact", "?"),
                     summary.get("recording_stamps", "-")))
        for finding in errors:
            print("ERROR [%s] %s  field=%s value=%s skew=%s\n  %s"
                  % (finding["artifact"], finding["location"], finding["field"],
                     finding["value"], finding["skew"], finding["detail"]))
        for finding in warnings:
            print("WARN  [%s] %s  field=%s value=%s\n  %s"
                  % (finding["artifact"], finding["location"], finding["field"],
                     finding["value"], finding["detail"]))
        for rel, lineno, rule, text in emitter_problems:
            print("ERROR emitter %s:%d  %s\n  %s" % (rel, lineno, rule, text))
        for problem in unreadable:
            print("UNVERIFIABLE %s" % problem)
        if errors or warnings or emitter_problems or unreadable:
            print("\n%d error(s), %d warning(s), %d emitter problem(s), "
                  "%d unverifiable input(s)"
                  % (len(errors), len(warnings), len(emitter_problems),
                     len(unreadable)))
        else:
            print("OK: every recording-time stamp is at or before now+tolerance "
                  "(%gs) and the page agrees with its manifest" % args.tolerance_seconds)

    if unreadable:
        return EXIT_UNVERIFIABLE
    if errors or emitter_problems:
        return EXIT_FINDINGS
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
