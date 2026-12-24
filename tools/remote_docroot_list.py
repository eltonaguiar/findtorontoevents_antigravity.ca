"""Authoritative remote listing of a 50webs docroot over FTPS.

WHY THIS EXISTS
---------------
The temp-PHP reaper has to answer one question per remote path: is the file
there? Every HTTP answer is unusable here. The shared client IP
(142.126.185.227) gets ``HTTP 412`` from mod_security for paths that exist AND
paths that do not, unpredictably: sometimes the first request after 90 s idle,
sometimes after 40 clean requests. A 412 is therefore not evidence of absence,
and treating it as such deletes live files. The only trustworthy signal is an
FTP directory listing, which reports the docroot as the server sees it.

Two clients are implemented, picked at run time and named in the output:

``lftp`` (preferred)
    ``lftp -f <script>`` in batch mode with ``set ftp:ssl-force true`` (FTPS) and
    ``recls -l --time-style=long-iso``. ``recls`` is used instead of ``cls``
    because lftp caches listings per session; a cache hit could report a file
    that was deleted after the first read. Gives name, size, kind and modtime.
    Credentials live in the script file (mode 0600, deleted afterwards), never in
    this process's argv.

``curl`` (fallback, documented, degraded)
    ``curl --netrc-file <file> --ssl-reqd -l ftp://...`` when lftp is absent.
    Credentials via a 0600 netrc file, so still never in argv. A name-only
    listing: ``size`` and ``modtime`` are ``null`` and ``kinds`` is reported
    ``false`` in the document. Names are enough for existence checks.

Environment variables (NAMES only, never values in this file)
----------------------------------------------------------------
``{--env-prefix}HOST``            e.g. ``FTP_HOST``  (``FTP_SERVER`` accepted as the
  second candidate because the older workflows split the two names)
``{--env-prefix}USER``            e.g. ``FTP_USER``
``{--env-prefix}PASS``            e.g. ``FTP_PASS``
``{--env-prefix}PASSWORD_50WEBS`` / ``{--env-prefix}USERNAME_50WEBS`` are also
  accepted, matching the ``FTP_PASSWORD_50WEBS`` / ``FTP_USERNAME_50WEBS``
  secrets the db-sync workflows use.
``FTP_SECRETS_FILE``              optional path to a ``KEY=VALUE`` secrets file,
  used when ``--secrets-file`` is not given.

There is deliberately no ``--pass`` argument: a password on a command line is
visible to every process on the box and lands in shell history and CI logs.

USAGE
-----
  FTP_USER=... FTP_PASS=... python3 tools/remote_docroot_list.py \\
      --host ftps2.50webs.com --remote-dir /findtorontoevents.ca \\
      --json-out /tmp/before.json

  python3 tools/remote_docroot_list.py --env-prefix FTP_ \\
      --remote-dir /findtorontoevents.ca --remote-dir /findtorontoevents.ca/_sync_tmp

OUTPUT (deterministic; keys sorted, entries sorted by name)
-----------------------------------------------------------
  {
    "schema_version": 1,
    "generated_at": "2026-12-24T21:04:05Z",
    "client": "lftp",
    "client_path": "/usr/bin/lftp",
    "host": "ftps2.50webs.com",
    "tls_verified": false,
    "complete": true,
    "exit_code": 0,
    "sizes": true,
    "kinds": true,
    "remote_dir": {
      "/findtorontoevents.ca": [
        {"name": "index.php", "size": 4845, "modtime": "2026-12-24T20:59", "kind": "file"}
      ]
    },
    "errors": []
  }

``complete`` is the honest flag: ``false`` whenever any requested directory
failed, produced unparsable lines, or the client reported a non-zero status.
A partial listing is NEVER exit 0: ``exit_code`` tells you why, and the
per-directory failure appears in ``errors`` with its class.

EXIT CODES
----------
The code names the WORST failure class seen, not how many directories succeeded;
``complete`` is the field that says whether the listing is whole.

  0  every requested directory listed completely, nothing unparsed
  2  at least one directory failed on auth/connection and none failed on parsing
  3  at least one directory failed on unparsable output or an empty parse (a
     partial listing lands here only when a parse problem, not auth, is the cause)
  4  no FTP client available (neither lftp nor curl on PATH)
  64 usage error (missing credentials, no --remote-dir, password on argv)

DIFF MODE: the external proof a sweep needs
-------------------------------------------
  python3 tools/remote_docroot_list.py --diff /tmp/before.json /tmp/after.json [--format text]

Takes two documents this tool wrote and reports, per docroot, which names
appeared and which disappeared, plus how many survived both listings. It is
READ-ONLY in the strongest sense: no credentials are read, no client is spawned,
nothing is deleted, so it can be run against a host by anyone reviewing a
deletion it did not perform.

It reports NAMES and classifies nothing. Deciding which leftover name is an
orphan is the reaper's rule set (``tools/reap_web_tmp_scripts.py`` on the
db-tmp-script-reaper branch); a diff that also judged could silently disagree
with what the sweep actually deleted, and the point of this mode is to check the
sweep, not to restate it.

A diff refuses (exit 3) instead of guessing when either document is
``complete: false`` - a partial listing cannot prove that a file appeared or
disappeared - or when the two documents cover different docroots.

``complete`` is the only field this mode arbitrates on, and the consequence is
deliberate: a listing client that exits 0 with no output marks the directory
``complete: false`` (see ``parse_*``), because an emptied directory and a
silently failed transfer are the same bytes from outside. So a docroot that
legitimately holds zero files is never diffed - the pair answers "I cannot prove
this one" with exit 3 instead of reporting every previous name as disappeared.
That is why a run that empties ``_sync_tmp`` cannot be confirmed by before/after
diffing alone; report it as unproven, not as a sweep that worked.

Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import datetime, timezone
from typing import Callable, Iterable, Sequence

SCHEMA_VERSION = 1

EXIT_OK = 0
EXIT_AUTH = 2
EXIT_UNPARSABLE = 3
EXIT_NO_CLIENT = 4
EXIT_USAGE = 64

# Failure classes, in the order they downgrade the exit code.
FAIL_AUTH = "auth"
FAIL_CONNECTION = "connection"
FAIL_UNPARSABLE = "unparsable"
FAIL_EMPTY_PARSE = "empty_parse"
FAIL_NO_CLIENT = "no_client"
FAIL_CLIENT_ERROR = "client_error"

_AUTH_MARKERS = (
    "login authentication failed",
    "530 ",
    "authentication failed",
    "access denied",
    "login incorrect",
    "not logged in",
)
_CONNECTION_MARKERS = (
    "connection refused",
    "connection timed out",
    "could not resolve host",
    "name or service not known",
    "no route to host",
    "network is unreachable",
    "could not connect",
    "timed out",
    "temporary failure in name resolution",
    "ssl",
    "tls",
)

_DEFAULT_TIMEOUT = 90


class ListingError(Exception):
    """Base class for anything that makes a listing unusable."""


class CredentialError(ListingError):
    """Missing or unusable credentials (never carries the value)."""


# --------------------------------------------------------------------------- #
# secrets
# --------------------------------------------------------------------------- #
def read_secrets_file(path: str) -> dict:
    """Parse a ``KEY=VALUE`` file. Quoted values are unquoted."""
    out: dict = {}
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            if key.startswith("export "):
                key = key[len("export "):].strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                val = val[1:-1]
            out[key] = val
    return out


def _first_nonempty(source: dict, names: Iterable[str]) -> str:
    for name in names:
        val = (source.get(name) or "").strip()
        if val:
            return val
    return ""


def resolve_credentials(
    host: str | None,
    user: str | None,
    env_prefix: str,
    secrets_file: str | None,
    env: dict | None = None,
) -> tuple[str, str, str]:
    """Return (host, user, password). Raises CredentialError naming the variable,
    never the value."""
    env = dict(os.environ if env is None else env)
    file_secrets: dict = {}
    path = secrets_file or env.get("FTP_SECRETS_FILE", "").strip()
    if path:
        if not os.path.exists(path):
            if secrets_file:
                raise CredentialError(f"secrets file not found: {path}")
        else:
            file_secrets = read_secrets_file(path)

    prefix = env_prefix

    def pick(env_names: Sequence[str], file_names: Sequence[str], label: str) -> str:
        val = _first_nonempty(env, env_names)
        if val:
            return val
        val = _first_nonempty(file_secrets, file_names)
        if val:
            return val
        raise CredentialError(
            f"missing {label}: set ${env_names[0]} or pass --secrets-file with {file_names[0]}"
        )

    host_val = (host or "").strip() or pick(
        (f"{prefix}HOST", f"{prefix}SERVER"), ("FTP_HOST", "FTP_SERVER"), "host"
    )
    user_val = (user or "").strip() or pick(
        (f"{prefix}USER", f"{prefix}USERNAME_50WEBS"), ("FTP_USER", "FTP_USERNAME_50WEBS"), "user"
    )
    pass_val = pick(
        (f"{prefix}PASS", f"{prefix}PASSWORD_50WEBS"),
        ("FTP_PASS", "FTP_PASSWORD_50WEBS"),
        "password",
    )
    return host_val, user_val, pass_val


# --------------------------------------------------------------------------- #
# client discovery
# --------------------------------------------------------------------------- #
def detect_client(which: Callable[[str], str | None] = shutil.which,
                  preferred: str = "auto") -> tuple[str | None, str | None]:
    """Return (client_name, path). ``("lftp", path)`` wins over curl."""
    if preferred in ("auto", "lftp"):
        path = which("lftp")
        if path:
            return "lftp", path
    if preferred in ("auto", "curl"):
        path = which("curl")
        if path:
            return "curl", path
    return None, None


# --------------------------------------------------------------------------- #
# parsing
# --------------------------------------------------------------------------- #
def _split_long_line(line: str) -> list[str]:
    """Split on runs of whitespace, but keep a date-time pair ('2026-12-24 20:59')
    as one token so classic Unix listings carry a usable modtime."""
    parts = line.split()
    out: list[str] = []
    i = 0
    while i < len(parts):
        tok = parts[i]
        if (len(tok) == 10 and tok[4] == "-" and tok[7] == "-"
                and i + 1 < len(parts) and len(parts[i + 1]) == 5 and parts[i + 1][2] == ":"):
            out.append(tok + "T" + parts[i + 1])
            i += 2
            continue
        out.append(tok)
        i += 1
    return out


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _date_span(tokens: list[str]) -> tuple[int, int] | None:
    """Locate the modtime inside a long-listing token list.

    Returns (first_index, last_index) inclusive, or None. Handles the merged
    ``2026-12-24T20:59`` form, the same date and time as two tokens, and the
    classic ``Dec 24 20:59`` triple.
    """
    for i, tok in enumerate(tokens):
        if len(tok) == 16 and tok[4] == "-" and tok[10] == "T":
            return i, i
        if len(tok) == 10 and tok[4] == "-" and tok[7] == "-" and i + 1 < len(tokens):
            nxt = tokens[i + 1]
            if len(nxt) == 5 and nxt[2] == ":":
                return i, i + 1
    for i in range(1, len(tokens) - 2):
        tok = tokens[i]
        if tok[:3] in _MONTHS and tok[:1].isalpha():
            day, clock = tokens[i + 1], tokens[i + 2]
            if len(day) <= 2 and day.isdigit() and len(clock) == 5 and clock[2] == ":":
                return i, i + 2
    return None


def parse_long_listing(text: str) -> tuple[list[dict], list[str]]:
    """Parse Unix-style ``ls -l`` / lftp ``cls -l`` output.

    The name is everything after the date field, so a name containing spaces
    survives intact. A symlink's ``-> target`` is dropped from the name.

    Returns (entries, unparsable_lines). Accepted shapes:

      lrwxrwxrwx 1 u g 12 2026-12-24T20:59 name -> target
      drwxr-xr-x 2 u g 4096 2026-12-24 20:59 name
      -rw-r--r-- 1 u g 1234 Dec 24 20:59 name
      -rw-r--r-- 1 u g 1234 20:59 name
      lrwxrwxrwx 1 u g 12 2026-12-24T20:59 name
    """
    entries: list[dict] = []
    bad: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if not line.strip():
            continue
        if line.startswith("total "):
            continue
        tokens = _split_long_line(line)
        if not tokens or len(tokens[0]) < 10 or tokens[0][0] not in "-dlbcps":
            bad.append(line)
            continue
        span = _date_span(tokens)
        if span is None:
            bad.append(line)
            continue
        head, name_part = tokens[:span[0]], tokens[span[1] + 1:]
        if not name_part:
            bad.append(line)
            continue
        if "->" in name_part:
            arrow = name_part.index("->")
            name = " ".join(name_part[:arrow]) if arrow else ""
        else:
            name = " ".join(name_part)
        if not name or name in (".", ".."):
            bad.append(line)
            continue
        perms = tokens[0]
        if perms[0] == "d":
            kind = "dir"
        elif perms[0] == "l":
            kind = "link"
        else:
            kind = "file"
        size = None
        for tok in reversed(head[1:]):
            if tok.isdigit():
                size = int(tok)
                break
        modtime = None
        if span[0] == span[1]:
            tok = tokens[span[0]]
            if len(tok) == 16 and tok[10] == "T":
                modtime = tok
        else:
            parts = tokens[span[0]:span[1] + 1]
            if len(parts) == 2 and tokens[span[0]][4:5] == "-":
                modtime = parts[0] + "T" + parts[1]
            else:
                modtime = " ".join(parts)
        entries.append({"name": name, "size": size, "modtime": modtime, "kind": kind})
    return entries, bad


def parse_name_listing(text: str) -> tuple[list[dict], list[str]]:
    """Parse a one-name-per-line listing (curl ``-l``). Anything that looks like a
    client error line is unparsable, never a file name."""
    entries: list[dict] = []
    bad: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if any(marker in low for marker in _AUTH_MARKERS + _CONNECTION_MARKERS):
            bad.append(line)
            continue
        if low.startswith(("curl:", "lftp:", "550 ", "530 ")):
            bad.append(line)
            continue
        entries.append({"name": line, "size": None, "modtime": None, "kind": "unknown"})
    return entries, bad


def sort_entries(entries: list[dict]) -> list[dict]:
    return sorted(entries, key=lambda e: (e.get("name") or "", e.get("kind") or ""))


# --------------------------------------------------------------------------- #
# command construction
# --------------------------------------------------------------------------- #
def _lftp_quote(value: str) -> str:
    """Quote for lftp's parser: it expands $ and ` inside double quotes."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("$", "\\$").replace("`", "\\`")
    return f'"{escaped}"'


def build_lftp_script(host: str, user: str, password: str, remote_dir: str,
                      verify_tls: bool = False, timeout: int = 20) -> str:
    lines = [
        f"set net:timeout {int(timeout)}",
        "set net:max-retries 1",
        "set ftp:ssl-force true",
        "set ftp:ssl-protect-data true",
        f"set ssl:verify-certificate {'yes' if verify_tls else 'no'}",
        "set cmd:fail-exit yes",
        "set ftp:passive-mode true",
        f"open -u {_lftp_quote(user)},{_lftp_quote(password)} {_lftp_quote(host)}",
        f"cd {_lftp_quote(remote_dir)}",
        "recls -l --time-style=long-iso",
        "bye",
    ]
    return "\n".join(lines) + "\n"


def build_curl_argv(client_path: str, host: str, remote_dir: str,
                    netrc_path: str, timeout: int = 20) -> list[str]:
    quoted_dir = "/".join(urllib.parse.quote(seg) for seg in remote_dir.split("/"))
    if not quoted_dir.startswith("/"):
        quoted_dir = "/" + quoted_dir
    if not quoted_dir.endswith("/"):
        quoted_dir += "/"
    return [
        client_path,
        "--silent",
        "--show-error",
        "--ftp-pasv",
        "--ssl-reqd",
        "--connect-timeout", str(timeout),
        "--max-time", str(max(timeout * 3, 60)),
        "--netrc-file", netrc_path,
        "-l",
        f"ftp://{host}{quoted_dir}",
    ]


def write_private_file(directory: str, name: str, content: str) -> str:
    """Create ``name`` inside ``directory`` readable only by the owner (0600)."""
    path = os.path.join(directory, name)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def classify_failure(text: str) -> str:
    low = (text or "").lower()
    if any(marker in low for marker in _AUTH_MARKERS):
        return FAIL_AUTH
    if any(marker in low for marker in _CONNECTION_MARKERS):
        return FAIL_CONNECTION
    return FAIL_CLIENT_ERROR


# --------------------------------------------------------------------------- #
# listing one directory
# --------------------------------------------------------------------------- #
Runner = Callable[[Sequence[str], int], tuple[int, str, str]]


def _default_runner(argv: Sequence[str], timeout: int) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        err = exc.stderr or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        if isinstance(err, bytes):
            err = err.decode("utf-8", "replace")
        return 124, out, (err + "\ntimed out").strip()


def list_directory(
    client: str,
    client_path: str,
    host: str,
    user: str,
    password: str,
    remote_dir: str,
    runner: Runner,
    verify_tls: bool = False,
    timeout: int = _DEFAULT_TIMEOUT,
) -> dict:
    """List one directory. Returns {entries, complete, error, error_class}.

    Never raises for a remote failure: the failure is part of the result, so the
    caller can tell "empty" from "unknown" instead of the two collapsing.
    """
    workdir = tempfile.mkdtemp(prefix="docroot_list_")
    try:
        if client == "lftp":
            script = build_lftp_script(host, user, password, remote_dir, verify_tls)
            script_path = write_private_file(workdir, "list.lftp", script)
            argv = [client_path, "-f", script_path]
            parser = parse_long_listing
        else:
            netrc = (
                f"machine {host}\nlogin {user}\npassword {password}\n"
            )
            netrc_path = write_private_file(workdir, "netrc", netrc)
            argv = build_curl_argv(client_path, host, remote_dir, netrc_path)
            parser = parse_name_listing

        rc, out, err = runner(argv, timeout)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    entries, bad = parser(out)

    if rc != 0:
        combined = (err + "\n" + out).strip()
        cls = classify_failure(combined)
        return {
            "entries": [],
            "complete": False,
            "error": f"client exited {rc}: {(err or out).strip().splitlines()[-1][:300] if (err or out).strip() else 'no output'}",
            "error_class": cls,
        }
    if bad:
        return {
            "entries": [],
            "complete": False,
            "error": f"{len(bad)} unparsable line(s), first: {bad[0][:200]}",
            "error_class": FAIL_UNPARSABLE,
        }
    if not entries:
        # rc 0 with nothing at all is indistinguishable from an empty directory to
        # the client, but we cannot prove which it was: refuse to call it complete.
        return {
            "entries": [],
            "complete": False,
            "error": "client exited 0 but produced no entries; cannot distinguish "
                     "an empty directory from a silently failed transfer",
            "error_class": FAIL_EMPTY_PARSE,
        }
    return {"entries": sort_entries(entries), "complete": True, "error": None,
            "error_class": None}


# --------------------------------------------------------------------------- #
# document assembly
# --------------------------------------------------------------------------- #
def aggregate_exit_code(results: dict) -> int:
    """0 only when every directory is complete."""
    if not results:
        return EXIT_USAGE
    if all(r["complete"] for r in results.values()):
        return EXIT_OK
    classes = {r.get("error_class") for r in results.values() if not r["complete"]}
    if classes <= {FAIL_AUTH, FAIL_CONNECTION}:
        return EXIT_AUTH
    return EXIT_UNPARSABLE


def build_document(
    remote_dirs: Sequence[str],
    results: dict,
    client: str | None,
    client_path: str | None,
    host: str,
    verify_tls: bool,
    generated_at: str | None = None,
) -> dict:
    exit_code = EXIT_NO_CLIENT if client is None else aggregate_exit_code(results)
    errors = []
    for d in remote_dirs:
        r = results.get(d) or {}
        if not r.get("complete"):
            errors.append({
                "remote_dir": d,
                "class": r.get("error_class") or FAIL_NO_CLIENT,
                "message": r.get("error") or "no client available",
            })
    remote_map = {}
    for d in sorted(remote_dirs):
        r = results.get(d) or {}
        remote_map[d] = r.get("entries") or []

    if client == "curl":
        sizes, kinds = False, False
    elif client == "lftp":
        sizes, kinds = True, True
    else:
        sizes, kinds = False, False

    doc = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "client": client,
        "client_path": client_path,
        "host": host,
        "tls_verified": bool(verify_tls),
        "complete": exit_code == EXIT_OK and bool(results),
        "exit_code": exit_code,
        "sizes": sizes,
        "kinds": kinds,
        "remote_dir": remote_map,
        "errors": errors,
        "requested_dirs": list(remote_dirs),
        "listing_tool": "remote_docroot_list.py",
    }
    return doc


def render(doc: dict) -> str:
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


# --------------------------------------------------------------------------- #
# before/after comparison
# --------------------------------------------------------------------------- #
DIFF_SCHEMA_VERSION = 1


class DiffError(Exception):
    """Two listing documents that cannot be compared, or a bad document."""


def _load_listing(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except OSError as exc:
        raise DiffError("cannot read %s: %s" % (path, exc)) from exc
    except json.JSONDecodeError as exc:
        raise DiffError("%s is not valid JSON: %s" % (path, exc)) from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("remote_dir"), dict):
        raise DiffError("%s is not a listing document (no remote_dir object)" % path)
    return doc


def compare_listings(before: dict, after: dict) -> dict:
    """Names that appeared or disappeared between two listing documents.

    Names only. WHICH of those names is a leftover is the reaper's rule set, not this
    tool's: a diff that also judged would silently disagree with whatever the sweep
    actually deletes, and the point of this mode is to check the sweep, not to repeat it.
    """
    for label, doc in (("before", before), ("after", after)):
        if doc.get("complete") is not True:
            raise DiffError(
                "%s listing is not complete (complete=%r, exit_code=%r); a partial "
                "listing cannot prove that a file appeared or disappeared"
                % (label, doc.get("complete"), doc.get("exit_code"))
            )
    before_dirs, after_dirs = set(before["remote_dir"]), set(after["remote_dir"])
    if before_dirs != after_dirs:
        raise DiffError(
            "docroots differ, so the two listings are not comparable: "
            "only_before=%s only_after=%s"
            % (sorted(before_dirs - after_dirs), sorted(after_dirs - before_dirs))
        )
    out = {}
    for directory in sorted(before_dirs):
        bnames = {e["name"] for e in before["remote_dir"][directory]}
        anames = {e["name"] for e in after["remote_dir"][directory]}
        out[directory] = {
            "appeared": sorted(anames - bnames),
            "disappeared": sorted(bnames - anames),
            "present_in_both": len(bnames & anames),
            "before_count": len(bnames),
            "after_count": len(anames),
        }
    return out


def build_diff_document(before: dict, after: dict, before_path: str, after_path: str,
                        generated_at: str | None = None) -> dict:
    diff = compare_listings(before, after)
    return {
        "schema_version": DIFF_SCHEMA_VERSION,
        "generated_at": generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "host": before.get("host") or after.get("host"),
        "before": {"path": before_path, "generated_at": before.get("generated_at")},
        "after": {"path": after_path, "generated_at": after.get("generated_at")},
        "docroots": diff,
        "appeared_total": sum(len(d["appeared"]) for d in diff.values()),
        "disappeared_total": sum(len(d["disappeared"]) for d in diff.values()),
    }


def render_diff(doc: dict) -> str:
    lines = ["before/after listing diff (names only, no classification)"]
    if doc.get("host"):
        lines.append("host: %s" % doc["host"])
    lines.append("before: %s (%s)" % (doc["before"]["path"], doc["before"]["generated_at"]))
    lines.append("after:  %s (%s)" % (doc["after"]["path"], doc["after"]["generated_at"]))
    for directory, d in doc["docroots"].items():
        lines.append("")
        lines.append(
            "%s: %d -> %d name(s), %d unchanged"
            % (directory, d["before_count"], d["after_count"], d["present_in_both"])
        )
        lines.append("  disappeared: %d" % len(d["disappeared"]))
        for name in d["disappeared"]:
            lines.append("    - %s" % name)
        lines.append("  appeared: %d" % len(d["appeared"]))
        for name in d["appeared"]:
            lines.append("    + %s" % name)
    lines.append("")
    lines.append("totals: disappeared=%d appeared=%d"
                 % (doc["disappeared_total"], doc["appeared_total"]))
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _reject_password_argv(argv: Sequence[str]) -> None:
    for token in argv:
        low = token.lower()
        if low in ("-p", "--pass", "--password", "--passwd") or low.startswith(("--pass=", "--password=")):
            raise CredentialError(
                "passwords must not be passed on the command line (visible in ps and "
                "shell history); use --env-prefix or --secrets-file"
            )


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Deterministic FTPS listing of one or more remote docroots, "
                    "or a before/after comparison of two such listings.",
        epilog="Exit 0 complete/comparable, 2 auth/connection, 3 unparsable/partial/"
               "not comparable, 4 no client, 64 usage.",
    )
    p.add_argument("--host", help="FTP host (default: ${PREFIX}HOST or ${PREFIX}SERVER)")
    p.add_argument("--user", help="FTP user (default: ${PREFIX}USER)")
    p.add_argument("--env-prefix", default="FTP_",
                   help="env var prefix for HOST/USER/PASS lookups (default FTP_)")
    p.add_argument("--secrets-file", help="KEY=VALUE file holding FTP_HOST/FTP_USER/FTP_PASS")
    p.add_argument("--remote-dir", action="append", default=[], metavar="PATH",
                   help="remote directory to list; repeatable (required unless --diff)")
    p.add_argument("--diff", nargs=2, metavar=("BEFORE", "AFTER"), default=None,
                   help="compare two listing JSON documents instead of listing; "
                        "prints what appeared and disappeared, names only")
    p.add_argument("--format", choices=("json", "text"), default="json",
                   help="output format for --diff (listing mode is always JSON)")
    p.add_argument("--client", choices=("auto", "lftp", "curl"), default="auto",
                   help="force a client instead of preferring lftp (default auto)")
    p.add_argument("--verify-tls", action="store_true",
                   help="verify the FTPS certificate (50webs presents an unverifiable chain)")
    p.add_argument("--timeout", type=int, default=_DEFAULT_TIMEOUT,
                   help="per-directory client timeout in seconds (default 90)")
    p.add_argument("--generated-at", help="override generated_at (deterministic fixtures)")
    p.add_argument("--json-out", help="also write the JSON document here")
    return p.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    env: dict | None = None,
    which: Callable[[str], str | None] = shutil.which,
    runner: Runner | None = None,
) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        _reject_password_argv(argv)
    except CredentialError as exc:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "complete": False,
                          "exit_code": EXIT_USAGE, "errors": [{"class": "usage",
                                                              "message": str(exc)}]},
                         indent=2, sort_keys=True))
        return EXIT_USAGE

    args = _parse_args(argv)
    if args.diff:
        return _run_diff(args)
    if args.format != "json":
        print(json.dumps({"schema_version": SCHEMA_VERSION, "complete": False,
                          "exit_code": EXIT_USAGE,
                          "errors": [{"class": "usage",
                                      "message": "--format only applies to --diff; a "
                                                 "listing is always the JSON document"}]},
                         indent=2, sort_keys=True))
        return EXIT_USAGE
    if not args.remote_dir:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "complete": False,
                          "exit_code": EXIT_USAGE,
                          "errors": [{"class": "usage",
                                      "message": "at least one --remote-dir is required "
                                                 "(or use --diff BEFORE AFTER)"}]},
                         indent=2, sort_keys=True))
        return EXIT_USAGE

    runner = runner or _default_runner
    try:
        host, user, password = resolve_credentials(
            args.host, args.user, args.env_prefix, args.secrets_file, env=env
        )
    except CredentialError as exc:
        doc = build_document(args.remote_dir, {}, None, None, args.host or "", args.verify_tls,
                             args.generated_at)
        doc["exit_code"] = EXIT_USAGE
        doc["errors"] = [{"remote_dir": d, "class": "usage", "message": str(exc)}
                         for d in args.remote_dir]
        print(render(doc))
        return EXIT_USAGE

    client, client_path = detect_client(which, args.client)
    results: dict = {}
    if client is None:
        for d in args.remote_dir:
            results[d] = {"entries": [], "complete": False,
                          "error": "neither lftp nor curl found on PATH",
                          "error_class": FAIL_NO_CLIENT}
        doc = build_document(args.remote_dir, results, None, None, host, args.verify_tls,
                             args.generated_at)
        text = render(doc)
        print(text)
        if args.json_out:
            with open(args.json_out, "w", encoding="utf-8") as fh:
                fh.write(text)
        return EXIT_NO_CLIENT

    for d in args.remote_dir:
        results[d] = list_directory(
            client, client_path, host, user, password, d, runner,
            verify_tls=args.verify_tls, timeout=args.timeout,
        )

    doc = build_document(args.remote_dir, results, client, client_path, host,
                         args.verify_tls, args.generated_at)
    text = render(doc)
    print(text)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            fh.write(text)
    return doc["exit_code"]


def _run_diff(args: argparse.Namespace) -> int:
    """Compare two listing documents. No credentials, no network, no deletion."""
    before_path, after_path = args.diff
    try:
        before = _load_listing(before_path)
        after = _load_listing(after_path)
        doc = build_diff_document(before, after, before_path, after_path,
                                  args.generated_at)
    except DiffError as exc:
        payload = {"schema_version": DIFF_SCHEMA_VERSION, "comparable": False,
                   "exit_code": EXIT_UNPARSABLE,
                   "errors": [{"class": "diff", "message": str(exc)}]}
        if args.format == "text":
            print("REFUSED: %s" % exc)
        else:
            print(json.dumps(payload, indent=2, sort_keys=True))
        return EXIT_UNPARSABLE
    text = render_diff(doc) if args.format == "text" else render(doc)
    print(text, end="")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            fh.write(render(doc))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
