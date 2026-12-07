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
MIN_MAJOR: dict[str, int] = {
    "actions/checkout": 6,
    "actions/setup-python": 6,
    "actions/upload-artifact": 6,
    "actions/download-artifact": 6,
    "actions/setup-node": 6,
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
    below = "      - uses: actions/checkout@v5\n"
    at = "      - uses: actions/checkout@v6\n"
    above = "      - uses: actions/checkout@v7\n"
    assert violations(below) == [("actions/checkout", 5, 1)]
    assert violations(at) == []
    assert violations(above) == []


def test_untracked_action_is_not_held_to_a_floor():
    # actions/cache is current on v5; it must not be flagged for being below 6.
    assert violations("      - uses: actions/cache@v4\n") == []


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
