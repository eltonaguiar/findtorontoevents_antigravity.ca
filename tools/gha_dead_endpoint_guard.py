#!/usr/bin/env python3
"""Fail when an active GitHub Actions workflow calls the retired findstocks/api surface.

WHY THIS EXISTS
---------------
On 2026-12-08 three scheduled workflows were still calling
``https://findtorontoevents.ca/findstocks/api/*``. That PHP backend has never
existed in this repository (``git log -- findstocks/api`` on main is empty) and
is gone from the live host: every file under it returns HTTP 404, as do
``/findstocks/portfolio/report.html`` and ``/findstocks/portfolio/quick-picks.html``.

Because each workflow downgraded the failure to ``::warning::``, piped curl
through ``python3 -c "... except: ..."`` or used ``continue-on-error: true``, the
runs went green twice a weekday while writing nothing. That is the defect this
guard prevents from coming back: a green schedule is a claim that work happened.

``daily-stock-refresh.yml`` and ``track-quick-picks.yml`` were retired to
``*.yml.disabled`` (GitHub ignores that suffix). ``alpha-engine-daily-picks.yml``
dropped its dead cascade call. If one of these endpoints is ever restored and
verified live (200 + real payload), delete the path from DEAD_PATHS in the same
commit that starts calling it again -- and make the calling step fail, not warn,
when the endpoint stops answering.

Usage: python3 tools/gha_dead_endpoint_guard.py [--workflows-dir PATH]
Exit:  0 = no active workflow references a dead path; 1 = reference found.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Paths probed 2026-12-08 with `curl -w '%{http_code} %{size_download}'`:
# every one returned 404 with an HTML error page, not JSON.
DEAD_PATHS = (
    "/findstocks/api/",
    "/findstocks/portfolio/report.html",
    "/findstocks/portfolio/quick-picks.html",
)

# A lint that matches nothing is indistinguishable from a clean lint, so refuse
# to report success over a collapsed tree (same floor idea as workflow-lint.yml).
MIN_ACTIVE_WORKFLOWS = 300

REPO_ROOT = Path(__file__).resolve().parent.parent


def active_workflows(workflows_dir: Path) -> list[Path]:
    """Only *.yml/*.yaml directly in the workflows dir: GHA ignores *.yml.disabled."""
    files = sorted(workflows_dir.glob("*.yml")) + sorted(workflows_dir.glob("*.yaml"))
    return [p for p in files if p.is_file()]


def scan_text(path: str, text: str) -> list[str]:
    hits: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue  # a comment recording history is not a call
        for needle in DEAD_PATHS:
            if needle in line:
                hits.append(f"{path}:{lineno}: {needle} -> {stripped[:160]}")
    return hits


def scan(workflows_dir: Path) -> tuple[int, list[str]]:
    files = active_workflows(workflows_dir)
    hits: list[str] = []
    for path in files:
        hits.extend(scan_text(path.name, path.read_text(encoding="utf-8", errors="replace")))
    return len(files), hits


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workflows-dir",
        type=Path,
        default=REPO_ROOT / ".github" / "workflows",
        help="directory holding active workflow files (default: .github/workflows)",
    )
    args = parser.parse_args(argv)

    if not args.workflows_dir.is_dir():
        print(f"::error title=dead-endpoint-guard::no workflow directory at {args.workflows_dir}")
        return 1

    count, hits = scan(args.workflows_dir)
    print(f"dead-endpoint guard: scanned {count} active workflow files in {args.workflows_dir}")
    if count < MIN_ACTIVE_WORKFLOWS:
        print(
            f"::error title=dead-endpoint-guard::matched only {count} active workflows "
            f"(floor {MIN_ACTIVE_WORKFLOWS}) - refusing to report a green guard over (almost) nothing."
        )
        return 1
    if hits:
        for hit in hits:
            print(f"::error title=dead-endpoint-guard::{hit}")
        print(
            "Active workflows still call a URL that returns HTTP 404 on the live host. "
            "Retire the workflow, or point it at an endpoint verified 200 with a real payload "
            "and make the step fail on error."
        )
        return 1
    print(f"dead-endpoint guard OK: {count} active workflows, 0 references to {len(DEAD_PATHS)} dead paths")
    return 0


if __name__ == "__main__":
    sys.exit(main())
