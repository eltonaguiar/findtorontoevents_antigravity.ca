"""Branch large-blob duplicate guard - API walk, no clone, sizes come with the tree.

Why this replaces the old scan
------------------------------
The old job used a blobless (`--filter=blob:none`) clone and then `git ls-tree -r -l` per
branch. `-l` needs each blob's SIZE, and in a blobless clone every missing size is a
promisor fetch. Measured on the 8 newest branches: **424,514 blob-size lookups per run**,
which is where 185 minutes went. It was never "walking branches slowly"; it was fetching
object headers one batch at a time.

The Git tree API returns `size` for every entry in one response per branch, with no object
download at all. One call per branch instead of ~48k object lookups per branch.

It also fixes the premise
--------------------------
97% of distinct blobs (48,024 of 49,439) appear on >=3 branches, because branches are forks
of main. "Same blob on 3+ branches" therefore matches almost every file and means nothing.
What matters is *wasted bytes* - size x (n_branches - 1) - and whether the blob is already
part of main's tree, which is normal content rather than duplication.

At the current 20 MB threshold there are ZERO qualifying blobs on main and on the 8 newest
branches, so the honest output of this guard is "nothing to report" - cheaply.

Usage
  python tools/branch_large_blob_guard.py --repo OWNER/REPO --token "$GITHUB_TOKEN"
  python tools/branch_large_blob_guard.py --repo OWNER/REPO --local /path/to/clone   # no API
Options: --min-size-mb 20  --min-branch-copies 3  --max-branches 100  --json-out FILE
Exit: 0 clean, 1 findings (with --fail-on-findings), 2 evaluation error.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"


# --- data sources -------------------------------------------------------------

RETRY_STATUS = {403, 429, 500, 502, 503, 504}

# A primary rate-limit window resets within the hour, so a wait up to this cap is worth
# taking inside a 180-minute job; anything longer is reported instead of silently slept.
MAX_RESET_WAIT = 900.0


def rate_limit_wait(headers, backoff: float, now: float | None = None) -> float:
    """Seconds to wait before retrying a rate-limited request.

    Retry-After wins when present. Otherwise, when the PRIMARY limit is exhausted
    (x-ratelimit-remaining: 0), the reset time is the only useful answer: exponential
    backoff caps at 120s, so it cannot outlast an hourly window and the old code burned
    all 5 attempts in ~2.5 minutes and failed the run (2026-12-27 run 52069163562).
    A reset further away than MAX_RESET_WAIT raises instead of sleeping for an hour.
    """
    ra = (headers.get("Retry-After") or "").strip()
    if ra.replace(".", "", 1).isdigit():
        return float(ra)
    remaining = (headers.get("x-ratelimit-remaining") or "").strip()
    reset = (headers.get("x-ratelimit-reset") or "").strip()
    if remaining == "0" and reset.isdigit():
        wait = max(0.0, int(reset) - (time.time() if now is None else now)) + 5.0
        if wait > MAX_RESET_WAIT:
            raise RuntimeError(
                f"primary API rate limit resets in {wait / 60:.0f} min "
                f"(more than the {MAX_RESET_WAIT / 60:.0f} min this job will wait)")
        return wait
    return backoff


def api_get(url: str, token: str, attempts: int = 5) -> dict:
    """GET with backoff, and with the failure reason PRINTED rather than swallowed.

    A 403 from api.github.com is normally the secondary rate limit, not a permission problem:
    this repo runs ~443 workflows and many of them share the same token from the same runner
    IPs. Observed 2026-12-22 (run 50966307680): the scan died on its very FIRST call with a
    bare "ERROR: HTTP Error 403: Forbidden", which is indistinguishable from a real permission
    error because urllib's HTTPError body was never read. So: retry the transient statuses with
    exponential backoff, honour Retry-After, and always surface the response body.
    """
    delay = 8.0
    for i in range(attempts):
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "gha-branch-large-blob-guard",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", "replace")[:400]
            except Exception:  # noqa: BLE001
                body = "<unreadable body>"
            short = url.split("?")[0]
            if e.code in RETRY_STATUS and i < attempts - 1:
                try:
                    wait = rate_limit_wait(e.headers, delay)
                except RuntimeError as limit_err:
                    raise RuntimeError(
                        f"API HTTP {e.code} for {short}: {limit_err}: {body[:200]}") from None
                print(f"  api_get HTTP {e.code} on {short} - retry {i + 1}/{attempts - 1} "
                      f"in {wait:.0f}s body={body[:160]!r}", file=sys.stderr)
                time.sleep(wait)
                delay = min(delay * 2, 120.0)
                continue
            raise RuntimeError(f"API HTTP {e.code} for {short}: {body[:300]}") from None
        except urllib.error.URLError as e:
            if i < attempts - 1:
                print(f"  api_get transport error on {url.split('?')[0]} - "
                      f"retry {i + 1}/{attempts - 1} in {delay:.0f}s: {e}", file=sys.stderr)
                time.sleep(delay)
                delay = min(delay * 2, 120.0)
                continue
            raise RuntimeError(f"API transport error for {url.split('?')[0]}: {e}") from None
    raise RuntimeError(f"API failed after {attempts} attempts: {url.split('?')[0]}")


def list_branches(repo: str, token: str | None) -> list[tuple[str, str]]:
    """[(branch, sha)] - git ls-remote needs no API quota."""
    if token:
        out = subprocess.run(["git", "ls-remote", "--heads",
                              f"https://x-access-token:{token}@github.com/{repo}.git"],
                             capture_output=True, text=True, timeout=120)
    else:
        out = subprocess.run(["git", "ls-remote", "--heads", f"https://github.com/{repo}.git"],
                             capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(f"ls-remote failed: {out.stderr.strip()[:200]}")
    pairs = []
    for line in out.stdout.splitlines():
        sha, ref = line.split("\t", 1)
        pairs.append((ref.replace("refs/heads/", ""), sha))
    return pairs


def tree_entries_api(repo: str, sha: str, token: str) -> tuple[list[dict], bool]:
    d = api_get(f"{API}/repos/{repo}/git/trees/{sha}?recursive=1", token)
    tree = d.get("tree", [])
    if not d.get("truncated"):
        return tree, False
    # The recursive listing is capped (~7 MB / 100k entries) on a 53k-file repo. Walk one
    # level down and recurse into each subtree instead - a handful of extra calls, and the
    # result is complete rather than silently partial.
    root = api_get(f"{API}/repos/{repo}/git/trees/{sha}", token).get("tree", [])
    blobs = [e for e in root if e.get("type") == "blob"]
    for sub in [e for e in root if e.get("type") == "tree"]:
        try:
            sub_blobs, _ = tree_entries_api(repo, sub["sha"], token)
            blobs.extend(sub_blobs)
        except urllib.error.HTTPError:
            continue
    return blobs, False


def tree_entries_local(clone: str, ref: str) -> tuple[list[dict], bool]:
    out = subprocess.run(["git", "-C", clone, "ls-tree", "-r", "-l", ref],
                         capture_output=True, text=True, timeout=600)
    entries = []
    for line in out.stdout.splitlines():
        meta, path = line.split("\t", 1)
        parts = meta.split()
        if len(parts) >= 4 and parts[1] == "blob":
            try:
                size = int(parts[3])
            except ValueError:
                continue
            entries.append({"type": "blob", "sha": parts[2], "size": size, "path": path})
    return entries, False


# --- scan ---------------------------------------------------------------------

def scan(entries_by_branch: dict[str, list[dict]], main_shas: set[str],
         min_bytes: int, min_copies: int) -> dict:
    size_by_blob: dict[str, int] = {}
    branches_by_blob: dict[str, set[str]] = collections.defaultdict(set)
    paths_by_blob: dict[str, set[str]] = collections.defaultdict(set)

    for branch, entries in entries_by_branch.items():
        for e in entries:
            if e.get("type") != "blob":
                continue
            size = e.get("size") or 0
            if size < min_bytes:
                continue
            sha = e["sha"]
            size_by_blob[sha] = size
            branches_by_blob[sha].add(branch)
            if len(paths_by_blob[sha]) < 3:
                paths_by_blob[sha].add(e.get("path", "?"))

    findings, expected = [], []
    for sha, branches in branches_by_blob.items():
        if len(branches) < min_copies:
            continue
        size = size_by_blob[sha]
        row = {
            "blob": sha,
            "size_mb": round(size / (1024 * 1024), 2),
            "branch_count": len(branches),
            "wasted_bytes": size * (len(branches) - 1),
            "branches": sorted(branches)[:10],
            "sample_paths": sorted(paths_by_blob[sha]),
            "on_main": sha in main_shas,
        }
        (expected if row["on_main"] else findings).append(row)

    for r in findings + expected:
        r["wasted_mb"] = round(r["wasted_bytes"] / (1024 * 1024), 1)
    findings.sort(key=lambda r: -r["wasted_bytes"])
    expected.sort(key=lambda r: -r["wasted_bytes"])
    return {"findings": findings, "on_main_only": expected,
            "scanned_branches": len(entries_by_branch)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"))
    ap.add_argument("--local", help="path to a full clone; skips the API entirely")
    ap.add_argument("--order-from", metavar="DIR",
                    help="a clone containing refs/remotes/origin (e.g. after "
                         "'git fetch --filter=tree:0 --depth=1 origin +refs/heads/*:refs/remotes/origin/*'); "
                         "branches are ordered newest-first from it, trees still come from the API")
    ap.add_argument("--min-size-mb", type=float, default=20.0)
    ap.add_argument("--min-branch-copies", type=int, default=3)
    ap.add_argument("--max-branches", type=int, default=100)
    ap.add_argument("--json-out", default="branch_large_blob_findings.json")
    ap.add_argument("--fail-on-findings", action="store_true")
    a = ap.parse_args()

    min_bytes = int(a.min_size_mb * 1024 * 1024)
    try:
        if a.local:
            branches = [("main", "origin/main")]
            out = subprocess.run(["git", "-C", a.local, "for-each-ref",
                                  "--format=%(refname:short)", "refs/remotes/origin"],
                                 capture_output=True, text=True, timeout=120)
            names = [n for n in out.stdout.split() if n and n != "origin/HEAD"]
            names = [n for n in names if n != "origin/main"][:a.max_branches]
            branches += [(n.replace("origin/", ""), n) for n in names]
            entries_by_branch, truncated = {}, []
            for name, ref in branches:
                e, tr = tree_entries_local(a.local, ref)
                entries_by_branch[name] = e
                if tr:
                    truncated.append(name)
            main_shas = {e["sha"] for e in entries_by_branch.get("main", [])}
            entries_by_branch.pop("main", None)
        else:
            if not a.token:
                print("ERROR: --token or GITHUB_TOKEN is required for API mode", file=sys.stderr)
                return 2
            if a.order_from:
                # commits only were fetched (--filter=tree:0), so ordering is free
                out = subprocess.run(["git", "-C", a.order_from, "for-each-ref",
                                      "--sort=-committerdate",
                                      "--format=%(refname:short) %(objectname)",
                                      "refs/remotes/origin"],
                                     capture_output=True, text=True, timeout=120)
                pairs = []
                for line in out.stdout.splitlines():
                    name, sha = line.split()
                    if name.endswith("/HEAD"):
                        continue
                    pairs.append((name.replace("origin/", ""), sha))
            else:
                pairs = list_branches(a.repo, a.token)
            main_sha = dict(pairs).get("main")
            main_entries, _ = tree_entries_api(a.repo, main_sha, a.token) if main_sha else ([], False)
            main_shas = {e["sha"] for e in main_entries if e.get("type") == "blob"}
            others = [(n, s) for n, s in pairs if n != "main"][:a.max_branches]
            entries_by_branch, truncated = {}, []
            for name, sha in others:
                e, tr = tree_entries_api(a.repo, sha, a.token)
                entries_by_branch[name] = e
                if tr:
                    truncated.append(name)
    except (RuntimeError, urllib.error.HTTPError, urllib.error.URLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    res = scan(entries_by_branch, main_shas, min_bytes, a.min_branch_copies)
    res.update({"min_size_mb": a.min_size_mb, "min_branch_copies": a.min_branch_copies,
                "truncated_trees": truncated, "mode": "local" if a.local else "api"})
    with open(a.json_out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)

    print(f"scanned {res['scanned_branches']} branches, {a.min_size_mb} MB threshold")
    print(f"findings (not on main): {len(res['findings'])}")
    print(f"large blobs already on main (not a finding): {len(res['on_main_only'])}")
    if res["truncated_trees"]:
        print(f"WARNING: {len(res['truncated_trees'])} tree(s) truncated by the API; "
              f"scan is partial for: {', '.join(res['truncated_trees'][:5])}")
    for r in res["findings"][:10]:
        print(f"  {r['size_mb']} MB x {r['branch_count']} branches = {r['wasted_mb']} MB wasted  "
              f"{r['blob'][:12]}  {', '.join(r['sample_paths'])}")

    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("## Branch large-blob duplicate guard\n\n")
            fh.write(f"- branches scanned: {res['scanned_branches']} (of up to {a.max_branches})\n")
            fh.write(f"- threshold: {a.min_size_mb} MB on >= {a.min_branch_copies} branches\n")
            fh.write(f"- findings: **{len(res['findings'])}**\n")
            if res["on_main_only"]:
                fh.write(f"- large blobs already on main (normal content): {len(res['on_main_only'])}\n")
            for r in res["findings"][:20]:
                fh.write(f"  - `{r['blob'][:12]}` {r['size_mb']} MB x {r['branch_count']} = "
                         f"{r['wasted_mb']} MB wasted\n")

    if a.fail_on_findings and res["findings"]:
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        # Exit 2 is the documented "evaluation error" code. A traceback buries the one line
        # that matters (the API status and body), which is exactly what made the 2026-12-22
        # 403 undiagnosable from the log.
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2) from None
