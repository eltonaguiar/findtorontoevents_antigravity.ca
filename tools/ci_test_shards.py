#!/usr/bin/env python3
"""ci_test_shards.py — deterministic, auditable test-file shards for ci-tests.yml.

Why this exists
---------------
`CI Tests` was one job running all ~10.4k tests in one pytest process (533 s of a
642 s job, measured on PR runs 2026-12-11). It is the repo's single longest gate,
so PR latency is dominated by it.

The obvious fix — `pytest -n auto --dist loadfile` — was tried on 2026-12-09 and
REVERTED: two workers finished in 311 s vs 409 s but SEVEN tests failed that the
serial leg passes, because one test's fixture mutates shared strategy-blocklist
state another file reads (`test_strategy_blocklist_rapid_fire_vsb.py` returned
'commodity-inverse-kill' where it expects 'retired-composite'). The suite assumes
a single process.

Sharding across RUNNERS is not the same experiment. Each shard is a separate
checkout and a separate interpreter, so cross-worker in-process coupling cannot
happen at all. What sharding CAN still disturb is *order within a file family*:
if test A mutates on-disk state that test B (in another file) reads, splitting A
and B apart changes the outcome exactly as xdist did.

So this tool does the least surprising split available:

  * every tracked test file is sorted by path;
  * shards are CONTIGUOUS ranges of that sort order, cut at byte-balanced
    boundaries. Alphabetically adjacent files are usually the same family
    (`test_strategy_blocklist_*`, `test_money_ready_*`), so a contiguous cut
    keeps coupled families on one runner far more often than a round-robin
    deal would;
  * assignment depends only on the file list and sizes — no RNG, no timing
    data, no per-run state — so a given commit always shards the same way;
  * `--verify` proves every file is selected exactly once. A new test file is
    picked up automatically (the list is discovered, never committed), and a
    file can never fall through the gap between shards.

`--print` emits the shard's files space-separated for `pytest`, and exits 2 when
the shard is empty: an empty shard would report green while testing nothing.

Usage
-----
    python3 tools/ci_test_shards.py --shard 1 --of 2 --print
    python3 tools/ci_test_shards.py --of 2 --verify
    python3 tools/ci_test_shards.py --of 2 --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence

# The same roots ci-tests.yml hands to pytest. Keep in sync with the gating run.
DEFAULT_ROOTS: Sequence[str] = (
    "tests",
    "paper_trading/tests",
    "alpha_engine/tests",
    "tools/tests",
)

EXIT_OK, EXIT_USAGE, EXIT_EMPTY = 0, 2, 3


def discover(root: Path, roots: Sequence[str] = DEFAULT_ROOTS) -> List[Path]:
    """Every `test_*.py` under the configured roots, sorted, repo-relative.

    Discovery, not a committed manifest: a new test file must never be able to
    be silently skipped because nobody regenerated a list.
    """
    found: List[Path] = []
    for rel in roots:
        base = root / rel
        if not base.exists():
            continue
        for path in base.rglob("test_*.py"):
            if "__pycache__" in path.parts:
                continue
            found.append(path.relative_to(root))
    return sorted(set(found), key=lambda p: p.as_posix())


def load_weights(path: Path) -> Dict[str, float]:
    """Per-file seconds from `ci/test_durations.json` (built from a real junit run).

    A missing or unparseable file is NOT an error: the split then falls back to
    byte weights, which is worse but still deterministic. Refusing to run because
    a timing snapshot is absent would turn a stale-data problem into a red CI.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    # Two shapes are accepted:
    #   {"tests/test_a.py": 1.2, ...}                       (hand-written)
    #   {"_meta": {...}, "files": {"tests/test_a.py": 1.2}} (tools/measure_test_costs.py)
    # Accepting only the flat form made the measured weights silently unusable:
    # the nested file parsed to an empty dict, `weights_for` fell back to bytes and
    # `--verify` still passed, so the split looked unchanged and nothing complained.
    if isinstance(raw.get("files"), dict):
        raw = raw["files"]
    out: Dict[str, float] = {}
    for key, value in raw.items():
        if isinstance(key, str) and isinstance(value, (int, float)) and value >= 0:
            out[key.replace("\\", "/")] = float(value)
    return out


def weights_for(
    files: Sequence[Path], root: Path, durations: Dict[str, float] | None = None
) -> List[float]:
    """Cost of each file: measured seconds when known, a small byte-derived floor otherwise.

    The floor matters: an untimed file (new test, or one that only ran on the other
    interpreter) must not weigh exactly 0, or a run of them would pile onto one
    shard unnoticed. ~0.5 MB of source is about 0.25 s here, far below any real
    file's runtime, so measurement dominates wherever it exists.
    """
    durations = durations or {}
    out: List[float] = []
    for f in files:
        key = f.as_posix()
        size_floor = max((root / f).stat().st_size, 1) / 2_000_000
        out.append(max(durations.get(key, 0.0), size_floor))
    return out


def split(
    files: Sequence[Path],
    of: int,
    root: Path,
    durations: Dict[str, float] | None = None,
) -> List[List[Path]]:
    """Contiguous, weight-balanced split of the sorted file list.

    The cut points minimise |shard weight - target weight| within the sorted
    order: we walk the list once and cut when the running weight passes the next
    target. Deterministic for a given (files, weights, of).

    Measured runtime is the weight when available: the first run of this split
    was byte-balanced and produced 271 s vs 458 s legs, because bytes do not
    predict a slow test. Duration weights from ci/test_durations.json bring the
    two legs within a few percent of each other.
    """
    if of < 1:
        raise ValueError("--of must be >= 1")
    n = len(files)
    if of > n:
        raise ValueError(f"cannot make {of} non-empty shards from {n} files")

    sizes = weights_for(files, root, durations)
    prefix = [0.0]
    for w in sizes:
        prefix.append(prefix[-1] + w)
    target = prefix[-1] / of

    # Exact contiguous partition, minimising the sum of squared segment-weight deviations
    # from `target`, with every segment non-empty.
    #
    # A greedy "cut when the running weight passes the target" walk is NOT enough: when one
    # file dominates the total (a 300 s test beside two tiny ones) the walk reaches the
    # target only after placing it, leaving the last shard empty. The empty shard then tests
    # nothing and reports green — the exact failure this tool exists to prevent. The DP
    # constrains the cut indices to 1 <= i1 < i2 < ... < n, so an empty shard is impossible
    # by construction rather than by a later check.
    inf = float("inf")
    dp = [[inf] * (n + 1) for _ in range(of + 1)]
    back = [[0] * (n + 1) for _ in range(of + 1)]
    dp[0][0] = 0.0
    for s in range(1, of + 1):
        # j is the end index (exclusive) of shard s; leave at least one file per
        # remaining shard, and take at least one for this shard.
        for j in range(s, n - (of - s) + 1):
            best, best_i = inf, -1
            for i in range(s - 1, j):
                if dp[s - 1][i] == inf:
                    continue
                seg = prefix[j] - prefix[i]
                cost = dp[s - 1][i] + (seg - target) ** 2
                if cost < best:  # strict: smallest i wins ties, so the split is deterministic
                    best, best_i = cost, i
            dp[s][j], back[s][j] = best, best_i

    cuts: List[int] = [n]
    for s in range(of, 0, -1):
        cuts.append(back[s][cuts[-1]])
    cuts.reverse()  # [0, i1, i2, ..., n]

    shards: List[List[Path]] = []
    for s in range(of):
        shards.append(list(files[cuts[s]:cuts[s + 1]]))
    return shards


def verify(files: Sequence[Path], shards: Sequence[Sequence[Path]]) -> List[str]:
    """Problems with a shard assignment. Empty list means every file is covered once."""
    problems: List[str] = []
    counts: Dict[str, int] = {}
    for shard in shards:
        for f in shard:
            counts[f.as_posix()] = counts.get(f.as_posix(), 0) + 1
    missing = [f.as_posix() for f in files if counts.get(f.as_posix(), 0) == 0]
    duplicated = sorted(k for k, v in counts.items() if v > 1)
    unknown = sorted(k for k in counts if k not in {f.as_posix() for f in files})
    if missing:
        problems.append(f"{len(missing)} test file(s) in no shard: {', '.join(missing[:10])}")
    if duplicated:
        problems.append(f"{len(duplicated)} test file(s) in more than one shard: {', '.join(duplicated[:10])}")
    if unknown:
        problems.append(f"{len(unknown)} shard entr(ies) not in the discovered list: {', '.join(unknown[:10])}")
    for i, shard in enumerate(shards, start=1):
        if not shard:
            problems.append(f"shard {i} is empty (it would report green while testing nothing)")
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root (default: .)")
    ap.add_argument(
        "--weights",
        default=None,
        help="per-file seconds JSON, opt-in (junit time excludes import cost; see docstring)",
    )
    ap.add_argument("--no-weights", action="store_true", help="ignore duration weights (byte balance)")
    ap.add_argument(
        "--require-weights",
        action="store_true",
        help="fail when --weights yielded no usable entries (the weights file and this tool disagree)",
    )
    ap.add_argument("--of", type=int, default=2, help="total number of shards (default: 2)")
    ap.add_argument("--shard", type=int, help="1-based shard number to emit")
    ap.add_argument("--print", dest="do_print", action="store_true", help="print the shard's files")
    ap.add_argument("--verify", action="store_true", help="prove every file lands in exactly one shard")
    ap.add_argument("--json", action="store_true", help="print the whole assignment as JSON")
    args = ap.parse_args(argv)
    # Usage validation happens BEFORE any filesystem work: a bad --shard is a caller
    # mistake, and reporting it as a partition error would send the reader looking at
    # the wrong thing.
    if args.of < 1:
        ap.error("--of must be >= 1")
    if args.shard is not None and not 1 <= args.shard <= args.of:
        ap.error(f"--shard must be between 1 and {args.of}")
    if args.shard is None and not (args.verify or args.json):
        ap.error("one of --shard or --verify/--json is required")

    root = Path(args.root).resolve()
    files = discover(root)
    if not files:
        print(f"::error title=ci-shards::no test_*.py found under {list(DEFAULT_ROOTS)}", file=sys.stderr)
        return EXIT_USAGE
    durations: Dict[str, float] = {}
    if args.weights and not args.no_weights:
        # Opt-in only. An auto-detected weights file made a miscalibrated model the
        # default: junit `time` excludes module import/collection cost, so on the
        # 2026-12-11 run a shard estimated at 230 s actually took 568 s. Byte balance is
        # the honest default until per-file WALL time is instrumented.
        weights_path = Path(args.weights)
        if not weights_path.is_absolute():
            weights_path = root / weights_path
        durations = load_weights(weights_path)
        if not durations:
            message = (
                f"--weights {args.weights} yielded no usable per-file entries "
                f"({len(files)} test files discovered); the split would silently fall back to bytes"
            )
            if args.require_weights:
                print(f"::error title=ci-shards::{message}", file=sys.stderr)
                return EXIT_USAGE
            print(f"::warning title=ci-shards::{message}", file=sys.stderr)
    elif args.require_weights:
        print("::error title=ci-shards::--require-weights needs --weights <file>", file=sys.stderr)
        return EXIT_USAGE
    shards = split(files, args.of, root, durations)

    if args.verify or args.json:
        problems = verify(files, shards)
        weights = weights_for(files, root, durations)
        per_file = {f.as_posix(): w for f, w in zip(files, weights)}
        payload = {
            "of": args.of,
            "files": len(files),
            "weights": "measured" if durations else "bytes",
            "shards": [
                {"shard": i, "files": len(s),
                 "bytes": sum((root / f).stat().st_size for f in s),
                 "seconds": round(sum(per_file[f.as_posix()] for f in s), 2),
                 "names": [f.as_posix() for f in s]}
                for i, s in enumerate(shards, start=1)
            ],
            "problems": problems,
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            for entry in payload["shards"]:
                print(
                    f"shard {entry['shard']}/{args.of}: {entry['files']} files, "
                    f"{entry['bytes']} bytes, ~{entry['seconds']}s"
                )
            for p in problems:
                print(f"::error title=ci-shards::{p}", file=sys.stderr)
        if problems:
            return EXIT_USAGE
        if not args.shard:
            return EXIT_OK

    chosen = shards[args.shard - 1]
    if not chosen:
        print(f"::error title=ci-shards::shard {args.shard}/{args.of} is empty", file=sys.stderr)
        return EXIT_EMPTY
    if args.do_print:
        print(" ".join(f.as_posix() for f in chosen))
    else:
        print(f"shard {args.shard}/{args.of}: {len(chosen)} files")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
