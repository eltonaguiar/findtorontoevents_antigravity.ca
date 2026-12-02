#!/usr/bin/env python3
"""Classify each GitHub Actions workflow against its OWN expected cadence.

Why this exists
---------------
The usual "flag anything that has not run in 7 days" rule is wrong in both
directions. It fires on manual-only release workflows that are perfectly
healthy, and it stays quiet on an hourly cron that silently stopped three hours
ago because something ran at 06:00 for an unrelated reason.

So the unit of audit is (workflow x its declared trigger), not (workflow x an
arbitrary age). This module is deliberately a pure, offline classifier: it reads
workflow YAML from disk plus an already-captured run census, and makes NO network
calls. Fetching the census is a separate, cacheable concern (see
tools/gha_api_cache.py and tools/gha_web_census.py) so this file stays testable
with no token and no quota -- which matters, because the token is often empty.

Report vocabulary (the six states this tool emits, plus two bookkeeping ones)
---------------------------------------------------------------------------
disabled              GitHub state is not active. Reported separately. Never a
                      failure, and never "late".
not_scheduled         No automatic timetable: manual-only, reusable-only,
                      release-only, or purely event-driven. It cannot be late by
                      construction, so it is never alerted on.
no_observed_run       Automatic trigger declared, but zero runs in the census.
late                  Scheduled, and the observed gap exceeds this workflow's own
                      cron gap plus an explicit grace period.
failed                Latest completed run concluded failure / timed_out /
                      action_required.
unexpectedly_skipped  Latest run concluded `skipped` on an automatic trigger.
                      This is EVIDENCE FOR REVIEW, not proof of a defect: skips
                      are frequently intentional (job-level `if:`, path filters,
                      `needs:` chains). It is reported, never counted as broken.
needs_review          Ambiguous, and the tool says so instead of guessing:
                      unparseable cron, latest run still in progress, cron health
                      masked by a non-scheduled run, or the census itself is too
                      old to judge.
healthy               Succeeded, within the expected window.

Two further states cover census records that have no workflow file:

github_managed        Run path is under ``dynamic/`` - the workflow is created by
                      GitHub itself (pages-build-deployment, copilot,
                      dependabot). Always expected, never a defect.
orphan_census_record  The census says this workflow ran, but no matching YAML
                      exists in the repo. Either the file was deleted while the
                      workflow stays enabled on GitHub, or the census is stale.
                      Worth a look: a workflow that runs from outside the repo
                      cannot be reviewed.

Provenance
----------
Every verdict is computed AS OF the census observation time, and the age of that
observation is reported alongside it. If the census is older than
``--max-audit-age-hours``, `late` findings are downgraded to `needs_review` with
reason ``audit_stale`` -- because a gap in our own data collection must never be
reported as a workflow failure. That distinction is the whole point of keeping
the audit timestamp.

Usage
-----
    python3 tools/gha_expected_cadence_audit.py \\
        --census /tmp/wf_census.tsv --json-out reports/cadence.json

    # fail the job only on a live failure (default), or extend:
    python3 tools/gha_expected_cadence_audit.py --fail-on failed,late

Census format
-------------
Tab-separated, header row, the columns produced by tools/gha_web_census.py:
    id  state  path  conclusion  status  created  event  branch  num  url  detail
`path` is the workflow file path and must match a file under .github/workflows/.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - environment guard
    print("PyYAML is required: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

WORKFLOW_DIR = Path(".github/workflows")
WORKFLOW_SUFFIXES = (".yml", ".yaml")

# ---------------------------------------------------------------------------
# Report vocabulary
# ---------------------------------------------------------------------------

DISABLED = "disabled"
NOT_SCHEDULED = "not_scheduled"
NO_OBSERVED_RUN = "no_observed_run"
LATE = "late"
FAILED = "failed"
UNEXPECTEDLY_SKIPPED = "unexpectedly_skipped"
NEEDS_REVIEW = "needs_review"
HEALTHY = "healthy"
GITHUB_MANAGED = "github_managed"
ORPHAN_CENSUS_RECORD = "orphan_census_record"

ALL_STATES = (
    DISABLED,
    NOT_SCHEDULED,
    NO_OBSERVED_RUN,
    LATE,
    FAILED,
    UNEXPECTEDLY_SKIPPED,
    NEEDS_REVIEW,
    HEALTHY,
    GITHUB_MANAGED,
    ORPHAN_CENSUS_RECORD,
)

# Conclusions that mean the last run genuinely did not do its work.
FAILURE_CONCLUSIONS = frozenset({"failure", "timed_out", "action_required", "startup_failure"})
# Conclusions where we simply cannot judge yet.
INCONCLUSIVE_CONCLUSIONS = frozenset({"in_progress", "queued", "waiting", "pending", "requested"})
# Sentinel used by the census generator when no run was ever found.
NEVER_RUN_SENTINEL = "NEVER_RUN"


# ---------------------------------------------------------------------------
# Cron handling
# ---------------------------------------------------------------------------

_ALIASES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}


def _expand_field(spec: str, low: int, high: int) -> set[int]:
    """Expand one cron field (`*`, `a-b`, `*/n`, `a-b/n`, `a,b`) into values.

    ``?`` is accepted as an alias for ``*`` for interchange with other
    schedulers. Values outside [low, high] are dropped rather than raising, so a
    sloppy expression degrades to a wider interval instead of crashing an audit.
    """
    values: set[int] = set()
    for part in spec.strip().split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            span, step_text = part.split("/", 1)
            try:
                step = max(1, int(step_text))
            except ValueError:
                continue
            part = span.strip()
        if part in ("*", "?"):
            start, end = low, high
        elif "-" in part:
            left, right = part.split("-", 1)
            try:
                start, end = int(left), int(right)
            except ValueError:
                continue
        else:
            try:
                start = end = int(part)
            except ValueError:
                continue
        if start > end:
            start, end = end, start
        values.update(range(start, end + 1, step))
    return {v for v in values if low <= v <= high}


def cron_max_gap_seconds(expr: str, horizon_days: int = 60) -> int | None:
    """Longest interval between consecutive fires of a 5-field cron expression.

    Returns ``None`` when the expression is unusable or never fires inside the
    horizon (e.g. ``0 0 30 2 *``). Walking a bounded horizon is intentional: it
    handles dom/dow unions and month filters correctly without a cron library,
    and 60 days is enough to observe at least two monthly fires.

    The anchor date is fixed so results are deterministic and testable.
    """
    expr = (expr or "").strip()
    if not expr:
        return None
    if expr.startswith("@"):
        expr = _ALIASES.get(expr.split()[0].lower(), "")
        if not expr:
            return None
    fields = expr.split()
    if len(fields) != 5:
        return None

    minute_spec, hour_spec, dom_spec, month_spec, dow_spec = fields
    minutes = _expand_field(minute_spec, 0, 59)
    hours = _expand_field(hour_spec, 0, 23)
    days_of_month = _expand_field(dom_spec, 1, 31)
    months = _expand_field(month_spec, 1, 12)
    # cron day-of-week is 0=Sunday; 7 is also Sunday.
    days_of_week = _expand_field(dow_spec.replace("7", "0"), 0, 6)
    if not minutes or not hours or not months:
        return None

    dom_restricted = dom_spec.strip() not in ("*", "?")
    dow_restricted = dow_spec.strip() not in ("*", "?")
    if dom_restricted and not days_of_month:
        return None
    if dow_restricted and not days_of_week:
        return None

    fires_per_day = len(minutes) * len(hours)
    if fires_per_day >= 720:  # sub-2-minute cadence: the horizon walk adds nothing
        ordered = sorted(minutes)
        step = min((b - a) for a, b in zip(ordered, ordered[1:])) if len(ordered) > 1 else 60
        return max(60, step * 60)

    anchor = datetime(2025, 1, 1, tzinfo=timezone.utc)  # deterministic, a Wednesday
    fire_times: list[int] = []
    for offset in range(horizon_days):
        day = anchor + timedelta(days=offset)
        if day.month not in months:
            continue
        cron_dow = (day.weekday() + 1) % 7  # Monday=0 -> cron Sunday=0
        if dom_restricted and dow_restricted:
            matched = day.day in days_of_month or cron_dow in days_of_week
        elif dom_restricted:
            matched = day.day in days_of_month
        elif dow_restricted:
            matched = cron_dow in days_of_week
        else:
            matched = True
        if not matched:
            continue
        base = int(day.timestamp())
        for hour in sorted(hours):
            for minute in sorted(minutes):
                fire_times.append(base + hour * 3600 + minute * 60)

    if len(fire_times) < 2:
        return None
    fire_times.sort()
    return max(b - a for a, b in zip(fire_times, fire_times[1:]))


def cadence_grace_seconds(expected_gap: int) -> int:
    """Grace period allowed on top of a cron gap before calling it late.

    Half the interval, floored at 3 minutes and capped at 6 hours: tight enough
    that a dead 5-minute cron surfaces within about 8 minutes, loose enough that
    a daily job is not flagged for starting 20 minutes late.
    """
    return min(6 * 3600, max(180, expected_gap // 2))


# ---------------------------------------------------------------------------
# Workflow inventory
# ---------------------------------------------------------------------------


def _as_trigger_map(raw) -> dict:
    """Normalise the ``on:`` value into a dict of trigger -> config.

    Handles the PyYAML gotcha where an unquoted ``on:`` key is parsed as the
    boolean ``True`` under YAML 1.1. Without this, every workflow silently looks
    triggerless and the whole audit reports ``not_scheduled``.

    List-valued configs are preserved verbatim: ``schedule:`` is a LIST of
    ``{cron: ...}`` mappings and ``push:`` may be a list of branches. Coercing
    those to ``{}`` silently discards every cron in the repository.
    """
    if raw is None:
        return {}
    if isinstance(raw, str):
        return {raw: {}}
    if isinstance(raw, list):
        return {str(item): {} for item in raw}
    if isinstance(raw, dict):
        normalised = {}
        for key, value in raw.items():
            if isinstance(value, (dict, list)):
                normalised[str(key)] = value
            else:
                normalised[str(key)] = {}
        return normalised
    return {}


def parse_workflow_file(path: Path) -> dict:
    """Extract the cadence-relevant facts from one workflow file."""
    info: dict = {
        "path": str(path).replace("\\", "/"),
        "name": path.stem,
        "triggers": {},
        "crons": [],
        "cancel_in_progress": False,
        "parse_error": None,
    }
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:  # noqa: BLE001 - report, never crash the sweep
        info["parse_error"] = str(exc)
        return info
    if not isinstance(data, dict):
        info["parse_error"] = "workflow root is not a mapping"
        return info

    info["name"] = data.get("name") or path.stem
    raw_on = data.get("on")
    if raw_on is None and True in data:  # YAML 1.1 boolean-ised `on:` key
        raw_on = data[True]
    triggers = _as_trigger_map(raw_on)
    info["triggers"] = triggers

    schedule = triggers.get("schedule")
    if isinstance(schedule, list):
        for entry in schedule:
            if isinstance(entry, dict) and entry.get("cron"):
                info["crons"].append(str(entry["cron"]).strip())

    for job in (data.get("jobs") or {}).values():
        if not isinstance(job, dict):
            continue
        concurrency = job.get("concurrency")
        if isinstance(concurrency, dict) and concurrency.get("cancel-in-progress") is True:
            info["cancel_in_progress"] = True
    concurrency = data.get("concurrency")
    if isinstance(concurrency, dict) and concurrency.get("cancel-in-progress") is True:
        info["cancel_in_progress"] = True

    return info


def classify_trigger(triggers: dict, crons: list[str]) -> tuple[str, str]:
    """Return (category, reason) describing what cadence to expect.

    Categories: ``scheduled``, ``manual``, ``reusable``, ``event``, ``release``,
    ``unknown``. Only ``scheduled`` can ever be late.
    """
    automatic = {name for name in triggers if name not in ("workflow_dispatch", "workflow_call")}
    if "workflow_dispatch" in triggers and not automatic:
        return "manual", "workflow_dispatch only - no timetable to miss"
    if "workflow_call" in triggers and not automatic:
        return "reusable", "workflow_call only - runs as part of a caller"
    if crons:
        return "scheduled", "cron schedule declared"
    if not triggers:
        return "unknown", "no trigger block could be read"
    if automatic <= {"release", "deployment", "deployment_status"}:
        return "release", "release/deployment only - fires per release, not per clock"
    return "event", "event-driven only (" + ", ".join(sorted(automatic)) + ")"


# ---------------------------------------------------------------------------
# Census
# ---------------------------------------------------------------------------


@dataclass
class Observation:
    """One workflow's most recent run, as captured by the census."""

    path: str
    state: str = "active"
    conclusion: str = ""
    status: str = ""
    created: datetime | None = None
    event: str = ""


def _parse_time(text: str) -> datetime | None:
    text = (text or "").strip()
    if not text:
        return None
    for candidate in (text.replace("Z", "+00:00"), text):
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            continue
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def load_census(path: Path) -> tuple[dict[str, Observation], datetime]:
    """Read the census TSV. The file mtime IS the observation timestamp."""
    observed_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    observations: dict[str, Observation] = {}
    text = path.read_text(encoding="utf-8", errors="replace")
    first_line = text.splitlines()[0] if text.splitlines() else ""
    delimiter = "\t" if "\t" in first_line else ","
    for row in csv.DictReader(text.splitlines(), delimiter=delimiter):
        normalised = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        workflow_path = normalised.get("path", "")
        if not workflow_path:
            continue
        observations[workflow_path.replace("\\", "/")] = Observation(
            path=workflow_path.replace("\\", "/"),
            state=normalised.get("state", "active") or "active",
            conclusion=normalised.get("conclusion", ""),
            status=normalised.get("status", ""),
            created=_parse_time(normalised.get("created", "")),
            event=normalised.get("event", ""),
        )
    return observations, observed_at


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------


@dataclass
class Verdict:
    path: str
    name: str
    classification: str
    reason: str
    evidence: dict = field(default_factory=dict)


def classify(
    workflow: dict,
    observation: Observation | None,
    observed_at: datetime,
    max_audit_age_hours: float = 24.0,
    now: datetime | None = None,
) -> Verdict:
    """Produce one verdict for one workflow.

    Freshness comparisons use ``observed_at`` (when the census was taken), never
    the wall clock, so a replayed census always classifies identically. ``now``
    only decides whether the census itself is too old to trust.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    path = workflow["path"]
    name = workflow["name"]
    evidence: dict = {
        "crons": workflow["crons"],
        "triggers": sorted(workflow["triggers"]),
        "cancel_in_progress": workflow["cancel_in_progress"],
    }
    if workflow.get("parse_error"):
        return Verdict(path, name, NEEDS_REVIEW, f"workflow YAML unreadable: {workflow['parse_error']}", evidence)

    if observation is not None:
        evidence.update(
            {
                "last_conclusion": observation.conclusion,
                "last_status": observation.status,
                "last_event": observation.event,
                "last_run_at": observation.created.isoformat() if observation.created else None,
                "github_state": observation.state,
            }
        )

    # 1. Not active. Reported, never counted as broken.
    if observation is not None and observation.state and observation.state != "active":
        return Verdict(path, name, DISABLED, f"GitHub state is '{observation.state}'", evidence)

    # 2. No timetable -> cannot be late.
    category, category_reason = classify_trigger(workflow["triggers"], workflow["crons"])
    evidence["cadence_category"] = category
    if category != "scheduled":
        return Verdict(path, name, NOT_SCHEDULED, category_reason, evidence)

    # 3. Scheduled: derive this workflow's own expected gap.
    gaps = [g for g in (cron_max_gap_seconds(c) for c in workflow["crons"]) if g]
    if not gaps:
        return Verdict(path, name, NEEDS_REVIEW, "cron expression could not be interpreted", evidence)
    expected_gap = min(gaps)
    grace = cadence_grace_seconds(expected_gap)
    evidence.update({"expected_gap_seconds": expected_gap, "grace_seconds": grace})

    # 4. Nothing observed at all.
    if observation is None or observation.conclusion in ("", NEVER_RUN_SENTINEL):
        return Verdict(path, name, NO_OBSERVED_RUN, "scheduled, but no run appears in the census", evidence)

    # 5. How stale is our own observation set?
    census_age_hours = max(0.0, (now - observed_at).total_seconds()) / 3600.0
    since_last_run = (observed_at - observation.created).total_seconds() if observation.created else None

    # 6. Latest run state.
    conclusion = observation.conclusion.lower()
    status = observation.status.lower()

    if conclusion in FAILURE_CONCLUSIONS:
        return Verdict(path, name, FAILED, f"latest run concluded '{conclusion}'", evidence)
    if conclusion in INCONCLUSIVE_CONCLUSIONS or status in INCONCLUSIVE_CONCLUSIONS:
        return Verdict(path, name, NEEDS_REVIEW, f"latest run is '{conclusion or status}', not finished", evidence)
    if conclusion == "skipped":
        return Verdict(
            path,
            name,
            UNEXPECTEDLY_SKIPPED,
            "latest run concluded 'skipped' on an automatic trigger - review the job conditions, "
            "this is often intentional",
            evidence,
        )
    if conclusion == "cancelled":
        detail = "with cancel-in-progress enabled" if workflow["cancel_in_progress"] else "with no cancel-in-progress"
        return Verdict(
            path,
            name,
            NEEDS_REVIEW,
            f"latest run was cancelled {detail} - correlate against newer runs before treating as a defect",
            evidence,
        )
    if conclusion != "success":
        return Verdict(path, name, NEEDS_REVIEW, f"unrecognised conclusion '{conclusion}'", evidence)

    if observation.created is None:
        return Verdict(path, name, NEEDS_REVIEW, "succeeded, but the run timestamp was unreadable", evidence)

    # 7. A green run does not prove the SCHEDULE works. If the latest run came
    #    from a different trigger, cron health is unverified.
    if observation.event and observation.event != "schedule" and "schedule" in workflow["triggers"]:
        return Verdict(
            path,
            name,
            NEEDS_REVIEW,
            f"latest run came from '{observation.event}', so cron health is unverified "
            f"(expected fires every {expected_gap // 60} min)",
            evidence,
        )

    # 8. Freshness against this workflow's own cadence.
    if since_last_run is None:
        return Verdict(path, name, NEEDS_REVIEW, "run timestamp unreadable", evidence)
    deadline = expected_gap + grace
    evidence["seconds_since_last_run"] = int(since_last_run)
    evidence["deadline_seconds"] = deadline

    if since_last_run <= deadline:
        return Verdict(path, name, HEALTHY, f"ran within its {expected_gap // 60} min cadence", evidence)

    # Downgrade late -> needs_review when our own census is stale.
    if census_age_hours > max_audit_age_hours:
        return Verdict(
            path,
            name,
            NEEDS_REVIEW,
            f"appears {int(since_last_run // 60)} min stale, but the census itself is "
            f"{census_age_hours:.0f}h old - refresh before concluding",
            evidence,
        )
    return Verdict(
        path,
        name,
        LATE,
        f"no run for {int(since_last_run // 60)} min against a {expected_gap // 60} min cadence "
        f"(deadline {int(deadline // 60)} min)",
        evidence,
    )


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def build_report(verdicts: list[Verdict], observed_at: datetime, census_path: Path) -> dict:
    counts = {state: 0 for state in ALL_STATES}
    for verdict in verdicts:
        counts[verdict.classification] = counts.get(verdict.classification, 0) + 1
    age_seconds = int((datetime.now(timezone.utc) - observed_at).total_seconds())
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "census_path": str(census_path),
        "audit_observed_at": observed_at.isoformat(timespec="seconds"),
        "audit_age_seconds": age_seconds,
        "provenance": "classifications are as-of audit_observed_at, not as-of generated_at",
        "counts": counts,
        "workflows": [
            {
                "path": verdict.path,
                "name": verdict.name,
                "classification": verdict.classification,
                "reason": verdict.reason,
                "evidence": verdict.evidence,
            }
            for verdict in sorted(verdicts, key=lambda v: (v.classification, v.path))
        ],
    }


def render_markdown(report: dict) -> str:
    counts = report["counts"]
    lines = [
        "# GitHub Actions expected-cadence audit",
        "",
        f"- Observed at: `{report['audit_observed_at']}` (census age {report['audit_age_seconds']}s)",
        f"- Census: `{report['census_path']}`",
        f"- Workflows: {len(report['workflows'])}",
        "",
        "| state | count |",
        "|---|---|",
    ]
    for state in ALL_STATES:
        lines.append(f"| {state} | {counts.get(state, 0)} |")

    interesting = [FAILED, LATE, UNEXPECTEDLY_SKIPPED, NO_OBSERVED_RUN, ORPHAN_CENSUS_RECORD]
    for state in interesting:
        rows = [w for w in report["workflows"] if w["classification"] == state]
        if not rows:
            continue
        lines += ["", f"## {state} ({len(rows)})", "", "| workflow | reason |", "|---|---|"]
        for row in rows:
            lines.append(f"| `{Path(row['path']).name}` | {row['reason']} |")

    review = ["needs_review"]
    for state in review:
        rows = [w for w in report["workflows"] if w["classification"] == state]
        if not rows:
            continue
        lines += ["", f"## {state} ({len(rows)})", "", "| workflow | reason |", "|---|---|"]
        for row in rows:
            lines.append(f"| `{Path(row['path']).name}` | {row['reason']} |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def collect_workflows(root: Path) -> list[dict]:
    directory = root / WORKFLOW_DIR
    if not directory.is_dir():
        return []
    return [
        parse_workflow_file(path)
        for path in sorted(directory.iterdir())
        if path.suffix in WORKFLOW_SUFFIXES and path.is_file()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--census", required=True, help="run census TSV/CSV captured by gha_web_census.py")
    parser.add_argument("--repo-root", default=".", help="repository root holding .github/workflows")
    parser.add_argument("--max-audit-age-hours", type=float, default=24.0,
                        help="downgrade late -> needs_review when the census is older than this")
    parser.add_argument("--json-out", help="write the machine-readable report here")
    parser.add_argument("--md-out", help="write a markdown summary here")
    parser.add_argument("--fail-on", default="failed",
                        help="comma-separated states that should exit 1 (default: failed)")
    args = parser.parse_args(argv)

    census_path = Path(args.census)
    if not census_path.is_file():
        print(f"census not found: {census_path}", file=sys.stderr)
        print("capture one first, e.g. python3 tools/gha_web_census.py --out /tmp/wf_census.tsv", file=sys.stderr)
        return 2

    observations, observed_at = load_census(census_path)
    workflows = collect_workflows(Path(args.repo_root))
    if not workflows:
        print(f"no workflow files under {args.repo_root}/{WORKFLOW_DIR}", file=sys.stderr)
        return 2

    now = datetime.now(timezone.utc)
    verdicts = [
        classify(workflow, observations.get(workflow["path"]), observed_at, args.max_audit_age_hours, now)
        for workflow in workflows
    ]
    # Census records with no file on disk are invisible to a file-driven audit.
    # Report them explicitly instead of dropping them.
    on_disk = {workflow["path"] for workflow in workflows}
    for path in sorted(set(observations) - on_disk):
        observation = observations[path]
        evidence = {
            "last_conclusion": observation.conclusion,
            "last_status": observation.status,
            "last_event": observation.event,
            "last_run_at": observation.created.isoformat() if observation.created else None,
            "github_state": observation.state,
        }
        if path.startswith("dynamic/"):
            verdicts.append(Verdict(path, Path(path).name, GITHUB_MANAGED,
                                    "workflow is created and owned by GitHub", evidence))
        else:
            verdicts.append(Verdict(path, Path(path).name, ORPHAN_CENSUS_RECORD,
                                    "census reports runs, but no YAML exists in the repo - "
                                    "deleted-but-enabled, or a stale census record", evidence))
    report = build_report(verdicts, observed_at, census_path)

    markdown = render_markdown(report)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.md_out:
        out = Path(args.md_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown, encoding="utf-8")
    print(markdown)

    fail_on = {token.strip().lower() for token in args.fail_on.split(",") if token.strip()}
    tripped = sorted(state for state in fail_on if report["counts"].get(state))
    if tripped:
        print(f"FAILING on {', '.join(tripped)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
