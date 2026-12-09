"""No workflow may pin a tracked action below its fleet-wide major version.

Every job in this repo runs on a GitHub runner whose Node runtime is tied to
the action major. `actions/checkout@v4` and `actions/setup-python@v5` both run
on the deprecated Node 20 runtime and emit a warning on every job; the fleet
moved to v6 (measured 2026-12-07: 428 checkout@v6 / 377 setup-python@v6).
A stale pin in one workflow is invisible until that workflow happens to run,
so the drift is cheap to reintroduce and expensive to notice. This test is the
ratchet: it reads every workflow file and fails on any pin below the floor.

Only actions that actually publish a v6 major are held to it. `actions/cache@v5`
and `actions/deploy-pages@v4` are current on their own version lines, so a
blanket "everything must say v6" check would be wrong and would have to be
deleted the first time it fired. Extend MIN_MAJOR when an action moves up.

Unpinned `uses:` entries (a branch name, a `docker://` image, a local `./` path)
and SHA-pinned third-party actions are out of scope: a SHA cannot be compared
to a major number, and third-party majors are not ours to enforce.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

# action slug -> lowest acceptable major version.
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# Every action used anywhere under .github/workflows must appear here; a slug
# that is absent is not guarded at all (see test_every_action_in_use_declares_a_floor).
MIN_MAJOR: dict[str, int] = {
    "actions/cache": 6,               # 11 uses  (raised 2026-12-08: #1599 moved the fleet to v6)
    "actions/checkout": 7,            # 434 uses
    "actions/deploy-pages": 5,        # 2 uses
    "actions/download-artifact": 8,   # 7 uses
    "actions/github-script": 9,       # 6 uses  (raised 2026-12-08: #1598 moved the fleet to v9)
    "actions/setup-node": 7,          # 8 uses
    "actions/setup-python": 7,        # 379 uses
    "actions/upload-artifact": 6,     # 63 uses
    "actions/upload-pages-artifact": 5,  # 1 use
<<<<<<< HEAD
=======
MIN_MAJOR: dict[str, int] = {
    "actions/checkout": 6,
    "actions/setup-python": 6,
    "actions/upload-artifact": 6,
    "actions/download-artifact": 6,
    "actions/setup-node": 6,
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
}

# `- uses: actions/checkout@v4`, `uses: "actions/checkout@v4"`, tabs/newlines.
USES_RE = re.compile(
    r"""^\s*(?:-\s*)?uses:\s*["']?(?P<slug>[\w.-]+/[\w.-]+?)@v(?P<major>\d+)[\w.]*["']?\s*$"""
)


def parse_pins(text: str) -> list[tuple[str, int, int]]:
    """Return [(slug, major, lineno)] for every `uses: owner/action@vN` line."""
    pins: list[tuple[str, int, int]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        m = USES_RE.match(line)
        if m:
            pins.append((m.group("slug"), int(m.group("major")), lineno))
    return pins


def violations(text: str) -> list[tuple[str, int, int]]:
    """Pins in `text` that sit below their floor, as [(slug, major, lineno)]."""
    return [
        (slug, major, lineno)
        for slug, major, lineno in parse_pins(text)
        if slug in MIN_MAJOR and major < MIN_MAJOR[slug]
    ]


def workflow_files() -> list[Path]:
    return sorted(
        list(WORKFLOW_DIR.glob("*.yml")) + list(WORKFLOW_DIR.glob("*.yaml")),
        key=lambda p: p.name.lower(),
    )


# --- parser behaviour -------------------------------------------------------


def test_parser_reads_plain_and_list_form():
    text = (
        "jobs:\n"
        "  a:\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "        uses: actions/setup-python@v6\n"
        "      -\tuses: 'actions/upload-artifact@v3'\n"
    )
    assert parse_pins(text) == [
        ("actions/checkout", 4, 4),
        ("actions/setup-python", 6, 5),
        ("actions/upload-artifact", 3, 6),
    ]


def test_parser_ignores_unpinned_sha_and_composite_and_docker():
    text = (
        "      - uses: actions/checkout@v4\n"
        "      - uses: SamKirkland/FTP-Deploy-Action@d0aa83872616587eb552bc831bb9166b3f9c5ad5\n"
        "      - uses: ./local/action\n"
        "      - uses: docker://alpine:3\n"
        "      - uses: actions/checkout@main\n"
    )
    assert parse_pins(text) == [("actions/checkout", 4, 1)]


def test_violation_reported_below_floor_and_clean_at_or_above():
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    floor = MIN_MAJOR["actions/checkout"]
    below = f"      - uses: actions/checkout@v{floor - 1}\n"
    at = f"      - uses: actions/checkout@v{floor}\n"
    above = f"      - uses: actions/checkout@v{floor + 1}\n"
    assert violations(below) == [("actions/checkout", floor - 1, 1)]
<<<<<<< HEAD
=======
    below = "      - uses: actions/checkout@v5\n"
    at = "      - uses: actions/checkout@v6\n"
    above = "      - uses: actions/checkout@v7\n"
    assert violations(below) == [("actions/checkout", 5, 1)]
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    assert violations(at) == []
    assert violations(above) == []


def test_untracked_action_is_not_held_to_a_floor():
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    # The skip is a property of the MECHANISM, so it is pinned with a slug this
    # repo does not use. Naming a real action here made the test rot: it asserted
    # actions/cache@v4 was clean, which stopped being true the moment cache was
    # given a floor.
    assert violations("      - uses: some-org/never-used-here@v1\n") == []
    # ...and the action that test used to exempt is now caught.
    assert violations("      - uses: actions/cache@v4\n") == [("actions/cache", 4, 1)]


def test_every_action_in_use_declares_a_floor():
    """A slug used in any workflow must appear in MIN_MAJOR.

    The floor test below only visits slugs it already knows about, so an action
    nobody declared is silently unguarded: it can be downgraded to any major and
    the suite stays green. This is the assertion that closes the set.
    """
    used: dict[str, int] = {}
    for path in workflow_files():
        for slug, _major, _lineno in parse_pins(
            path.read_text(encoding="utf-8", errors="replace")
        ):
            used[slug] = used.get(slug, 0) + 1
    undeclared = sorted(slug for slug in used if slug not in MIN_MAJOR)
    assert not undeclared, (
        "Workflow actions with no declared floor - add them to MIN_MAJOR:\n  "
        + "\n  ".join(f"{slug} ({used[slug]} uses)" for slug in undeclared)
    )
<<<<<<< HEAD
=======
    # actions/cache is current on v5; it must not be flagged for being below 6.
    assert violations("      - uses: actions/cache@v4\n") == []
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main


def test_patch_and_prerelease_suffixes_still_compare_on_major():
    assert violations("      - uses: actions/checkout@v4.2.2\n")[0][1] == 4
    assert violations("      - uses: actions/checkout@v6-beta\n") == []


# --- the ratchet ------------------------------------------------------------


def test_no_workflow_pins_a_tracked_action_below_its_floor():
    offenders: list[str] = []
    for path in workflow_files():
        for slug, major, lineno in violations(path.read_text(encoding="utf-8", errors="replace")):
            offenders.append(
                f"{path.relative_to(REPO_ROOT)}:{lineno} pins {slug}@v{major} "
                f"(floor v{MIN_MAJOR[slug]})"
            )
    assert not offenders, (
        "Workflow action pins below the fleet floor:\n  " + "\n  ".join(offenders)
    )


def test_workflow_dir_is_actually_scanned():
    # Guards against a path/glob change silently turning the ratchet into a no-op.
    files = workflow_files()
    assert len(files) > 100, f"expected the full workflow set, found {len(files)}"
    assert any(parse_pins(p.read_text(encoding="utf-8", errors="replace")) for p in files)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main


def test_floor_tracks_the_highest_major_in_use():
    """The floor must not fall behind usage - this is what makes it a ratchet.

    test_no_workflow_pins_a_tracked_action_below_its_floor only rejects pins BELOW
    the floor. On its own it accepts a fleet that has moved up while the floor
    stayed put, and then accepts a later downgrade back to the old major: with a
    floor of v6, both v7 usage and a v6 downgrade pass. This assertion closes that
    - when a major lands, MIN_MAJOR must be raised in the same change.

    The floor stays an explicit number rather than max(in use) on purpose: a
    derived floor would let a fleet-wide downgrade lower its own guard, whereas an
    explicit floor that is only asserted against usage can only be raised.
    """
    used: dict[str, int] = {}
    for path in workflow_files():
        for slug, major, _lineno in parse_pins(
            path.read_text(encoding="utf-8", errors="replace")
        ):
            if slug in MIN_MAJOR:
                used[slug] = max(used.get(slug, 0), major)
    behind = [
        f"{slug}: floor v{MIN_MAJOR[slug]} but v{mx} is in use - raise MIN_MAJOR[{slug!r}] to {mx}"
        for slug, mx in sorted(used.items())
        if MIN_MAJOR[slug] < mx
    ]
    assert not behind, (
        "Workflow action floors are behind current usage:\n  " + "\n  ".join(behind)
    )
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
