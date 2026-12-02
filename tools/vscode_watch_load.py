#!/usr/bin/env python3
"""Measure the file-watcher / search load of a VS Code workspace.

VS Code watches every directory it is not told to ignore, and searches every
file its exclude patterns do not cover. On Linux each watched directory costs
one inotify watch, and that budget is per-user (``fs.inotify.max_user_watches``,
default ~65k here) and shared with every other process. A repo full of
generated directories therefore exhausts the budget silently: the editor stops
seeing changes and prints "Unable to watch for file changes".

This tool applies the workspace's ``files.watcherExclude`` /
``search.exclude`` / ``files.exclude`` globs to the real tree and reports what
remains in scope, so a settings edit can be judged before/after instead of by
feel.

Usage:
    python3 tools/vscode_watch_load.py                 # human summary
    python3 tools/vscode_watch_load.py --json          # machine readable
    python3 tools/vscode_watch_load.py --scope search  # ripgrep scope
    python3 tools/vscode_watch_load.py --settings /tmp/base.json
    python3 tools/vscode_watch_load.py --root . --scope explorer
    python3 tools/vscode_watch_load.py --dir-budget-pct 1 --fail-on-budget

Scopes:
    watch      files.watcherExclude          (inotify directory watches)
    search     search.exclude + files.exclude (Ctrl+Shift+F / ripgrep)
    explorer   files.exclude                 (tree view + Quick Open)

Budget:
    The ``watch`` scope also attributes every in-scope directory to its
    top-level directory and flags each one that crosses ``--dir-budget-pct``
    percent of ``fs.inotify.max_user_watches`` (default 1%). A single tree
    that large is what silently starves the rest of the editor.

Exit codes: 0 measured, 2 settings file missing/unreadable/invalid,
            3 a directory crosses the inotify budget (only with --fail-on-budget).
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys

DEFAULT_SETTINGS = os.path.join(".vscode", "settings.json")
SCOPES = ("watch", "search", "explorer")


def glob_to_regex(pattern: str) -> str:
    """Translate a VS Code glob (``*``, ``**``, ``?``) into an anchored regex."""
    out = []
    i, n = 0, len(pattern)
    while i < n:
        if pattern.startswith("**", i):
            while i < n and pattern[i] == "*":
                i += 1
            if i < n and pattern[i] == "/":
                i += 1
                out.append("(?:.*/)?")
            else:
                out.append(".*")
            continue
        ch = pattern[i]
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(ch))
        i += 1
    return "^" + "".join(out) + "$"


class PathMatcher:
    """Match workspace-relative paths against a list of VS Code globs."""

    def __init__(self, patterns):
        self.patterns = [p for p in patterns if p]
        self.regexes = [re.compile(glob_to_regex(p)) for p in self.patterns]

    def matches(self, relpath: str) -> bool:
        if not relpath:
            return False
        candidates = (relpath, relpath + "/")
        return any(rx.match(c) for rx in self.regexes for c in candidates)


def _strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments and trailing commas from a JSONC string."""
    out = []
    i, n = 0, len(text)
    in_string = False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        out.append(ch)
        i += 1
    cleaned = "".join(out)
    # Drop trailing commas before } or ].
    return re.sub(r",(\s*[}\]])", r"\1", cleaned)


def load_settings(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.loads(_strip_jsonc(fh.read()))


def _enabled_keys(settings: dict, key: str):
    value = settings.get(key) or {}
    if isinstance(value, dict):
        return [pattern for pattern, active in value.items() if active]
    return []


def _scope_patterns(settings: dict, scope: str):
    if scope not in SCOPES:
        raise ValueError("unknown scope: %r (choose from %s)" % (scope, ", ".join(SCOPES)))
    if scope == "watch":
        return _enabled_keys(settings, "files.watcherExclude")
    if scope == "explorer":
        return _enabled_keys(settings, "files.exclude")
    return _enabled_keys(settings, "search.exclude") + _enabled_keys(settings, "files.exclude")


def _max_user_watches():
    try:
        with open("/proc/sys/fs/inotify/max_user_watches", "r", encoding="ascii") as fh:
            return int(fh.read().strip())
    except (OSError, ValueError):
        return None


def measure(root: str, settings: dict, scope: str = "watch",
            dir_budget_pct: float = 1.0) -> dict:
    """Count directories/files left in scope for one VS Code subsystem.

    Also attributes every in-scope directory to its top-level directory, so a
    single subtree that eats the inotify budget can be named instead of showing
    up as a healthy-looking total.
    """
    root = os.path.abspath(root)
    matcher = PathMatcher(_scope_patterns(settings, scope))
    filter_files = scope in ("search", "explorer")

    dirs = 1  # the workspace root itself is watched
    files = 0
    py_files = 0
    total_bytes = 0
    pruned_dirs = 0
    top_dirs = collections.Counter()
    top_dirs["."] = 1  # the workspace root watch itself

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel = os.path.relpath(dirpath, root)
        rel = "" if rel == "." else rel.replace(os.sep, "/")
        kept = []
        for name in dirnames:
            child = name if not rel else rel + "/" + name
            if matcher.matches(child):
                pruned_dirs += 1
                continue
            kept.append(name)
        dirnames[:] = kept
        dirs += len(kept)
        for name in kept:
            child = name if not rel else rel + "/" + name
            top_dirs[child.split("/", 1)[0]] += 1

        for name in filenames:
            child = name if not rel else rel + "/" + name
            if filter_files and matcher.matches(child):
                continue
            files += 1
            if name.endswith(".py"):
                py_files += 1
            try:
                total_bytes += os.path.getsize(os.path.join(dirpath, name))
            except OSError:
                pass

    budget = _max_user_watches() if scope == "watch" else None
    flagged = []
    dir_budget = None
    if budget and dir_budget_pct and dir_budget_pct > 0:
        dir_budget = budget * dir_budget_pct / 100.0
        for name, count in sorted(top_dirs.items(), key=lambda kv: -kv[1]):
            if count > dir_budget:
                flagged.append({
                    "dir": name,
                    "dirs": count,
                    "pct_of_budget": round(100.0 * count / budget, 2),
                })
    return {
        "root": root,
        "scope": scope,
        "patterns": _scope_patterns(settings, scope),
        "dirs": dirs,
        "files": files,
        "py_files": py_files,
        "bytes": total_bytes,
        "pruned_dirs": pruned_dirs,
        "inotify_max_user_watches": budget,
        "inotify_headroom": (budget - dirs) if budget is not None else None,
        "per_top_dirs": dict(top_dirs.most_common()),
        "dir_budget_pct": dir_budget_pct,
        "dir_budget_watches": dir_budget,
        "over_budget_dirs": flagged,
    }


def _human(result: dict) -> str:
    lines = [
        "scope={scope}  root={root}".format(**result),
        "  dirs (inotify watches) : {dirs:,}".format(**result),
        "  files                  : {files:,}".format(**result),
        "  python files           : {py_files:,}".format(**result),
        "  bytes                  : {:.1f} MB".format(result["bytes"] / (1024 * 1024)),
        "  pruned directories     : {pruned_dirs:,}".format(**result),
        "  exclude patterns       : {:,}".format(len(result["patterns"])),
    ]
    if result["inotify_max_user_watches"]:
        lines.append(
            "  inotify budget         : {:,} (headroom {:+,})".format(
                result["inotify_max_user_watches"], result["inotify_headroom"]
            )
        )
        if result["inotify_headroom"] < 0:
            lines.append("  WARNING: watch demand exceeds the per-user inotify budget.")

        top = result.get("per_top_dirs") or {}
        if top:
            lines.append("  largest top-level trees:")
            for name, count in list(top.items())[:5]:
                lines.append("      {:<40s} {:>8,}".format(name, count))
        flagged = result.get("over_budget_dirs") or []
        for item in flagged:
            lines.append(
                "  BUDGET FLAG: {dir} holds {dirs:,} in-scope director{plural}, "
                "{pct_of_budget:.2f}% of the {budget:,}-watch budget (flag at {pct:g}%).".format(
                    plural="y" if item["dirs"] == 1 else "ies",
                    budget=result["inotify_max_user_watches"],
                    pct=result["dir_budget_pct"],
                    **item
                )
            )
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=".", help="workspace root (default: .)")
    parser.add_argument("--settings", default=DEFAULT_SETTINGS, help="path to settings.json (default: .vscode/settings.json)")
    parser.add_argument("--scope", default="watch", choices=SCOPES, help="which exclude set to apply")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a summary")
    parser.add_argument("--dir-budget-pct", type=float, default=1.0,
                        help="flag a top-level directory holding more than this percent of "
                             "the inotify budget (default: 1)")
    parser.add_argument("--fail-on-budget", action="store_true",
                        help="exit 3 when any top-level directory crosses the budget")
    args = parser.parse_args(argv)

    if not os.path.exists(args.settings):
        print("settings file not found: %s" % args.settings, file=sys.stderr)
        return 2
    try:
        settings = load_settings(args.settings)
    except (OSError, ValueError) as exc:
        print("cannot read settings %s: %s" % (args.settings, exc), file=sys.stderr)
        return 2
    if not os.path.isdir(args.root):
        print("workspace root not found: %s" % args.root, file=sys.stderr)
        return 2

    result = measure(args.root, settings, args.scope, args.dir_budget_pct)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(_human(result))
    if args.fail_on_budget and result.get("over_budget_dirs"):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
