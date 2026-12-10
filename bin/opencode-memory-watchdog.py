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
from datetime import datetime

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


def main():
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
