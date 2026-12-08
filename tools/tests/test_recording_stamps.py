"""Pytest suite for tools/check_recording_stamps.py.

Pins the two halves of kanban t_808df6f2:

* a published RECORDING stamp (generated_at / regenerated_at / vintage ...)
  more than 60 s ahead of now fails, naming the field, the value and the skew;
* an EVENT stamp (expires_ts / stale_after / next_run / maturity) in the future
  still passes - that false positive is what would make the gate red on every
  open pick, so both directions are asserted with real exit codes.

Also pins the emitter lint (local clock + literal Z, aware isoformat + Z, JS
slice(0,16) + Z) and asserts the live source tree is clean.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "check_recording_stamps.py"
sys.path.insert(0, str(ROOT))

from tools.check_recording_stamps import (  # noqa: E402
    RECORDING_FIELDS,
    check_document,
    check_html,
    check_page_agreement,
    parse_iso,
    scan_emitters,
)

NOW_TEXT = "2026-12-08T12:29:00Z"
NOW = parse_iso(NOW_TEXT)
TOL = 60.0


def _hub(generated_at="2026-12-08T12:28:30+00:00", expires="2026-12-15T12:28:30+00:00"):
    """A hub shaped like the published one: recording stamps + an open pick."""
    return {
        "protocol": "strategy-record/v1",
        "generated_at": generated_at,
        "open_picks": [{
            "row_id": "R18",
            "expires_ts": expires,
            "stale_after": "2026-12-08T13:29:00Z",
            "next_run": "2026-12-08T14:00:00Z",
            "maturity": "2026-12-20T00:00:00Z",
        }],
        "strategies": [{"id": "R18", "generated_at": generated_at}],
    }


def _write(tmp_path, name, payload):
    path = tmp_path / name
    path.write_text(json.dumps(payload) if not isinstance(payload, str) else payload,
                    encoding="utf-8")
    return path


def _run(*args):
    return subprocess.run([sys.executable, str(TOOL)] + [str(a) for a in args],
                          capture_output=True, text=True)


# ── parsing ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("raw,expected", [
    ("2026-12-08T17:55Z", NOW.replace(hour=17, minute=55)),
    ("2026-12-08T12:29:00+00:00", NOW),
    ("2026-12-08 12:29:00", NOW),          # naive -> UTC
    ("2026-12-08T07:29:00-05:00", NOW),    # offset normalised
])
def test_parse_iso(raw, expected):
    assert parse_iso(raw) == expected


def test_parse_iso_flags_double_timezone_suffix():
    with pytest.raises(ValueError, match="double timezone suffix"):
        parse_iso("2026-12-08T12:29:00+00:00Z")


# ── the allow-list itself ────────────────────────────────────────────────
def test_event_fields_are_not_recording_fields():
    for event_field in ("expires_ts", "stale_after", "next_run", "maturity",
                        "hold_until", "entry_ts", "exit_ts"):
        assert event_field not in RECORDING_FIELDS


# ── recording time in the future -> red ──────────────────────────────────
def test_future_generated_at_fails_with_field_value_and_skew():
    findings, _summary = check_document("hub", _hub(generated_at="2026-12-08T13:29:30+00:00"),
                                        NOW, TOL)
    errors = [f for f in findings if f["severity"] == "error"]
    assert errors, findings
    message = errors[0]["detail"]
    assert "generated_at" in errors[0]["location"]
    assert "2026-12-08T13:29:30+00:00" in message
    assert "+1.01h" in message or "+1.0" in message


def test_five_hour_vintage_in_the_future_is_red():
    """The peer report: a page pinning 17:55Z when UTC was 12:29Z."""
    findings, _ = check_document("hub", _hub(generated_at="2026-12-08T17:55:00Z"), NOW, TOL)
    errors = [f for f in findings if f["severity"] == "error"]
    assert len(errors) == 2  # top-level and the row copy
    assert abs(errors[0]["skew_seconds"] - 5.4333 * 3600) < 60


# ── event time in the future -> green (the crux) ─────────────────────────
def test_future_event_stamps_pass():
    findings, summary = check_document("hub", _hub(), NOW, TOL)
    assert [f for f in findings if f["severity"] == "error"] == []
    assert summary["recording_stamps"] == 2


def test_mutation_shift_expires_ts_plus_one_hour_stays_green(tmp_path):
    hub = _hub()
    hub["open_picks"][0]["expires_ts"] = "2026-12-08T13:29:00Z"   # +1h
    hub["open_picks"][0]["stale_after"] = "2026-12-08T13:29:00Z"
    hub["open_picks"][0]["next_run"] = "2026-12-08T13:29:00Z"
    path = _write(tmp_path, "hub.json", hub)
    result = _run("--hub", path, "--now", NOW_TEXT)
    assert result.returncode == 0, result.stdout


def test_mutation_shift_generated_at_plus_one_hour_is_red(tmp_path):
    path = _write(tmp_path, "hub.json", _hub(generated_at="2026-12-08T13:29:00Z"))
    result = _run("--hub", path, "--now", NOW_TEXT)
    assert result.returncode == 1, result.stdout
    assert "generated_at" in result.stdout
    assert "+1.00h" in result.stdout


# ── page prose ───────────────────────────────────────────────────────────
def test_rendered_vintage_ahead_of_now_is_red():
    html = ("<html><body><div class='meta'>vintage 2026-12-08T17:55Z</div>"
            "<p>expires 2026-12-15T00:00:00Z</p></body></html>")
    findings, summary = check_html("page", html, NOW, TOL)
    errors = [f for f in findings if f["severity"] == "error"]
    assert len(errors) == 1
    assert errors[0]["field"].lower() == "vintage"
    assert errors[0]["value"] == "2026-12-08T17:55Z"
    assert summary["recording_stamps"] == 1


def test_page_vintage_must_agree_with_manifest():
    findings = check_page_agreement(
        "<div>vintage 2026-12-08T12:29Z</div>", "generated_utc",
        "2026-12-08T07:29:00Z", NOW, TOL, require_page_stamp=True)
    assert findings and findings[0]["severity"] == "error"
    assert "disagrees" in findings[0]["detail"]


def test_page_vintage_within_tolerance_passes():
    findings = check_page_agreement(
        "<div>vintage 2026-12-08T12:29Z</div>", "generated_utc",
        "2026-12-08T12:29:30Z", NOW, TOL, require_page_stamp=True)
    assert findings == []


def test_require_page_stamp_rejects_a_page_with_no_stamp():
    findings = check_page_agreement("<div>no stamp here</div>", "generated_utc",
                                    "2026-12-08T12:29:00Z", NOW, TOL,
                                    require_page_stamp=True)
    assert findings and findings[0]["severity"] == "error"


def test_page_and_manifest_agree_end_to_end(tmp_path):
    hub = _hub()
    hub_path = _write(tmp_path, "hub.json", hub)
    page = _write(tmp_path, "page.html",
                  "<div class='meta'>generated 2026-12-08T12:28:30+00:00</div>")
    result = _run("--hub", hub_path, "--html", page, "--manifest", hub_path,
                  "--require-page-stamp", "--now", NOW_TEXT)
    assert result.returncode == 0, result.stdout


# ── malformed stamps: warn, do not confuse with "future" ─────────────────
def test_malformed_recording_stamp_is_a_warning_not_an_error():
    findings, _ = check_document(
        "payload", {"pending_spa_alerts": {"generated_at": "2026-12-08T12:37:56+00:00Z"}},
        NOW, TOL)
    assert [f for f in findings if f["severity"] == "error"] == []
    warnings = [f for f in findings if f["severity"] == "warning"]
    assert warnings and "double timezone suffix" in warnings[0]["detail"]


# ── emitter lint ─────────────────────────────────────────────────────────
def _emitter_tree(tmp_path, line, name="gen.py"):
    (tmp_path / name).write_text("from datetime import datetime\n" + line + "\n",
                                 encoding="utf-8")
    return tmp_path


def test_emitter_lint_flags_local_clock_plus_z(tmp_path):
    tree = _emitter_tree(tmp_path, 'stamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")')
    problems = scan_emitters(tree)
    assert problems and problems[0][2] == "local-clock-plus-Z"


def test_emitter_lint_flags_aware_isoformat_plus_z(tmp_path):
    tree = _emitter_tree(
        tmp_path,
        'stamp = datetime.now(timezone.utc).isoformat() + "Z"')
    problems = scan_emitters(tree)
    assert problems and problems[0][2] == "aware-isoformat-plus-Z"


def test_emitter_lint_flags_js_slice_dropping_the_offset(tmp_path):
    tree = _emitter_tree(
        tmp_path, "var s = String(d.generated_at).slice(0,16) + 'Z';", name="page.html")
    problems = scan_emitters(tree)
    assert problems and problems[0][2] == "js-slice-drops-offset-plus-Z"


def test_emitter_lint_allows_toisoformat_and_the_escape_hatch(tmp_path):
    tree = _emitter_tree(
        tmp_path,
        "var s = new Date().toISOString().slice(0,16) + 'Z';", name="ok.html")
    assert scan_emitters(tree) == []
    tree2 = _emitter_tree(
        tmp_path, 'stamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")  # recording-stamp-ok',
        name="allowed.py")
    assert scan_emitters(tree2) == []


def test_live_source_tree_has_no_local_clock_plus_z_emitters():
    problems = scan_emitters(ROOT)
    assert problems == [], "\n".join("%s:%d %s -> %s" % p for p in problems)
