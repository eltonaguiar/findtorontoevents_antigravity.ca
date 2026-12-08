"""No workflow may pin a tracked action below its stated floor, and the floor
must move when the fleet moves.

Every job in this repo runs on a GitHub runner whose Node runtime is tied to
the action major. `actions/checkout@v4` and `actions/setup-python@v5` both run
on the deprecated Node 20 runtime and emit a warning on every job; the fleet
moved to v6 (measured 2026-12-07: 428 checkout@v6 / 377 setup-python@v6).
A stale pin in one workflow is invisible until that workflow happens to run,
so the drift is cheap to reintroduce and expensive to notice. This test is the
ratchet: it reads every workflow file and fails on any pin below the floor.

TWO FAILURES, TWO DIFFERENT DEFECTS
-----------------------------------
1. A pin BELOW the floor (`v4` while the floor is `v6`). Someone downgraded a
   workflow. The message names the file and line: "a pin is below the floor".
2. A FLOOR THAT LAGS THE FLEET (`MAX_FLOOR_LAG` or more majors behind the
   highest major any workflow pins). Nobody downgraded anything; the floor was
   simply not turned when the fleet moved. The message says exactly that --
   "the floor has not been turned since the fleet moved" -- because the remedy
   is to raise `MIN_MAJOR[action]`, not to hunt for a bad pin.

Without (2) the ratchet is decorative. A Dependabot major bump lands, every
pin moves to the new major, the floor keeps the old value, and the exact
regression this file exists to catch -- setting a workflow back to the old
major -- passes, because the old major is still `>= MIN_MAJOR`. That happened
with the seven 2026-12-08 major PRs (#1597..#1603).

TURNING THE RATCHET
-------------------
A pin upgrade and a floor upgrade travel together. When a Dependabot PR (or a
hand bump) raises an action's major, raise `MIN_MAJOR[slug]` in the same change
-- or in a follow-up commit immediately after, which is why one major of lag is
tolerated (`MAX_FLOOR_LAG = 1`) and two are not.

COVERAGE
--------
Every action that any workflow pins by major (`uses: owner/action@vN`) is either
in `MIN_MAJOR` or listed in `EXEMPT` with a reason. An action that is in neither
is a hole in the guard, so `test_every_major_pinned_action_is_covered` fails.
`UPLOAD_PAGES_ARTIFACT`/`DEPLOY_PAGES` were that hole until 2026-12-08: they
were pinned in the Pages deploy workflow and held to no floor at all.

Unpinned `uses:` entries (a branch name, a `docker://` image, a local `./` path)
and SHA-pinned third-party actions are out of scope: a SHA cannot be compared
to a major number, and third-party majors are not ours to enforce.
"""
import re
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

# action slug -> lowest acceptable major version.
# Every action used anywhere under .github/workflows must appear here; a slug
# that is absent is not guarded at all (see test_every_action_in_use_declares_a_floor).
MIN_MAJOR: dict[str, int] = {
    "actions/cache": 6,               # 11 uses  (raised 2026-12-08: #1599 bumped the fleet to v6)
    "actions/checkout": 6,            # 434 uses
    "actions/deploy-pages": 4,        # 2 uses
    "actions/download-artifact": 6,   # 7 uses
    "actions/github-script": 9,       # 6 uses  (raised 2026-12-08: #1598 bumped the fleet to v9)
    "actions/setup-node": 6,          # 8 uses
    "actions/setup-python": 6,        # 379 uses
    "actions/upload-artifact": 6,     # 63 uses
    "actions/upload-pages-artifact": 4,  # 1 use
}

# How many majors the floor may sit behind the highest major in use. One covers
# the window in which a pin bump has landed and its floor bump is the very next
# commit; two means it was forgotten.
MAX_FLOOR_LAG = 1

# slug -> why this action is held to no floor. Empty today: every major-pinned
# action in the fleet is covered. An entry here is a promise the guard does not
# protect that action, so it needs a reason, not a shrug.
EXEMPT: dict[str, str] = {}

# `- uses: actions/checkout@v4`, `uses: "actions/checkout@v4"`, tabs/newlines.
USES_RE = re.compile(
    r"""^\s*(?:-\s*)?uses:\s*["']?(?P<slug>[\w.-]+/[\w.-]+?)@v(?P<major>\d+)[\w.]*["']?\s*$"""
)

BELOW_FLOOR = "a pin is below the floor"
FLOOR_NOT_TURNED = "the floor has not been turned since the fleet moved"


def parse_pins(text: str) -> list[tuple[str, int, int]]:
    """Return [(slug, major, lineno)] for every `uses: owner/action@vN` line."""
    pins: list[tuple[str, int, int]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        m = USES_RE.match(line)
        if m:
            pins.append((m.group("slug"), int(m.group("major")), lineno))
    return pins


def violations(
    text: str, min_major: dict[str, int] | None = None
) -> list[tuple[str, int, int]]:
    """Pins in `text` that sit below their floor, as [(slug, major, lineno)]."""
    floors = MIN_MAJOR if min_major is None else min_major
    return [
        (slug, major, lineno)
        for slug, major, lineno in parse_pins(text)
        if slug in floors and major < floors[slug]
    ]


def fleet_majors(texts) -> dict[str, int]:
    """Highest major pinned per action across `texts` (the fleet in use)."""
    fleet: dict[str, int] = {}
    for text in texts:
        for slug, major, _lineno in parse_pins(text):
            if major > fleet.get(slug, 0):
                fleet[slug] = major
    return fleet


def stale_floors(
    fleet: dict[str, int],
    min_major: dict[str, int] | None = None,
    max_lag: int = MAX_FLOOR_LAG,
) -> list[str]:
    """Floors that lag the fleet by more than `max_lag` majors, as messages."""
    floors = MIN_MAJOR if min_major is None else min_major
    stale: list[str] = []
    for slug, used in sorted(fleet.items()):
        floor = floors.get(slug)
        if floor is None:
            continue  # uncovered: reported by the coverage test, not this one
        if used - floor > max_lag:
            stale.append(
                f"{slug}: floor v{floor} but the fleet pins v{used} "
                f"({used - floor} majors behind) -- {FLOOR_NOT_TURNED}"
            )
    return stale


def uncovered_actions(
    fleet: dict[str, int],
    min_major: dict[str, int] | None = None,
    exempt: dict[str, str] | None = None,
) -> list[str]:
    """Major-pinned actions held to neither a floor nor a documented exemption."""
    floors = MIN_MAJOR if min_major is None else min_major
    exempted = EXEMPT if exempt is None else exempt
    return [
        f"{slug}@v{used} is held to no floor and is not in EXEMPT"
        for slug, used in sorted(fleet.items())
        if slug not in floors and slug not in exempted
    ]


def workflow_files(workflow_dir: Path | None = None) -> list[Path]:
    d = WORKFLOW_DIR if workflow_dir is None else Path(workflow_dir)
    return sorted(
        list(d.glob("*.yml")) + list(d.glob("*.yaml")),
        key=lambda p: p.name.lower(),
    )


def workflow_texts(workflow_dir: Path | None = None) -> list[str]:
    return [
        p.read_text(encoding="utf-8", errors="replace")
        for p in workflow_files(workflow_dir)
    ]


def pin_offenders(
    workflow_dir: Path | None = None, min_major: dict[str, int] | None = None
) -> list[str]:
    """Every pin below its floor, as `<relpath>:<line> ... -- a pin is below the floor`."""
    d = Path(WORKFLOW_DIR if workflow_dir is None else workflow_dir)
    floors = MIN_MAJOR if min_major is None else min_major
    out: list[str] = []
    for path in workflow_files(d):
        for slug, major, lineno in violations(
            path.read_text(encoding="utf-8", errors="replace"), floors
        ):
            out.append(
                f"{path.name}:{lineno} pins {slug}@v{major} (floor v{floors[slug]}) "
                f"-- {BELOW_FLOOR}"
            )
    return out


def stale_floor_offenders(
    workflow_dir: Path | None = None,
    min_major: dict[str, int] | None = None,
    max_lag: int = MAX_FLOOR_LAG,
) -> list[str]:
    return stale_floors(fleet_majors(workflow_texts(workflow_dir)), min_major, max_lag)


def coverage_offenders(
    workflow_dir: Path | None = None,
    min_major: dict[str, int] | None = None,
    exempt: dict[str, str] | None = None,
) -> list[str]:
    return uncovered_actions(fleet_majors(workflow_texts(workflow_dir)), min_major, exempt)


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
    below = "      - uses: actions/checkout@v5\n"
    at = "      - uses: actions/checkout@v6\n"
    above = "      - uses: actions/checkout@v7\n"
    assert violations(below) == [("actions/checkout", 5, 1)]
    assert violations(at) == []
    assert violations(above) == []


def test_untracked_action_is_not_held_to_a_floor():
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


def test_patch_and_prerelease_suffixes_still_compare_on_major():
    assert violations("      - uses: actions/checkout@v4.2.2\n")[0][1] == 4
    assert violations("      - uses: actions/checkout@v6-beta\n") == []


# --- the ratchet: pins below the floor --------------------------------------


def test_no_workflow_pins_a_tracked_action_below_its_floor():
    offenders = pin_offenders()
    assert not offenders, (
        "Workflow action pins below the fleet floor:\n  " + "\n  ".join(offenders)
    )


def test_downgrade_after_the_floor_moved_fails_the_pin_test():
    """The ratchet protects the CURRENT value: a v6 pin fails once the floor is v7.

    Recorded live on 2026-12-08: `MIN_MAJOR["actions/checkout"]` moved 6 -> 7 with
    PR #1597; reverting one workflow's `actions/checkout@v7` to `@v6` must fail.
    This case reproduces that in a scratch workflow tree so the repo is untouched.
    """
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "downgraded.yml").write_text(
            "jobs:\n  a:\n    steps:\n      - uses: actions/checkout@v6\n",
            encoding="utf-8",
        )
        offenders = pin_offenders(Path(tmp), {"actions/checkout": 7})
        assert len(offenders) == 1, offenders
        assert "pins actions/checkout@v6 (floor v7)" in offenders[0]
        assert BELOW_FLOOR in offenders[0]
        # ... and the same pin is clean while the floor is still v6, which is
        # exactly why the floor has to move with the bump.
        assert pin_offenders(Path(tmp), {"actions/checkout": 6}) == []


# --- the ratchet: floors that do not move with the fleet --------------------


def test_no_floor_lags_the_fleet():
    offenders = stale_floor_offenders()
    assert not offenders, (
        "MIN_MAJOR has not been turned since the fleet moved:\n  "
        + "\n  ".join(offenders)
    )


def test_staleness_check_bites_on_a_floor_two_majors_behind():
    """Acceptance case: scratch MIN_MAJOR["actions/checkout"] = 4 while pins say v6."""
    scratch = dict(MIN_MAJOR)
    scratch["actions/checkout"] = 4
    offenders = stale_floor_offenders(min_major=scratch)
    hits = [o for o in offenders if o.startswith("actions/checkout:")]
    assert hits, offenders
    # The witness comes from the real workflows: this repo pins checkout v6+.
    assert "floor v4" in hits[0] and "the fleet pins v" in hits[0]
    assert FLOOR_NOT_TURNED in hits[0]
    assert BELOW_FLOOR not in hits[0], "a stale floor is not a bad pin"


def test_one_major_of_lag_is_tolerated_and_two_are_not():
    fleet = {"actions/checkout": 7}
    assert stale_floors(fleet, {"actions/checkout": 6}) == []
    assert len(stale_floors(fleet, {"actions/checkout": 5})) == 1
    assert FLOOR_NOT_TURNED in stale_floors(fleet, {"actions/checkout": 5})[0]


# --- coverage ---------------------------------------------------------------


def test_every_major_pinned_action_is_covered():
    offenders = coverage_offenders()
    assert not offenders, (
        "Workflow actions outside the pin guard (add to MIN_MAJOR or EXEMPT "
        "with a reason):\n  " + "\n  ".join(offenders)
    )


def test_exemptions_carry_a_reason():
    for slug, reason in EXEMPT.items():
        assert reason.strip(), f"EXEMPT[{slug!r}] needs a reason"
        assert slug not in MIN_MAJOR, f"{slug} is both floored and exempt"


def test_exempt_action_is_not_required_in_min_major():
    fleet = fleet_majors(["      - uses: acme/deploy@v3\n"])
    assert uncovered_actions(fleet) == ["acme/deploy@v3 is held to no floor and is not in EXEMPT"]
    assert uncovered_actions(fleet, {}, {"acme/deploy": "vendor action, majors are the vendor's"}) == []


def test_workflow_dir_is_actually_scanned():
    # Guards against a path/glob change silently turning the ratchet into a no-op.
    files = workflow_files()
    assert len(files) > 100, f"expected the full workflow set, found {len(files)}"
    assert any(parse_pins(p.read_text(encoding="utf-8", errors="replace")) for p in files)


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
