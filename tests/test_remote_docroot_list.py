"""Offline tests for tools/remote_docroot_list.py.

No network, no FTP, no credentials. Every case feeds a stubbed runner (the
callable that would spawn lftp/curl) and a stubbed ``which``, so the tool's
decisions - which client, what counts as complete, what exit code - are executed
for real while no socket is ever opened.

The behaviours pinned here are the ones a reaper (tools/reap_web_tmp_scripts.py in
PR #2709, which deletes) has to be able to trust:
  * a long listing parses to name/size/modtime/kind, sorted;
  * an auth failure is exit 2 and is NEVER reported as an empty (exit 0) list;
  * an incomplete listing says so in the document and never exits 0;
  * no client at all is exit 4, not a silent empty docroot;
  * credentials never appear in a client's argv.

And the ``--diff`` mode, which is the proof a sweep needs and a deleter cannot
produce about itself:
  * a name that disappeared and a name that appeared are reported separately;
  * a partial listing is refused as evidence (exit 3), never diffed;
  * two listings of different docroots are refused as not comparable;
  * the diff names files and classifies nothing - the reaper owns the rules.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools import remote_docroot_list as rdl  # noqa: E402


LFTP_LONG = """\
-rw-r--r--    1 ejaguiar1 ejaguiar1     4845 2026-12-24 20:59 index.html
-rw-r--r--    1 ejaguiar1 ejaguiar1      512 2026-12-24 20:58 db_export_tmp.php
-rw-r--r--    1 ejaguiar1 ejaguiar1      128 2026-12-24 20:57 _opsprobe_abc.php
drwxr-xr-x    2 ejaguiar1 ejaguiar1     4096 2026-12-24 20:56 _sync_tmp
lrwxrwxrwx    1 ejaguiar1 ejaguiar1       11 2026-12-24 20:55 latest -> index.html
"""


def _which_factory(available):
    def which(name):
        return f"/usr/bin/{name}" if name in available else None
    return which


def _runner_factory(rc=0, out="", err="", record=None):
    def runner(argv, timeout):
        if record is not None:
            record.append(list(argv))
        return rc, out, err
    return runner


def _run(argv, monkeypatch, env=None, available=("lftp", "curl"), runner=None):
    """Invoke main() with credentials in the environment only."""
    base_env = {"FTP_HOST": "ftps2.50webs.com", "FTP_USER": "ejaguiar1",
                "FTP_PASS": "s3cret"}
    if env:
        base_env.update(env)
    for key in ("FTP_HOST", "FTP_USER", "FTP_PASS", "FTP_SERVER", "FTP_SECRETS_FILE"):
        monkeypatch.delenv(key, raising=False)
    return rdl.main(
        argv,
        env=base_env,
        which=_which_factory(available),
        runner=runner or _runner_factory(0, LFTP_LONG),
    )


# --------------------------------------------------------------------------- #
# parsing
# --------------------------------------------------------------------------- #
def test_long_listing_parses_name_size_modtime_kind_and_sorts():
    entries, bad = rdl.parse_long_listing(LFTP_LONG)
    assert bad == []
    by_name = {e["name"]: e for e in entries}
    assert by_name["index.html"]["size"] == 4845
    assert by_name["index.html"]["modtime"] == "2026-12-24T20:59"
    assert by_name["index.html"]["kind"] == "file"
    assert by_name["_sync_tmp"]["kind"] == "dir"
    assert by_name["latest"]["kind"] == "link"
    assert by_name["latest"]["name"] == "latest"          # '-> index.html' dropped
    assert [e["name"] for e in rdl.sort_entries(entries)] == sorted(by_name)


def test_long_listing_keeps_a_name_with_spaces_and_classic_dates():
    text = (
        "-rw-r--r-- 1 u g 12 Dec 24 20:59 keep me _tmp.php\n"
        "-rw-r--r-- 1 u g 99 2026-12-24T20:59 plain_tmp.php\n"
    )
    entries, bad = rdl.parse_long_listing(text)
    assert bad == []
    names = {e["name"]: e for e in entries}
    assert "keep me _tmp.php" in names
    assert names["keep me _tmp.php"]["modtime"] == "Dec 24 20:59"
    assert names["plain_tmp.php"]["modtime"] == "2026-12-24T20:59"


def test_unparsable_line_is_reported_not_dropped():
    entries, bad = rdl.parse_long_listing("not a listing line at all\n")
    assert entries == []
    assert bad == ["not a listing line at all"]


def test_name_listing_rejects_client_error_lines():
    entries, bad = rdl.parse_name_listing("index.html\ncurl: (67) Login denied\n")
    assert [e["name"] for e in entries] == ["index.html"]
    assert bad == ["curl: (67) Login denied"]


# --------------------------------------------------------------------------- #
# client selection
# --------------------------------------------------------------------------- #
def test_lftp_is_preferred_over_curl():
    assert rdl.detect_client(_which_factory({"lftp", "curl"})) == ("lftp", "/usr/bin/lftp")


def test_curl_is_the_documented_fallback():
    assert rdl.detect_client(_which_factory({"curl"})) == ("curl", "/usr/bin/curl")


def test_no_client_reports_no_client_not_a_clean_listing(monkeypatch, capsys):
    rc = _run(["--remote-dir", "/site"], monkeypatch, available=())
    assert rc == rdl.EXIT_NO_CLIENT
    doc = json.loads(capsys.readouterr().out)
    assert doc["exit_code"] == rdl.EXIT_NO_CLIENT
    assert doc["complete"] is False
    assert doc["client"] is None
    assert doc["errors"][0]["class"] == rdl.FAIL_NO_CLIENT


# --------------------------------------------------------------------------- #
# failure classification
# --------------------------------------------------------------------------- #
def test_auth_failure_is_exit_2_and_never_an_empty_listing(monkeypatch, capsys):
    runner = _runner_factory(rc=1, out="", err="530 Login authentication failed")
    rc = _run(["--remote-dir", "/site"], monkeypatch, runner=runner)
    captured = capsys.readouterr().out
    doc = json.loads(captured)
    assert rc == rdl.EXIT_AUTH
    assert doc["exit_code"] == rdl.EXIT_AUTH
    assert doc["complete"] is False
    assert doc["remote_dir"]["/site"] == []
    assert doc["errors"][0]["class"] == rdl.FAIL_AUTH
    # the distinction that matters: no exit 0 and no "complete" for an auth error
    assert doc["exit_code"] != 0


def test_connect_failure_is_exit_2(monkeypatch, capsys):
    runner = _runner_factory(rc=1, out="", err="Could not resolve host: nope.invalid")
    rc = _run(["--remote-dir", "/site"], monkeypatch, runner=runner)
    doc = json.loads(capsys.readouterr().out)
    assert rc == rdl.EXIT_AUTH
    assert doc["errors"][0]["class"] == rdl.FAIL_CONNECTION


def test_garbage_output_is_exit_3_not_complete(monkeypatch, capsys):
    runner = _runner_factory(rc=0, out="<html>500 Server error!</html>\n", err="")
    rc = _run(["--remote-dir", "/site"], monkeypatch, runner=runner)
    doc = json.loads(capsys.readouterr().out)
    assert rc == rdl.EXIT_UNPARSABLE
    assert doc["complete"] is False
    assert doc["errors"][0]["class"] == rdl.FAIL_UNPARSABLE


def test_empty_client_output_is_incomplete_not_clean(monkeypatch, capsys):
    """Exit 0 with no output cannot prove an empty directory, so it must not claim one."""
    runner = _runner_factory(rc=0, out="", err="")
    rc = _run(["--remote-dir", "/site"], monkeypatch, runner=runner)
    doc = json.loads(capsys.readouterr().out)
    assert rc == rdl.EXIT_UNPARSABLE
    assert doc["complete"] is False
    assert doc["errors"][0]["class"] == rdl.FAIL_EMPTY_PARSE


def test_partial_listing_across_two_dirs_is_not_complete(monkeypatch, capsys):
    """One docroot fine, one failing: the document must not read as a clean sweep."""
    calls = {"n": 0}

    def runner(argv, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            return 0, LFTP_LONG, ""
        return 1, "", "530 Login authentication failed"

    rc = _run(["--remote-dir", "/site", "--remote-dir", "/site/_sync_tmp"],
              monkeypatch, runner=runner)
    doc = json.loads(capsys.readouterr().out)
    # The code names the worst failure class (auth here); `complete` is what marks
    # the listing as partial, which is the flag the reaper refuses on.
    assert rc == rdl.EXIT_AUTH
    assert doc["complete"] is False
    assert doc["remote_dir"]["/site"]                # the good half survives
    assert doc["remote_dir"]["/site/_sync_tmp"] == []
    classes = {e["remote_dir"]: e["class"] for e in doc["errors"]}
    assert classes == {"/site/_sync_tmp": rdl.FAIL_AUTH}


def test_complete_listing_is_exit_0_and_deterministic(monkeypatch, capsys):
    argv = ["--remote-dir", "/site", "--generated-at", "2026-12-24T21:00:00Z"]
    assert _run(argv, monkeypatch) == rdl.EXIT_OK
    first = capsys.readouterr().out
    assert _run(argv, monkeypatch) == rdl.EXIT_OK
    second = capsys.readouterr().out
    assert first == second                        # same input -> byte-identical document
    doc = json.loads(first)
    assert doc["schema_version"] == rdl.SCHEMA_VERSION
    assert doc["complete"] is True and doc["exit_code"] == 0
    assert doc["client"] == "lftp"
    assert doc["sizes"] is True and doc["kinds"] is True
    names = [e["name"] for e in doc["remote_dir"]["/site"]]
    assert names == sorted(names)
    assert "_opsprobe_abc.php" in names


def test_curl_fallback_document_marks_sizes_and_kinds_unknown(monkeypatch, capsys):
    runner = _runner_factory(rc=0, out="index.html\ndb_export_tmp.php\n", err="")
    rc = _run(["--remote-dir", "/site"], monkeypatch,
              available=("curl",), runner=runner)
    doc = json.loads(capsys.readouterr().out)
    assert rc == rdl.EXIT_OK
    assert doc["client"] == "curl"
    assert doc["sizes"] is False and doc["kinds"] is False
    assert [e["name"] for e in doc["remote_dir"]["/site"]] == [
        "db_export_tmp.php", "index.html"]


# --------------------------------------------------------------------------- #
# credentials
# --------------------------------------------------------------------------- #
def test_password_never_appears_in_client_argv(monkeypatch, tmp_path):
    record = []
    runner = _runner_factory(0, LFTP_LONG, record=record)
    _run(["--remote-dir", "/site"], monkeypatch, runner=runner)
    assert record, "the runner must have been called"
    flat = " ".join(" ".join(a) for a in record)
    assert "s3cret" not in flat


def test_password_on_argv_is_refused(monkeypatch, capsys):
    rc = _run(["--remote-dir", "/site", "--pass", "s3cret"], monkeypatch)
    assert rc == rdl.EXIT_USAGE
    out = capsys.readouterr().out
    assert "s3cret" not in out
    assert json.loads(out)["exit_code"] == rdl.EXIT_USAGE


def test_credentials_come_from_a_secrets_file(monkeypatch, tmp_path, capsys):
    secrets = tmp_path / "ftp.env"
    secrets.write_text("FTP_USER=fromfile\nFTP_PASS=filepass\n", encoding="utf-8")
    runner = _runner_factory(0, LFTP_LONG)

    def which(name):
        return f"/usr/bin/{name}" if name == "lftp" else None

    rc = rdl.main(
        ["--host", "ftps2.50webs.com", "--secrets-file", str(secrets),
         "--remote-dir", "/site"],
        env={},
        which=which,
        runner=runner,
    )
    assert rc == rdl.EXIT_OK
    doc = json.loads(capsys.readouterr().out)
    assert doc["complete"] is True
    assert "filepass" not in json.dumps(doc)


def test_missing_credentials_is_usage_not_a_clean_listing(monkeypatch, capsys):
    def which(name):
        return f"/usr/bin/{name}"
    rc = rdl.main(["--remote-dir", "/site"], env={}, which=which,
                  runner=_runner_factory(0, LFTP_LONG))
    doc = json.loads(capsys.readouterr().out)
    assert rc == rdl.EXIT_USAGE
    assert doc["complete"] is False


def test_lftp_script_forces_ftps_and_never_verifies_by_default():
    script = rdl.build_lftp_script("h", "u", "p", "/site")
    assert "set ftp:ssl-force true" in script
    assert "set ssl:verify-certificate no" in script
    assert "recls -l" in script                  # cache bypass: a stale cache would lie
    assert "set cmd:fail-exit yes" in script


def test_lftp_password_with_specials_is_escaped_not_executed():
    script = rdl.build_lftp_script("h", "u", 'pa"ss$word`x`', "/site")
    assert '\\"' in script and "\\$" in script and "\\`" in script
    assert "pa\"ss$word`x`" not in script


# --------------------------------------------------------------------------- #
# --diff: before/after proof
# --------------------------------------------------------------------------- #
DOCROOT = "/findtorontoevents.ca"


def _listing_doc(names, *, remote_dir=DOCROOT, complete=True, exit_code=0, errors=()):
    """The exact shape build_document() emits, built without a client."""
    return {
        "schema_version": rdl.SCHEMA_VERSION,
        "generated_at": "2026-12-24T21:00:00Z",
        "client": "lftp",
        "client_path": "/usr/bin/lftp",
        "host": "ftps2.50webs.com",
        "tls_verified": False,
        "complete": complete,
        "exit_code": exit_code,
        "sizes": True,
        "kinds": True,
        "remote_dir": {remote_dir: [
            {"name": n, "size": 10, "modtime": "2026-12-24T20:59", "kind": "file"}
            for n in names
        ]},
        "errors": list(errors),
        "requested_dirs": [remote_dir],
        "listing_tool": "remote_docroot_list.py",
    }


def _write_doc(tmp_path, name, doc):
    path = tmp_path / name
    path.write_text(json.dumps(doc), encoding="utf-8")
    return str(path)


def _diff(before, after, *extra, env=None, which=None, runner=None):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = rdl.main(["--diff", before, after, *extra],
                      env=env, which=which, runner=runner)
    return rc, out.getvalue()


def _diff_error(out):
    """The message of a refused diff, or "" when the output is not a refusal."""
    try:
        return json.loads(out)["errors"][0]["message"]
    except (json.JSONDecodeError, KeyError, IndexError):
        return ""


def test_diff_reports_what_appeared_and_what_disappeared(tmp_path):
    before = _write_doc(tmp_path, "before.json", _listing_doc([
        "_probe.php", "db_export_tmp.php", "index.html",
    ]))
    after = _write_doc(tmp_path, "after.json", _listing_doc([
        "index.html", "brand_new_tmp.php",
    ]))
    rc, out = _diff(before, after)
    assert rc == rdl.EXIT_OK
    doc = json.loads(out)
    d = doc["docroots"][DOCROOT]
    assert d["disappeared"] == ["_probe.php", "db_export_tmp.php"]
    assert d["appeared"] == ["brand_new_tmp.php"]
    assert d["present_in_both"] == 1
    assert (doc["disappeared_total"], doc["appeared_total"]) == (2, 1)


def test_diff_proves_a_sweep_that_did_nothing(tmp_path):
    """The failure a deleter cannot report about itself: same names before and after."""
    before = _write_doc(tmp_path, "b.json", _listing_doc(["_probe.php"]))
    after = _write_doc(tmp_path, "a.json", _listing_doc(["_probe.php"]))
    rc, out = _diff(before, after)
    assert rc == rdl.EXIT_OK
    d = json.loads(out)["docroots"][DOCROOT]
    assert d["disappeared"] == [] and d["appeared"] == []
    assert d["present_in_both"] == 1


def test_diff_refuses_a_partial_before_listing(tmp_path):
    before = _write_doc(tmp_path, "b.json", _listing_doc(
        [], complete=False, exit_code=2,
        errors=[{"remote_dir": DOCROOT, "class": "auth", "message": "530 Login authentication failed"}]))
    after = _write_doc(tmp_path, "a.json", _listing_doc([]))
    rc, out = _diff(before, after)
    assert rc == rdl.EXIT_UNPARSABLE          # not 0: it proved nothing
    doc = json.loads(out)
    assert doc["comparable"] is False
    assert "before listing is not complete" in doc["errors"][0]["message"]


def test_diff_refuses_a_partial_after_listing(tmp_path):
    before = _write_doc(tmp_path, "b.json", _listing_doc(["_probe.php"]))
    after = _write_doc(tmp_path, "a.json", _listing_doc(
        [], complete=False, exit_code=3,
        errors=[{"remote_dir": DOCROOT, "class": "empty_parse", "message": "0 lines"}]))
    rc, out = _diff(before, after, "--format", "text")
    assert rc == rdl.EXIT_UNPARSABLE
    assert "REFUSED" in out and "after listing is not complete" in out


def test_diff_refuses_mismatched_docroots(tmp_path):
    before = _write_doc(tmp_path, "b.json", _listing_doc(["_probe.php"]))
    after = _write_doc(tmp_path, "a.json", _listing_doc(["_probe.php"], remote_dir="/tdotevent.ca"))
    rc, out = _diff(before, after)
    assert rc == rdl.EXIT_UNPARSABLE
    assert "not comparable" in _diff_error(out)


def test_diff_handles_several_docroots_in_one_pair(tmp_path):
    before = {
        "schema_version": rdl.SCHEMA_VERSION, "generated_at": "t0", "host": "h",
        "complete": True, "exit_code": 0,
        "remote_dir": {DOCROOT: [{"name": "a_tmp.php", "size": 1, "modtime": "", "kind": "file"}],
                       DOCROOT + "/_sync_tmp": [{"name": "payload.b64", "size": 2,
                                                 "modtime": "", "kind": "file"}]},
    }
    after = {
        "schema_version": rdl.SCHEMA_VERSION, "generated_at": "t1", "host": "h",
        "complete": True, "exit_code": 0,
        "remote_dir": {DOCROOT: [],
                       DOCROOT + "/_sync_tmp": []},
    }
    rc, out = _diff(_write_doc(tmp_path, "b.json", before),
                    _write_doc(tmp_path, "a.json", after))
    assert rc == rdl.EXIT_OK
    doc = json.loads(out)
    assert doc["docroots"][DOCROOT]["disappeared"] == ["a_tmp.php"]
    assert doc["docroots"][DOCROOT + "/_sync_tmp"]["disappeared"] == ["payload.b64"]
    assert doc["disappeared_total"] == 2


def test_diff_names_files_and_classifies_nothing(tmp_path):
    """The reaper owns the rules; a diff that also judged could silently disagree."""
    before = _write_doc(tmp_path, "b.json", _listing_doc(["_fwd_read_tmp.php", "x.php"]))
    after = _write_doc(tmp_path, "a.json", _listing_doc(["x.php"]))
    rc, out = _diff(before, after)
    assert rc == rdl.EXIT_OK
    doc = json.loads(out)
    # _fwd_read_tmp.php IS reported: the diff is evidence, the keep-list is policy.
    assert doc["docroots"][DOCROOT]["disappeared"] == ["_fwd_read_tmp.php"]
    assert not any(k in doc for k in ("removed", "orphans", "kept", "safe_to_delete"))


def test_diff_text_output_is_readable(tmp_path):
    before = _write_doc(tmp_path, "b.json", _listing_doc(["_probe.php", "keep.php"]))
    after = _write_doc(tmp_path, "a.json", _listing_doc(["keep.php"]))
    rc, out = _diff(before, after, "--format", "text")
    assert rc == rdl.EXIT_OK
    assert "disappeared: 1" in out and "- _probe.php" in out
    assert "totals: disappeared=1 appeared=0" in out


def test_emptied_docroot_and_blind_listing_are_the_same_payload(tmp_path):
    """A finished sweep and a listing that proved nothing are ONE document shape.

    Both list zero names in the same docroot. Nothing in ``remote_dir`` separates
    them, so the only field a diff may arbitrate on is ``complete`` - not the name
    count, not ``generated_at``, not the file the document came from.
    """
    emptied_before = _write_doc(tmp_path, "before.json", _listing_doc(["_probe.php"]))
    emptied_after = _write_doc(tmp_path, "after.json", _listing_doc([]))
    blind_after = _write_doc(tmp_path, "blind.json", _listing_doc(
        [], complete=False, exit_code=3,
        errors=[{"remote_dir": DOCROOT, "class": rdl.FAIL_EMPTY_PARSE,
                 "message": "client exited 0 but produced no entries"}]))

    as_docs = [_listing_doc([])["remote_dir"],
               _listing_doc([], complete=False, exit_code=3)["remote_dir"]]
    assert as_docs[0] == as_docs[1]     # identical payload; only complete/exit_code differ

    rc_complete, out_complete = _diff(emptied_before, emptied_after)
    rc_blind, out_blind = _diff(emptied_before, blind_after)

    assert rc_complete == rdl.EXIT_OK
    assert json.loads(out_complete)["docroots"][DOCROOT]["disappeared"] == ["_probe.php"]

    assert rc_blind == rdl.EXIT_UNPARSABLE         # refused, not "nothing disappeared"
    assert json.loads(out_blind)["comparable"] is False
    assert "after listing is not complete" in _diff_error(out_blind)


def test_complete_is_the_arbiter_not_exit_code_or_name_count(tmp_path):
    """``complete`` decides; ``exit_code`` only explains. Both directions pinned."""
    # A complete listing with a stale non-zero exit_code is still evidence.
    before = _write_doc(tmp_path, "b.json", _listing_doc(["gone.php"]))
    after = _write_doc(tmp_path, "a.json", _listing_doc([], exit_code=3))
    rc, out = _diff(before, after)
    assert rc == rdl.EXIT_OK
    assert json.loads(out)["docroots"][DOCROOT]["disappeared"] == ["gone.php"]

    # An incomplete listing that claims exit 0 proves nothing and is still refused.
    before2 = _write_doc(tmp_path, "b2.json", _listing_doc(["gone.php"]))
    after2 = _write_doc(tmp_path, "a2.json", _listing_doc([], complete=False, exit_code=0))
    rc2, out2 = _diff(before2, after2)
    assert rc2 == rdl.EXIT_UNPARSABLE
    assert "after listing is not complete" in _diff_error(out2)


def test_a_real_emptied_subtree_cannot_be_proven_by_this_pair(monkeypatch, capsys, tmp_path):
    """End to end with the lister's own output: the conservative refusal is the answer.

    The lister marks rc 0 with no entries ``complete: false`` because an emptied
    directory and a silently failed transfer are indistinguishable from the client.
    So a sweep whose result is an EMPTY ``_sync_tmp`` cannot be confirmed by
    before/after diffing alone - it comes back exit 3, naming the reason. That is the
    honest outcome, and this test is what keeps it from being "fixed" into a guess.
    """
    runner = _runner_factory(rc=0, out="", err="")
    rc = _run(["--remote-dir", DOCROOT], monkeypatch, runner=runner)
    capped = capsys.readouterr().out
    after_doc = json.loads(capped)
    assert rc == rdl.EXIT_UNPARSABLE
    assert after_doc["complete"] is False
    assert after_doc["remote_dir"][DOCROOT] == []

    after = _write_doc(tmp_path, "after.json", after_doc)
    before = _write_doc(tmp_path, "before.json", _listing_doc(["_probe.php", "x.php"]))
    diff_rc, out = _diff(before, after)
    assert diff_rc == rdl.EXIT_UNPARSABLE
    assert "after listing is not complete" in _diff_error(out)


def test_diff_refuses_a_file_that_is_not_a_listing(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{\"remote_dir\": []}", encoding="utf-8")
    good = _write_doc(tmp_path, "a.json", _listing_doc([]))
    rc, out = _diff(str(bad), good)
    assert rc == rdl.EXIT_UNPARSABLE
    assert "no remote_dir object" in _diff_error(out)


def test_diff_refuses_missing_and_unparsable_files(tmp_path):
    good = _write_doc(tmp_path, "a.json", _listing_doc([]))
    rc, out = _diff(str(tmp_path / "nope.json"), good)
    assert rc == rdl.EXIT_UNPARSABLE and "cannot read" in _diff_error(out)
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    rc, out = _diff(str(broken), good)
    assert rc == rdl.EXIT_UNPARSABLE and "not valid JSON" in _diff_error(out)


def test_format_text_without_diff_is_a_usage_error(monkeypatch, capsys):
    """--format is a diff flag; accepting it silently in listing mode would lie."""
    rc = _run(["--remote-dir", "/site", "--format", "text"], monkeypatch)
    doc = json.loads(capsys.readouterr().out)
    assert rc == rdl.EXIT_USAGE
    assert "--format only applies to --diff" in doc["errors"][0]["message"]


def test_diff_makes_no_client_call_and_needs_no_credentials(tmp_path):
    """--diff cannot touch a host: no client on PATH, no runner, no credentials."""
    def explode(*_a, **_k):
        raise AssertionError("--diff must not list anything")

    before = _write_doc(tmp_path, "b.json", _listing_doc(["old_tmp.php"]))
    after = _write_doc(tmp_path, "a.json", _listing_doc(["new_tmp.php"]))
    rc, out = _diff(before, after, env={}, which=explode, runner=explode)
    assert rc == rdl.EXIT_OK
    d = json.loads(out)["docroots"][DOCROOT]
    assert d["disappeared"] == ["old_tmp.php"] and d["appeared"] == ["new_tmp.php"]
