# -*- coding: utf-8 -*-
"""Guards the upload lists in `.github/workflows/deploy-fc-api-hotfix.yml`.

Two independent PRs (#2685, #2697) added the same `/fc/api/` dependency closure to
the same three lists within the hour. Both were correct alone; merged, the workflow
uploaded 15 files twice per host. A duplicate `(local, remote)` tuple is never
intended — the lists exist so one pass reaches every target exactly once — so the
first test fails on any repeat.

The second test pins the reason the closure exists at all: `/fc/api/save_creators.php`
includes `sync_log.php` beside it, and the coalescing fold only takes effect if the
*folded* `sync_log.php` is the copy that include loads. Dropping the tuple silently
restores the ~175 KB-per-save changelog growth.

Stdlib only, no network: the workflow is read as text and the tuples are parsed.
"""

import re
import unittest
from collections import defaultdict
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "deploy-fc-api-hotfix.yml"
TUPLE = re.compile(r'^\s*\("([^"]+)", "([^"]+)"\),\s*$')

# remote path -> list block it belongs to; every one must carry sync_log.php
FC_API_TARGETS = (
    "findtorontoevents.ca/fc/api/sync_log.php",
    "tdotevent.ca/fc/api/sync_log.php",
    "fc/api/sync_log.php",              # GoDaddy docroot-relative
)


def _tuples():
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    return [(m.group(1), m.group(2), i) for i, line in enumerate(lines, 1)
            for m in [TUPLE.match(line)] if m]


class UniqueUploadTests(unittest.TestCase):
    def test_workflow_exists(self):
        self.assertTrue(WORKFLOW.is_file(), "deploy-fc-api-hotfix.yml moved; update this guard")

    def test_no_duplicate_local_remote_pair(self):
        seen = defaultdict(list)
        for local, remote, line in _tuples():
            seen[(local, remote)].append(line)
        dupes = {pair: where for pair, where in seen.items() if len(where) > 1}
        self.assertEqual(
            dupes, {},
            "each (local, remote) tuple must appear once; duplicates mean the same file "
            "is uploaded twice per run: %r" % (dupes,))

    def test_no_duplicate_remote_target(self):
        # A second entry for one remote path is only defensible when it uploads a
        # DIFFERENT local file (that is an intentional "ship A instead of B" and does
        # not exist today). Two locals for one remote is an upload-order coin flip.
        holders = defaultdict(set)
        for local, remote, _ in _tuples():
            holders[remote].add(local)
        clashes = {remote: sorted(locals_) for remote, locals_ in holders.items()
                   if len(locals_) > 1}
        self.assertEqual(clashes, {}, "one remote path, several local sources: %r" % (clashes,))


class FoldIsDeployedTests(unittest.TestCase):
    def test_sync_log_reaches_every_fc_api_target(self):
        remotes = {remote for _, remote, _ in _tuples()}
        missing = [t for t in FC_API_TARGETS if t not in remotes]
        self.assertEqual(
            missing, [],
            "sync_log.php must be uploaded to each /fc/api/ target, or that host's "
            "save path loads an unfolded copy and appends a full row per save")

    def test_save_creators_reaches_every_fc_api_target(self):
        # The endpoint that includes sync_log.php must land with it, or the deployed
        # sync_log.php is never loaded by the save path at all.
        remotes = {remote for _, remote, _ in _tuples()}
        missing = [t.replace("sync_log.php", "save_creators.php")
                   for t in FC_API_TARGETS
                   if t.replace("sync_log.php", "save_creators.php") not in remotes]
        self.assertEqual(missing, [], "save_creators.php missing beside sync_log.php")


if __name__ == "__main__":
    unittest.main()
