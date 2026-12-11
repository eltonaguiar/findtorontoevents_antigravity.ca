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


def split(files: Sequence[Path], of: int, root: Path) -> List[List[Path]]:
    """Contiguous, byte-balanced split of the sorted file list.

    The cut points minimise |shard weight - target weight| within the sorted
    order: we walk the list once and cut when the running weight passes the next
    target. Deterministic for a given (files, sizes, of).
    """
    if of < 1:
        raise ValueError("--of must be >= 1")
    sizes = [max((root / f).stat().st_size, 1) for f in files]
    total = sum(sizes)
    shards: List[List[Path]] = [[] for _ in range(of)]
    running = 0
    idx = 0
    for i, (f, size) in enumerate(zip(files, sizes)):
        # Cut before adding f when we have already passed this shard's target and
        # the remaining files can still fill the remaining shards (>=1 each).
        while idx < of - 1 and running >= total * (idx + 1) / of and (len(files) - i) >= (of - idx - 1):
            idx += 1
        shards[idx].append(f)
        running += size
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
    ap.add_argument("--of", type=int, default=2, help="total number of shards (default: 2)")
    ap.add_argument("--shard", type=int, help="1-based shard number to emit")
    ap.add_argument("--print", dest="do_print", action="store_true", help="print the shard's files")
    ap.add_argument("--verify", action="store_true", help="prove every file lands in exactly one shard")
    ap.add_argument("--json", action="store_true", help="print the whole assignment as JSON")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    files = discover(root)
    if not files:
        print(f"::error title=ci-shards::no test_*.py found under {list(DEFAULT_ROOTS)}", file=sys.stderr)
        return EXIT_USAGE
    shards = split(files, args.of, root)

    if args.verify or args.json:
        problems = verify(files, shards)
        payload = {
            "of": args.of,
            "files": len(files),
            "shards": [
                {"shard": i, "files": len(s), "bytes": sum((root / f).stat().st_size for f in s),
                 "names": [f.as_posix() for f in s]}
                for i, s in enumerate(shards, start=1)
            ],
            "problems": problems,
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            for entry in payload["shards"]:
                print(f"shard {entry['shard']}/{args.of}: {entry['files']} files, {entry['bytes']} bytes")
            for p in problems:
                print(f"::error title=ci-shards::{p}", file=sys.stderr)
        if problems:
            return EXIT_USAGE
        if not args.shard:
            return EXIT_OK

    if args.shard is None:
        ap.error("one of --shard or --verify/--json is required")
    if not 1 <= args.shard <= args.of:
        ap.error(f"--shard must be between 1 and {args.of}")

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
