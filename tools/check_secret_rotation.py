#!/usr/bin/env python3
"""Enforce the declared expiry of the credentials the fast path depends on.

`GH_PAT` is what carries `fte-registry-changed` from this repository to
`eltonaguiar/antigravity_review_Nov192026`. When it is rotated badly, revoked or
left to expire, the dispatch simply stops arriving: the review repo repairs its
mirror from the source of record on a 6-hourly schedule, so every gate stays
green and the fast path's death looks like a quiet day.

So the expiry is recorded (docs/secret_rotation_registry.json) with an owner and
enforced on a clock:

    python tools/check_secret_rotation.py                      # gate: today
    python tools/check_secret_rotation.py --today 2027-01-02   # replay a date
    python tools/check_secret_rotation.py --json out.json --step-summary "$GITHUB_STEP_SUMMARY"

Exit codes follow this repository's registry tools: 0 all clear, 1 a credential
is due inside its `warn_days` window or already past `expiry`, 2 the registry
cannot be read or is malformed (fail closed - a rotation list that cannot be
parsed is not evidence that nothing is due).

Every entry must also name the files that consume it, and those files must
exist. A rotation list pointing at a renamed workflow is the same silent failure
one step earlier: the credential is watched, but nothing uses it.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_REGISTRY = os.path.join(ROOT, "docs", "secret_rotation_registry.json")
SCHEMA = "secret-rotation-registry/v1"
REQUIRED = ("name", "owner", "expiry", "repository")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def evaluate(registry, today, root=ROOT):
    doc = {"schema": "secret-rotation-check/v1",
           "generated_utc": datetime.datetime.now(datetime.timezone.utc)
                                    .strftime("%Y-%m-%dT%H:%M:%SZ"),
           "today": today.isoformat(),
           "secrets": [],
           "due": [],
           "failures": [],
           "ok": True}
    if not isinstance(registry, dict):
        doc["failures"].append("registry is not a JSON object")
        doc["ok"] = False
        return doc
    if registry.get("schema") != SCHEMA:
        doc["failures"].append("registry schema is %r, expected %r"
                               % (registry.get("schema"), SCHEMA))
        doc["ok"] = False
    secrets = registry.get("secrets")
    if not isinstance(secrets, list) or not secrets:
        doc["failures"].append("registry carries no secrets list")
        doc["ok"] = False
        return doc
    default_warn = int((registry.get("policy") or {}).get("warn_days_default", 7))
    for entry in secrets:
        if not isinstance(entry, dict):
            doc["failures"].append("secrets contains a non-object entry")
            doc["ok"] = False
            continue
        row = {"name": entry.get("name"), "owner": entry.get("owner"),
               "expiry": entry.get("expiry"), "status": "ok", "days_left": None,
               "warn_days": int(entry.get("warn_days", default_warn)),
               "purpose": entry.get("purpose"),
               "on_expiry": entry.get("on_expiry"),
               "confirmed_at": entry.get("confirmed_at")}
        missing = [field for field in REQUIRED if not entry.get(field)]
        if missing:
            row["status"] = "malformed"
            doc["failures"].append("%s: missing required field(s) %s"
                                   % (row["name"] or "<unnamed>", ", ".join(missing)))
            doc["ok"] = False
            doc["secrets"].append(row)
            continue
        try:
            expiry = datetime.date.fromisoformat(str(entry["expiry"]))
        except ValueError:
            row["status"] = "malformed"
            doc["failures"].append("%s: expiry %r is not YYYY-MM-DD"
                                   % (row["name"], entry["expiry"]))
            doc["ok"] = False
            doc["secrets"].append(row)
            continue
        row["days_left"] = (expiry - today).days
        if row["days_left"] < 0:
            row["status"] = "expired"
            doc["due"].append(row)
            doc["ok"] = False
        elif row["days_left"] <= row["warn_days"]:
            row["status"] = "due"
            doc["due"].append(row)
            doc["ok"] = False
        for consumer in entry.get("consumers") or []:
            if not os.path.exists(os.path.join(root, consumer)):
                row.setdefault("missing_consumers", []).append(consumer)
                doc["failures"].append("%s: consumer %r does not exist"
                                       % (row["name"], consumer))
                doc["ok"] = False
        doc["secrets"].append(row)
    return doc


def markdown(doc):
    lines = ["### Secret rotation (declared expiry)", "",
             "| secret | owner | expiry | days left | status |",
             "| --- | --- | --- | --- | --- |"]
    for row in doc["secrets"]:
        lines.append("| `%s` | %s | %s | %s | **%s** |"
                     % (row.get("name"), row.get("owner"), row.get("expiry"),
                        row.get("days_left"), row.get("status")))
    lines.append("")
    lines.append("- today: `%s`" % doc["today"])
    for failure in doc["failures"]:
        lines.append("- malformed: %s" % failure)
    for row in doc["due"]:
        lines.append("- **%s** `%s`: expires %s (owner: %s) - %s"
                     % (row["status"].upper(), row.get("name"), row.get("expiry"),
                        row.get("owner"), row.get("purpose") or ""))
    if doc["ok"]:
        lines.append("- verdict: **all credentials inside their declared expiry**")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", default=DEFAULT_REGISTRY)
    parser.add_argument("--today", default=None,
                        help="evaluate as if today were this UTC date (YYYY-MM-DD)")
    parser.add_argument("--json", dest="json_out")
    parser.add_argument("--step-summary", default=None)
    args = parser.parse_args(argv)

    today = (datetime.date.fromisoformat(args.today) if args.today
             else datetime.datetime.now(datetime.timezone.utc).date())
    try:
        registry = load(args.registry)
    except (OSError, ValueError) as exc:
        doc = {"schema": "secret-rotation-check/v1", "today": today.isoformat(),
               "secrets": [], "due": [],
               "failures": ["cannot read the registry: %s" % exc], "ok": False}
        print(markdown(doc))
        print("::error::secret rotation registry is unreadable (%s) - fail closed: a "
              "rotation list that cannot be parsed is not evidence that nothing is due"
              % exc)
        return 2

    doc = evaluate(registry, today)
    doc["registry"] = os.path.relpath(args.registry, ROOT).replace(os.sep, "/")
    if args.json_out:
        directory = os.path.dirname(os.path.abspath(args.json_out))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(doc, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    body = markdown(doc)
    print(body)
    if args.step_summary:
        with open(args.step_summary, "a", encoding="utf-8") as handle:
            handle.write("\n" + body + "\n")

    if not doc["ok"]:
        for row in doc["due"]:
            # The consequence comes from the row: a database password does not
            # kill the registry mirror fast path, and printing that it does sends
            # the reader to the wrong file.
            print("::error::`%s` is %s: expiry %s, %s day(s) left (owner %s) - %s"
                  % (row.get("name"), row["status"], row.get("expiry"),
                     row.get("days_left"), row.get("owner"),
                     row.get("on_expiry")
                     or "nothing in this repository observes its expiry"))
        for failure in doc["failures"]:
            print("::error::secret rotation registry: %s" % failure)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
