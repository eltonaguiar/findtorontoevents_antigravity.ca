#!/usr/bin/env python3
"""Memory watchdog for the opencode background service.

Context (2026-12-10): opencode's `serve --service` process wedged at ~1.5 GB RSS.
The port stayed open and the server kept answering HTTP, but every `opencode run`
blocked with no output and no log lines until the process was killed. A healthy
service sits at ~350-460 MB. This watchdog samples the service's working set and
warns as it approaches that cliff, so the failure is caught before users hit it.

Usage:
  python bin/opencode-memory-watchdog.py                   # watch: 1 sample/min, forever
  python bin/opencode-memory-watchdog.py --once            # single sample (cron/CI friendly)
  python bin/opencode-memory-watchdog.py --status          # last sample + recent history
  python bin/opencode-memory-watchdog.py --diagnose        # one command: wedge / snapshot crash / router / normal
  python bin/opencode-memory-watchdog.py --diagnose --window 5   # only signatures from the last 5 min count
  python bin/opencode-memory-watchdog.py --interval 30 --threshold 900 --duration 360
  python bin/opencode-memory-watchdog.py --restart         # on breach, run `opencode service restart`

Exit codes: 0 healthy, 1 threshold breached, 2 could not sample.

Thresholds (defaults, from measurement on this machine):
  healthy   350-460 MB
  warn      900 MB          (--threshold)
  wedge     ~1500 MB        (what actually broke runs)

Outputs:
  ~/.local/share/opencode/memory-watch.log            one JSON line per sample
  ~/.local/share/opencode/memory-watch.ALERT          written while over threshold
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

def _home():
    """Resolve the user home the way the running account sees it.

    Matters when the script is launched by Task Scheduler: running as SYSTEM makes
    ``os.path.expanduser("~")`` point at ``C:\\Windows\\system32\\config\\systemprofile``,
    which would scatter the log away from opencode's real data dir. Fall back to the
    directory above ``bin/`` (this file lives in ``<home>/bin/``).
    """
    h = os.environ.get("USERPROFILE") or os.environ.get("HOME")
    if h and os.path.isdir(h) and os.path.basename(h).lower() != "systemprofile":
        return h
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


DATA = os.path.join(_home(), ".local", "share", "opencode")
LOG = os.path.join(DATA, "memory-watch.log")
ALERT = os.path.join(DATA, "memory-watch.ALERT")
DEFAULTS = {"interval": 60, "threshold": 900, "duration": 0, "restart": False}


def arg(name, default):
    if f"--{name}" in sys.argv:
        i = sys.argv.index(f"--{name}")
        if name == "restart":
            return True
        if i + 1 < len(sys.argv):
            try:
                return type(default)(sys.argv[i + 1])
            except ValueError:
                pass
    return default


def sample():
    """Return (procs, rss_mb) for all opencode processes, or (0, 0) if none."""
    ps = (
        "$p = @(Get-Process opencode -ErrorAction SilentlyContinue); "
        "'{0} {1}' -f $p.Count, [int]((($p | Measure-Object WorkingSet64 -Sum).Sum)/1MB)"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=25,
        ).stdout.strip()
        procs, mb = out.split()
        return int(procs), int(mb)
    except Exception:
        return None, None


def record(procs, mb, threshold):
    row = {
        "ts": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "epoch": int(time.time()),
        "procs": procs,
        "rss_mb": mb,
        "threshold_mb": threshold,
        "over": mb is not None and mb >= threshold,
    }
    os.makedirs(DATA, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return row


def restart_service():
    """Use the designed path (serve stop/start), never taskkill."""
    try:
        out = subprocess.run(["opencode", "service", "restart"],
                             capture_output=True, text=True, timeout=120)
        return f"restart rc={out.returncode} {out.stdout.strip()[:120]}"
    except Exception as e:
        return f"restart failed: {e}"


LOG_DIR = os.path.join(DATA, "log")
SIGNATURES = {
    "snapshot-failure": "failed to capture snapshot",
    "git-refresh-failed": "Git refresh failed",
    "econreset": "ECONNRESET",
    "model-unavailable": "ModelUnavailableError",
}


def recent_signatures(minutes=120):
    """Scan the opencode logs for the known silent-failure signatures.

    A service wedge leaves NO log line, which is what makes it invisible. The other two
    silent failures *do* log: the snapshot crash (WARN failed to capture snapshot ...
    Git refresh failed, immediately before the CLI reports ECONNRESET) and model
    resolution failures. Reporting them here is what makes one command enough.
    """
    import glob
    import re
    cutoff = time.time() - minutes * 60
    hits = {k: [] for k in SIGNATURES}
    files = []
    main_log = os.path.join(LOG_DIR, "opencode.log")
    if os.path.exists(main_log):
        files.append(main_log)
    files += sorted(glob.glob(os.path.join(LOG_DIR, "*.log")),
                    key=os.path.getmtime, reverse=True)[:4]
    ts_re = re.compile(r"timestamp=(\d{4}-\d{2}-\d{2}T[0-9:.]+Z)")
    for path in dict.fromkeys(files):
        try:
            with open(path, "rb") as f:
                f.seek(max(0, os.path.getsize(path) - 2_000_000))
                text = f.read().decode("utf-8", "replace")
        except Exception:
            continue
        for line in text.splitlines():
            for key, needle in SIGNATURES.items():
                if needle not in line:
                    continue
                m = ts_re.search(line)
                when = None
                if m:
                    try:
                        # log timestamps are UTC (`...T20:45:50.444Z`). Parsing them as
                        # naive local time made every entry look ~5h in the FUTURE on a
                        # UTC-5 host, so any window matched and the verdict always
                        # claimed an old snapshot crash was current.
                        when = datetime.strptime(m.group(1)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                    except Exception:
                        when = None
                if when is None or when.timestamp() >= cutoff:
                    hits[key].append((os.path.basename(path), when))
    return hits


def check_router(timeout=6):
    """Cheap liveness probe of the local model router on :31415 (no tokens spent)."""
    import urllib.error
    import urllib.request
    start = time.time()
    try:
        urllib.request.urlopen("http://127.0.0.1:31415/v1/models", timeout=timeout)
        alive = True
    except urllib.error.HTTPError:
        alive = True          # 401 means it answered - it is alive
    except Exception:
        alive = False
    return alive, round((time.time() - start) * 1000)


def diagnose(threshold):
    """One command -> which of the four silent failures is happening right now.

    Signatures are judged "current" only inside a short window (--window, default 15 min).
    Using a wide window reported a snapshot crash from history that had already been fixed,
    which is exactly the kind of false positive that makes an alerting tool get ignored.
    """
    window = arg("window", 15)
    procs, mb = sample()
    hits = recent_signatures(window)
    historical = recent_signatures(120)
    alive, rtt = check_router()
    print(f"sample       : procs={procs} rss={mb} MB (threshold {threshold} MB)")
    print(f"router :31415: {'alive' if alive else 'NO ANSWER'} ({rtt} ms)")
    print(f"signal window: last {window} min")
    for key, where in hits.items():
        if where:
            last = where[-1]
            print(f"log signature: {key} x{len(where)} (last {last[0]}"
                  f"{', ' + last[1].strftime('%H:%M:%S') + 'Z' if last[1] else ''})")
    older = {k: len(v) for k, v in historical.items() if v and not hits.get(k)}
    if older:
        print(f"historical (last 2h, NOT counted): "
              + ", ".join(f"{k} x{n}" for k, n in older.items()))
    print()
    if mb is not None and mb >= threshold:
        print("VERDICT: SERVICE WEDGE - RSS at/over threshold. The port may still answer HTTP,"
              " but runs block. Fix: opencode service restart (not taskkill).")
        return 1
    if hits.get("snapshot-failure") or (hits.get("git-refresh-failed") and hits.get("econreset")):
        print("VERDICT: SNAPSHOT CRASH - 'failed to capture snapshot' => ECONNRESET, run never exits."
              " Fix: project-level opencode.json with \"snapshots\": false in the failing directory."
              " Upstream #69762.")
        return 1
    if not alive:
        print("VERDICT: ROUTER DOWN - local model router on :31415 is not answering; every"
              " freellmapi/* run will stall. Fix: start/restart that service.")
        return 1
    if hits.get("model-unavailable"):
        print("VERDICT: MODEL UNAVAILABLE - see ModelUnavailableError in the log; check"
              " `opencode models` / auth for that provider.")
        return 1
    print("VERDICT: NORMAL - memory in range, no snapshot/transport signatures, router answering."
          " If a run still looks stuck, check the run log for the newest sessionID.")
    return 0


def main():
    if "--diagnose" in sys.argv:
        return diagnose(arg("threshold", DEFAULTS["threshold"]))
    if "--status" in sys.argv:
        if not os.path.exists(LOG):
            print(f"no samples yet ({LOG})")
            return 0
        rows = [json.loads(l) for l in open(LOG, encoding="utf-8") if l.strip()]
        if not rows:
            print("log empty")
            return 0
        last = rows[-1]
        peak = max(r["rss_mb"] or 0 for r in rows)
        over = sum(1 for r in rows if r.get("over"))
        print(f"samples      : {len(rows)}")
        print(f"last sample  : {last['ts']}  procs={last['procs']}  {last['rss_mb']} MB")
        print(f"peak         : {peak} MB (threshold {rows[-1]['threshold_mb']} MB)")
        print(f"over-threshold samples: {over}")
        print(f"alert marker : {'PRESENT' if os.path.exists(ALERT) else 'absent'}")
        hits = recent_signatures(120)
        sig = ", ".join(f"{k} x{len(v)}" for k, v in hits.items() if v) or "none in the last 2h"
        print(f"log signatures: {sig}")
        print("full diagnosis : python bin/opencode-memory-watchdog.py --diagnose")
        return 1 if last.get("over") else 0

    interval = arg("interval", DEFAULTS["interval"])
    threshold = arg("threshold", DEFAULTS["threshold"])
    duration = arg("duration", DEFAULTS["duration"])
    do_restart = "--restart" in sys.argv
    once = "--once" in sys.argv

    procs, mb = sample()
    if mb is None:
        print("could not sample opencode processes (powershell failed)")
        return 2

    row = record(procs, mb, threshold)
    if mb >= threshold:
        with open(ALERT, "w", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        msg = (f"ALERT {row['ts']}: opencode RSS {mb} MB >= {threshold} MB threshold "
               f"(procs={procs}). A service that keeps growing toward ~1500 MB is the "
               f"known wedge: port open, HTTP answers, but every run blocks.")
        print(msg)
        if do_restart:
            print(restart_service())
        if once:
            return 1
    else:
        if os.path.exists(ALERT) and mb < threshold * 0.75:
            os.remove(ALERT)
        print(f"{row['ts']} procs={procs} rss={mb} MB (threshold {threshold} MB)")
        if once:
            return 0

    if once:
        return 0

    started = time.time()
    breached = mb >= threshold
    while True:
        if duration and (time.time() - started) >= duration:
            break
        time.sleep(interval)
        procs, mb = sample()
        if mb is None:
            continue
        row = record(procs, mb, threshold)
        if mb >= threshold:
            breached = True
            with open(ALERT, "w", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            print(f"ALERT {row['ts']}: {mb} MB >= {threshold} MB (procs={procs})")
            if do_restart:
                print(restart_service())
        else:
            if os.path.exists(ALERT) and mb < threshold * 0.75:
                os.remove(ALERT)
            print(f"{row['ts']} procs={procs} rss={mb} MB")
    return 1 if breached else 0


if __name__ == "__main__":
    raise SystemExit(main())
