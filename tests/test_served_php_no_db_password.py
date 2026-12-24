"""No served PHP body may carry a database password (2026-12-24).

Why this file exists
--------------------
``https://findtorontoevents.ca/_fwd_read_tmp.php`` was built by substituting the
``DB_PASS_STOCKS`` secret into ``scripts/db_read_runner.php`` before upload, so
the live 15 KB endpoint -- served from the docroot, fetched by anyone who asked
for it -- contained the ``ejaguiar1_stocks`` MySQL password in cleartext. Every
other guard in this repo scans *committed* files and the committed file was
clean: the secret only appeared in the uploaded copy, which is why nothing caught
it for months.

Three layers, because they fail differently:

1. **Committed sources.** No runner may take its password from a deploy-time
   placeholder. Placeholders that a *tolerated* pipeline fills are allowed, and
   that set is read out of the pipeline itself, so migrating a pipeline means
   deleting one entry from ``TOLERATED_PIPELINES`` -- nothing stays tolerated by
   inertia, and a new placeholder in a new workflow is red on arrival.

2. **Deploy-time substitution.** Read every workflow step that writes a PHP body
   for upload and fail when a password secret is joined into it. Tokens
   (``*_TOKEN``, ``*_USER``) stay allowed; that is what
   ``FORWARD_READ_TOKEN_PLACEHOLDER`` is for.

3. **Runtime behaviour** of ``db_read_runner.php``: with the credential file
   present it connects with the password from that file; absent or empty, it
   answers 500 + JSON instead of attempting a passwordless connection. That runs
   under PHP's built-in server (``php://input`` is empty in CLI) with the
   ``mysql_*`` functions stubbed through ``auto_prepend_file`` (PHP 8 removed
   them).

Runtime cases skip when no ``php`` binary is on PATH (Windows dev boxes: set
``PHP_BINARY`` or run under WSL).
"""
from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER = REPO_ROOT / "scripts" / "db_read_runner.php"
PHP = os.environ.get("PHP_BINARY") or shutil.which("php")

# Pipelines that still substitute a password into the PHP they upload, each with
# the reason it was not migrated here. A separate migration per pipeline: another
# host, another secret pair, and its own 403 probe on the far side.
TOLERATED_PIPELINES = {
    "db-sync-bidirectional.yml": (
        "uploads scripts/sync/*.php to findtorontoevents.ca/$SYNC_SCRIPT_DIR with "
        "DB_USER_PLACEHOLDER / DB_PASS_PLACEHOLDER substituted, so that whole sync "
        "API carries the password. Same host as the endpoint fixed here, so the "
        "same private-directory treatment applies -- as its own change, because it "
        "deploys 9 scripts plus its own .htaccess/probe pair."
    ),
    "db-sync-to-mirror.yml": (
        "uploads db_import_runner.php to torontoevent.net (GoDaddy) with "
        "IMPORT_DB_USER_PLACEHOLDER / IMPORT_DB_PASS_PLACEHOLDER, and "
        "db_export_runner.php to findtorontoevents.ca with a per-database "
        "credential map built into the body. Different host, different secret pair."
    ),
    "torontoevent-deploy-live-monitor.yml": (
        "writes db_config.php and the *_50webs.php helpers with "
        "TORONTOEVENT_DB_PASS / DB_PASSWORDS_JSON substituted, and uploads them "
        "served. Older pipeline, many bodies, its own deploy assertions -- a "
        "separate migration."
    ),
}

# A password assignment in a committed runner: `$db_pass = 'X_PLACEHOLDER'`, or the
# empty-with-a-marker form (`$db_pass = ''; // FORWARD_DB_PASS`) that a workflow
# rewrites at deploy time.
PASSWORD_ASSIGN = re.compile(
    r"\$(?P<var>[A-Za-z_]*pass[A-Za-z_]*)\s*=\s*'(?P<tok>[A-Z][A-Z0-9_]*)'")
PASSWORD_EMPTY_MARKER = re.compile(
    r"\$(?P<var>[A-Za-z_]*pass[A-Za-z_]*)\s*=\s*''\s*;\s*//\s*(?P<tok>[A-Z][A-Z0-9_]*)")

# A secret read in Python that can end up in an injected body.
SECRET_READ = re.compile(
    r"os\.environ(?:\[|\.get\(\s*)(?P<q>['\"])(?P<name>[A-Z0-9_]+)(?P=q)")
PASSWORD_SECRET = re.compile(r"PASS|PWD|SECRET")

# One `python3 - <<'PY'` block: the unit that builds one piece of content.
HEREDOC = re.compile(r"<<'(?P<tag>[A-Z]+)'\n(?P<body>.*?)\n\s*(?P=tag)\b", re.S)
UPLOAD_TO = re.compile(r"put\s+(?P<src>[^\s-]+)\s+-o\s+(?P<dest>\S+)")
# A destination the server refuses to serve: a dot-directory whose name says it is
# private, uploaded with the same `.htaccess` the repo already trusts.
PRIVATE_DIR = re.compile(r"(?:^|/)(?P<dir>\.[A-Za-z0-9_-]*(?:private|priv)[A-Za-z0-9_-]*)/")
PHP_NAME = re.compile(r"(?P<name>[A-Za-z0-9_.-]+\.php)$")

PHP_ROOTS = ("scripts", "deployed_snapshot", "TORONTOEVENTS_ANTIGRAVITY")


def _workflow_texts() -> dict[str, str]:
    base = REPO_ROOT / ".github" / "workflows"
    if not base.is_dir():
        return {}
    return {p.name: p.read_text(encoding="utf-8", errors="replace")
            for p in sorted(base.glob("*.yml"))}


def _tolerated_placeholders() -> dict[str, str]:
    """Placeholder token -> the tolerated pipeline that fills it."""
    texts = _workflow_texts()
    tolerated: dict[str, str] = {}
    for name in TOLERATED_PIPELINES:
        text = texts.get(name)
        assert text is not None, (
            f"TOLERATED_PIPELINES names {name}, which no longer exists; delete the "
            "entry so its placeholders stop being tolerated")
        for match in SECRET_READ.finditer(text):
            if PASSWORD_SECRET.search(match.group("name")):
                tolerated.setdefault(match.group("name"), name)
        for block in HEREDOC.finditer(text):
            body = block.group("body")
            if not PASSWORD_SECRET.search(
                    " ".join(m.group("name") for m in SECRET_READ.finditer(body))):
                continue
            for lit in re.findall(r"['\"]([A-Z][A-Z0-9_]*)['\"]", body):
                tolerated.setdefault(lit, name)
    return tolerated


def _php_sources() -> list[Path]:
    found: list[Path] = []
    for root in PHP_ROOTS:
        base = REPO_ROOT / root
        if base.is_dir():
            found.extend(p for p in base.rglob("*.php") if p.is_file())
    return found


def _uploads(text: str) -> dict[str, str]:
    """Bare filename -> destination, for every `put ... -o dest` in a workflow."""
    return {Path(m.group("src")).name: m.group("dest")
            for m in UPLOAD_TO.finditer(text)}


def test_no_committed_runner_takes_the_password_from_a_deploy_placeholder() -> None:
    tolerated = _tolerated_placeholders()
    offenders: dict[str, str] = {}
    for path in _php_sources():
        rel = path.relative_to(REPO_ROOT).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in PASSWORD_ASSIGN.finditer(text):
            if match.group("tok") not in tolerated:
                offenders[rel] = (
                    f"${match.group('var')} from {match.group('tok')}, which no "
                    "tolerated pipeline fills")
        for match in PASSWORD_EMPTY_MARKER.finditer(text):
            if match.group("tok") not in tolerated:
                offenders[rel] = (
                    f"${match.group('var')} left empty under {match.group('tok')} "
                    "for a workflow to overwrite at deploy time")
    assert not offenders, (
        "a served PHP body must not take the DB password from a deploy-time "
        "substitution; write it to a Deny-from-all directory and require() it:\n  "
        + "\n  ".join(f"{k}: {v}" for k, v in sorted(offenders.items())))


def _written_php_files(body: str) -> list[tuple[str, bool]]:
    """`(filename, tainted)` for every `.php` file a block writes.

    ``tainted`` means the value written traces back to a password secret: a name
    assigned from ``os.environ[...]`` with PASS/PWD/SECRET in it, or anything a
    tainted name flows into. Parsed as Python so a block that builds two files --
    a served body and a private credential -- is judged per file instead of as a
    whole. A block that does not parse is treated as tainted (fail closed).
    """
    import ast
    import textwrap

    try:
        tree = ast.parse(textwrap.dedent(body))
    except SyntaxError:
        return [(m.group("name"), True) for m in
                re.finditer(r"['\"](?:/tmp/)?([A-Za-z0-9_.-]+\.php)['\"]", body)]

    tainted: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        value = node.value
        names = {n.id for n in ast.walk(value) if isinstance(n, ast.Name)}
        source = ""
        if isinstance(value, ast.Call):
            for arg in ast.walk(value):
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    source = arg.value
                elif isinstance(arg, ast.Subscript):
                    source = ast.unparse(arg) if hasattr(ast, "unparse") else ""
        secret = PASSWORD_SECRET.search(source) is not None and (
            "environ" in (ast.unparse(value) if hasattr(ast, "unparse") else ""))
        if secret or names & tainted:
            for target in node.targets:
                for n in ast.walk(target):
                    if isinstance(n, ast.Name):
                        tainted.add(n.id)

    written: list[tuple[str, bool]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        fname = getattr(func, "attr", None) or getattr(func, "id", None)
        if fname not in ("write_text", "write"):
            continue
        if not node.args:
            continue
        first = node.args[0]
        if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
            continue
        match = PHP_NAME.search(first.value)
        if not match:
            continue
        payload_tainted = bool({n.id for n in ast.walk(node.args[-1])
                               if isinstance(n, ast.Name)} & tainted)
        written.append((match.group("name"), payload_tainted))
    return written


def test_no_workflow_injects_a_password_into_a_served_php_body() -> None:
    """The uploaded copy is never committed, so the workflow is the only trace."""
    offenders: list[str] = []
    for name, text in _workflow_texts().items():
        if name in TOLERATED_PIPELINES:
            continue
        uploads = {Path(m.group("src")).name: m.group("dest")
                   for m in UPLOAD_TO.finditer(text)}
        if not uploads:
            continue
        for block in HEREDOC.finditer(text):
            for filename, tainted in _written_php_files(block.group("body")):
                dest = uploads.get(filename)
                if dest is None or not tainted:
                    continue
                private = PRIVATE_DIR.search(dest)
                if private and f"{private.group('dir')}/.htaccess" in text \
                        and "Deny from all" in text:
                    continue
                line = text.count("\n", 0, block.start()) + 1
                offenders.append(
                    f"{name}:{line} builds {filename} from a password secret and "
                    f"uploads it served as {dest}")
    assert not offenders, (
        "a workflow substitutes a password into a PHP file it uploads to a served "
        "path; that copy is never scanned by git-based secret guards:\n  "
        + "\n  ".join(offenders))


def test_tolerated_pipelines_are_still_offenders() -> None:
    """If a tolerated pipeline is fixed, its entry must go, not linger."""
    texts = _workflow_texts()
    cleaned = [name for name in TOLERATED_PIPELINES
               if not any(PASSWORD_SECRET.search(m.group("name"))
                          for m in SECRET_READ.finditer(texts[name]))]
    assert not cleaned, (
        "these pipelines no longer inject a password; drop them from "
        f"TOLERATED_PIPELINES: {cleaned}")


def test_runner_reads_the_password_from_the_private_directory() -> None:
    source = RUNNER.read_text(encoding="utf-8", errors="replace")
    assert "FORWARD_DB_PASS" not in source, (
        "db_read_runner.php still exposes a deploy-time password placeholder")
    assert ".fwd-db-private/credentials.php" in source, (
        "db_read_runner.php must require its credential from the private dir")
    htaccess = REPO_ROOT / "scripts" / ".fwd-db-private" / ".htaccess"
    assert htaccess.is_file(), "the credential directory needs its Deny-from-all"
    assert "Deny from all" in htaccess.read_text(encoding="utf-8"), (
        "the credential directory must be denied by the server, not merely hidden")


def test_credential_file_is_never_committed() -> None:
    ignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8", errors="replace")
    assert ".fwd-db-private/credentials.php" in ignore, (
        "the runtime credential path must be gitignored")


# -- runtime -------------------------------------------------------------------

STUB = r"""<?php
function mysql_connect($host, $user, $pass) {
    if ($pass === '') { return false; }
    return (object) array('u' => $user);
}
function mysql_error($link = null) { return 'stub error'; }
function mysql_select_db($db, $link = null) { return true; }
function mysql_query($sql, $link = null) { return true; }
function mysql_fetch_assoc($res) { return false; }
function mysql_free_result($res) { return true; }
function mysql_real_escape_string($s, $link = null) { return addslashes($s); }
"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _Server:
    def __init__(self, docroot: Path) -> None:
        stub = docroot / "_stub.php"
        stub.write_text(STUB, encoding="utf-8")
        self.port = _free_port()
        self.proc = subprocess.Popen(
            [PHP, "-d", "auto_prepend_file=" + str(stub),
             "-S", f"127.0.0.1:{self.port}", "-t", str(docroot)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", self.port), 0.2):
                    return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError("php -S did not start")

    def post(self, path: str, body: bytes) -> tuple[int, str]:
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=body,
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", "replace")

    def stop(self) -> None:
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


@pytest.fixture()
def deployed(tmp_path: Path):
    """A docroot holding the token-substituted runner, no credential yet."""
    if PHP is None:
        pytest.skip("no php binary on PATH (set PHP_BINARY or run under WSL)")
    text = RUNNER.read_text(encoding="utf-8").replace(
        "FORWARD_READ_TOKEN_PLACEHOLDER", "test-token-123")
    (tmp_path / "runner.php").write_text(text, encoding="utf-8")
    server = _Server(tmp_path)
    try:
        yield tmp_path, server
    finally:
        server.stop()


def _write_cred(root: Path, password: str) -> None:
    directory = root / ".fwd-db-private"
    directory.mkdir(exist_ok=True)
    (directory / ".htaccess").write_text("Deny from all\n", encoding="utf-8")
    quoted = password.replace("\\", "\\\\").replace("'", "\\'")
    (directory / "credentials.php").write_text(
        "<?php\nreturn array(\n    'host' => 'localhost',\n"
        "    'user' => 'ejaguiar1_stocks',\n"
        f"    'pass' => '{quoted}',\n);\n", encoding="utf-8")


def _ping(server: _Server) -> tuple[int, str]:
    return server.post("/runner.php", b'{"op":"ping","token":"test-token-123"}')


def test_runtime_uses_the_password_from_the_credential_file(deployed) -> None:
    root, server = deployed
    _write_cred(root, "s3cr3t-with'quote")
    status, body = _ping(server)
    assert status == 200, body
    assert '"status":"ok"' in body, body
    assert "s3cr3t" not in body, "the password must never be echoed back"


def test_runtime_fails_closed_without_a_credential(deployed) -> None:
    _root, server = deployed
    status, body = _ping(server)
    assert status == 500, body
    assert "credential include missing" in body, body


def test_runtime_fails_closed_on_an_empty_password(deployed) -> None:
    root, server = deployed
    _write_cred(root, "")
    status, body = _ping(server)
    assert status == 500, body
    assert "credential include empty" in body, body


def test_runtime_still_refuses_a_bad_token(deployed) -> None:
    root, server = deployed
    _write_cred(root, "hunter2")
    status, body = server.post("/runner.php", b'{"op":"ping","token":"nope"}')
    assert status == 403, body
