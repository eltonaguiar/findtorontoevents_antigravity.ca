"""Guard: a temp PHP script uploaded to a served docroot must also be swept.

Card Home-105. `tdotevent.ca/_fwd_read_tmp.php` answered
403 {"error":"Forbidden"} on 2026-12-24 — the file exists and is token-gated —
even though the only workflow that uploads that name
(`forward-observations-ingest.yml`) writes it to `/findtorontoevents.ca` and
nothing else. The copy got there because `mirror-site.yml` mirrors the whole
`findtorontoevents.ca` tree into `/tdotevent.ca` on the same FTP account: an
`.ca` leftover becomes a `.ca`-and-`.net` leftover on the next mirror, and no
workflow then updates or removes the second copy.

So there are two invariants, and this module pins both:

1. **Sweep coverage.** Every PHP filename a workflow uploads into a served
   50webs docroot is named by `TRANSIENT_RUNNER_NAMES` (or is the export
   runner, which the cleanup already handles explicitly) in
   `db-sync-to-mirror.yml`, so the `always()` cleanup can remove it.
2. **No laundering.** `mirror-site.yml` excludes those names from both the
   download into `/tmp/site_mirror` and the upload into `/tdotevent.ca`, so a
   leftover cannot be copied from one docroot into the other.

Both are text assertions, not YAML load: these workflows keep their FTP scripts
inside `<<LFTPEOF` heredocs, which no YAML parser sees as steps. The repo has no
lftp either, so a behavioural test is out of reach — the same constraint
`tests/test_diag_endpoints_gated.py` documents for PHP.

Each test also proves the detector can fail on a synthetic tree, so a green run
is not a vacuous one.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

# The two web-served docroots on the shared 50webs account. The FTP login
# directory is the account root, NOT the web root, so every script `cd`s into
# one of these first (see the 2026-12-01 note in forward-observations-ingest.yml).
SERVED_DOCROOTS = ("findtorontoevents.ca", "tdotevent.ca")

# `put /tmp/thing.php -o name.php`. The local side is a path or a heredoc body,
# so the uploaded name is the operand after `-o`. Workflows also pass the name
# as an env var (`-o $EXPORT_SCRIPT_PATH`), which `resolve_env` below expands.
PUT_RE = re.compile(r"\bput\s+\S+\s+-o\s+(\S+)")
# `cd findtorontoevents.ca` and `cd /findtorontoevents.ca` both happen: the FTP
# login directory is the account root, so some workflows need the leading slash.
CD_RE = re.compile(r"""(?:\bcd\s+|\.cwd\(\s*["'])/?(%s)\b""" % "|".join(SERVED_DOCROOTS))
HEREDOC_START_RE = re.compile(r"<<-?\s*['\"]?\w+['\"]?\s*$")
HEREDOC_END_RE = re.compile(r"^\s*(quit|bye)\s*$")
# `EXPORT_SCRIPT_PATH: "db_export_tmp.php"` — a workflow-level env default.
ENV_PHP_RE = re.compile(r"^\s*([A-Z][A-Z0-9_]*):\s*[\"']([A-Za-z0-9_.-]+\.php)[\"']", re.M)


def resolve_env(text: str) -> dict[str, str]:
    """PHP names a workflow binds to an env var, so `-o $FOO` can be resolved."""
    return dict(ENV_PHP_RE.findall(text))


def served_php_uploads(text: str) -> set[str]:
    """PHP names uploaded into a served 50webs docroot, per this workflow text.

    Tracks the docroot by the most recent `cd <docroot>` and forgets it when the
    FTP script ends (`quit`/`bye`) or a new heredoc starts, so a `put` aimed at
    the GoDaddy mirror (or at the FTP root) is not counted as a 50webs upload.

    A `-o` operand that is an env var is resolved through the file's own env
    defaults; one that resolves to nothing is returned as ``<unresolved:$VAR>``
    so a caller comparing against a sweep list fails loudly instead of silently
    skipping the upload.
    """
    env = resolve_env(text)
    names: set[str] = set()
    docroot: str | None = None
    for line in text.splitlines():
        if HEREDOC_START_RE.search(line) or HEREDOC_END_RE.match(line):
            docroot = None
            continue
        cd_match = CD_RE.search(line)
        if cd_match:
            docroot = cd_match.group(1)
            continue
        put_match = PUT_RE.search(line)
        if not put_match or not docroot:
            continue
        target = put_match.group(1).strip("\"'")
        var_match = re.fullmatch(r"\$\{?([A-Z][A-Z0-9_]*)\}?", target)
        if var_match:
            name = env.get(var_match.group(1))
            names.add(name or f"<unresolved:${var_match.group(1)}>")
        elif target.endswith(".php"):
            names.add(target)
    return names


def tracked_workflows(workflow_dir: Path) -> list[Path]:
    """The workflows that are actually part of the tree under test.

    Not a plain ``glob``: CI reuses a self-hosted runner workspace, so a
    half-finished branch from another run can leave an untracked workflow on
    disk. Globbing the filesystem then audits code that is in nobody's PR and
    fails the branch under test for a file it does not contain -- which is what
    happened when another agent's throwaway ``zz-always-cancel-probe.yml`` sat
    in the shared checkout and reddened this file on an unrelated branch.

    ``git ls-files`` asks the same question the reviewer asks: what is in this
    commit? Falls back to the glob outside a git checkout so the test still
    works from an exported tarball.
    """
    try:
        listing = subprocess.run(
            ["git", "ls-files", "-z", "--", ".github/workflows"],
            cwd=workflow_dir.parents[1],
            capture_output=True,
            check=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return sorted(path for path in workflow_dir.glob("*.yml"))

    tracked = [workflow_dir.parents[1] / rel for rel in listing.split("\0") if rel]
    return sorted(path for path in tracked if path.suffix == ".yml")


def all_served_php_uploads(workflow_dir: Path) -> dict[str, set[str]]:
    """{workflow filename: served PHP names it uploads} — only non-empty entries."""
    found: dict[str, set[str]] = {}
    for path in tracked_workflows(workflow_dir):
        names = served_php_uploads(path.read_text(encoding="utf-8", errors="replace"))
        if names:
            found[path.name] = names
    return found


def declared_sweep_names(sync_text: str) -> set[str]:
    """Names the db-sync cleanup sweeps: the env list plus the export runner."""
    list_match = re.search(r"^\s*TRANSIENT_RUNNER_NAMES:\s*\"([^\"]*)\"", sync_text, re.M)
    assert list_match, "TRANSIENT_RUNNER_NAMES is missing from db-sync-to-mirror.yml"
    names = set(list_match.group(1).split())
    export = resolve_env(sync_text).get("EXPORT_SCRIPT_PATH")
    assert export, "EXPORT_SCRIPT_PATH is not a literal PHP name in db-sync-to-mirror.yml"
    names.add(export)
    return names


def cleanup_loop(text: str) -> str:
    """The cleanup step's body from its docroot loop to the end of the step.

    Raises rather than returning "" when either piece is missing: an absent loop
    would make the coverage assertions below pass for the wrong reason.
    """
    cleanup_start = text.find("Clean up temp scripts from both servers")
    assert cleanup_start != -1, "the db-sync cleanup step is gone"
    loop_start = text.find("for DOCROOT in", cleanup_start)
    assert loop_start != -1, "the cleanup no longer loops over docroots"
    return text[loop_start:]


def test_cleanup_sweeps_both_docroots() -> None:
    """The sweep loops over both served docroots and rm -f's the declared names."""
    sync_text = (WORKFLOW_DIR / "db-sync-to-mirror.yml").read_text(encoding="utf-8")
    loop = cleanup_loop(sync_text)

    for docroot in SERVED_DOCROOTS:
        assert docroot in loop, (
            f"the cleanup loop never cd's into {docroot}; a runner left there survives "
            "the run that created it (Home-105)"
        )
    assert re.search(r"for NAME in\b", loop), (
        "the cleanup no longer iterates the transient names; a hardcoded single name "
        "cannot keep up with the workflows that add new ones"
    )
    # Every declared name must actually reach the generated lftp script, which is
    # what `for NAME in ... $TRANSIENT_RUNNER_NAMES` does at run time.
    assert "TRANSIENT_RUNNER_NAMES" in loop, (
        "the cleanup loop does not reference TRANSIENT_RUNNER_NAMES, so the declared "
        "list and the files actually removed can drift apart"
    )
    assert re.search(r"\brm\s+-f\s+\$NAME\b", loop), "the loop no longer removes $NAME"


def test_every_served_php_upload_is_swept() -> None:
    """Invariant 1: nothing a workflow can drop into a served docroot is unswept."""
    sync_text = (WORKFLOW_DIR / "db-sync-to-mirror.yml").read_text(encoding="utf-8")
    swept = declared_sweep_names(sync_text)
    assert swept, "TRANSIENT_RUNNER_NAMES / EXPORT_SCRIPT_PATH not found in db-sync-to-mirror.yml"

    uploads = all_served_php_uploads(WORKFLOW_DIR)
    assert uploads, "detector found no served docroot uploads at all - it scanned the wrong tree"

    uncovered = {
        f"{workflow}: {name}"
        for workflow, names in uploads.items()
        for name in names
        if name not in swept
    }
    assert not uncovered, (
        "these workflows upload PHP into a served 50webs docroot but "
        "db-sync-to-mirror.yml's cleanup does not sweep the name:\n  "
        + "\n  ".join(sorted(uncovered))
        + "\nAdd it to TRANSIENT_RUNNER_NAMES (or to EXPORT_SCRIPT_PATH if it is "
        "the export runner itself) so the always() cleanup removes it."
    )




def test_mirror_does_not_launder_transient_names() -> None:
    """Invariant 2: the .ca -> tdotevent.ca mirror refuses these names both ways."""
    mirror_text = (WORKFLOW_DIR / "mirror-site.yml").read_text(encoding="utf-8")
    sync_text = (WORKFLOW_DIR / "db-sync-to-mirror.yml").read_text(encoding="utf-8")

    # Only the names the mirror could actually see: the export runner is uploaded
    # after the mirror's own schedule and swept by db-sync, but it is still a file
    # in .ca, so it belongs in the exclude list too.
    for name in sorted(declared_sweep_names(sync_text)):
        assert mirror_text.count(f"--exclude-glob={name}") >= 2, (
            f"mirror-site.yml must exclude {name} from BOTH the download into "
            "/tmp/site_mirror and the upload into /tdotevent.ca, otherwise a single "
            "leftover in .ca is copied into the second served docroot and outlives "
            "the run that created it"
        )


def test_detector_fails_on_an_unlisted_upload(tmp_path: Path) -> None:
    """The guard above must be able to fail: an unlisted name is reported."""
    (tmp_path / "fake.yml").write_text(
        "steps:\n"
        "  - run: |\n"
        "      cat > /tmp/u.script <<LFTPEOF\n"
        "      cd tdotevent.ca\n"
        "      put /tmp/x.php -o _brand_new_tmp.php\n"
        "      quit\n"
        "      LFTPEOF\n",
        encoding="utf-8",
    )
    uploads = all_served_php_uploads(tmp_path)
    assert uploads == {"fake.yml": {"_brand_new_tmp.php"}}, uploads
    sync_text = (WORKFLOW_DIR / "db-sync-to-mirror.yml").read_text(encoding="utf-8")
    assert "_brand_new_tmp.php" not in declared_sweep_names(sync_text)


def test_detector_ignores_uploads_outside_a_served_docroot(tmp_path: Path) -> None:
    """A put aimed at the GoDaddy mirror or the FTP root is not a 50webs upload."""
    (tmp_path / "mirror.yml").write_text(
        "steps:\n"
        "  - run: |\n"
        "      cat > /tmp/u.script <<LFTPEOF\n"
        "      mirror --reverse /tmp/site_mirror/ /\n"
        "      put /tmp/import_runner.php -o _db_import_tmp.php\n"
        "      quit\n"
        "      LFTPEOF\n",
        encoding="utf-8",
    )
    assert all_served_php_uploads(tmp_path) == {}
