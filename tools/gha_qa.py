#!/usr/bin/env python3
"""gha_qa.py — GitHub Actions QA for a multi-repo estate.

WHY THIS EXISTS
---------------
A GitHub Actions audit that only reads `conclusion` is a status display, not a
QA tool. In this estate we have repeatedly found that **a green job is not
evidence that work was done**:

  * a job exiting 0 while printing the same warning 400 times,
  * a step whose `|| true` decorrelated it from its own failure,
  * a missing tool that failed *closed* and silently skipped two downstream
    steps for eleven days,
  * cron workflows that were disabled (or never triggered) and therefore
    reported nothing at all.

So this tool classifies runs into six states, reads logs to find evidence that
contradicts the badge, and ranks findings by severity x silence.

SUBCOMMANDS
    inventory   workflow list + state + triggers (parsed from local YAML)
    runs        normalised recent-run history
    triage      per-run and per-workflow state classification
    logs        log fetch + line classification into E1..E8
    report      markdown report from the JSON emitted by the above

EXIT CODES (all subcommands)
    0  all healthy / nothing above threshold
    1  findings above threshold
    2  could not complete (auth, rate limit, unreachable repo, partial data)
    3  nothing to check (no workflows or no runs found)

PREREQUISITES
    `gh` on PATH, authenticated:  gh auth status   (needs `repo` scope; the
    Actions endpoints require read access to actions on the target repos).
    This tool never stores credentials; it shells out to `gh` and caches only
    the *response bodies*.

USAGE
    python3 tools/gha_qa.py inventory --json --out reports/gha_inventory.json
    python3 tools/gha_qa.py runs      --limit 30 --json --out reports/gha_runs.json
    python3 tools/gha_qa.py triage    --runs reports/gha_runs.json --json
    python3 tools/gha_qa.py logs      --run 123456 --repo <owner/repo> --failed-only
    python3 tools/gha_qa.py report    --triage reports/gha_triage.json \
                                      --logs reports/gha_logs.json --out reports/R.md
    # global flags: --refresh (bypass cache) --max-age-min N --json --out PATH

Never prints secrets: every string that reaches stdout is passed through
redact() first (tokens, keys, JWTs, URLs with embedded credentials).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / "tools" / ".cache" / "gha"
LOG_CACHE_DIR = CACHE_DIR / "logs"

DEFAULT_REPOS = [
    "eltonaguiar/findtorontoevents_antigravity.ca",
    "eltonaguiar/antigravity_review_Nov192026",
    "eltonaguiar/BESTIEJOB",
]

# Local checkouts, used only to parse trigger blocks out of the YAML text (the
# REST API does not return `on:` triggers). Missing dirs are not an error.
LOCAL_CHECKOUTS = {
    "eltonaguiar/findtorontoevents_antigravity.ca": REPO_ROOT,
    "eltonaguiar/antigravity_review_Nov192026": Path("/home/eaguiar2015/antigravity_review_Nov192026"),
    "eltonaguiar/BESTIEJOB": Path("/home/eaguiar2015/bestiejob"),
}

# ---------------------------------------------------------------------------
# TUNABLES — every number a human might want to argue with lives here.
# ---------------------------------------------------------------------------
STALL_MINUTES_DEFAULT = 120     # queued/in_progress older than this == STALLED
E3_STORM_THRESHOLD_DEFAULT = 50  # identical normalised message repeated >= N times
LOG_SAMPLES_DEFAULT = 5         # evidence lines kept per category (never whole logs)
E3_TOP_N = 20
RUNS_PER_PAGE = 100
PROBE_BUDGET_DEFAULT = 250      # max per-workflow "has it ever run?" API calls

# ---------------------------------------------------------------------------
# LOG LINE TAXONOMY (E1..E8)
#
# Each entry is a list of regexes. A line may match several categories; we count
# it in each, because "403" is both an auth signal and a hard error and the
# operator wants to see both rollups.
#
# These are deliberately OUR definitions, not a generic log parser: the strings
# below were harvested from this estate's own scripts. Extend them at the top of
# the file; nothing else needs to change.
# ---------------------------------------------------------------------------
TAXONOMY: Dict[str, Dict[str, Any]] = {
    "E1_HARD_ERROR": {
        "label": "Hard error",
        "patterns": [
            r"Traceback \(most recent call last\)",
            r"##\[error\]",
            r"\b(?:Key|Value|Type|Name|Attribute|Import|Index|OS|IO|Runtime|"
            r"ModuleNot|FileNot|ZeroDivision|Connection|Timeout|JSONDecode|"
            r"UnicodeDecode|Permission|Assertion|Memory|Recursion)Error\b",
            r"\bcommand not found\b",
            r"\bNo such file or directory\b",
            r"\bfatal:\s",
            r"\bProcess completed with exit code [1-9]\d*\b",
            r"\bSegmentation fault\b",
            r"\bpytest\b.*\b[1-9]\d* failed\b",
            r"^\s*E\s{2,}\w+.*(?:Error|Exception)",
        ],
    },
    "E2_SKIPPED_WORK": {
        "label": "Skipped work",
        "patterns": [
            r"##\[warning\]Skip",
            r"\b[Ss]kipping\b",
            r"\bskipped\b",
            r"\bnothing to do\b",
            r"\bno work to do\b",
            r"\bno changes\b",
            r"\bup[- ]to[- ]date,? skipping\b",
            r"\bno[- ]?op\b",
            r"\bnot applicable\b",
            r"\bgate (?:closed|blocked)\b",
        ],
    },
    "E3_WARNING": {
        # E3 is special: matching is only step 1. Step 2 aggregates by
        # normalised message; a "storm" is one message repeated >= threshold.
        "label": "Warning",
        "patterns": [
            r"##\[warning\]",
            r"\bWARNING\b",
            r"\bWarning\b",
            r"\bwarn(?:ing)?:",
            r"\bUserWarning\b",
            r"\bDeprecationWarning\b",
            r"\bRuntimeWarning\b",
        ],
    },
    "E4_SYMBOL_LOOKUP": {
        "label": "Symbol lookup",
        "patterns": [
            r"[Qq]uote not found for symbol",
            r"\bsymbol\b[^\n]{0,40}\bnot found\b",
            r"\b(?:no|could not find|missing) data (?:found )?for (?:symbol|ticker|pair)\b",
            r"\b[Cc]ould not (?:fetch|resolve|look ?up|get) (?:data|prices?|quotes?)? ?(?:for )?(?:symbol|ticker|pair)?\b",
            r"\bunresolved (?:symbol|ticker|pair)s?\b",
            r"\binvalid (?:symbol|ticker|pair)\b",
            r"\bunknown (?:symbol|ticker|pair)\b",
            r"\bsymbol resolution failed\b",
            r"\bdelisted\b",
            r"\b(?:ticker|symbol|pair) [^\n]{0,30}(?:is )?(?:invalid|unsupported|not supported)\b",
            r"\bno klines?\b",
            r"\bempty (?:price|ohlcv|candle) (?:series|data)\b",
            r"\b[0-9]+ (?:symbols?|tickers?|pairs?) (?:failed|unresolved|skipped)\b",
        ],
    },
    "E5_UNIT_ANOMALY": {
        "label": "Unit/scale anomaly",
        "patterns": [
            r"\bNaN\b",
            r"\binf(?:inity)?\b",
            r"\bout of range\b",
            r"\bnegative (?:price|volume|notional|balance)\b",
            r"\babsurd\b",
            r"\bunit (?:mismatch|error|bug)\b",
            r"\bscale (?:factor|error|mismatch)\b",
            r"\bsanity check failed\b",
            r"\bimplausible\b",
            r"\boverflow\b",
            r"\bwrong (?:magnitude|decimal|scale)\b",
            r"\bprice\b[^\n]{0,20}(?:<=|=<)\s*0(?:\.0+)?\b",
        ],
    },
    "E6_SILENT_ZERO": {
        "label": "Silent zero",
        "patterns": [
            r"resolved this run:\s*0\b",
            r"\bwrote 0\b",
            r"\b0 rows\b",
            r"\bwritten.?=.?0\b",
            r"\b0 (?:rows|records|picks|symbols|trades|events|prices) "
            r"(?:written|inserted|updated|resolved|emitted|processed|found|returned)\b",
            r"\b(?:inserted|updated|processed|resolved|fetched|emitted|queued) 0\b",
            r"\bno rows (?:to )?(?:write|insert|update)\b",
            r"\b0/\d+ (?:resolved|succeeded|ok|valid)\b",
            r"\bresult(?:s)?:? 0\b",
            r"\bempty (?:result|result set|dataset)\b",
        ],
    },
    "E7_AUTH": {
        "label": "Auth/permission",
        "patterns": [
            r"[Aa]ccess denied",
            r"\b1045\b",
            r"\b403\b",
            r"\b401\b",
            r"[Bb]ad credentials",
            r"\binvalid (?:api )?(?:key|token|credential)s?\b",
            r"\bapi key (?:is )?(?:missing|not set|invalid|expired)\b",
            r"\bauthentication failed\b",
            r"\bnot authorized\b",
            r"\bpermission denied\b",
            r"\bResource not accessible by (?:integration|personal access token)\b",
            r"\bsecret [A-Z0-9_]+ (?:is )?(?:not set|missing|empty)\b",
        ],
    },
    "E8_DEPRECATION": {
        "label": "Deprecation",
        "patterns": [
            r"\bdeprecat(?:ed|ion)\b",
            r"\bno longer supported\b",
            r"\bwill be removed\b",
            r"\bobsolete\b",
            r"\bNode\.js \d+ .{0,120}deprecated\b",
            r"actions/(?:upload|download)-artifact@v[1-3]\b",
            r"\bset-output\b[^\n]{0,80}deprecat",
            r"\bend[- ]of[- ]life\b",
        ],
    },
}

E1, E2, E3, E4, E5, E6, E7, E8 = (
    "E1_HARD_ERROR",
    "E2_SKIPPED_WORK",
    "E3_WARNING",
    "E4_SYMBOL_LOOKUP",
    "E5_UNIT_ANOMALY",
    "E6_SILENT_ZERO",
    "E7_AUTH",
    "E8_DEPRECATION",
)
E_ORDER = [E1, E2, E3, E4, E5, E6, E7, E8]


def _compile_taxonomy() -> Dict[str, List[re.Pattern]]:
    return {k: [re.compile(p) for p in v["patterns"]] for k, v in TAXONOMY.items()}


COMPILED = _compile_taxonomy()

# ---------------------------------------------------------------------------
# REDACTION — nothing secret ever reaches stdout, a cache file, or a report.
# ---------------------------------------------------------------------------
REDACTIONS = [
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"), "gh[pousr]_***REDACTED***"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "github_pat_***REDACTED***"),
    (re.compile(r"\bAKIA[0-9A-Z]{12,}\b"), "AKIA***REDACTED***"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "sk-***REDACTED***"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b"), "xox*-***REDACTED***"),
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._\-]{12,}"), r"\1 ***REDACTED***"),
    (re.compile(r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key)\b\s*[=:]\s*"
                r"(?!\*\*\*)[\"']?[^\s\"',;]{4,}"), r"\1=***REDACTED***"),
    (re.compile(r"(?i)([a-z][a-z0-9+.\-]*://)[^/\s:@]+:[^/\s@]+@"), r"\1***REDACTED***@"),
]


def redact(text: Any) -> str:
    """Strip anything that looks like a credential. Applied to every emission."""
    if text is None:
        return ""
    s = str(text)
    for pat, repl in REDACTIONS:
        s = pat.sub(repl, s)
    return s


def _redact_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        return {k: _redact_obj(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_obj(v) for v in obj]
    return obj


# ---------------------------------------------------------------------------
# TIME HELPERS
# ---------------------------------------------------------------------------
def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(v, fmt)
                break
            except ValueError:
                continue
        else:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def humanise_age(seconds: Optional[float]) -> str:
    if seconds is None:
        return "?"
    s = int(seconds)
    if s < 90:
        return f"{s}s"
    if s < 5400:
        return f"{s // 60}m"
    if s < 172800:
        return f"{s // 3600}h"
    return f"{s // 86400}d"


# ---------------------------------------------------------------------------
# TRANSPORT: one place that shells out to `gh`, caches the response, surfaces
# every failure (command + stderr + rc) and classifies it. Nothing above this
# layer calls subprocess for the API.
# ---------------------------------------------------------------------------
ERR_KINDS = ("auth", "ratelimit", "notfound", "forbidden", "network", "gh-missing", "other")


class GhResult:
    __slots__ = ("ok", "data", "stderr", "rc", "kind", "cached", "cmd", "attempts")

    def __init__(self, ok: bool, data: Any = None, stderr: str = "", rc: int = 0,
                 kind: Optional[str] = None, cached: bool = False, cmd: str = "",
                 attempts: int = 1):
        self.ok = ok
        self.data = data
        self.stderr = stderr
        self.rc = rc
        self.kind = kind
        self.cached = cached
        self.cmd = cmd
        self.attempts = attempts

    @property
    def message(self) -> str:
        if self.ok:
            return ""
        return redact(f"`{self.cmd}` -> rc={self.rc} kind={self.kind}: "
                      f"{self.stderr.strip().splitlines()[0] if self.stderr.strip() else '(no stderr)'}")

    def to_json(self) -> Dict[str, Any]:
        return {"ok": self.ok, "kind": self.kind, "rc": self.rc,
                "cached": self.cached, "cmd": self.cmd,
                "stderr": redact(self.stderr)[:2000]}


class Gh:
    """Caching, rate-limit-aware wrapper around the `gh` CLI.

    Cache key = hash of the exact argv. `--refresh` bypasses reads. Failures are
    *not* cached as successes: a failed response is cached with ok=false and a
    short TTL so a rate-limit does not poison the cache for a day.
    """

    FAIL_TTL_S = 300

    def __init__(self, cache_dir: Path = CACHE_DIR, refresh: bool = False,
                 max_age_min: int = 60, verbose: bool = False,
                 retries: int = 1, backoff_s: float = 4.0):
        self.cache_dir = cache_dir
        self.refresh = refresh
        self.max_age_s = max_age_min * 60
        self.verbose = verbose
        self.retries = retries
        self.backoff_s = backoff_s
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.rate_limit_hits = 0
        self.dead = False
        self.calls_live = 0
        self.calls_cached = 0
        self.errors: List[Dict[str, Any]] = []
        self.rate_limit_reset: Optional[str] = None
        self.gh_path = shutil.which("gh")

    # -- cache ------------------------------------------------------------
    def _key(self, argv: List[str]) -> str:
        return hashlib.sha256("\x00".join(argv).encode()).hexdigest()[:32]

    def _cache_path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def _read_cache(self, key: str) -> Optional[Dict[str, Any]]:
        p = self._cache_path(key)
        if not p.exists():
            return None
        try:
            payload = json.loads(p.read_text())
        except Exception:
            return None
        age = time.time() - payload.get("fetched_at", 0)
        ttl = self.max_age_s if payload.get("ok") else min(self.FAIL_TTL_S, self.max_age_s)
        if age > ttl:
            return None
        return payload

    def _write_cache(self, key: str, payload: Dict[str, Any]) -> None:
        try:
            tmp = self._cache_path(key).with_suffix(".tmp")
            tmp.write_text(json.dumps(payload))
            tmp.replace(self._cache_path(key))
        except Exception as exc:  # cache failure must never break the run
            if self.verbose:
                print(f"[cache] write failed: {exc}", file=sys.stderr)

    # -- classify ---------------------------------------------------------
    @staticmethod
    def classify(stderr: str, rc: int) -> str:
        s = (stderr or "").lower()
        if "rate limit" in s or "secondary rate" in s or "abuse detection" in s:
            return "ratelimit"
        if "bad credentials" in s or "http 401" in s or "authentication" in s and "fail" in s:
            return "auth"
        if "http 404" in s or "not found" in s:
            return "notfound"
        if "http 403" in s or "resource not accessible" in s or "forbidden" in s:
            return "forbidden"
        if "could not resolve host" in s or "connection" in s or "timed out" in s or "tls" in s:
            return "network"
        return "other" if rc else "other"

    # -- core -------------------------------------------------------------
    def api(self, path: str, jq: Optional[str] = None,
            label: Optional[str] = None) -> GhResult:
        argv = ["gh", "api", path]
        if jq:
            argv += ["--jq", jq]
        cmd = "gh api " + path + (f" --jq '{jq}'" if jq else "")
        key = self._key(argv)

        if not self.refresh:
            cached = self._read_cache(key)
            if cached is not None:
                self.calls_cached += 1
                return GhResult(cached["ok"], cached.get("data"), cached.get("stderr", ""),
                                cached.get("rc", 0), cached.get("kind"),
                                cached=True, cmd=cmd)

        if not self.gh_path:
            r = GhResult(False, kind="gh-missing", rc=127, cmd=cmd,
                         stderr="gh CLI not found on PATH")
            self._record(r, label or path)
            return r

        if self.dead:
            r = GhResult(False, kind="ratelimit", rc=0, cmd=cmd,
                         stderr=f"skipped: rate limit backoff active (reset {self.rate_limit_reset})")
            self._record(r, label or path)
            return r

        last: Optional[GhResult] = None
        for attempt in range(1, self.retries + 2):
            self.calls_live += 1
            try:
                proc = subprocess.run(argv, capture_output=True, text=True, timeout=180)
                rc, out, err = proc.returncode, proc.stdout, proc.stderr
            except subprocess.TimeoutExpired:
                rc, out, err = 124, "", "gh api timed out after 180s"
            except Exception as exc:
                rc, out, err = 125, "", f"{type(exc).__name__}: {exc}"

            if rc == 0:
                try:
                    data = json.loads(out) if out.strip() else None
                except json.JSONDecodeError:
                    data = out
                r = GhResult(True, data, "", 0, None, False, cmd, attempt)
                self._write_cache(key, {"ok": True, "data": data, "fetched_at": time.time(),
                                        "rc": 0, "stderr": "", "cmd": cmd})
                return r

            kind = self.classify(err, rc)
            last = GhResult(False, None, err, rc, kind, False, cmd, attempt)
            if kind == "ratelimit":
                self.rate_limit_hits += 1
                self._note_reset(err)
            if kind in ("auth", "notfound", "forbidden", "gh-missing"):
                break  # retrying cannot help
            if attempt <= self.retries:
                time.sleep(self.backoff_s * attempt)

        assert last is not None
        self._write_cache(key, {"ok": False, "data": None, "fetched_at": time.time(),
                                "rc": last.rc, "stderr": last.stderr, "kind": last.kind,
                                "cmd": cmd})
        self._record(last, label or path)
        if last.kind == "ratelimit":
            # After a handful of rate-limit hits, stop spending wall-clock and
            # let the caller finish with whatever is already cached.
            if self.rate_limit_hits >= 3:
                self.dead = True
        if self.verbose:
            print(f"[gh] {last.message}", file=sys.stderr)
        return last

    def _note_reset(self, err: str) -> None:
        m = re.search(r"reset(?:s)? (?:at|in) ([^\n\.]+)", err or "")
        if m:
            self.rate_limit_reset = m.group(1).strip()
        if not self.rate_limit_reset:
            try:
                out = subprocess.run(["gh", "api", "rate_limit"], capture_output=True,
                                     text=True, timeout=60).stdout
                d = json.loads(out)["resources"]["core"]
                self.rate_limit_reset = iso(
                    datetime.fromtimestamp(d["reset"], timezone.utc))
            except Exception:
                self.rate_limit_reset = "unknown"

    def _record(self, r: GhResult, label: str) -> None:
        self.errors.append({"label": label, "kind": r.kind, "rc": r.rc,
                            "cmd": redact(r.cmd), "stderr": redact(r.stderr)[:1500]})

    # -- convenience ------------------------------------------------------
    def paginate(self, path: str, list_key: str, limit: int,
                 label: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Page a list endpoint until `limit` items or exhaustion.

        Returns (items, errors). Errors are never raised: a partial list is
        better than no list, and the caller must know it is partial.
        """
        items: List[Dict[str, Any]] = []
        errs: List[Dict[str, Any]] = []
        page = 1
        while len(items) < limit:
            sep = "&" if "?" in path else "?"
            url = f"{path}{sep}per_page={RUNS_PER_PAGE}&page={page}"
            r = self.api(url, label=f"{label} p{page}")
            if not r.ok:
                errs.append(r.to_json())
                break
            data = r.data or {}
            batch = data.get(list_key) or []
            if not batch:
                break
            items.extend(batch)
            if len(batch) < RUNS_PER_PAGE:
                break
            page += 1
            if page > 50:
                break
        return items[:limit], errs


# ---------------------------------------------------------------------------
# WORKFLOW YAML — triggers are not in the REST payload, so parse the local file.
# PyYAML is present in this estate, but a regex fallback keeps the tool usable
# on a bare runner.
# ---------------------------------------------------------------------------
WF_STATE_MAP = {
    # The Actions API really returns `disabled_manually`; older docs and a lot of
    # tooling say `disabled_manual`. Accept every spelling we have seen and emit
    # one canonical form, otherwise a disabled workflow silently counts as healthy.
    "disabled_manually": "disabled_manual",
    "disabled_manual": "disabled_manual",
    "disabled_inactivity": "disabled_inactivity",
    "active": "active",
}


def canonical_wf_state(state: Optional[str]) -> str:
    s = (state or "").strip().lower()
    return WF_STATE_MAP.get(s, s or "unknown")


def parse_triggers(path: Path) -> Dict[str, Any]:
    out = {
        "file": str(path.relative_to(REPO_ROOT)) if REPO_ROOT in path.parents else path.name,
        "exists": path.exists(),
        "events": [],
        "has_schedule": False,
        "crons": [],
        "parse": "none",
    }
    if not path.exists():
        return out
    text = path.read_text(errors="replace")
    try:
        import yaml  # type: ignore
        doc = yaml.safe_load(text)
        out["parse"] = "yaml"
        if isinstance(doc, dict):
            # YAML 1.1 maps the bare key `on` to boolean True.
            trig = doc.get("on", doc.get(True))
            if isinstance(trig, str):
                out["events"] = [trig]
            elif isinstance(trig, list):
                out["events"] = [str(x) for x in trig]
            elif isinstance(trig, dict):
                out["events"] = [str(k) for k in trig.keys()]
                sched = trig.get("schedule")
                if isinstance(sched, list):
                    for entry in sched:
                        if isinstance(entry, dict) and "cron" in entry:
                            out["crons"].append(str(entry["cron"]))
                elif isinstance(sched, dict) and "cron" in sched:
                    out["crons"].append(str(sched["cron"]))
                elif sched is not None and out["events"] == []:
                    out["events"].append("schedule")
            if not out["events"] and "on" not in doc and True not in doc:
                # `on:` missing entirely is itself a finding.
                out["parse"] = "yaml-no-on"
    except Exception:
        out["parse"] = "regex"
    if out["parse"] in ("regex", "yaml-no-on") or (out["parse"] == "yaml" and not out["events"]):
        # Fallback: find the top-level `on:` block and its 2-space children.
        m = re.search(r"^on:\s*$((?:\n[ \t]+.*|\n)*?)(?=^\S|\Z)", text, re.M)
        if m:
            block = m.group(1)
            keys = re.findall(r"^\s{2}([A-Za-z_][\w\-]*):", block, re.M)
            out["events"] = out["events"] or sorted(set(keys))
            out["crons"] = out["crons"] or re.findall(
                r"cron:\s*['\"]?([^'\"\n]+)", block)
        elif re.search(r"^on:\s*\[", text, re.M):
            inline = re.search(r"^on:\s*\[([^\]]*)\]", text, re.M)
            if inline:
                out["events"] = [x.strip().strip("'\"") for x in inline.group(1).split(",")
                                 if x.strip()]
        if out["parse"] == "yaml-no-on" and out["events"]:
            out["parse"] = "regex"
    out["has_schedule"] = bool(out["crons"]) or "schedule" in out["events"]
    return out


def workflow_local_path(repo: str, remote_path: str) -> Path:
    base = LOCAL_CHECKOUTS.get(repo)
    if base is None:
        return Path("/nonexistent") / remote_path
    # remote_path is like `.github/workflows/foo.yml`
    return base / remote_path


# ---------------------------------------------------------------------------
# STATE MODEL
# ---------------------------------------------------------------------------
RUN_STATES = ["SUCCESS", "FAILURE", "CANCELLED", "STALLED", "SKIPPED", "NEVER_RUN"]
# Per-workflow states that are not per-run:
WF_STATES = ["NEVER_RUN", "NO_RUNS_IN_WINDOW", "DISABLED_MANUAL", "DISABLED_INACTIVITY",
             "UNREACHABLE"]

BAD_CONCLUSIONS = {"failure", "timed_out", "startup_failure", "action_required", "stale"}
PENDING_STATUSES = {"queued", "in_progress", "waiting", "pending", "requested"}

# Severity x silence ranking. A defect that reports nothing outranks one that
# shouts, because the shouting one gets noticed for free.
SEVERITY_WEIGHT = {"S1": 10.0, "S2": 5.0, "S3": 2.0, "S4": 1.0}
SILENCE_WEIGHT = {"silent": 5.0, "whisper": 4.0, "muted": 3.0, "normal": 2.0, "loud": 1.0}
SILENCE_LABEL = {
    "silent": "reports nothing at all",
    "whisper": "reports into a stream nobody gates on",
    "muted": "reports, but the badge contradicts it",
    "normal": "reports normally",
    "loud": "fails loudly",
}


def finding(severity: str, silence: str, kind: str, subject: str, detail: str,
            url: Optional[str] = None, repo: Optional[str] = None,
            evidence: Optional[str] = None) -> Dict[str, Any]:
    score = SEVERITY_WEIGHT.get(severity, 1.0) * SILENCE_WEIGHT.get(silence, 1.0)
    return {
        "score": round(score, 2),
        "severity": severity,
        "silence": silence,
        "silence_meaning": SILENCE_LABEL.get(silence, ""),
        "kind": kind,
        "repo": repo,
        "subject": subject,
        "detail": detail,
        "url": url,
        "evidence": evidence,
    }


def classify_run(run: Dict[str, Any], stall_minutes: float) -> Dict[str, Any]:
    """Classify one normalised run into exactly one of the six states."""
    status = (run.get("status") or "").lower()
    concl = (run.get("conclusion") or "").lower()
    created = parse_iso(run.get("created_at"))
    updated = parse_iso(run.get("updated_at"))
    now = utcnow()
    ref = updated or created
    age_min = (now - (created or now)).total_seconds() / 60.0

    state: str
    reason: str
    if status in PENDING_STATUSES:
        # queued/in_progress: stalled if the clock has run away. Uses the newer
        # of created_at/updated_at so a long-but-progressing run is not punished
        # by created_at alone... but a run that has not updated in N minutes and
        # has not completed is stalled either way.
        idle_min = (now - ref).total_seconds() / 60.0 if ref else age_min
        if age_min >= stall_minutes or idle_min >= stall_minutes:
            state = "STALLED"
            reason = (f"status={status} for {age_min:.0f}m since creation "
                      f"(threshold {stall_minutes:.0f}m), last update {idle_min:.0f}m ago")
        else:
            state = "IN_FLIGHT"
            reason = f"status={status} for {age_min:.0f}m (under {stall_minutes:.0f}m threshold)"
    elif status == "completed":
        if concl in BAD_CONCLUSIONS:
            state = "FAILURE"
            reason = f"conclusion={concl}"
        elif concl == "cancelled":
            state = "CANCELLED"
            reason = "conclusion=cancelled"
        elif concl == "skipped":
            state = "SKIPPED"
            reason = "conclusion=skipped"
        elif concl == "success":
            state = "SUCCESS"
            reason = "conclusion=success"
        elif concl == "neutral":
            state = "SUCCESS"
            reason = "conclusion=neutral (treated as green; verify steps ran)"
        else:
            state = "FAILURE"
            reason = f"conclusion={concl or '?'}"
    else:
        state = "FAILURE"
        reason = f"unexpected status={status or '?'} conclusion={concl or '?'}"

    out = dict(run)
    out.update({"state": state, "state_reason": reason,
                "age_minutes": round(age_min, 1),
                "idle_minutes": round((now - ref).total_seconds() / 60.0, 1) if ref else None})
    return out


# ---------------------------------------------------------------------------
# SUBCOMMAND: inventory
# ---------------------------------------------------------------------------
def fetch_workflows(gh: Gh, repo: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Optional[str]]:
    """Return (workflows, errors, unreachable_reason)."""
    items, errs = gh.paginate(f"repos/{repo}/actions/workflows", "workflows",
                              limit=1000, label=f"{repo} workflows")
    unreachable = None
    if not items and errs:
        kind = errs[0].get("kind")
        if kind == "notfound":
            unreachable = "404 not found (private repo without access, or wrong name)"
        elif kind in ("forbidden", "auth"):
            unreachable = "403/401 (token lacks Actions read scope for this repo)"
        elif kind == "ratelimit":
            unreachable = "rate limited (core quota exhausted)"
        else:
            unreachable = f"gh failed ({kind})"
    return items, errs, unreachable


def cmd_inventory(args, gh: Gh) -> Tuple[Dict[str, Any], int]:
    repos = args.repos or DEFAULT_REPOS
    payload: Dict[str, Any] = {
        "tool": "gha_qa.py",
        "subcommand": "inventory",
        "generated_at": iso(utcnow()),
        "repos": [],
        "errors": [],
    }
    any_data = False
    incomplete = False
    for repo in repos:
        wfs, errs, unreachable = fetch_workflows(gh, repo)
        entry: Dict[str, Any] = {"repo": repo, "counts": {}, "workflows": [],
                                 "errors": errs, "unreachable": unreachable}
        state_counts: Counter = Counter()
        for wf in wfs:
            path = wf.get("path") or ""
            trig = parse_triggers(workflow_local_path(repo, path))
            state = canonical_wf_state(wf.get("state"))
            state_counts[state] += 1
            entry["workflows"].append({
                "name": wf.get("name"),
                "id": wf.get("id"),
                "path": path,
                "state": state,
                "state_raw": wf.get("state"),
                "has_schedule": trig["has_schedule"],
                "crons": trig["crons"],
                "events": trig["events"],
                "trigger_parse": trig["parse"],
                "local_file": trig["file"],
                "local_file_exists": trig["exists"],
                "created_at": wf.get("created_at"),
                "url": wf.get("html_url"),
            })
        entry["workflows"].sort(key=lambda w: (w["name"] or "").lower())
        entry["counts"] = {
            "total": len(wfs),
            "by_state": dict(state_counts),
            "with_schedule": sum(1 for w in entry["workflows"] if w["has_schedule"]),
            "cron_workflows": sum(1 for w in entry["workflows"] if w["crons"]),
            "disabled": sum(1 for w in entry["workflows"]
                            if w["state"] in ("disabled_manual", "disabled_inactivity")),
            "local_yaml_available": sum(1 for w in entry["workflows"] if w["local_file_exists"]),
        }
        if wfs:
            any_data = True
        if unreachable or errs:
            incomplete = True
        payload["repos"].append(entry)
        payload["errors"].extend({"repo": repo, **e} for e in errs)

    payload["totals"] = {
        "repos": len(repos),
        "workflows": sum(r["counts"].get("total", 0) for r in payload["repos"]),
        "disabled": sum(r["counts"].get("disabled", 0) for r in payload["repos"]),
        "with_schedule": sum(r["counts"].get("with_schedule", 0) for r in payload["repos"]),
        "unreachable_repos": sum(1 for r in payload["repos"] if r["unreachable"]),
    }
    payload["rate_limit"] = gh_rate(gh)
    code = 2 if incomplete else (0 if any_data else 3)
    return payload, code


def gh_rate(gh: Gh) -> Dict[str, Any]:
    return {
        "live_calls": gh.calls_live,
        "cache_hits": gh.calls_cached,
        "rate_limit_hits": gh.rate_limit_hits,
        "reset_hint": gh.rate_limit_reset,
        "backoff_active": gh.dead,
        "errors": len(gh.errors),
    }


# ---------------------------------------------------------------------------
# SUBCOMMAND: runs
# ---------------------------------------------------------------------------
def normalise_run(repo: str, raw: Dict[str, Any]) -> Dict[str, Any]:
    created = parse_iso(raw.get("created_at"))
    started = parse_iso(raw.get("run_started_at"))
    updated = parse_iso(raw.get("updated_at"))
    duration = None
    if updated and (started or created):
        duration = round((updated - (started or created)).total_seconds(), 1)
    return {
        "repo": repo,
        "workflow": raw.get("name") or (raw.get("workflow") or {}).get("name"),
        "workflow_id": raw.get("workflow_id"),
        "run_id": raw.get("id"),
        "run_number": raw.get("run_number"),
        "run_attempt": raw.get("run_attempt"),
        "event": raw.get("event"),
        "status": raw.get("status"),
        "conclusion": raw.get("conclusion"),
        "branch": raw.get("head_branch"),
        "created_at": raw.get("created_at"),
        "updated_at": raw.get("updated_at"),
        "run_started_at": raw.get("run_started_at"),
        "url": raw.get("html_url"),
        "duration_s": duration,
    }


def fetch_runs(gh: Gh, repo: str, limit: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    raws, errs = gh.paginate(f"repos/{repo}/actions/runs", "workflow_runs",
                             limit=limit, label=f"{repo} runs")
    return [normalise_run(repo, r) for r in raws], errs


def cmd_runs(args, gh: Gh) -> Tuple[Dict[str, Any], int]:
    repos = args.repos or DEFAULT_REPOS
    payload: Dict[str, Any] = {"tool": "gha_qa.py", "subcommand": "runs",
                               "generated_at": iso(utcnow()), "limit": args.limit,
                               "repos": [], "errors": []}
    any_data, incomplete = False, False
    for repo in repos:
        runs, errs = fetch_runs(gh, repo, args.limit)
        if runs:
            any_data = True
        if errs:
            incomplete = True
        payload["repos"].append({"repo": repo, "runs": runs, "count": len(runs),
                                 "errors": errs})
        payload["errors"].extend({"repo": repo, **e} for e in errs)
        for r in runs:
            payload.setdefault("_flat_deprecated", None)
        print(f"[runs] {repo}: {len(runs)} runs"
              + (f"  ({len(errs)} error(s))" if errs else ""), file=sys.stderr)
    payload["totals"] = {"runs": sum(r["count"] for r in payload["repos"]),
                         "repos_with_data": sum(1 for r in payload["repos"] if r["count"])}
    payload["rate_limit"] = gh_rate(gh)
    payload.pop("_flat_deprecated", None)
    return payload, (2 if incomplete else (0 if any_data else 3))


# ---------------------------------------------------------------------------
# SUBCOMMAND: triage
# ---------------------------------------------------------------------------
def probe_workflow_run(gh: Gh, repo: str, workflow_id: Any) -> Tuple[Optional[Dict[str, Any]], int]:
    """Ask GitHub: has this workflow EVER run? Returns (latest_run|None, total_count)."""
    r = gh.api(f"repos/{repo}/actions/workflows/{workflow_id}/runs?per_page=1",
               label=f"{repo} probe wf {workflow_id}")
    if not r.ok or not isinstance(r.data, dict):
        return None, -1
    total = r.data.get("total_count", 0)
    runs = r.data.get("workflow_runs") or []
    return (normalise_run(repo, runs[0]) if runs else None), total


def cmd_triage(args, gh: Gh) -> Tuple[Dict[str, Any], int]:
    repos = args.repos or DEFAULT_REPOS
    stall = args.stall_minutes
    runs_payload = load_json(args.runs) if args.runs else None
    inv_payload = load_json(args.inventory) if args.inventory else None

    payload: Dict[str, Any] = {
        "tool": "gha_qa.py", "subcommand": "triage",
        "generated_at": iso(utcnow()),
        "thresholds": {"stall_minutes": stall, "e3_storm": args.e3_threshold,
                       "runs_window": args.limit, "probe_budget": args.probe_budget},
        "repos": [], "errors": [],
    }
    any_data, incomplete = False, False

    for repo in repos:
        # ---- runs ---------------------------------------------------
        if runs_payload:
            repo_runs = next((r for r in runs_payload.get("repos", [])
                              if r["repo"] == repo), None)
            if repo_runs is None:
                runs, errs = [], []
                incomplete = True
                payload["errors"].append({"repo": repo, "kind": "missing-input",
                                          "stderr": "no runs for this repo in --runs file"})
            else:
                runs, errs = repo_runs.get("runs", []), repo_runs.get("errors", [])
        else:
            runs, errs = fetch_runs(gh, repo, args.limit)
        if runs:
            any_data = True
        if errs:
            incomplete = True

        triaged = [classify_run(r, stall) for r in runs]
        by_state: Counter = Counter()
        in_flight = []
        for r in triaged:
            if r["state"] == "IN_FLIGHT":
                in_flight.append(r)
            else:
                by_state[r["state"]] += 1

        latest_per_wf: Dict[str, Dict[str, Any]] = {}
        for r in sorted(triaged, key=lambda x: x.get("created_at") or ""):
            latest_per_wf[r.get("workflow") or "?"] = r

        # ---- workflows ----------------------------------------------
        if inv_payload:
            inv_repo = next((r for r in inv_payload.get("repos", []) if r["repo"] == repo), {})
            workflows = inv_repo.get("workflows", [])
            unreachable = inv_repo.get("unreachable")
        else:
            wfs_raw, wf_errs, unreachable = fetch_workflows(gh, repo)
            if wf_errs:
                incomplete = True
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            workflows = []
            for w in wfs_raw:
                # Bind the trigger parse before building the row: the previous
                # one-liner referenced _trig inside the same dict literal, where it
                # is not bound yet (NameError for every workflow).
                _trig = parse_triggers(workflow_local_path(repo, w.get("path") or ""))
                workflows.append({
                    "name": w.get("name"), "id": w.get("id"),
                    "path": w.get("path"), "_trig": _trig,
                    "state": canonical_wf_state(w.get("state")),
                    "has_schedule": _trig["has_schedule"],
                    "crons": _trig["crons"],
                    "events": _trig["events"],
                    "url": w.get("html_url"),
                })
<<<<<<< HEAD
=======
            workflows = [{"name": w.get("name"), "id": w.get("id"),
                          "path": w.get("path"),
                          "_trig": parse_triggers(workflow_local_path(repo, w.get("path") or "")),
                          "state": canonical_wf_state(w.get("state")),
                          "has_schedule": _trig["has_schedule"],
                          "crons": _trig["crons"],
                          "events": _trig["events"],
                          "url": w.get("html_url")} for w in wfs_raw]
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        if unreachable:
            incomplete = True

        wf_entries = []
        probes_used = 0
        for wf in workflows:
            name = wf.get("name")
            wf_state = canonical_wf_state(wf.get("state"))
            latest = latest_per_wf.get(name)
            entry = {
                "workflow": name,
                "workflow_id": wf.get("id"),
                "workflow_state": wf_state,
                "has_schedule": wf.get("has_schedule", False),
                "crons": wf.get("crons", []),
                "events": wf.get("events", []),
                "url": wf.get("url"),
                "last_run_id": latest.get("run_id") if latest else None,
                "last_run_at": latest.get("created_at") if latest else None,
                "last_run_url": latest.get("url") if latest else None,
                "evidence": "runs-window",
            }
            if latest:
                entry["state"] = latest["state"]
                entry["state_reason"] = latest["state_reason"]
            elif wf_state in ("disabled_manual", "disabled_inactivity"):
                entry["state"] = wf_state.upper()
                entry["state_reason"] = f"workflow disabled ({wf_state}); no run in window"
                entry["evidence"] = "workflow-state"
            elif unreachable:
                entry["state"] = "UNREACHABLE"
                entry["state_reason"] = unreachable
                entry["evidence"] = "api"
            else:
                # Not seen in the window. Do NOT call this NEVER_RUN unless we
                # asked the API and it said total_count == 0.
                probed = False
                if args.probe_budget and probes_used < args.probe_budget and gh.gh_path and not gh.dead:
                    latest_ever, total = probe_workflow_run(gh, repo, wf.get("id"))
                    probes_used += 1
                    probed = True
                    if total == 0:
                        # A reusable workflow (`on: workflow_call`) is INVOKED by
                        # other workflows and never gets a run record of its own.
                        # Reporting that as a silent defect would be a false
                        # positive, so it is separated out with its own state.
                        if "workflow_call" in (entry.get("events") or []):
                            entry["state"] = "NEVER_RUN_REUSABLE"
                            entry["state_reason"] = (
                                "total_count=0, but `on: workflow_call` means it is "
                                "invoked by other workflows and never runs standalone")
                        else:
                            entry["state"] = "NEVER_RUN"
                            entry["state_reason"] = ("API reports total_count=0: "
                                                     "no run record exists")
                        entry["evidence"] = "workflow-probe"
                        entry["total_runs_ever"] = 0
                    elif total < 0:
                        entry["state"] = "NO_RUNS_IN_WINDOW"
                        entry["state_reason"] = "probe failed; run history unknown"
                        entry["evidence"] = "workflow-probe-failed"
                    else:
                        entry["state"] = "NO_RUNS_IN_WINDOW"
                        entry["state_reason"] = (f"{total} run(s) exist but none in the "
                                                 f"last {len(runs)} runs scanned")
                        entry["evidence"] = "workflow-probe"
                        entry["total_runs_ever"] = total
                        if latest_ever:
                            entry["last_run_id"] = latest_ever.get("run_id")
                            entry["last_run_at"] = latest_ever.get("created_at")
                            entry["last_run_url"] = latest_ever.get("url")
                if not probed:
                    entry["state"] = "NO_RUNS_IN_WINDOW"
                    entry["state_reason"] = ("not observed in scanned window; "
                                             "run-existence not probed")
                    entry["evidence"] = "runs-window-only"
            wf_entries.append(entry)

        wf_by_state: Counter = Counter(e["state"] for e in wf_entries)
        payload["repos"].append({
            "repo": repo,
            "unreachable": unreachable,
            "runs": triaged,
            "in_flight": in_flight,
            "by_state": {s: by_state.get(s, 0) for s in RUN_STATES},
            # len(by_state) would be the number of DISTINCT states (<=5), which is
            # a nonsense "runs triaged" figure. Sum the counts.
            "runs_triaged": sum(by_state.values()),
            "in_flight_count": len(in_flight),
            "workflows": wf_entries,
            "workflows_by_state": dict(wf_by_state),
            "workflows_probed": probes_used,
            "errors": errs,
        })
        payload["errors"].extend({"repo": repo, **e} for e in errs)
        print(f"[triage] {repo}: {len(by_state)} runs -> "
              + ", ".join(f"{k}={v}" for k, v in payload['repos'][-1]['by_state'].items() if v)
              + f" | workflows={len(wf_entries)}"
              + (f" probed={probes_used}" if probes_used else ""),
              file=sys.stderr)

    tot = {s: sum(r["by_state"].get(s, 0) for r in payload["repos"]) for s in RUN_STATES}
    payload["totals"] = {
        "runs_triaged": sum(r["runs_triaged"] for r in payload["repos"]),
        "in_flight": sum(r["in_flight_count"] for r in payload["repos"]),
        "by_state": tot,
        "workflows": sum(len(r["workflows"]) for r in payload["repos"]),
        "workflows_probed": sum(r["workflows_probed"] for r in payload["repos"]),
        "unreachable_repos": sum(1 for r in payload["repos"] if r["unreachable"]),
    }
    payload["rate_limit"] = gh_rate(gh)

    # Exit-code contract for triage: 1 when anything is not green.
    # CANCELLED alone is not a finding here: this estate's concurrency groups
    # collapse queued runs by design. FAILURE / STALLED / SKIPPED / NEVER_RUN are.
    unhealthy = (tot["FAILURE"] + tot["STALLED"] + tot["SKIPPED"]
                 + tot["NEVER_RUN"])
    if incomplete:
        code = 2
    elif unhealthy:
        code = 1
    elif any_data or payload["totals"]["workflows"]:
        code = 0
    else:
        code = 3
    return payload, code


# ---------------------------------------------------------------------------
# SUBCOMMAND: logs
# ---------------------------------------------------------------------------
TS_PATTERNS = [
    re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?Z?"),
    re.compile(r"\b\d{2}:\d{2}:\d{2}(?:[.,]\d+)?\b"),
]
PATH_PATTERN = re.compile(r"(?:/[\w.\-]+){2,}/?")
NUM_PATTERN = re.compile(r"\b\d+(?:[.,]\d+)?\b")
HEX_PATTERN = re.compile(r"\b(?:0x)?[0-9a-f]{8,}\b", re.I)
UUID_PATTERN = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
RUN_PREFIX = re.compile(r"^[^\t]{0,80}\t[^\t]{0,80}\t")  # `job\tstep\t<msg>` from gh run view --log


def normalise_message(line: str) -> str:
    """Collapse a log line to a comparable message shape.

    Strips the job/step prefix, timestamps, uuids, hex ids, paths and numbers so
    that 400 iterations of one warning aggregate to ONE key. This is the whole
    point of E3 — a raw grep count tells you a word appeared; this tells you a
    *message* repeated.
    """
    s = line
    m = RUN_PREFIX.match(s)
    if m:
        s = s[m.end():]
    s = UUID_PATTERN.sub("<uuid>", s)
    for pat in TS_PATTERNS:
        s = pat.sub("<ts>", s)
    s = HEX_PATTERN.sub("<hex>", s)
    s = PATH_PATTERN.sub("<path>", s)
    s = NUM_PATTERN.sub("<n>", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:300]


def classify_line(line: str) -> List[str]:
    hits = []
    for cat in E_ORDER:
        for pat in COMPILED[cat]:
            if pat.search(line):
                hits.append(cat)
                break
    return hits


def _log_summary_path(repo: str, run_id: str) -> Path:
    return LOG_CACHE_DIR / f"{repo.replace('/', '__')}__{run_id}.json"


def _classify_stream(lines: Iterable[str], sample_cap: int) -> Dict[str, Any]:
    """Shared line classifier: counters + capped samples + E3 message aggregation."""
    counters: Counter = Counter()
    samples: Dict[str, List[str]] = {c: [] for c in E_ORDER}
    msg_counts: Counter = Counter()
    msg_sample: Dict[str, str] = {}
    msg_cat: Dict[str, str] = {}
    lines_seen = 0
    bytes_seen = 0
    for line in lines:
        lines_seen += 1
        bytes_seen += len(line)
        cats = classify_line(line)
        if not cats:
            continue
        clean = redact(line.rstrip("\n"))[:400]
        for cat in cats:
            counters[cat] += 1
            if len(samples[cat]) < sample_cap:
                samples[cat].append(clean)
        if E3 in cats:
            key = normalise_message(line)
            msg_counts[key] += 1
            if key not in msg_sample:
                msg_sample[key] = clean
                msg_cat[key] = next((c for c in cats if c != E3), E3)
    top = [{"count": c, "normalised": k, "first_seen": msg_sample.get(k, ""),
            "also": msg_cat.get(k)} for k, c in msg_counts.most_common(E3_TOP_N)]
    return {
        "lines_scanned": lines_seen,
        "bytes_scanned": bytes_seen,
        "categories": {c: {"label": TAXONOMY[c]["label"], "count": counters.get(c, 0),
                           "samples": samples[c]} for c in E_ORDER},
        "e3_top_messages": top,
        "e3_storms": [t for t in top if t["count"] >= E3_STORM_THRESHOLD_DEFAULT],
    }


def log_via_zip_api(repo: str, run_id: str, sample_cap: int,
                    max_bytes: int = 64 * 1024 * 1024) -> Optional[Dict[str, Any]]:
    """Fetch a run's log archive from the REST endpoint and classify it.

    WHY THIS EXISTS
    ---------------
    `gh run view <id> --log` can exit 0 having printed NOTHING while the REST
    endpoint `.../actions/runs/<id>/logs` returns HTTP 200 with a real zip. A
    QA tool that trusts the first call reports "no matches" for a run it never
    actually read. Observed live on this estate for several runs.
    """
    import io
    import zipfile
    argv = ["gh", "api", f"repos/{repo}/actions/runs/{run_id}/logs"]
    try:
        proc = subprocess.run(argv, capture_output=True, timeout=300)
    except Exception:
        return None
    if proc.returncode != 0 or not proc.stdout:
        return None
    try:
        zf = zipfile.ZipFile(io.BytesIO(proc.stdout))
    except Exception:
        return None
    # Concatenate every step file in stable order, streaming line by line.
    def gen():
        total = 0
        for name in sorted(zf.namelist()):
            with zf.open(name) as fh:
                for raw in io.TextIOWrapper(fh, errors="replace"):
                    total += len(raw)
                    if total > max_bytes:
                        return
                    yield raw
    out = _classify_stream(gen(), sample_cap)
    out["source"] = "rest_logs_zip"
    out["archive_bytes"] = len(proc.stdout)
    out["archive_files"] = len(zf.namelist())
    return out


def stream_run_log(gh: Gh, repo: str, run_id: str, failed_only: bool = False,
                   max_bytes: int = 64 * 1024 * 1024,
                   keep_raw: bool = False) -> Dict[str, Any]:
    """Stream `gh run view --log` and classify lines without holding the log.

    Returns counters + capped samples. Never prints the log itself.
    """
    argv = ["gh", "run", "view", str(run_id), "--repo", repo,
            "--log-failed" if failed_only else "--log"]
    cmd = " ".join(argv)
    counters: Counter = Counter()
    samples: Dict[str, List[str]] = {c: [] for c in E_ORDER}
    msg_counts: Counter = Counter()
    msg_sample: Dict[str, str] = {}
    msg_cat: Dict[str, str] = {}
    lines = 0
    nbytes = 0
    caps_hit: Counter = Counter()
    rc = 0
    stderr = ""
    sample_cap = E3_SAMPLE_CAP

    raw_chunks: List[str] = [] if keep_raw else None
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, errors="replace", bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            lines += 1
            nbytes += len(line)
            if nbytes > max_bytes:
                stderr += f"\n[log truncated at {max_bytes} bytes]"
                proc.kill()
                break
            if keep_raw and raw_chunks is not None:
                raw_chunks.append(line)
            cats = classify_line(line)
            if not cats:
                continue
            clean = redact(line.rstrip("\n"))[:400]
            for cat in cats:
                counters[cat] += 1
                if len(samples[cat]) < sample_cap:
                    samples[cat].append(clean)
                elif cat == E3:
                    caps_hit[cat] += 1
            if E3 in cats:
                key = normalise_message(line)
                msg_counts[key] += 1
                if key not in msg_sample:
                    msg_sample[key] = clean
                    msg_cat[key] = next((c for c in cats if c != E3), E3)
        proc.wait(timeout=60)
        rc = proc.returncode
        err = (proc.stderr.read() if proc.stderr else "") or ""
        stderr += err
    except Exception as exc:
        rc = rc or 125
        stderr += f"{type(exc).__name__}: {exc}"

    if keep_raw and raw_chunks:
        try:
            LOG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            with gzip.open(_log_summary_path(repo, str(run_id)).with_suffix(".log.gz"),
                           "wt", errors="replace") as fh:
                fh.writelines(raw_chunks)
        except Exception:
            pass

    top = [{"count": c, "normalised": k, "first_seen": msg_sample.get(k, ""),
            "also": msg_cat.get(k)} for k, c in msg_counts.most_common(E3_TOP_N)]
    storms = [t for t in top if t["count"] >= E3_STORM_THRESHOLD_DEFAULT]

    # `gh run view --log` exits 0 with EMPTY output when a run's logs have been
    # expired/deleted, OR (observed live here) when it simply fails to render an
    # archive that the REST endpoint serves fine. Treating that as "no findings"
    # would be the exact silent failure this tool exists to catch.
    no_log = (lines == 0 and rc == 0)
    fallback_note = None
    if lines == 0 and not failed_only:
        fb = log_via_zip_api(repo, str(run_id), sample_cap, max_bytes=max_bytes)
        if fb and fb["lines_scanned"]:
            # Replace the empty `gh run view` result with the real archive.
            lines = fb["lines_scanned"]
            nbytes = fb["bytes_scanned"]
            counters = Counter({c: v["count"] for c, v in fb["categories"].items()})
            samples = {c: v["samples"] for c, v in fb["categories"].items()}
            top = fb["e3_top_messages"]
            storms = fb["e3_storms"]
            no_log = False
            fallback_note = (f"`gh run view --log` returned 0 bytes (rc={rc}); recovered "
                             f"{lines} lines from the REST logs archive "
                             f"({fb['archive_files']} files, "
                             f"{fb['archive_bytes'] // 1024} KiB zip).")
        elif fb is None:
            fallback_note = ("`gh run view --log` returned 0 bytes and the REST logs "
                             "archive could not be fetched: this run has NO readable log.")

    return {
        "run_id": str(run_id),
        "repo": repo,
        "command": cmd,
        "no_log_available": no_log,
        "fallback": fallback_note,
        "scope": "failed" if failed_only else "all",
        "rc": rc,
        "stderr": redact(stderr)[:1500],
        "lines_scanned": lines,
        "bytes_scanned": nbytes,
        "truncated": nbytes > max_bytes,
        "categories": {c: {"label": TAXONOMY[c]["label"], "count": counters.get(c, 0),
                           "samples": samples[c]} for c in E_ORDER},
        "e3_top_messages": top,
        "e3_storms": storms,
        "e3_threshold": E3_STORM_THRESHOLD_DEFAULT,
    }


E3_SAMPLE_CAP = LOG_SAMPLES_DEFAULT


def cmd_logs(args, gh: Gh) -> Tuple[Dict[str, Any], int]:
    repos = args.repos or DEFAULT_REPOS
    targets: List[Tuple[str, str]] = []
    if args.run:
        if len(repos) == 1:
            targets = [(repos[0], str(r)) for r in args.run]
        elif args.repo:
            targets = [(args.repo, str(r)) for r in args.run]
        else:
            print("[logs] --run given with multiple repos; pass --repo or a single --repos",
                  file=sys.stderr)
            return {"tool": "gha_qa.py", "subcommand": "logs", "runs": [],
                    "error": "ambiguous repo for --run"}, 2
    elif args.from_triage:
        tp = load_json(args.from_triage)
        want = args.states or ["FAILURE", "STALLED", "SUCCESS"]
        # --limit means "per repo", so one noisy repo cannot starve the others.
        for repo_block in tp.get("repos", []):
            seen = 0
            for r in repo_block.get("runs", []):
                if r.get("state") in want and seen < args.limit:
                    targets.append((repo_block["repo"], str(r["run_id"])))
                    seen += 1
    else:
        print("[logs] need --run ID(s) or --from-triage PATH", file=sys.stderr)
        return {"tool": "gha_qa.py", "subcommand": "logs", "runs": [],
                "error": "no targets"}, 3

    global E3_STORM_THRESHOLD_DEFAULT, E3_SAMPLE_CAP
    E3_STORM_THRESHOLD_DEFAULT = args.e3_threshold
    E3_SAMPLE_CAP = args.samples

    payload: Dict[str, Any] = {"tool": "gha_qa.py", "subcommand": "logs",
                               "generated_at": iso(utcnow()), "runs": [],
                               "e3_threshold": args.e3_threshold,
                               "samples_per_category": args.samples,
                               "errors": []}
    incomplete = False
    for repo, run_id in targets:
        cache_path = _log_summary_path(repo, run_id)
        if cache_path.exists() and not args.refresh:
            try:
                cached = json.loads(cache_path.read_text())
                age = time.time() - cached.get("_cached_at", 0)
                if age < args.max_age_min * 60:
                    cached["_from_cache"] = True
                    payload["runs"].append(cached)
                    print(f"[logs] {repo} run {run_id}: cached summary "
                          f"({cached['lines_scanned']} lines)", file=sys.stderr)
                    continue
            except Exception:
                pass
        summary = stream_run_log(gh, repo, run_id, failed_only=args.failed_only,
                                 max_bytes=int(args.max_mb * 1024 * 1024),
                                 keep_raw=args.keep_raw)
        summary["job_conclusions"] = fetch_run_jobs(gh, repo, run_id)
        summary["run_meta"] = fetch_run_meta(gh, repo, run_id)
        summary["_cached_at"] = time.time()
        try:
            LOG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(summary))
        except Exception:
            pass
        if summary["rc"] != 0:
            incomplete = True
            payload["errors"].append({"repo": repo, "run_id": run_id, "rc": summary["rc"],
                                      "stderr": summary["stderr"]})
        payload["runs"].append(summary)
        nz = {k: v["count"] for k, v in summary["categories"].items() if v["count"]}
        print(f"[logs] {repo} run {run_id}: {summary['lines_scanned']} lines "
              f"({summary['bytes_scanned']//1024} KiB) -> "
              + (", ".join(f"{k.split('_')[0]}={v}" for k, v in nz.items()) or "no matches")
              + (f" | {len(summary['e3_storms'])} storm(s)" if summary["e3_storms"] else ""),
              file=sys.stderr)

    payload["totals"] = {c: sum(r["categories"][c]["count"] for r in payload["runs"])
                         for c in E_ORDER}
    payload["rate_limit"] = gh_rate(gh)
    if incomplete:
        code = 2
    elif not payload["runs"]:
        code = 3
    elif sum(payload["totals"].values()):
        code = 1
    else:
        code = 0
    return payload, code


def fetch_run_meta(gh: Gh, repo: str, run_id: str) -> Dict[str, Any]:
    """Run metadata, so a log summary is self-describing.

    Without this, log evidence for a run that is NOT in the scanned 30-run window
    is silently dropped by `report` - which would hide the most important finding
    class (a green run whose log contradicts it).
    """
    r = gh.api(f"repos/{repo}/actions/runs/{run_id}", label=f"{repo} run meta {run_id}")
    if not r.ok or not isinstance(r.data, dict):
        return {}
    d = r.data
    return {"workflow": d.get("name"), "conclusion": d.get("conclusion"),
            "status": d.get("status"), "event": d.get("event"),
            "branch": d.get("head_branch"), "created_at": d.get("created_at"),
            "url": d.get("html_url"), "run_id": str(d.get("id") or run_id)}


def fetch_run_jobs(gh: Gh, repo: str, run_id: str) -> List[Dict[str, Any]]:
    """Per-step conclusions: the evidence for intentional vs accidental skips."""
    r = gh.api(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100",
               label=f"{repo} jobs {run_id}")
    out: List[Dict[str, Any]] = []
    if not r.ok or not isinstance(r.data, dict):
        return out
    for job in r.data.get("jobs") or []:
        out.append({
            "job": job.get("name"),
            "conclusion": job.get("conclusion"),
            "started_at": job.get("started_at"),
            "completed_at": job.get("completed_at"),
            "steps": [{"name": s.get("name"), "conclusion": s.get("conclusion"),
                       "number": s.get("number")} for s in (job.get("steps") or [])],
        })
    return out


# ---------------------------------------------------------------------------
# SUBCOMMAND: report
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# STEP-LEVEL VERDICTS — implements methodology §4: a green job whose real work
# never ran is a no-op, and a green job whose *step* failed was tolerated.
# ---------------------------------------------------------------------------
SUBSTANTIVE_STEP = re.compile(
    r"deploy|publish|upload|ingest|sync|scan|commit|push|refresh|update|post|"
    r"send|build|generate|resolve|fetch|write|run|execute|migrate|backfill",
    re.I)
NOISE_STEP = re.compile(r"checkout|setup|artifact|summary|announce|notify|cleanup", re.I)


def step_verdict(job_conclusions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Summarise what a run's steps actually did.

    Deliberately name-heuristic: there is no API field for "this step does the
    real work". What matters is the *shape* — did anything substantive succeed?
    """
    steps: List[Dict[str, Any]] = []
    for job in job_conclusions or []:
        for s in job.get("steps") or []:
            steps.append({**s, "job": job.get("job")})
    subst = [s for s in steps
             if SUBSTANTIVE_STEP.search(s.get("name") or "")
             and not NOISE_STEP.search(s.get("name") or "")]
    ran = [s for s in subst if (s.get("conclusion") or "") == "success"]
    failed = [s for s in subst if (s.get("conclusion") or "") == "failure"]
    skipped = [s for s in subst if (s.get("conclusion") or "") == "skipped"]
    return {
        "steps_total": len(steps),
        "substantive": len(subst),
        "substantive_succeeded": len(ran),
        "substantive_failed": len(failed),
        "substantive_skipped": len(skipped),
        "failed_names": [s.get("name") for s in failed][:5],
        "skipped_names": [s.get("name") for s in skipped][:5],
    }


def derive_findings(triage: Optional[Dict[str, Any]],
                    logs: Optional[Dict[str, Any]],
                    inventory: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Turn triage + log data into scored findings.

    This is where severity x silence is actually applied. The rules are
    deliberately explicit so they can be argued with:

      S1 SEVERE      the pipeline claims success and its own output says otherwise
      S2 HIGH        work did not happen (never ran / stalled / disabled)
      S3 MEDIUM      it failed, but visibly
      S4 LOW         hygiene (deprecations, cancelled-by-concurrency)

      silence weights: silent=5, whisper=4, muted=3, normal=2, loud=1
    """
    out: List[Dict[str, Any]] = []
    log_by_run = {}
    if logs:
        for r in logs.get("runs", []):
            log_by_run[(r["repo"], str(r["run_id"]))] = r

    if triage:
        for repo_block in triage.get("repos", []):
            repo = repo_block["repo"]
            if repo_block.get("unreachable"):
                out.append(finding("S2", "silent", "REPO_UNREACHABLE", repo,
                                   f"could not read Actions data: {repo_block['unreachable']}",
                                   repo=repo))
            for r in repo_block.get("runs", []):
                st = r.get("state")
                log = log_by_run.get((repo, str(r.get("run_id"))))
                cats = {k: v["count"] for k, v in (log or {}).get("categories", {}).items()} if log else {}
                evidence_bits = []
                if cats:
                    for k in (E1, E6, E4, E5, E7, E3):
                        if cats.get(k):
                            evidence_bits.append(f"{k.split('_')[0]}={cats[k]}")
                ev = ", ".join(evidence_bits) if evidence_bits else None

                if st == "SUCCESS" and log and (cats.get(E1) or cats.get(E6)
                                                or cats.get(E7) or cats.get(E5)
                                                or cats.get(E4, 0) >= 10):
                    # The core defect class: green badge, contradicting log.
                    out.append(finding(
                        "S1", "whisper", "GREEN_WITH_ERRORS",
                        f"{repo} :: {r.get('workflow')}#{r.get('run_id')}",
                        f"conclusion=success but log shows {ev}",
                        url=r.get("url"), repo=repo, evidence=ev))
                elif st == "SUCCESS" and log and (log.get("e3_storms") or []):
                    top = log["e3_storms"][0]
                    out.append(finding(
                        "S2", "muted", "WARNING_STORM_ON_GREEN",
                        f"{repo} :: {r.get('workflow')}#{r.get('run_id')}",
                        f"green run repeats one message {top['count']}x: "
                        f"{top['first_seen'][:120]}",
                        url=r.get("url"), repo=repo, evidence=f"E3={cats.get(E3,0)}"))
                elif st == "FAILURE":
                    out.append(finding("S3", "loud", "RUN_FAILED",
                                       f"{repo} :: {r.get('workflow')}#{r.get('run_id')}",
                                       f"{r.get('state_reason')} event={r.get('event')} "
                                       f"branch={r.get('branch')}",
                                       url=r.get("url"), repo=repo, evidence=ev))
                elif st == "STALLED":
                    out.append(finding("S2", "silent", "RUN_STALLED",
                                       f"{repo} :: {r.get('workflow')}#{r.get('run_id')}",
                                       f"{r.get('state_reason')}",
                                       url=r.get("url"), repo=repo))
                elif st == "SKIPPED":
                    out.append(finding("S3", "muted", "RUN_SKIPPED",
                                       f"{repo} :: {r.get('workflow')}#{r.get('run_id')}",
                                       f"{r.get('state_reason')}",
                                       url=r.get("url"), repo=repo))
                elif st == "CANCELLED":
                    out.append(finding("S4", "normal", "RUN_CANCELLED",
                                       f"{repo} :: {r.get('workflow')}#{r.get('run_id')}",
                                       f"{r.get('state_reason')} (often concurrency collapse)",
                                       url=r.get("url"), repo=repo))

                # --- step-level verdicts (methodology §4) ----------------
                sv = step_verdict((log or {}).get("job_conclusions") or [])
                if st == "SUCCESS" and sv["substantive"]:
                    if sv["substantive_failed"]:
                        out.append(finding(
                            "S1", "whisper", "GREEN_BUT_TOLERATED",
                            f"{repo} :: {r.get('workflow')}#{r.get('run_id')}",
                            f"job succeeded while {sv['substantive_failed']} substantive "
                            f"step(s) failed (continue-on-error / `|| true`): "
                            f"{sv['failed_names']}",
                            url=r.get("url"), repo=repo))
                    elif not sv["substantive_succeeded"] and sv["substantive_skipped"]:
                        out.append(finding(
                            "S1", "silent", "GREEN_BUT_SKIPPED",
                            f"{repo} :: {r.get('workflow')}#{r.get('run_id')}",
                            f"green run where NO substantive step ran "
                            f"({sv['substantive_skipped']} skipped: {sv['skipped_names']}) "
                            f"— a no-op that reports success",
                            url=r.get("url"), repo=repo))

            for w in repo_block.get("workflows", []):
                st = w.get("state")
                if st == "NEVER_RUN":
                    out.append(finding("S2", "silent", "NEVER_RUN",
                                       f"{repo} :: {w.get('workflow')}",
                                       "no run record exists (API total_count=0)"
                                       + (" — has a cron schedule" if w.get("has_schedule") else ""),
                                       url=w.get("url"), repo=repo))
                elif st == "NEVER_RUN_REUSABLE":
                    out.append(finding("S4", "whisper", "REUSABLE_TEMPLATE_NO_RUNS",
                                       f"{repo} :: {w.get('workflow')}",
                                       "workflow_call template with no run record - "
                                       "expected, but confirms it has never been invoked",
                                       url=w.get("url"), repo=repo))
                elif st in ("DISABLED_MANUAL", "DISABLED_INACTIVITY"):
                    sev = "S2" if w.get("has_schedule") else "S3"
                    out.append(finding(sev, "silent", "WORKFLOW_DISABLED",
                                       f"{repo} :: {w.get('workflow')}",
                                       f"state={st}"
                                       + (f", cron={w.get('crons')}" if w.get("crons") else ""),
                                       url=w.get("url"), repo=repo))
                elif st == "NO_RUNS_IN_WINDOW" and w.get("evidence") == "runs-window-only":
                    out.append(finding("S4", "whisper", "UNVERIFIED_RUN_STATE",
                                       f"{repo} :: {w.get('workflow')}",
                                       "not in scanned window and existence not probed: "
                                       "state unknown, not assumed healthy",
                                       url=w.get("url"), repo=repo))

    # Log-derived findings must NOT depend on the run being in the triage window.
    if logs:
        for r in logs.get("runs", []):
            meta = r.get("run_meta") or {}
            concl = (meta.get("conclusion") or "").lower()
            cats = {k: v["count"] for k, v in r.get("categories", {}).items()}
            if concl in ("success", "neutral") and (
                    cats.get(E1) or cats.get(E6) or cats.get(E7) or cats.get(E5)
                    or cats.get(E4, 0) >= 10):
                out.append(finding(
                    "S1", "whisper", "GREEN_WITH_ERRORS",
                    f"{r['repo']} :: {meta.get('workflow') or '?'}#{r['run_id']}",
                    "conclusion=success but its own log shows "
                    + ", ".join(f"{c.split('_')[0]}={cats[c]}"
                                for c in (E1, E4, E5, E6, E7) if cats.get(c)),
                    url=meta.get("url"), repo=r["repo"]))
            if r.get("no_log_available"):
                out.append(finding(
                    "S2", "silent", "LOG_UNAVAILABLE",
                    f"{r['repo']} :: run {r['run_id']}",
                    "gh returned exit 0 with an EMPTY log: the run has no archived "
                    "log, so nothing about it is verified. `no matches` here means "
                    "'no evidence', not 'clean'.",
                    repo=r["repo"]))
            storms = r.get("e3_storms") or []
            for s in storms[:3]:
                out.append(finding("S2", "muted", "WARNING_STORM",
                                   f"{r['repo']} :: run {r['run_id']}",
                                   f"{s['count']}x `{s['normalised'][:110]}`",
                                   repo=r["repo"],
                                   evidence=r.get("command")))
    out.sort(key=lambda f: (-f["score"], f["repo"] or "", f["subject"]))
    return out


def md_table(headers: List[str], rows: List[List[Any]]) -> str:
    def cell(v: Any) -> str:
        s = redact("" if v is None else v)
        return str(s).replace("|", "\\|").replace("\n", " ")[:160]
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(cell(c) for c in row) + " |")
    return "\n".join(out)


def cmd_report(args, gh: Gh) -> Tuple[Dict[str, Any], int]:
    triage = load_json(args.triage) if args.triage else None
    logs = load_json(args.logs) if args.logs else None
    inventory = load_json(args.inventory) if args.inventory else None

    if not any([triage, logs, inventory]):
        print("[report] nothing to report: pass --triage/--logs/--inventory", file=sys.stderr)
        return {"tool": "gha_qa.py", "subcommand": "report", "error": "no inputs"}, 3

    findings = derive_findings(triage, logs, inventory)
    above = [f for f in findings if f["score"] >= args.fail_on_score]

    lines: List[str] = []
    L = lines.append
    L(f"# GitHub Actions QA report")
    L("")
    L(f"Generated **{iso(utcnow())}** by `tools/gha_qa.py report`.")
    L("")
    provenance = []
    if triage:
        provenance.append(f"triage `{args.triage}` ({triage.get('generated_at')})")
    if logs:
        provenance.append(f"logs `{args.logs}` ({logs.get('generated_at')})")
    if inventory:
        provenance.append(f"inventory `{args.inventory}` ({inventory.get('generated_at')})")
    L("Inputs: " + "; ".join(provenance))
    if triage:
        t = triage.get("thresholds", {})
        L(f"Thresholds: stale run >= **{t.get('stall_minutes')} min**, "
          f"warning storm >= **{t.get('e3_storm')}** identical messages, "
          f"runs window **{t.get('runs_window')}**/repo, probe budget {t.get('probe_budget')}.")
    L("")
    # ---- provenance: live vs cached vs unobtainable --------------------
    L("## Data provenance")
    L("")
    L("Which numbers in this document came from a live GitHub call, which from "
      "the local cache, and which could not be obtained at all.")
    L("")
    prov_rows = []
    for name, payload in (("inventory", inventory), ("runs", None), ("triage", triage),
                          ("logs", logs)):
        if not payload:
            continue
        rl = payload.get("rate_limit", {})
        prov_rows.append([name, payload.get("generated_at"),
                          rl.get("live_calls", "n/a"), rl.get("cache_hits", "n/a"),
                          rl.get("rate_limit_hits", 0),
                          "yes" if rl.get("backoff_active") else "no"])
    if prov_rows:
        L(md_table(["Input", "Collected at", "Live gh calls", "Cache hits",
                    "Rate-limit hits", "Backed off"], prov_rows))
        L("")
    if triage:
        rows = []
        for rb in triage.get("repos", []):
            basis = ("live/cached API" if not rb.get("unreachable")
                     else f"UNOBTAINABLE ({rb['unreachable']})")
            rows.append([rb["repo"], basis, len(rb.get("workflows", [])),
                         rb.get("runs_triaged", 0), rb.get("workflows_probed", 0),
                         len(rb.get("errors") or [])])
        L(md_table(["Repo", "Evidence basis", "Workflows", "Runs triaged",
                    "Workflows probed", "gh errors"], rows))
        L("")
    if logs:
        rows = [[r["repo"], r["run_id"], r["lines_scanned"],
                 f"{r['bytes_scanned'] // 1024} KiB",
                 "yes" if r.get("truncated") else "no",
                 ("NO LOG (rc=0, 0 lines)" if r.get("no_log_available") else
                  "cached" if r.get("_from_cache") else "live")]
                for r in logs.get("runs", [])]
        if rows:
            L(md_table(["Repo", "Run", "Lines", "Size", "Truncated", "Source"], rows))
            L("")
    for note in (args.note or []):
        L(f"> {note}")
        L("")

    L("> [!IMPORTANT]")
    L("> A green job is not evidence of work done. Read the findings table, not the badges.")
    L("")
    if triage and not logs:
        succ = (triage.get("totals", {}).get("by_state", {}) or {}).get("SUCCESS", 0)
        L("> [!WARNING]")
        L(f"> No log data was supplied, so {succ} SUCCESS run(s) are **unexamined**. A green "
          f"run can still have printed errors, written zero rows, or skipped every "
          f"substantive step. Run `logs --from-triage` before trusting the green numbers.")
        L("")

    # ---- verdict ------------------------------------------------------
    if triage:
        tot = triage.get("totals", {})
        bs = tot.get("by_state", {})
        L("## Verdict")
        L("")
        L(md_table(["Metric", "Value"], [
            ["Runs triaged", tot.get("runs_triaged")],
            ["Runs still in flight (no verdict yet)", tot.get("in_flight", 0)],
            ["SUCCESS", bs.get("SUCCESS", 0)],
            ["FAILURE", bs.get("FAILURE", 0)],
            ["CANCELLED", bs.get("CANCELLED", 0)],
            ["STALLED", bs.get("STALLED", 0)],
            ["SKIPPED", bs.get("SKIPPED", 0)],
            ["Workflows enumerated", tot.get("workflows", 0)],
            ["Workflows probed for existence", tot.get("workflows_probed", 0)],
            ["Repos unreachable", tot.get("unreachable_repos", 0)],
            ["Findings at/above score %.1f" % args.fail_on_score, len(above)],
        ]))
        L("")

    # ---- per repo -----------------------------------------------------
    if triage:
        L("## Per-repository state")
        L("")
        for rb in triage.get("repos", []):
            L(f"### {rb['repo']}")
            L("")
            if rb.get("unreachable"):
                L(f"> [!WARNING]")
                L(f"> Unreachable: {rb['unreachable']}. Every number below is partial.")
                L("")
            rows = [[k, v] for k, v in rb.get("by_state", {}).items() if v]
            L(md_table(["Run state", "Count"], rows or [["(none)", 0]]))
            L("")
            wbs = rb.get("workflows_by_state", {})
            if wbs:
                L(md_table(["Workflow state", "Count"],
                           [[k, v] for k, v in sorted(wbs.items(), key=lambda x: -x[1])]))
                L("")
            inc = [w for w in rb.get("workflows", [])
                   if w.get("state") in ("DISABLED_MANUAL", "DISABLED_INACTIVITY")
                   and w.get("has_schedule")]
            if inc:
                L(f"**Disabled but still carrying a cron schedule "
                  f"({len(inc)})** — these will never fire again:")
                L("")
                for w in inc[:20]:
                    L(f"- `{w.get('workflow')}` — {w.get('state')} — cron `{w.get('crons')}`"
                      + (f" — [workflow]({w['url']})" if w.get("url") else ""))
                L("")

    # ---- findings -----------------------------------------------------
    L("## Findings, ranked by severity x silence")
    L("")
    L("Silence is how loudly the defect reports *itself*. A silent S2 outranks a "
      "loud S3 because nobody will ever notice the silent one.")
    L("")
    if findings:
        rows = []
        for f in findings[:args.max_findings]:
            subj = f["subject"]
            if f.get("url"):
                subj = f"[{subj}]({f['url']})"
            rows.append([f["score"], f["severity"], f["silence"], f["kind"], subj,
                         (f["detail"] or "")[:150]])
        L(md_table(["Score", "Sev", "Silence", "Kind", "Subject", "Detail"], rows))
        if len(findings) > args.max_findings:
            L("")
            L(f"_({len(findings) - args.max_findings} more findings omitted; raise `--max-findings`.)_")
    else:
        L("_No findings derived from the supplied inputs._")
    L("")

    # ---- explicit lists ----------------------------------------------
    if triage:
        failing, stalled, skipped, never = [], [], [], []
        for rb in triage.get("repos", []):
            for r in rb.get("runs", []):
                if r.get("state") == "FAILURE":
                    failing.append((rb["repo"], r))
                elif r.get("state") == "STALLED":
                    stalled.append((rb["repo"], r))
                elif r.get("state") == "SKIPPED":
                    skipped.append((rb["repo"], r))
            for w in rb.get("workflows", []):
                if w.get("state") == "NEVER_RUN":
                    never.append((rb["repo"], w))
        L("## Failing runs")
        L("")
        if failing:
            L(md_table(["Repo", "Workflow", "Run", "Event", "Branch", "Conclusion"],
                       [[repo, r.get("workflow"), f"#{r.get('run_id')}", r.get("event"),
                         r.get("branch"), r.get("conclusion")] for repo, r in failing[:40]]))
        else:
            L("_None in the scanned window._")
        L("")
        L("## Stalled runs (no progress beyond threshold)")
        L("")
        if stalled:
            L(md_table(["Repo", "Workflow", "Run", "Status", "Age (min)", "Reason"],
                       [[repo, r.get("workflow"), f"#{r.get('run_id')}", r.get("status"),
                         r.get("age_minutes"), r.get("state_reason")] for repo, r in stalled[:40]]))
        else:
            L("_None._")
        L("")
        L("## Never-run workflows (API-confirmed `total_count=0`)")
        L("")
        if never:
            L(md_table(["Repo", "Workflow", "Cron", "URL"],
                       [[repo, w.get("workflow"), (w.get("crons") or ""), w.get("url")]
                        for repo, w in never[:60]]))
        else:
            L("_None confirmed. `NEVER_RUN` is only asserted when the API says "
              "`total_count=0`; a workflow merely absent from the scanned window is "
              "reported as `NO_RUNS_IN_WINDOW`._")
        L("")
        if any(rb.get("workflows_probed", 0) == 0 for rb in triage.get("repos", [])):
            L("> [!NOTE]")
            L("> At least one repo had 0 workflows probed (budget 0 or API unavailable), "
              "so `NEVER_RUN` could not be asserted there. Those workflows are "
              "`NO_RUNS_IN_WINDOW`/`UNVERIFIED_RUN_STATE`, not healthy.")
            L("")

    # ---- log taxonomy -------------------------------------------------
    if logs:
        L("## Log taxonomy totals (E1–E8)")
        L("")
        rows = []
        for c in E_ORDER:
            tot = logs.get("totals", {}).get(c, 0)
            rows.append([c.split("_")[0], TAXONOMY[c]["label"], tot])
        L(md_table(["Code", "Category", "Matches"], rows))
        L("")
        L(f"Scanned {len(logs.get('runs', []))} run log(s): "
          + ", ".join(f"`{r['run_id']}` ({r['lines_scanned']} lines)"
                      for r in logs.get("runs", [])[:10]) + ".")
        L("")
        storms = []
        for r in logs.get("runs", []):
            for s in r.get("e3_storms", []):
                storms.append((r["repo"], r["run_id"], s["count"], s["normalised"][:120]))
        L("### Warning storms (one normalised message repeated >= threshold)")
        L("")
        if storms:
            L(md_table(["Repo", "Run", "Count", "Normalised message"],
                       [[a, b, c, d] for a, b, c, d in sorted(storms, key=lambda x: -x[2])[:25]]))
        else:
            L("_None above threshold._")
        L("")
        L("### Top repeated messages per run (aggregated, not raw greps)")
        L("")
        for r in logs.get("runs", []):
            top = r.get("e3_top_messages", [])[:8]
            if not top:
                continue
            L(f"**{r['repo']} :: run {r['run_id']}**")
            L("")
            L(md_table(["Count", "Normalised message"],
                       [[t["count"], t["normalised"][:130]] for t in top]))
            L("")
        # evidence samples
        # ---- what the steps actually did (methodology §4) -------------
        step_rows = []
        for r in logs.get("runs", []):
            sv = step_verdict(r.get("job_conclusions") or [])
            if not sv["steps_total"]:
                continue
            verdict = ("GREEN_NO_WORK" if sv["substantive"] == 0
                       else "TOLERATED_FAILURE" if sv["substantive_failed"]
                       else "NO_SUBSTANTIVE_STEP_RAN"
                       if not sv["substantive_succeeded"] else "WORK_DONE")
            step_rows.append([r["repo"], r["run_id"], sv["substantive"],
                              sv["substantive_succeeded"], sv["substantive_failed"],
                              sv["substantive_skipped"], verdict])
        if step_rows:
            L("### What the steps actually did")
            L("")
            L("`substantive` counts steps whose name implies real work (deploy, publish, "
              "scan, resolve, write…), excluding checkout/setup/summary noise. A green run "
              "with `substantive_succeeded = 0` did nothing, whatever its badge says.")
            L("")
            L(md_table(["Repo", "Run", "Substantive", "Succeeded", "Failed",
                        "Skipped", "Step verdict"], step_rows))
            L("")

        # evidence samples
        for r in logs.get("runs", []):
            interesting = {c: v for c, v in r.get("categories", {}).items()
                           if v["count"] and c != E3}
            if not interesting:
                continue
            L(f"### Evidence samples — {r['repo']} run {r['run_id']}")
            L("")
            for c, v in interesting.items():
                L(f"**{c.split('_')[0]} {TAXONOMY[c]['label']}** ({v['count']} matches)")
                L("")
                for s in v.get("samples", [])[:args.samples]:
                    L(f"- `{s[:220]}`")
                L("")

    # ---- unobtained ---------------------------------------------------
    L("## What this report could not obtain")
    L("")
    gaps = []
    if triage:
        for rb in triage.get("repos", []):
            if rb.get("unreachable"):
                gaps.append(f"`{rb['repo']}`: {rb['unreachable']}")
            for e in (rb.get("errors") or [])[:3]:
                gaps.append(f"`{rb['repo']}`: {redact(str(e.get('stderr', '')))[:200]}")
        rl = triage.get("rate_limit", {})
        if rl.get("rate_limit_hits"):
            gaps.append(f"rate-limit hits: {rl['rate_limit_hits']} "
                        f"(reset hint: {rl.get('reset_hint')})")
    if logs:
        for e in logs.get("errors", []):
            gaps.append(f"log fetch failed {e.get('repo')} run {e.get('run_id')}: "
                        f"rc={e.get('rc')} {redact(str(e.get('stderr', '')))[:160]}")
    for name, payload in (("triage", triage), ("logs", logs), ("inventory", inventory)):
        if payload:
            for e in payload.get("errors", [])[:10]:
                line = f"{name}: {e.get('repo') or ''} {e.get('label') or e.get('kind') or ''} " \
                       f"{redact(str(e.get('stderr', '')))[:160]}"
                if line not in gaps:
                    gaps.append(line)
    if gaps:
        for g in dict.fromkeys(gaps):
            L(f"- {g}")
    else:
        L("_Nothing missing for the inputs supplied._")
    L("")
    L("## Exit-code contract")
    L("")
    L("| Code | Meaning |")
    L("|---|---|")
    L("| 0 | all healthy, nothing at/above the findings threshold |")
    L("| 1 | findings at/above threshold |")
    L("| 2 | could not complete (auth, rate limit, unreachable repo, partial data) |")
    L("| 3 | nothing to check |")
    L("")

    md = "\n".join(lines)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(md)
        print(f"[report] wrote {args.out}", file=sys.stderr)
    elif not args.json:
        print(md)

    payload = {
        "tool": "gha_qa.py", "subcommand": "report", "generated_at": iso(utcnow()),
        "findings": findings, "findings_above_threshold": len(above),
        "fail_on_score": args.fail_on_score,
        "markdown_path": args.out,
        "markdown_chars": len(md),
        "provenance": provenance,
    }
    if not findings:
        code = 3
    elif above:
        code = 1
    else:
        code = 0
    if triage and triage.get("totals", {}).get("unreachable_repos"):
        code = max(code, 2) if code != 1 else 1
    return payload, code


# ---------------------------------------------------------------------------
# HELPERS / CLI
# ---------------------------------------------------------------------------
def load_json(path: Optional[str]) -> Optional[Dict[str, Any]]:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        print(f"[warn] input not found: {path}", file=sys.stderr)
        return None
    try:
        return json.loads(p.read_text())
    except Exception as exc:
        print(f"[warn] could not parse {path}: {exc}", file=sys.stderr)
        return None


def emit(payload: Dict[str, Any], args) -> None:
    payload = _redact_obj(payload)
    # `report --out` already wrote markdown there; never overwrite it with JSON.
    if args.out and not payload.get("markdown_path"):
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(payload, indent=2, sort_keys=False))
        print(f"[out] wrote {args.out}", file=sys.stderr)
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=False))
        return
    # human summary (short by design)
    sub = payload.get("subcommand")
    if sub == "inventory":
        for r in payload.get("repos", []):
            c = r["counts"]
            print(f"{r['repo']}")
            print(f"  workflows={c.get('total')} disabled={c.get('disabled')} "
                  f"with_schedule={c.get('with_schedule')} cron={c.get('cron_workflows')} "
                  f"local_yaml={c.get('local_yaml_available')}")
            print(f"  states={c.get('by_state')}")
            if r.get("unreachable"):
                print(f"  UNREACHABLE: {r['unreachable']}")
        t = payload.get("totals", {})
        print(f"TOTAL workflows={t.get('workflows')} disabled={t.get('disabled')} "
              f"unreachable_repos={t.get('unreachable_repos')}")
    elif sub == "runs":
        for r in payload.get("repos", []):
            print(f"{r['repo']}: {r['count']} runs")
        print(f"TOTAL {payload.get('totals', {}).get('runs')} runs")
    elif sub == "triage":
        for r in payload.get("repos", []):
            print(f"{r['repo']}")
            print("  runs: " + ", ".join(f"{k}={v}" for k, v in r["by_state"].items() if v))
            if r.get("in_flight_count"):
                print(f"  in flight (no verdict): {r['in_flight_count']}")
            print(f"  workflows: {r['workflows_by_state']} probed={r['workflows_probed']}")
            if r.get("unreachable"):
                print(f"  UNREACHABLE: {r['unreachable']}")
        t = payload.get("totals", {})
        print(f"TOTAL runs={t.get('runs_triaged')} by_state={t.get('by_state')}")
    elif sub == "logs":
        for r in payload.get("runs", []):
            nz = {k: v["count"] for k, v in r["categories"].items() if v["count"]}
            print(f"{r['repo']} run {r['run_id']}: {r['lines_scanned']} lines "
                  f"({r['bytes_scanned']//1024} KiB)")
            print(f"  {nz or 'no taxonomy matches'}")
            for s in r.get("e3_storms", [])[:3]:
                print(f"  STORM {s['count']}x {s['normalised'][:100]}")
        print(f"TOTALS {payload.get('totals')}")
    elif sub == "report":
        print(f"findings={len(payload.get('findings', []))} "
              f"above_threshold={payload.get('findings_above_threshold')} "
              f"md={payload.get('markdown_path')} ({payload.get('markdown_chars')} chars)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gha_qa.py",
        description="GitHub Actions QA: inventory, runs, triage, logs, report.",
        epilog="Exit codes: 0 healthy | 1 findings | 2 could not complete | 3 nothing to check")
    p.add_argument("--repos", nargs="*", default=None,
                   help=f"owner/repo list (default: {', '.join(DEFAULT_REPOS)})")
    p.add_argument("--json", action="store_true", help="emit JSON to stdout")
    p.add_argument("--out", help="also write the JSON payload here")
    p.add_argument("--refresh", action="store_true", help="bypass the gh response cache")
    p.add_argument("--max-age-min", type=int, default=60,
                   help="cache freshness window in minutes (default 60)")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--no-cache", action="store_true", help="disable cache reads and writes")

    # Global flags must also be accepted AFTER the subcommand. A parent parser
    # with SUPPRESS defaults does that without the subparser's defaults
    # clobbering values already parsed from the main parser.
    over = argparse.ArgumentParser(add_help=False)
    over.add_argument("--repos", nargs="*", default=argparse.SUPPRESS)
    over.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    over.add_argument("--out", default=argparse.SUPPRESS)
    over.add_argument("--refresh", action="store_true", default=argparse.SUPPRESS)
    over.add_argument("--max-age-min", type=int, default=argparse.SUPPRESS)
    over.add_argument("--verbose", action="store_true", default=argparse.SUPPRESS)
    over.add_argument("--no-cache", action="store_true", default=argparse.SUPPRESS)

    sub = p.add_subparsers(dest="cmd", required=True)

    inv = sub.add_parser("inventory", help="workflow list, state, triggers", parents=[over])
    inv.set_defaults(func=cmd_inventory)

    runs = sub.add_parser("runs", help="normalised run history", parents=[over])
    runs.add_argument("--limit", type=int, default=30, help="runs per repo (default 30)")
    runs.set_defaults(func=cmd_runs)

    tri = sub.add_parser("triage", help="classify runs and workflows", parents=[over])
    tri.add_argument("--runs", help="reuse runs JSON from `runs --out`")
    tri.add_argument("--inventory", help="reuse inventory JSON from `inventory --out`")
    tri.add_argument("--limit", type=int, default=30,
                     help="runs per repo to fetch when --runs is not given")
    tri.add_argument("--stall-minutes", type=float, default=STALL_MINUTES_DEFAULT,
                     help=f"STALLED threshold in minutes (default {STALL_MINUTES_DEFAULT})")
    tri.add_argument("--probe-budget", type=int, default=PROBE_BUDGET_DEFAULT,
                     help="max per-workflow 'has it ever run?' calls (0 disables)")
    tri.add_argument("--e3-threshold", type=int, default=E3_STORM_THRESHOLD_DEFAULT)
    tri.set_defaults(func=cmd_triage)

    lg = sub.add_parser("logs", help="fetch a run log and classify lines", parents=[over])
    lg.add_argument("--run", nargs="*", help="run id(s)")
    lg.add_argument("--repo", help="repo for --run when --repos is ambiguous")
    lg.add_argument("--from-triage", help="pick runs from a triage JSON")
    lg.add_argument("--states", nargs="*", default=None,
                    help="states to pick with --from-triage (default FAILURE STALLED SUCCESS)")
    lg.add_argument("--limit", type=int, default=5, help="runs to pick with --from-triage")
    lg.add_argument("--failed-only", action="store_true", help="use `gh run view --log-failed`")
    lg.add_argument("--samples", type=int, default=LOG_SAMPLES_DEFAULT,
                    help="evidence lines kept per category")
    lg.add_argument("--e3-threshold", type=int, default=E3_STORM_THRESHOLD_DEFAULT)
    lg.add_argument("--keep-raw", action="store_true", help="gzip the raw log into the cache")
    lg.add_argument("--max-mb", type=float, default=64.0,
                    help="stop reading a log after N MiB (default 64)")
    lg.set_defaults(func=cmd_logs)

    rep = sub.add_parser("report", help="render markdown from JSON", parents=[over])
    rep.add_argument("--triage")
    rep.add_argument("--logs")
    rep.add_argument("--inventory")
    rep.add_argument("--fail-on-score", type=float, default=10.0,
                     help="finding score at/above which exit=1 (default 10 = S3 loud)")
    rep.add_argument("--max-findings", type=int, default=60)
    rep.add_argument("--samples", type=int, default=LOG_SAMPLES_DEFAULT)
    rep.add_argument("--note", action="append", default=[],
                     help="free-text provenance note embedded in the report (repeatable)")
    rep.set_defaults(func=cmd_report)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    global CACHE_DIR
    if getattr(args, "no_cache", False):
        CACHE_DIR = Path("/tmp/gha_qa_nocache")
    gh = Gh(cache_dir=CACHE_DIR, refresh=args.refresh,
            max_age_min=args.max_age_min, verbose=args.verbose)
    if not gh.gh_path:
        print("gha_qa: `gh` CLI not found on PATH. Install GitHub CLI and run "
              "`gh auth login` (see docs/GHA_QA_METHODOLOGY.md).", file=sys.stderr)
        return 2
    try:
        payload, code = args.func(args, gh)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 2
    emit(payload, args)
    if code == 2:
        print(f"[warn] incomplete: {len(gh.errors)} gh error(s); "
              f"rate_limit_hits={gh.rate_limit_hits}"
              + (f", reset={gh.rate_limit_reset}" if gh.rate_limit_reset else ""),
              file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
