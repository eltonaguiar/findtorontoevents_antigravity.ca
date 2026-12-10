#!/usr/bin/env python3
"""gha_quality_framework.py - structural quality rules (Q1-Q11) for GitHub Actions workflows.

Complements, does not replace, tools/gha_health_audit.py (R1-R12 = "what is broken NOW" from run
history). This tool asks whether the workflow *file itself* is well built: offline, deterministic,
no network, no token.

Layers:
  A  inventory  - parse every workflow YAML, record triggers, cron, permissions, timeouts,
                   secrets, actions and pins, continue-on-error, `|| true`, push steps,
                   artifacts produced/consumed.
  B  rules      - Q1..Q11 (see RULES below), each fail-closed.
  C  runtime    - optionally reads GHACTIONS_LIVE/gha_health.json (R1-R12 output) to add
                   broken-now / flapping signals to the score. Skipped if the file is absent.
  D  scoring    - per-workflow 0-100 score with stated weights; repo aggregate.
  E  gate       - --check exits non-zero on any blocking rule violation.

Modes:
  python3 tools/gha_quality_framework.py --dry-run         # offline, all workflows, writes nothing
  python3 tools/gha_quality_framework.py --check           # exit 1 on blocking violations
  python3 tools/gha_quality_framework.py --workflows-dir X --dry-run
  python3 tools/gha_quality_framework.py --self-test       # Q-rule fixtures, no repo needed

Writes (only when not --dry-run/--self-test and --out given):
  GHACTIONS_LIVE/gha_quality.json and GHACTIONS_LIVE/gha_quality.md
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - hard dependency for this tool
    yaml = None

DEFAULT_WORKFLOWS = Path(".github/workflows")
_REPO_ROOT: Optional[Path] = None
DEFAULT_OUT = Path("GHACTIONS_LIVE")

# ---------------------------------------------------------------- rule registry
# severity: P0 = blocking under --check, P1 = blocking, P2 = advisory (reported, score only).
RULES: Dict[str, Dict[str, Any]] = {
    "Q1": {"name": "cron-stampede", "severity": "P2",
           "why": "two workflows scheduled at the same minute contend for runners and API budget"},
    "Q2": {"name": "unpinned-action", "severity": "P1",
           "why": "a mutable tag (or none) can change under you or be taken over"},
    "Q3": {"name": "write-all-default", "severity": "P1",
           "why": "a pushing workflow with no `permissions:` runs with the repo default (often write-all)"},
    "Q4": {"name": "self-push-without-skip-ci", "severity": "P2",
           "why": "a commit step without [skip ci] re-triggers the workflow (push trigger => loop)"},
    "Q5": {"name": "duplicate-producer", "severity": "P0",
           "why": "two workflows write the same artifact path (the class of bug that made /audit lag /audit3)"},
    "Q6": {"name": "orphan-artifact", "severity": "P2",
           "why": "a produced JSON that no workflow consumes (dead output, or a consumer was renamed)"},
    "Q7": {"name": "silent-failure", "severity": "P0",
           "why": "continue-on-error or `|| true` on a gate-shaped step hides a failed check"},
    "Q8": {"name": "missing-timeout", "severity": "P1",
           "why": "no timeout-minutes is the phantom-queue generator (runs hang until GitHub kills them)"},
    "Q9": {"name": "secret-sprawl", "severity": "P2",
           "why": "one secret referenced by more workflows than the fan-in bound widens blast radius"},
    "Q10": {"name": "dead-schedule", "severity": "P2",
            "why": "a cron whose workflow has not run in > 2x its interval is silently dead"},
    "Q13": {"name": "outcome-ref-unresolved", "severity": "P1",
            "why": "a step reads steps.<id>.outcome for an id that does not exist in that job, so the guard can "
                   "never resolve - permanently red, or permanently green because it never matches"},
    "Q12": {"name": "schedule-string-drift", "severity": "P1",
            "why": "an `if: github.event.schedule == '<cron>'` that names a cron the file no longer has means "
                   "that step never runs on schedule - it fails open, silently, with a green badge"},
    "Q11": {"name": "dispatch-default-shadows-var", "severity": "P2",
            "why": "`inputs.x || vars.Y` can never reach vars.Y when the dispatch input has a non-empty default, so a manual run silently uses the wrong threshold"},
}

BLOCKING_SEVERITIES = {"P0", "P1"}
SECRET_FANIN_BOUND = 8       # Q9: a secret used by more than this many workflows is flagged
DEAD_SCHEDULE_HOURS = 48     # Q10 fallback bound when no run history is available (2x a daily cron)

GATE_WORD_RE = re.compile(r"\b(gate|check|lint|test|verify|validate|assert|guard)\b", re.I)
# Q11: the falsy-fallback idiom, whichever spelling of the inputs context is used
DISPATCH_SHADOW_RE = re.compile(r"(?:github\.event\.inputs|inputs)\.([A-Za-z_][\w-]*)\s*\|\|\s*vars\.", re.I)
# a step whose first action is one of these is not a gate, even if its text says "verify"
# (deploy/commit steps are retried or tolerated by design)
NON_GATE_ACTION_RE = re.compile(r"^(commit|deploy|push|upload|download|mirror|prepare|sync|fetch|prune|alert)\b", re.I)
# an explicit declaration that failure is tolerated: not "silent", so not a Q7 hit
# 2026-12-10: a step whose pre-mask `outcome`/`conclusion` is read by another step in the same job is
# compensated by design (multi-asset-scanner.yml, ab_analysis.yml). Matched on ids so the reader must
# actually name the step.
# Q12b: the same drift through a shell variable - `CRON="${{ github.event.schedule }}"` followed by
# `[ "$CRON" = "0 5,11,17,23 * * *" ]`. meta-strategy.yml did exactly this and its full pipeline never ran.
SCHED_VAR_ASSIGN_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=\"?\$\{\{\s*github\.event\.schedule\s*\}\}")
CRON_SHAPE_RE = re.compile(r"^\s*[\d*,\-/]+\s+[\d*,\-/]+\s+[\d*,\-/]+\s+[\d*,\-/]+\s+[\d*,\-/]+\s*$")
SCHEDULE_REF_RE = re.compile(r"github\.event\.schedule\s*==\s*['\"]([^'\"]+)['\"]")
OUTCOME_REF_RE = re.compile(r"steps\.([A-Za-z0-9_-]+)\.(?:outcome|conclusion)")
TOLERANT_DECL_RE = re.compile(
    r"optional|non[- ]fatal|non[- ]blocking|best[- ]effort|advisory|informational|"
    r"preview|verification only|\(loud|soft[- ]fail|continue|"
    # 2026-12-08: a step that declares itself a measurement in its own name is a
    # measurement, not a gate - "Time the full suite (measurement, not a gate)" and
    # "Measure the test tree (collect-only, nothing executed)" both carry
    # `continue-on-error: true` BY DESIGN and were reported as silent gates
    # (2 of the 10 NEW findings in run 48129000161).
    r"measurement|not a gate|collect-only", re.I)
# first-party action owners: a major tag is the documented convention for them
FIRST_PARTY_OWNERS = {"actions", "github"}


# ---------------------------------------------------------------- model
@dataclass
class Workflow:
    path: str
    name: str = ""
    data: Dict[str, Any] = field(default_factory=dict)
    parse_error: Optional[str] = None
    triggers: Set[str] = field(default_factory=set)
    crons: List[str] = field(default_factory=list)
    has_permissions: bool = False
    permissions: Any = None
    concurrency: Any = None
    secrets: Set[str] = field(default_factory=set)
    actions: List[Tuple[str, str]] = field(default_factory=list)   # (uses, pin)
    continue_on_error: int = 0
    or_true: int = 0
    gate_steps: List[str] = field(default_factory=list)
    silent_gate_steps: List[str] = field(default_factory=list)
    acknowledged_gate_steps: List[str] = field(default_factory=list)
    outcome_gate_steps: List[str] = field(default_factory=list)
    dangling_schedule_refs: List[str] = field(default_factory=list)
    unresolved_outcome_refs: List[str] = field(default_factory=list)
    has_timeout: bool = False
    job_timeouts: Dict[str, Optional[int]] = field(default_factory=dict)
    reusable_jobs: Set[str] = field(default_factory=set)   # jobs that `uses:` a reusable workflow
    push_steps: List[str] = field(default_factory=list)
    push_has_skip_ci: bool = False
    produces: Set[str] = field(default_factory=set)
    artifacts_written: Set[str] = field(default_factory=set)   # "> path": this workflow computes it
    artifacts_staged: Set[str] = field(default_factory=set)    # "git add path": it only commits it
    consumes: Set[str] = field(default_factory=set)
    writes_repo: bool = False


ARTIFACT_RE = re.compile(r"([\w.\-/]+\.(?:json|jsonl|csv|parquet|md))")
SKIP_CI_RE = re.compile(r"\[skip ci\]|\[ci skip\]|\[no ci\]|\[skip-ci\]", re.I)


def _as_list(x: Any) -> List[Any]:
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def _cron_minute(expr: str) -> Optional[str]:
    parts = expr.split()
    return parts[0] if parts else None


def load_workflows(workflows_dir: Path) -> List[Workflow]:
    wfs: List[Workflow] = []
    for p in sorted(list(workflows_dir.glob("*.yml")) + list(workflows_dir.glob("*.yaml"))):
        wf = Workflow(path=str(p))
        try:
            # encoding matters: workflows are UTF-8 (em-dashes etc). On a Windows
            # runner the locale default (cp1252) throws UnicodeDecodeError on 5
            # files, and a "parse error" here means the workflow was invisible to
            # every rule - fail-closed becomes silently-half-blind instead.
            data = yaml.safe_load(p.read_text(encoding="utf-8")) if yaml else None
            if not isinstance(data, dict):
                raise ValueError("top-level is not a mapping")
            wf.data = data
        except Exception as e:  # fail closed: an unparsable workflow is still inventoried
            wf.parse_error = f"{type(e).__name__}: {e}"
            wfs.append(wf)
            continue
        inventory(wf)
        wfs.append(wf)
    return wfs


def inventory(wf: Workflow) -> None:
    """Layer A."""
    d = wf.data
    wf.name = str(d.get("name") or Path(wf.path).stem)
    # `on` may be a string, list, or dict; YAML 1.1 makes bare `on` a bool True
    on = d.get("on", d.get(True))
    if isinstance(on, str):
        wf.triggers = {on}
    elif isinstance(on, list):
        wf.triggers = {str(x) for x in on}
    elif isinstance(on, dict):
        wf.triggers = {str(k) for k in on.keys()}
        sched = on.get("schedule") or []
        for s in _as_list(sched):
            if isinstance(s, dict) and s.get("cron"):
                wf.crons.append(str(s["cron"]))
    if "permissions" in d:
        wf.has_permissions = True
        wf.permissions = d.get("permissions")
    wf.concurrency = d.get("concurrency")
    jobs = d.get("jobs") or {}
    if isinstance(jobs, dict):
        for jname, job in jobs.items():
            if not isinstance(job, dict):
                continue
            # A job that calls a reusable workflow (`uses:`) cannot declare
            # `timeout-minutes` - GitHub rejects the key - so its timeout lives in
            # the callee's own job. Invoicing it as "missing" reddened the gate on
            # every caller of ./.github/workflows/_schedule-fields.yml (7 of the 10
            # NEW findings in run 48129000161). Reusable-call jobs are excluded from
            # Q8; the callee is linted as its own workflow file.
            if job.get("uses"):
                wf.reusable_jobs.add(str(jname))
                continue
            tmo = job.get("timeout-minutes")
            wf.job_timeouts[str(jname)] = tmo
            _steps = [st for st in _as_list(job.get("steps")) if isinstance(st, dict)]
            # A masked step is not silently swallowing if another step in the same job reads its
            # pre-mask outcome/conclusion and acts on it - that is how failure semantics get restored
            # after a commit step that must still run. Collected per job because the reader may precede
            # or follow the step.
            _readers: Set[str] = set()
            for _st in _steps:
                _blob = " ".join(str(_st.get(k)) for k in ("run", "if", "env", "with") if _st.get(k))
                _readers.update(m.group(1) for m in OUTCOME_REF_RE.finditer(_blob))
            # Q13: a reader that names a step id which does not exist can never resolve - the guard is
            # either permanently red (compares '' to success) or permanently green (never matches).
            _ids = {str(st.get("id")) for st in _steps if st.get("id")}
            for _u in sorted(_readers - _ids):
                wf.unresolved_outcome_refs.append(f"{jname}:{_u}")
            for step in _steps:
                _scan_step(wf, step, str(jname), outcome_readers=_readers)
                _cond = " ".join(str(step.get(k) or "") for k in ("if", "run", "env"))
                wf.dangling_schedule_refs.extend(SCHEDULE_REF_RE.findall(_cond))
                if isinstance(step.get("run"), str):
                    wf.dangling_schedule_refs.extend(_schedule_var_literals(step["run"]))
    # a workflow-level timeout does not exist in GHA; timeouts are per job
    wf.has_timeout = bool(wf.job_timeouts) and all(v is not None for v in wf.job_timeouts.values())


def _strip_shell_comments(run: str) -> str:
    """Drop `# ...` comments so an idiom *mentioned* in prose is not a finding.

    Measured 2026-12-10: torontoevent-deploy-live-monitor.yml carried the comment
    "# Use || true so slow endpoints ... don't fail the step" and Q7 flagged the step for the comment alone.
    """
    out = []
    for line in run.splitlines():
        idx = line.find("#")
        if idx == 0 or (idx > 0 and line[idx - 1] in " \t"):
            line = line[:idx]
        out.append(line)
    return "\n".join(out)


def _scan_step(wf: Workflow, step: Dict[str, Any], job: str,
               outcome_readers: Optional[Set[str]] = None) -> None:
    uses = step.get("uses")
    if uses:
        uses = str(uses)
        if "@" in uses:
            ref = uses.rsplit("@", 1)
            wf.actions.append((ref[0], ref[1]))
        else:
            wf.actions.append((uses, ""))
    run = step.get("run")
    name = str(step.get("name") or "").strip()
    if step.get("continue-on-error") in (True, "true"):
        wf.continue_on_error += 1
    if isinstance(run, str):
        if "|| true" in run or "|| :" in run:
            wf.or_true += run.count("|| true") + run.count("|| :")
        label = name or run.strip().splitlines()[0][:80]
        is_gate = (bool(GATE_WORD_RE.search(label))
                   and not NON_GATE_ACTION_RE.match(label)
                   and not TOLERANT_DECL_RE.search(label))
        if is_gate:
            wf.gate_steps.append(label)
            _code = _strip_shell_comments(run)
            _swallows = (step.get("continue-on-error") in (True, "true")
                         or "|| true" in _code or "|| :" in _code)
            if _swallows:
                # 2026-12-10: a swallow can be COMPENSATED - `RESULT=$(curl ...) || true` followed by a
                # python block that exits 1 when the body is empty or unparseable does fail the step.
                # The author declares that inline with a `gate-compensated: <why>` comment, so the claim
                # is auditable in the file rather than the rule inferring it or the finding being deleted.
                _sid = str(step.get("id") or "")
                if _sid and outcome_readers and _sid in outcome_readers:
                    # another step reads steps.<id>.outcome and decides what to do with it
                    wf.outcome_gate_steps.append(label)
                elif "gate-compensated:" in run:
                    wf.acknowledged_gate_steps.append(label)
                else:
                    wf.silent_gate_steps.append(label)
        # artifact producers / consumers / push detection
        for m in ARTIFACT_RE.finditer(run):
            tok = m.group(1)
            # An absolute path is runner-local scratch (${RUNNER_TEMP}/x.md,
            # /tmp/x.md): every run gets its own directory, so two workflows writing
            # "the same" absolute path cannot collide. Treating them as repo
            # artifacts produced a phantom Q5 ("2 workflows write /issue_body.md" -
            # both are ${RUNNER_TEMP}/issue_body.md, one per run).
            if tok.startswith("/"):
                continue
            # 2026-12-10: `> "updates/${DATE}-strategy-scorecard.md"` split inside ${...} and yielded the token
            # "-strategy-scorecard.md", which Q6 then reported as an orphan artifact. A path never begins with "-",
            # so dash-leading tokens are flags, not artifacts.
            if tok.startswith("-"):
                continue
            esc = re.escape(tok)
            # Two hazards were conflated here, and Q5's headline number was wrong because of it:
            #   WRITE ("> path", ">> path")  - this workflow computes the artifact. Two writers means two
            #                                  sources of truth that can disagree.
            #   STAGE ("git add path")       - this workflow only commits what someone else wrote. Several
            #                                  committers is a commit race (last push wins), not duplicated work.
            # 2026-12-10: data/freshpicks_gate_state.json was reported as "6 workflows write it" when one
            # script (cross_aggregation/freshpicks_gate.py) writes it and six workflows `git add` it.
            # Both still count as `produces` so Q6 (orphan artifact) keeps seeing the file.
            _is_write = bool(re.search(r">>?\s*\S*" + esc, run))
            _is_stage = bool(re.search(r"git\s+add\s+\S*" + esc, run))
            if _is_write or _is_stage:
                wf.produces.add(tok)
                if _is_write:
                    wf.artifacts_written.add(tok)
                if _is_stage:
                    wf.artifacts_staged.add(tok)
            # consumer: the file is read, e.g. `cat out.json`, `jq ... out.json`, `open("out.json")`,
            # `< out.json`, or passed as an argument to a script that is not a write
            if (re.search(r"\b(?:cat|jq|head|tail|less|grep|wc)\b[^|;\n]*" + esc, run)
                    or re.search(r"open\(\s*['\"]?" + esc, run)
                    or re.search(r"<\s*" + esc, run)
                    or re.search(r"python3?\s+\S+\.py\s+[^|;\n]*" + esc, run)):
                wf.consumes.add(tok)
        if re.search(r"\bgit\s+(push|commit)\b", run):
            wf.push_steps.append(name or f"step in {job}")
            wf.writes_repo = True
            if SKIP_CI_RE.search(run) or SKIP_CI_RE.search(name):
                wf.push_has_skip_ci = True
        if re.search(r"\bgit\s+push\b", run) and SKIP_CI_RE.search(run):
            wf.push_has_skip_ci = True
    # secrets in env / with blocks
    for txt in (json.dumps(step.get("env") or {}), json.dumps(step.get("with") or {})):
        for m in re.finditer(r"secrets\.([A-Za-z0-9_]+)", txt):
            wf.secrets.add(m.group(1))
    if isinstance(run, str):
        for m in re.finditer(r"\$\{\{\s*secrets\.([A-Za-z0-9_]+)", run):
            wf.secrets.add(m.group(1))


# ---------------------------------------------------------------- rules (Layer B)
def _finding(rule: str, wf: str, detail: str, evidence: str = "") -> Dict[str, Any]:
    return {"rule": rule, "rule_name": RULES[rule]["name"], "severity": RULES[rule]["severity"],
            "workflow": wf, "detail": detail, "evidence": evidence}


def q1_cron_stampede(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    by_minute: Dict[str, List[str]] = defaultdict(list)
    for wf in wfs:
        for c in wf.crons:
            m = _cron_minute(c)
            if m is not None and m != "*":
                by_minute[m].append(f"{wf.name} ({c})")
    out = []
    for minute, names in sorted(by_minute.items()):
        if len(names) > 1:
            out.append(_finding("Q1", "(repo)", f"{len(names)} workflows share cron minute :{minute}",
                                "; ".join(sorted(names))))
    return out


def q2_unpinned_action(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    """Third-party actions must be pinned. First-party `actions/*` may use a major tag.

    Rationale: GitHub's own actions are the documented convention to reference by major
    (actions/checkout@v6); a SHA pin there is high churn, low value. A third-party action on a
    mutable tag is a real supply-chain risk.
    """
    out = []
    for wf in wfs:
        for uses, pin in wf.actions:
            if uses.startswith("./"):
                continue
            owner = uses.split("/", 1)[0].lower()
            if not pin:
                out.append(_finding("Q2", wf.name, f"action without version: {uses}"))
            elif owner not in FIRST_PARTY_OWNERS and not re.fullmatch(r"[0-9a-f]{40}", pin):
                out.append(_finding("Q2", wf.name, f"third-party action not SHA-pinned: {uses}@{pin}"))
    return out


def q3_write_all_default(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    out = []
    for wf in wfs:
        if wf.writes_repo and not wf.has_permissions:
            out.append(_finding("Q3", wf.name, "pushes to the repo but declares no `permissions:`"))
        elif wf.writes_repo and wf.permissions == "write-all":
            out.append(_finding("Q3", wf.name, "pushes and declares `permissions: write-all`"))
    return out


def q4_self_push_no_skip_ci(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    out = []
    for wf in wfs:
        if wf.push_steps and not wf.push_has_skip_ci:
            out.append(_finding("Q4", wf.name,
                                f"{len(wf.push_steps)} commit/push step(s) with no [skip ci]",
                                ", ".join(wf.push_steps[:4])))
    return out


def q5_duplicate_producer(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    """Artifacts computed by more than one workflow.

    Only WRITES count. A workflow that merely `git add`s an artifact is committing someone else's output - many
    committers is a commit race, not duplicated compute, and counting it made this rule report "6 workflows write
    data/freshpicks_gate_state.json" for a file with exactly one producer.
    """
    producers: Dict[str, Set[str]] = defaultdict(set)
    stagers: Dict[str, Set[str]] = defaultdict(set)
    for wf in wfs:
        for a in wf.artifacts_written:
            producers[a].add(wf.name)
        for a in wf.artifacts_staged:
            stagers[a].add(wf.name)
    out = []
    # 2026-12-10: the token loop already skips ABSOLUTE scratch paths ("/tmp/x", "${RUNNER_TEMP}/x") because every
    # run gets its own directory. A RELATIVE `tmp/...` path is the same thing - each run checks out its own tree, so
    # two workflows writing tmp/audit/result.json cannot collide. Measured for the one P0 this rule produced:
    # quant-auditor-deep-nightly commits a date-stamped reports/quant_auditor_deep/<date>.json and uploads an
    # artifact named quant-auditor-deep-<timestamp>; quant-auditor-fast-pr neither stages nor uploads the path.
    # The exemption does NOT apply when any workflow stages the path (`git add tmp/x`), which makes it a repo artifact.
    SCRATCH_PREFIXES = ("tmp/", ".tmp/", "tmpdir/")
    for art, names in sorted(producers.items()):
        if art.startswith(SCRATCH_PREFIXES) and art not in stagers:
            continue
        if len(names) > 1:
            staged = sorted(stagers.get(art, set()) - names)
            detail = ", ".join(sorted(names))
            if staged:
                detail += f" (also staged by {len(staged)} other workflow(s): {', '.join(staged)})"
            out.append(_finding("Q5", "(repo)", f"{len(names)} workflows write {art}", detail))
    return out


def _client_side_consumers(root: Optional[Path], names: Set[str]) -> Set[str]:
    """Artifact basenames that a page or script loads at runtime (fetch('/data/x.json')).

    Q6 only knew about workflow-to-workflow references, so a JSON fetched by the dashboard in the browser counted as
    an orphan. Measured 2026-12-10: audit3_ledger.json and denominator.json were flagged, and /audit3 loads both.
    Uses one `git grep` over page-shaped files; if git is unavailable the rule behaves as before.
    """
    out: Set[str] = set()
    if not root or not names:
        return out
    bases = sorted({os.path.basename(n) for n in names if n})
    if not bases:
        return out
    pat = "|".join(re.escape(b) for b in bases)
    # Bare "git" resolves to the WindowsApps alias on this host and dies with WinError 5 (Access is denied) when
    # launched with cwd set, which silently turned this whole rule into a no-op. Prefer an explicit binary.
    git_bin = os.environ.get("GIT_BIN")
    if not git_bin:
        for cand in ("/usr/bin/git", r"C:\Program Files\Git\cmd\git.exe"):
            if os.path.exists(cand):
                git_bin = cand
                break
    git_bin = git_bin or "git"
    try:
        r = subprocess.run([git_bin, "grep", "-l", "-E", pat, "--", "*.html", "*.js", "*.php", "*.ts"],
                           cwd=str(root), capture_output=True, text=True, timeout=120)
    except Exception:
        return out
    files = [f for f in (r.stdout or "").splitlines() if f and not f.startswith(".github/")]
    for f in files:
        try:
            txt = (root / f).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for b in bases:
            if b in txt:
                out.add(b)
    return out


def q6_orphan_artifact(wfs: List[Workflow], page_consumers: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    produced: Dict[str, Set[str]] = defaultdict(set)
    consumed: Set[str] = set()
    for wf in wfs:
        for a in wf.produces:
            produced[a].add(wf.name)
        consumed |= wf.consumes
    pc = page_consumers or set()
    out = []
    for art, names in sorted(produced.items()):
        if art not in consumed and os.path.basename(art) not in pc:
            out.append(_finding("Q6", ", ".join(sorted(names)), f"produced but never consumed: {art}"))
    return out


def _schedule_var_literals(run: str) -> List[str]:
    """Cron-shaped literals compared against a variable assigned from github.event.schedule."""
    out: List[str] = []
    for var in set(SCHED_VAR_ASSIGN_RE.findall(run)):
        for m in re.finditer(r'\$\{?' + re.escape(var) + r'\}?"?\s*=+\s*"([^"]+)"', run):
            lit = m.group(1)
            if CRON_SHAPE_RE.match(lit):
                out.append(lit)
    return out


def q12_schedule_string_drift(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    """An `if:` naming a cron this file no longer schedules never matches, so the step is skipped forever.

    Found 2026-12-10 while throttling meme-scanner-v2: changing the cron without changing the step's
    `github.event.schedule == '...'` guard turns the scan step into dead code, and the run stays green.
    """
    out = []
    for wf in wfs:
        live = set(wf.crons)
        if not live:
            continue
        for ref in sorted(set(wf.dangling_schedule_refs) - live):
            out.append(_finding("Q12", wf.name,
                                f"if: names a cron the file does not schedule: {ref!r}",
                                f"scheduled: {', '.join(sorted(live))}"))
    return out


def q13_outcome_ref_unresolved(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    """A reader naming a step id that is not in its job.

    Found 2026-12-10 by my own aggregator: I added `${{ steps.execute.outcome }}` to live-monitor-refresh.yml
    before re-adding `id: execute` to the step, so every reference resolved to an empty string and the aggregate
    step failed while all seven producers were green.
    """
    out = []
    for wf in wfs:
        for ref in wf.unresolved_outcome_refs:
            out.append(_finding("Q13", wf.name,
                                f"reads steps.<id>.outcome for an id that does not exist: {ref}"))
    return out


def q7_acknowledged_count(wfs: List[Workflow]) -> int:
    """Swallow-shaped gate steps whose author declared the compensating exit inline."""
    return sum(len(wf.acknowledged_gate_steps) for wf in wfs)


def q7_silent_failure(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    out = []
    for wf in wfs:
        for step in wf.silent_gate_steps:
            out.append(_finding("Q7", wf.name, f"gate-shaped step swallows failure: {step}"))
    return out


def q8_missing_timeout(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    out = []
    for wf in wfs:
        if not wf.job_timeouts:
            continue
        missing = [j for j, v in wf.job_timeouts.items() if v is None]
        if missing:
            out.append(_finding("Q8", wf.name, f"{len(missing)} job(s) without timeout-minutes",
                                ", ".join(missing[:5])))
    return out


def q9_secret_sprawl(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    users: Dict[str, Set[str]] = defaultdict(set)
    for wf in wfs:
        for s in wf.secrets:
            users[s].add(wf.name)
    out = []
    for s, names in sorted(users.items()):
        if len(names) > SECRET_FANIN_BOUND:
            out.append(_finding("Q9", "(repo)", f"{s} used by {len(names)} workflows (bound {SECRET_FANIN_BOUND})"))
    return out


def q10_dead_schedule(wfs: List[Workflow], runtime: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """From the trigger side: a scheduled workflow with no run in > 2x its interval.

    Offline we can only flag schedules whose cadence is implausible (impossible minute/hour
    values) or, when the R1-R12 report is supplied, workflows whose last run is far older than
    their cron interval.
    """
    out = []
    last_run: Dict[str, float] = {}
    if runtime:
        for row in (runtime.get("rules", {}).get("R1", {}) or {}).get("rows", []) or []:
            wname = str(row.get("workflow") or "")
            age = row.get("age_hours")
            if wname and isinstance(age, (int, float)):
                last_run[wname] = max(last_run.get(wname, 0.0), float(age))
    for wf in wfs:
        if not wf.crons:
            continue
        for c in wf.crons:
            parts = c.split()
            if len(parts) != 5:
                out.append(_finding("Q10", wf.name, f"malformed cron {c!r}"))
                continue
            minute, hour = parts[0], parts[1]
            if not (minute.isdigit() or minute in {"*", "*/5", "*/10", "*/15", "*/30"} or minute.startswith("*/")):
                out.append(_finding("Q10", wf.name, f"unusual cron minute {minute!r} in {c!r}"))
            interval_h = _interval_hours(hour, parts[2])
            age = last_run.get(wf.name)
            if interval_h and age is not None and age > 2 * interval_h:
                out.append(_finding("Q10", wf.name, f"last run {age:.0f}h ago vs cron interval {interval_h:.0f}h"))
    return out


def _interval_hours(hour: str, dom: str) -> Optional[float]:
    try:
        if dom != "*":
            return 24 * 30
        if hour == "*":
            return 1.0
        if hour.startswith("*/"):
            return float(hour[2:])
        return 24.0
    except Exception:
        return None


def _iter_strings(node: Any):
    """Every string leaf under a parsed workflow, so expressions inside step env are visible."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _iter_strings(k)
            yield from _iter_strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _iter_strings(v)


# `${{ github.event.inputs.x || vars.Y }}` — the input, when it has a default, always wins
def q11_dispatch_default_shadows_var(wfs: List[Workflow]) -> List[Dict[str, Any]]:
    """A workflow_dispatch input with a non-empty `default` makes `inputs.x || vars.Y` dead code.

    The falsy-fallback idiom only reaches `vars.Y` when the input is empty, and a declared
    default fills it on every dispatch. Measured 2026-12-01: sign-coherence-gate ran a cron
    with BASELINE=0 (from vars.SIGN_FLIP_BASELINE) and failed on 1 flip, then a manual
    dispatch of the same commit reported success because its input default was 367. The
    difference was invisible unless you compared the two runs' baseline lines.

    Advisory (P2): a fail-safe default such as `apply: "0"` (dry-run) is a legitimate use, so
    the report names the pair and a reviewer decides rather than the rule failing the build.

    Known accepted instance (reviewed 2026-12-01, do not "fix" it blindly):
    auto-retire-daily.yml `apply: "0"` is a `type: choice` input over ["0","1"], so the input
    always wins on a dispatch and vars.AUTO_RETIRE_APPLY is only read by the scheduled path --
    which is the path that drives the automation. The default is the fail-safe direction (a
    dispatch cannot start quarantining picks), the variable does not currently exist, and all
    six scheduled runs to that date were clean dry-runs. Leaving it flagged is the correct
    outcome: the finding is a reminder that the variable is unreachable *on dispatch*, not a
    defect to suppress.
    """
    out = []
    for wf in wfs:
        if wf.parse_error:
            continue
        on = wf.data.get("on", wf.data.get(True))
        if not isinstance(on, dict):
            continue
        dispatch = on.get("workflow_dispatch")
        if not isinstance(dispatch, dict):
            continue
        inputs = dispatch.get("inputs")
        if not isinstance(inputs, dict):
            continue
        defaults = {str(k): (v.get("default") if isinstance(v, dict) else None)
                    for k, v in inputs.items()}
        shadowed = set()
        for text in _iter_strings(wf.data):
            for m in DISPATCH_SHADOW_RE.finditer(text):
                shadowed.add(m.group(1))
        for name in sorted(shadowed):
            default = defaults.get(name, "<no such input>")
            if default is None or default == "":
                continue  # an empty default leaves the variable reachable: correct
            out.append(_finding(
                "Q11", wf.name,
                f"dispatch input {name!r} defaults to {default!r}, shadowing `{name} || vars.*`",
                f"default={default}"))
    return out


# ---------------------------------------------------------------- scoring (Layer D)
WEIGHTS = {"parse_error": 30, "Q7": 25, "Q5": 15, "Q8": 10, "Q3": 10, "Q2": 5, "Q4": 5, "Q1": 5, "Q6": 3, "Q9": 3, "Q10": 3, "Q11": 3}


def score_workflow(wf: Workflow, findings: List[Dict[str, Any]], broken_now: bool = False) -> int:
    score = 100
    if wf.parse_error:
        score -= WEIGHTS["parse_error"]
    for f in findings:
        if f["workflow"] == wf.name or wf.name in f["workflow"]:
            score -= WEIGHTS.get(f["rule"], 3)
    if broken_now:
        score -= 10
    return max(0, score)


# ---------------------------------------------------------------- report
def build_report(wfs: List[Workflow], runtime: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    findings += q1_cron_stampede(wfs)
    findings += q2_unpinned_action(wfs)
    findings += q3_write_all_default(wfs)
    findings += q4_self_push_no_skip_ci(wfs)
    findings += q5_duplicate_producer(wfs)
    _all_produced = set()
    for _wf in wfs:
        _all_produced |= _wf.produces
    findings += q6_orphan_artifact(wfs, _client_side_consumers(_REPO_ROOT, _all_produced))
    findings += q7_silent_failure(wfs)
    findings += q8_missing_timeout(wfs)
    findings += q9_secret_sprawl(wfs)
    findings += q10_dead_schedule(wfs, runtime)
    findings += q11_dispatch_default_shadows_var(wfs)
    findings += q12_schedule_string_drift(wfs)
    findings += q13_outcome_ref_unresolved(wfs)

    broken = set()
    if runtime:
        for row in (runtime.get("rules", {}).get("R1", {}) or {}).get("rows", []) or []:
            if row.get("workflow"):
                broken.add(str(row["workflow"]))

    scores = {wf.name: score_workflow(wf, findings, wf.name in broken) for wf in wfs}
    by_rule: Dict[str, int] = defaultdict(int)
    by_sev: Dict[str, int] = defaultdict(int)
    for f in findings:
        by_rule[f["rule"]] += 1
        by_sev[f["severity"]] += 1
    aggregate = round(sum(scores.values()) / len(scores), 1) if scores else 100.0
    return {
        "schema": "gha_quality.v1",
        "n_workflows": len(wfs),
        "n_parse_errors": sum(1 for wf in wfs if wf.parse_error),
        "aggregate_score": aggregate,
        "by_rule": dict(sorted(by_rule.items())),
        "by_severity": dict(sorted(by_sev.items())),
        "blocking_violations": sum(1 for f in findings if f["severity"] in BLOCKING_SEVERITIES),
        # Swallow-shaped gate steps whose author declared the compensating exit inline. Reported so an
        # acknowledgement stays visible in the report instead of only removing a finding.
        "q7_acknowledged": q7_acknowledged_count(wfs),
        # masked gate steps whose outcome is read by another step (compensated by design)
        "q7_outcome_compensated": sum(len(wf.outcome_gate_steps) for wf in wfs),
        "rules": {k: v for k, v in RULES.items()},
        "findings": findings,
        "scores": scores,
        "weights": WEIGHTS,
        "runtime_used": runtime is not None,
    }


def render_md(rep: Dict[str, Any]) -> str:
    lines = ["# GHA quality framework (Q1-Q10)", "",
             f"- workflows scanned: {rep['n_workflows']} (parse errors: {rep['n_parse_errors']})",
             f"- aggregate score: {rep['aggregate_score']}/100",
             f"- blocking violations: {rep['blocking_violations']}",
             f"- runtime signals merged: {rep['runtime_used']}", "",
             "## Findings by rule", "", "| Rule | Name | Severity | Count |", "|---|---|---|---|"]
    for r, meta in rep["rules"].items():
        lines.append(f"| {r} | {meta['name']} | {meta['severity']} | {rep['by_rule'].get(r, 0)} |")
    lines += ["", "## Blocking findings", ""]
    blocking = [f for f in rep["findings"] if f["severity"] in BLOCKING_SEVERITIES]
    if not blocking:
        lines.append("_None._")
    else:
        lines += ["| Rule | Workflow | Detail |", "|---|---|---|"]
        for f in blocking[:80]:
            lines.append(f"| {f['rule']} | {f['workflow']} | {f['detail'].replace('|', '/')} |")
    low = sorted(rep["scores"].items(), key=lambda kv: kv[1])[:15]
    lines += ["", "## Lowest-scoring workflows", "", "| Workflow | Score |", "|---|---|"]
    for n, s in low:
        lines.append(f"| {n} | {s} |")
    lines += ["", "## Advisory findings (P2)", ""]
    advisory = [f for f in rep["findings"] if f["severity"] == "P2"]
    if not advisory:
        lines.append("_None._")
    else:
        for f in advisory[:40]:
            lines.append(f"- {f['rule']} {f['workflow']}: {f['detail']}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- self-test (Layer C fixtures)
GOOD_WF = """\
name: good-wf
on:
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: good-wf
  cancel-in-progress: false
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v6.0.0
      - name: Run tests
        run: python3 -m pytest -q
"""

BAD_WF = """\
name: bad-wf
on:
  schedule:
    - cron: '0 0 * * *'
  push:
concurrency:
  group: bad-wf
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: some/action@main
      - name: Lint gate
        continue-on-error: true
        run: python3 tools/lint.py || true
      - name: Commit report
        run: |
          git add out.json
          git commit -m "report"
          git push
      - name: Write
        run: echo '{}' > out.json
"""

BAD_WF2 = """\
name: bad-wf2
on:
  schedule:
    - cron: '0 0 * * *'
  workflow_dispatch:
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v6
      - name: Compute report
        run: echo '{}' > out.json
      - name: Commit report
        run: |
          git add out.json
          git commit -m "report"
          git push
"""

COMMENT_ONLY_WF = """\
name: comment-only-wf
on: workflow_dispatch
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Verify thing
        run: |
          # Use || true here so a slow endpoint does not fail the step
          RESULT=$(curl -s https://example.com)
          echo "$RESULT"
"""

UNRESOLVED_WF = """\
name: unresolved-wf
on: workflow_dispatch
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Verify thing
        id: probe
        continue-on-error: true
        run: python tools/probe.py
      - name: Gate outcomes
        if: always()
        env:
          O_ONE: ${{ steps.probe.outcome }}
          O_TWO: ${{ steps.missing.outcome }}
        run: python -c "import os,sys; sys.exit(0)"
"""

DRIFT_VAR_WF = """\
name: drift-var-wf
on:
  schedule:
    - cron: '56 5,11,17,23 * * *'
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Mode
        run: |
          CRON="${{ github.event.schedule }}"
          if [ "$CRON" = "0 5,11,17,23 * * *" ]; then
            echo full
          fi
"""

DRIFT_WF = """\
name: drift-wf
on:
  schedule:
    - cron: '7 * * * *'
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Scan
        if: github.event.schedule == '6-59/10 * * * *'
        run: echo hi
"""

OUTCOME_READER_WF = """\
name: outcome-reader-wf
on: workflow_dispatch
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Verify thing
        id: probe
        continue-on-error: true
        run: |
          python tools/probe.py || echo "probe non-fatal"
      - name: Commit results
        run: |
          git add -A && git commit -m "x"
      - name: Gate outcomes
        if: always()
        env:
          O_PROBE: ${{ steps.probe.outcome }}
        run: |
          python -c "import os,sys; sys.exit(0 if os.environ['O_PROBE']=='success' else 1)"
"""

UNACK_GATE_WF = """\
name: unack-gate-wf
on: workflow_dispatch
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Verify thing
        run: |
          RESULT=$(curl -s https://example.com) || true
          echo "$RESULT"
"""

ACK_GATE_WF = """\
name: ack-gate-wf
on: workflow_dispatch
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Verify thing
        run: |
          # gate-compensated: curl || true is network-only; an empty body fails json.load and exits 1
          RESULT=$(curl -s https://example.com) || true
          echo "$RESULT" | python3 -c "import json,sys; json.load(sys.stdin)"
"""

STAGE_ONLY_WF = """\
name: stage-only-wf
on: workflow_dispatch
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v6
      - name: Commit someone else's artifact
        run: |
          git add out.json
          git commit -m "x"
          git push
"""

SPRAWL_WF = """\
name: sprawl-wf
on: workflow_dispatch
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Use a popular secret
        env:
          TOKEN: ${{ secrets.SHARED_TOKEN }}
        run: echo ok
"""
SPRAWL_USERS = 9  # one more than SECRET_FANIN_BOUND

# Q11: a dispatch input whose default defeats the `|| vars.` fallback it is chained with
SHADOW_WF = """
name: shadow-wf
on:
  workflow_dispatch:
    inputs:
      baseline:
        description: Override baseline
        required: false
        default: "367"
  schedule:
    - cron: '0 4 * * *'
jobs:
  gate:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Gate decision
        env:
          BASELINE: ${{ github.event.inputs.baseline || vars.SIGN_FLIP_BASELINE || '367' }}
        run: echo "$BASELINE"
"""

# Q11 control: the same idiom with an EMPTY default, which correctly reaches vars.*
NO_SHADOW_WF = SHADOW_WF.replace('default: "367"', 'default: ""').replace("shadow-wf", "noshadow-wf")


# 2026-12-08 regression fixtures: the three shapes the rules misread in run
# 48129000161. Each one is a legitimate pattern that must produce NO finding.
REUSABLE_CALL_WF = """
name: reusable-call
on:
  schedule:
    - cron: '7 5 * * *'
jobs:
  fields:
    uses: ./.github/workflows/_schedule-fields.yml
    with:
      schedule: ${{ github.event.schedule }}
  work:
    needs: [fields]
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - run: echo hi
"""

# two workflows "writing the same" absolute path: runner scratch, not an artifact
TEMP_WRITE_WF = """
name: temp-wf
on:
  workflow_dispatch:
jobs:
  post:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Compose body
        run: |
          { echo hello; } > "${RUNNER_TEMP}/issue_body.md"
"""

Q6_PAGE_WF = """
name: q6page-wf
on: workflow_dispatch
jobs:
  a:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4
      - run: echo '{}' > data/page_loaded.json
      - run: echo '{}' > data/nobody_reads_this.json
"""

TMP_REL_WF = """
name: tmp-rel-wf
on: workflow_dispatch
jobs:
  a:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - run: echo '{}' > tmp/audit/result.json
"""

# Same write, plus `git add` of the path: staging makes it a repo artifact, so two producers is a real collision.
TMP_REL_STAGED_WF = """
name: tmp-rel-staged-wf
on: workflow_dispatch
jobs:
  a:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@v4
      - run: echo '{}' > tmp/audit/result.json
      - run: git add tmp/audit/result.json && git commit -m x && git push
"""

MEASUREMENT_WF = """
name: measurement-wf
on:
  workflow_dispatch:
jobs:
  measure:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Measure the test tree (collect-only, nothing executed)
        continue-on-error: true
        run: |
          set +e
          python3 tools/collect_test_inventory.py --collect-only tests/
"""


def _wf_from_text(text: str, name: str) -> Workflow:
    wf = Workflow(path=f"<fixture:{name}>")
    wf.data = yaml.safe_load(text) or {}
    inventory(wf)
    return wf


def self_test() -> Tuple[bool, List[str]]:
    log: List[str] = []
    if yaml is None:
        return False, ["PyYAML not available"]
    good = _wf_from_text(GOOD_WF, "good")
    bad = _wf_from_text(BAD_WF, "bad")
    bad2 = _wf_from_text(BAD_WF2, "bad2")
    sprawl = [_wf_from_text(SPRAWL_WF.replace("sprawl-wf", f"sprawl-wf-{i}"), f"sprawl{i}")
              for i in range(SPRAWL_USERS)]
    allw = [good, bad, bad2]
    checks = {
        # bad and bad2 share cron minute 0
        "Q1": lambda: q1_cron_stampede(allw),
        "Q2": lambda: q2_unpinned_action(allw),
        "Q3": lambda: q3_write_all_default(allw),
        "Q4": lambda: q4_self_push_no_skip_ci(allw),
        # bad and bad2 both write out.json
        "Q5": lambda: q5_duplicate_producer([bad, bad2]),
        "Q6": lambda: q6_orphan_artifact([bad]),
        "Q7": lambda: q7_silent_failure(allw),
        "Q8": lambda: q8_missing_timeout(allw),
        "Q9": lambda: q9_secret_sprawl(sprawl),
        "Q10": lambda: q10_dead_schedule([_wf_from_text(BAD_WF.replace("'0 0 * * *'", "'bad cron'"), "badcron")]),
        # shadow fires; its empty-default twin must stay silent
        "Q11": lambda: [f for f in q11_dispatch_default_shadows_var(
            [_wf_from_text(SHADOW_WF, "shadow"), _wf_from_text(NO_SHADOW_WF, "noshadow")])
            if "shadow" in f["workflow"] and "noshadow" not in f["workflow"]],
        # Q12 and Q13 were added with regression pins only ("PIN Q12 ...", "PIN Q13 ...").
        # tests/test_gha_quality_framework_q11.py::test_self_test_covers_every_declared_rule
        # requires a "<rule>:" line for every key in RULES, so each needs a fixture here.
        "Q12": lambda: q12_schedule_string_drift([_wf_from_text(DRIFT_WF, "drift")]),
        "Q13": lambda: q13_outcome_ref_unresolved([_wf_from_text(UNRESOLVED_WF, "unres")]),
    }
    ok = True
    for rule, fn in checks.items():
        try:
            found = fn()
        except Exception as e:  # a rule that crashes on a fixture fails
            ok = False
            log.append(f"{rule}: EXCEPTION {type(e).__name__}: {e}")
            continue
        good_hit = any("good" in f["workflow"] for f in found)
        fired = len(found) > 0
        if fired and not good_hit:
            log.append(f"{rule}: PASS (fires on bad, silent on good) - {len(found)} finding(s)")
        else:
            ok = False
            log.append(f"{rule}: FAIL fired={fired} good_hit={good_hit} findings={found[:2]}")
    # ---- regression pins for the 2026-12-08 false-positive classes.
    # These are the exact shapes that produced "10 NEW blocking violations" in run
    # 48129000161 while nothing was actually wrong. A rule that re-grows one of
    # these gaps fails the self-test instead of reddening the scheduled gate.
    guards = {
        "PIN Q8 reusable-call job is not 'missing a timeout'":
            not q8_missing_timeout([_wf_from_text(REUSABLE_CALL_WF, "reusable-call")]),
            "PIN Q5 a relative tmp/ path written by two workflows is per-run scratch, not a collision":
            not q5_duplicate_producer([
                _wf_from_text(TMP_REL_WF, "rel1"),
                _wf_from_text(TMP_REL_WF.replace("tmp-rel-wf", "tmp-rel-wf2"), "rel2"),
            ]),
        "PIN Q5 a relative tmp/ path one workflow stages is a real repo artifact":
            len(q5_duplicate_producer([
                _wf_from_text(TMP_REL_WF, "rel3"),
                _wf_from_text(TMP_REL_STAGED_WF, "rel4"),
            ])) == 1,
    "PIN Q6 an artifact a page loads in the browser is not an orphan":
        len(q6_orphan_artifact([_wf_from_text(Q6_PAGE_WF, "q6page")], {"page_loaded.json"})) == 1,
    "PIN Q6 with no page consumer both artifacts are orphans":
        len(q6_orphan_artifact([_wf_from_text(Q6_PAGE_WF, "q6page")])) == 2,
    "PIN Q6 a dash-leading flag is not an artifact":
        not any("price-scorecard" in f["detail"] for f in q6_orphan_artifact(
            [_wf_from_text(Q6_PAGE_WF.replace("data/page_loaded.json", '"updates/${D}-price-scorecard.md"'), "q6dash")])),
    "PIN Q5 staging a shared artifact is not a duplicate producer":
            not q5_duplicate_producer([
                _wf_from_text(STAGE_ONLY_WF, "stage1"),
                _wf_from_text(STAGE_ONLY_WF.replace("stage-only-wf", "stage-only-wf2"), "stage2"),
            ]),
        "PIN Q5 $RUNNER_TEMP scratch is not a shared artifact":
            not q5_duplicate_producer([
                _wf_from_text(TEMP_WRITE_WF, "temp1"),
                _wf_from_text(TEMP_WRITE_WF.replace("temp-wf", "temp-wf2"), "temp2"),
            ]),
        "PIN Q7 an idiom mentioned only in a comment is not a swallow":
            not q7_silent_failure([_wf_from_text(COMMENT_ONLY_WF, "cment")]),
        "PIN Q13 an outcome reference to a missing id fires":
            len(q13_outcome_ref_unresolved([_wf_from_text(UNRESOLVED_WF, "unres")])) == 1,
        "PIN Q13 all references resolvable is silent":
            not q13_outcome_ref_unresolved([_wf_from_text(UNRESOLVED_WF.replace("steps.missing", "steps.probe"), "unres2")]),
        "PIN Q12 a cron compared through a shell variable still fires":
            len(q12_schedule_string_drift([_wf_from_text(DRIFT_VAR_WF, "driftvar")])) == 1,
        "PIN Q12 an if naming a cron the file no longer schedules fires":
            len(q12_schedule_string_drift([_wf_from_text(DRIFT_WF, "drift")])) == 1,
        "PIN Q12 a matching cron reference is silent":
            not q12_schedule_string_drift([_wf_from_text(DRIFT_WF.replace("6-59/10 * * * *", "7 * * * *"), "drift2")]),
        "PIN Q7 a masked step whose outcome another step reads is not a silent gate":
            (not q7_silent_failure([_wf_from_text(OUTCOME_READER_WF, "or")])
             and len(_wf_from_text(OUTCOME_READER_WF, "or").outcome_gate_steps) == 1),
        "PIN Q7 an unacknowledged swallow in a gate-shaped step still fires":
            len(q7_silent_failure([_wf_from_text(UNACK_GATE_WF, "unack")])) == 1,
        "PIN Q7 a gate-compensated acknowledgement is not a silent gate":
            (not q7_silent_failure([_wf_from_text(ACK_GATE_WF, "ack")])
             and q7_acknowledged_count([_wf_from_text(ACK_GATE_WF, "ack")]) == 1),
        "PIN Q7 declared measurement is not a silent gate":
            not q7_silent_failure([_wf_from_text(MEASUREMENT_WF, "measurement")]),
    }
    for name, passed in guards.items():
        ok = ok and bool(passed)
        log.append(f"{name}: {'PASS' if passed else 'FAIL'}")

    # Q3 intentionally cannot fire on GOOD_WF (it has permissions)
    return ok, log


# ---------------------------------------------------------------- main
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workflows-dir", default=str(DEFAULT_WORKFLOWS))
    ap.add_argument("--dry-run", action="store_true", help="offline inventory + rules, writes nothing")
    ap.add_argument("--check", action="store_true", help="exit 1 when a blocking (P0/P1) rule fires")
    ap.add_argument("--self-test", action="store_true", help="run the Q-rule fixtures and exit")
    ap.add_argument("--out", default=None, help="directory for gha_quality.json/.md (default GHACTIONS_LIVE)")
    ap.add_argument("--runtime-report", default="GHACTIONS_LIVE/gha_health.json",
                    help="optional R1-R12 report to merge runtime signals")
    ap.add_argument("--baseline", default=None,
                    help="baseline JSON report; --check fails only on blocking findings NOT in it")
    ap.add_argument("--write-baseline", default=None,
                    help="write the current blocking findings as a baseline file, then exit 0")
    ap.add_argument("--no-runtime", action="store_true", help="ignore the R1-R12 report even if present")
    ap.add_argument("--json", action="store_true", help="print the JSON report to stdout")
    args = ap.parse_args(argv)

    if yaml is None:
        print("ERROR: PyYAML is required (pip install pyyaml)", file=sys.stderr)
        return 2

    if args.self_test:
        ok, log = self_test()
        for line in log:
            print(line)
        print("\nSELF-TEST", "PASS" if ok else "FAIL")
        return 0 if ok else 1

    wdir = Path(args.workflows_dir)
    global _REPO_ROOT
    _REPO_ROOT = wdir.resolve().parent.parent
    if not wdir.is_dir():
        print(f"ERROR: workflows dir not found: {wdir}", file=sys.stderr)
        return 2
    wfs = load_workflows(wdir)

    runtime = None
    if not args.no_runtime:
        rp = Path(args.runtime_report)
        if rp.is_file():
            try:
                runtime = json.loads(rp.read_text(encoding="utf-8"))
            except Exception:
                runtime = None

    rep = build_report(wfs, runtime)
    rep["generated_at"] = None  # filled by caller/CI to keep output diff-stable
    if args.json:
        print(json.dumps(rep, indent=1))
    elif args.dry_run or args.check:
        print(render_md(rep))
    if not args.dry_run and not args.check:
        outdir = Path(args.out or DEFAULT_OUT)
        outdir.mkdir(parents=True, exist_ok=True)
        (outdir / "gha_quality.json").write_text(json.dumps(rep, indent=1))
        (outdir / "gha_quality.md").write_text(render_md(rep))
        print(f"wrote {outdir/'gha_quality.json'} and {outdir/'gha_quality.md'}")
    if args.write_baseline:
        base = {"schema": "gha_quality_baseline.v1",
                "keys": sorted(_finding_key(f) for f in rep["findings"]
                               if f["severity"] in BLOCKING_SEVERITIES)}
        Path(args.write_baseline).write_text(json.dumps(base, indent=1))
        print(f"wrote baseline with {len(base['keys'])} blocking finding(s) to {args.write_baseline}")
        return 0
    if args.check:
        blocking = [f for f in rep["findings"] if f["severity"] in BLOCKING_SEVERITIES]
        if args.baseline and Path(args.baseline).is_file():
            known = set(json.loads(Path(args.baseline).read_text(encoding="utf-8")).get("keys", []))
            new = [f for f in blocking if _finding_key(f) not in known]
            print(f"\n--check (baseline): {len(new)} NEW blocking violation(s) "
                  f"of {len(blocking)} total", file=sys.stderr)
            for f in new[:40]:
                print(f"  NEW {f['rule']} {f['workflow']}: {f['detail']}", file=sys.stderr)
            return 1 if new else 0
        print(f"\n--check: {len(blocking)} blocking violation(s)", file=sys.stderr)
        return 1 if blocking else 0
    return 0


def _finding_key(f: Dict[str, Any]) -> str:
    return f"{f['rule']}|{f['workflow']}|{f['detail']}"


if __name__ == "__main__":
    sys.exit(main())
