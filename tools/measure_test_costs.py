#!/usr/bin/env python3
"""measure_test_costs.py — per-file WALL time for the test suite.

Why this exists
---------------
The CI test suite is sharded by a deterministic partition in
tools/ci_test_shards.py. Its default weight is file size, because nothing better
was available; that produced legs of 390 s / 310 s / 231 s on run 48837285232,
and the slowest leg is the whole job.

Two cheaper signals were tried and both failed, measured on 2026-12-11:

  * per-file junit `time` (ci/test_durations.json) predicted 230 s vs 199 s and
    the next run measured 568 s vs 218 s. junit `time` is the testCASE call; it
    excludes interpreter start, plugin load, module import and collection.
  * `time = a*tests + b*bytes`, fitted from the two measured partitions, came
    back with a NEGATIVE per-test coefficient (-0.135 s/test), i.e. not a model
    of the system.

So measure the quantity the shard actually needs: one subprocess per test file,
timed end to end. That includes the import cost junit misses, which is exactly
what byte balance is a bad proxy for.

This is a ONE-OFF measurement, not a per-PR step: ~950 files at ~0.7 s of
interpreter startup alone is minutes of wall clock. Run it in the dispatch-only
matrix (.github/workflows/measure-test-costs.yml), merge the parts, commit the
weights, and let `ci_test_shards.py --weights` consume them.

Usage
-----
    python tools/measure_test_costs.py --out ci/test_wall_weights.json
    python tools/measure_test_costs.py --shard 2 --of 4 --out ci/partial_2.json
    python tools/measure_test_costs.py --merge ci/partial_*.json --out ci/test_wall_weights.json

The output is {"_meta": {...}, "files": {"tests/test_x.py": 12.4, ...}}. A file
whose run failed is recorded with its duration under "_failed" instead of being
silently averaged in: a shard must not be balanced on a file that errors out in
0.2 s.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci_test_shards import DEFAULT_ROOTS, discover  # noqa: E402  (script-style import)

EXIT_OK, EXIT_USAGE = 0, 2


def pytest_supports_no_cov(env=None) -> bool:
    """True when `--no-cov` is a recognised flag in this environment.

    It comes from pytest-cov. CI installs the plugin; a workstation that runs with
    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 does not, and passing an unknown flag makes
    pytest exit 4 before collecting anything - measured on 2026-12-11, when every
    file "failed" in 0.4 s. Probing once is cheaper than misreading a usage error
    as a fast test.
    """
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "--help"],
            capture_output=True, text=True, env=env, timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "--no-cov" in (proc.stdout or "")


def _pytest_command(file: Path, cov_supported: bool = True) -> List[str]:
    # `--no-cov` mirrors the gating step in ci-tests.yml (line ~502) rather than
    # `-p no:cov`: the plugin stays loadable and coverage tracing is switched off,
    # so a file is measured without paying coverage's per-line overhead.
    cmd = [
        sys.executable, "-m", "pytest", file.as_posix(),
        "-q", "--no-header", "-p", "no:cacheprovider",
    ]
    if cov_supported:
        cmd.append("--no-cov")
    return cmd


def adjust_for_startup(seconds: float, startup: float) -> float:
    """Per-file cost minus the one startup a shard pays for all of its files.

    A shard runs ONE pytest process, so interpreter start, plugin load, conftest
    import and pytest's own collection overhead are paid once per leg, not once
    per file. Two files of 0.5 s and 0.9 s where 0.4 s is startup are really
    0.1 s and 0.5 s of work; weighting them 0.5 and 0.9 over-weights the small one
    by 5x. That is not theory: measured 2026-12-11, a split predicted at
    363/363/364 ran 336/183/238, because the two light legs were full of files
    whose measured time was mostly startup.
    """
    return round(max(0.0, seconds - startup), 3)


def measure_startup(root: Path, cov_supported: bool, timeout: float) -> float:
    """Time a pytest run over a single trivial test - the fixed cost of a leg."""
    env = dict(os.environ)
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "test_measure_startup_probe.py"
        probe.write_text("def test_noop(): pass\n", encoding="utf-8")
        start = time.perf_counter()
        try:
            subprocess.run(
                _pytest_command(probe, cov_supported), cwd=root, env=env,
                capture_output=True, text=True, timeout=timeout,
            )
        except (OSError, subprocess.TimeoutExpired):
            return 0.0
        return round(time.perf_counter() - start, 3)


def measure(
    files: Sequence[Path], root: Path, timeout: float, cov_supported: bool = True,
    startup: float = 0.0,
) -> tuple[Dict[str, float], Dict[str, str]]:
    env = dict(os.environ)
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    measured: Dict[str, float] = {}
    failed: Dict[str, str] = {}
    for i, rel in enumerate(files, start=1):
        start = time.perf_counter()
        try:
            proc = subprocess.run(
                _pytest_command(rel, cov_supported), cwd=root, env=env,
                capture_output=True, text=True, timeout=timeout,
            )
            elapsed = time.perf_counter() - start
            code = proc.returncode
        except subprocess.TimeoutExpired:
            elapsed = timeout
            code = -1
        key = rel.as_posix()
        measured[key] = adjust_for_startup(elapsed, startup)
        if code != 0:
            # Keep the reason. A bare exit code is how "every file failed in 0.4 s"
            # stays unexplained: exit 3 is an internal error, exit 4 a usage error
            # (e.g. a flag the environment does not know), exit 1 a genuine failure.
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            failed[key] = f"pytest exit {code}: " + (" | ".join(detail[-3:]) if detail else "no output")
        print(f"[{i}/{len(files)}] {elapsed:7.2f}s rc={code:<3} {key}", flush=True)
    return measured, failed


def merge(
    paths: Sequence[Path],
) -> tuple[Dict[str, float], Dict[str, str], List[str], Dict[str, float]]:
    files: Dict[str, float] = {}
    failed: Dict[str, str] = {}
    sources: List[str] = []
    startups: Dict[str, float] = {}
    for path in paths:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        sources.append(str(path))
        # Keep each runner's measured startup: the merge takes the max per file but
        # startup is a property of the runner, not of a file, and losing it makes the
        # weights impossible to re-derive or audit later.
        startup = (raw.get("_meta") or {}).get("startup_s")
        if isinstance(startup, (int, float)):
            startups[Path(path).name] = float(startup)
        for key, value in (raw.get("files") or {}).items():
            files[key] = max(files.get(key, 0.0), float(value))
        failed.update(raw.get("failed") or {})
    return files, failed, sources, startups


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root (default: .)")
    ap.add_argument("--out", required=True, help="JSON file to write")
    ap.add_argument("--merge", nargs="+", default=None, help="merge partial JSONs instead of measuring")
    ap.add_argument("--shard", type=int, default=1, help="1-based matrix shard (default: 1)")
    ap.add_argument("--of", type=int, default=1, help="number of matrix shards (default: 1)")
    ap.add_argument("--timeout", type=float, default=900.0, help="per-file timeout in seconds")
    args = ap.parse_args(argv)
    if args.of < 1 or not 1 <= args.shard <= args.of:
        ap.error("--shard must be between 1 and --of")

    root = Path(args.root).resolve()
    if args.merge:
        files, failed, sources, startups = merge(args.merge)
        meta = {
            "mode": "merge", "sources": sources, "files": len(files),
            "failed": len(failed), "startup_s": startups,
        }
    else:
        discovered = discover(root, DEFAULT_ROOTS)
        if not discovered:
            print(f"::error title=measure-test-costs::no test files under {list(DEFAULT_ROOTS)}", file=sys.stderr)
            return EXIT_USAGE
        # Strided selection spreads alphabetically adjacent families across
        # shards, so a slow family does not dominate one measuring runner.
        selected = discovered[args.shard - 1 :: args.of]
        print(f"measuring {len(selected)} of {len(discovered)} files (shard {args.shard}/{args.of})", flush=True)
        cov_supported = pytest_supports_no_cov(dict(os.environ))
        if not cov_supported:
            print("note: --no-cov unavailable (pytest-cov not loaded); measuring without it", flush=True)
        startup = measure_startup(root, cov_supported, args.timeout)
        print(f"per-process startup measured at {startup:.2f}s; subtracting it from every file", flush=True)
        files, failed = measure(selected, root, args.timeout, cov_supported, startup)
        meta = {
            "mode": "measure", "shard": args.shard, "of": args.of,
            "files": len(files), "failed": len(failed), "timeout_s": args.timeout,
            # Recorded because it changes what a file measures: with autoload off,
            # plugin-provided fixtures are absent and a file can fail to collect.
            "plugin_autoload": os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD") != "1",
            "no_cov_supported": cov_supported,
            "startup_s": startup,
        }

    payload = {"_meta": meta, "files": dict(sorted(files.items())), "failed": failed}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    total = sum(files.values())
    slowest = sorted(files.items(), key=lambda kv: kv[1], reverse=True)[:5]
    print(f"\nwrote {out}: {len(files)} files, {total:.1f}s total, {len(failed)} failed")
    for name, seconds in slowest:
        print(f"  {seconds:7.2f}s {name}")
    if failed:
        print("\nfailed files (excluded from balance by ci_test_shards? no - weights still apply):")
        for name, why in sorted(failed.items())[:10]:
            print(f"  {name}: {why}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
