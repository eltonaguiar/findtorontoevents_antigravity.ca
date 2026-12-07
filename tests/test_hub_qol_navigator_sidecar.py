#!/usr/bin/env python3
"""Guard tests for the #library navigator sidecar and its fixture.

The sidecar (tools/strategy_hub_qol_navigator.js) is injected verbatim into
docs/strategy_hub/strategies.html at the __NAV_JS__ token
(tools/strategy_hub.py:4314 / :4444). It is JavaScript, so these tests check the
things that only break the PAGE and would otherwise be invisible to CI:

  1. the file exists, parses, and stays inside a byte budget (the page is
     already 28 MB; a runaway sidecar is a deploy problem),
  2. its port of safe_name() still agrees with the Python authority in
     tools/hub_ledger_export.py:124 - if the two drift, every drilldown fetch
     404s and the reader silently sees the 5-trade inline sample instead of the
     full ledger,
  3. the committed fixture still contains the CURRENT sidecar, so the
     Playwright spec cannot pass against yesterday's JS,
  4. no unexpanded template token, no external origin, no eval: the hub page is
     served to the public, and this file is injected into it.

Run: python3 -m pytest tests/test_hub_qol_navigator_sidecar.py -q
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.hub_ledger_export import safe_name as py_safe_name  # noqa: E402

SIDECAR = ROOT / "tools" / "strategy_hub_qol_navigator.js"
FIXTURE = ROOT / "tests" / "fixtures" / "hub_qol_fixture.html"
FIX_LEDGERS = ROOT / "tests" / "fixtures" / "ledgers"

# The page is 28 MB and every byte of this file is downloaded by every reader.
SIZE_BUDGET = 40 * 1024

# row_ids that have actually appeared in the hub, plus deliberately hostile ones.
HOSTILE = [
    "FX-01", "CR-10", "R6_crypto_rp_mom_top3", "FU-08", "KYT-01",
    "a.b.c.d", "a..b", "...", "", "   ", "foo/bar", "..\\..\\etc",
    "HERMES-CRYPTO-ALT-CROSS-MOM", "row with spaces", "e\u0301t\u00e9",
    "em\u2014dash", "\U0001f600", "x" * 300, "-_-.--", "0", "00",
    "name.with.dots.and-dashes_123", "'; DROP TABLE--", "<script>",
]


def sidecar_text() -> str:
    assert SIDECAR.is_file(), f"missing {SIDECAR}"
    return SIDECAR.read_text(encoding="utf-8")


def js_safe_name_block() -> str:
    """The sidecar delimits its port of safe_name() so this test can extract
    exactly the mapping that decides which ledger file gets fetched."""
    txt = sidecar_text()
    m = re.search(r"--> ?safe_name:start(.*?)<--- ?safe_name:end", txt, re.S)
    assert m, ("sidecar lost its safe_name:start/end markers - the parity test "
               "cannot run and the JS/Python mapping can drift silently")
    return m.group(1)


def node_available() -> bool:
    return shutil.which("node") is not None


# --------------------------------------------------------------- file shape

def test_sidecar_exists_and_parses():
    txt = sidecar_text()
    assert txt.strip(), "sidecar is empty: the __NAV_JS__ token would inject nothing"
    if not node_available():
        pytest.skip("node not on PATH")
    r = subprocess.run(["node", "--check", str(SIDECAR)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"node --check failed:\n{r.stderr}"


def test_sidecar_stays_inside_its_byte_budget():
    n = SIDECAR.stat().st_size
    assert 500 < n <= SIZE_BUDGET, (
        f"sidecar is {n} B (budget {SIZE_BUDGET}). The hub page is already ~28 MB; "
        "this is downloaded by every reader. Trim it or split the feature.")


def hub_template_tokens() -> set:
    """Every __TOKEN__ the hub's render() actually substitutes, read from
    tools/strategy_hub.py itself so the list can never go stale."""
    src = (ROOT / "tools" / "strategy_hub.py").read_text(encoding="utf-8")
    return set(re.findall(r'\.replace\("(__[A-Z][A-Z0-9_]{2,}__)"', src))


def test_sidecar_carries_no_hub_template_token():
    """strategy_hub.py expands tokens by CHAINED sequential .replace() calls
    (:4435-4460). Anything shaped like a hub token inside an injected sidecar is
    therefore live input to the NEXT replace in the chain: it can be silently
    substituted with someone else's HTML, or ship to production as literal
    __TEXT__ in a public page. Never write a hub token literally in a sidecar -
    name the hook in prose instead."""
    txt = sidecar_text()
    tokens = hub_template_tokens()
    assert tokens, "could not read the hub token chain - did render() change?"
    hits = sorted(t for t in tokens if t in txt)
    assert not hits, (
        f"sidecar contains hub template token(s) {hits}. Write the hook name in "
        "prose (e.g. 'the NAV JS token at tools/strategy_hub.py:4314') rather "
        "than the literal token.")


def test_sidecar_touches_no_external_origin_and_no_dynamic_execution():
    """Injected into a public page. No CDN, no eval, no remote fetch."""
    txt = sidecar_text()
    for bad in ("http://", "https://", "//cdn", "eval(", "new Function",
                "document.write"):
        assert bad not in txt, f"sidecar contains {bad!r}"


def test_sidecar_fetches_only_same_origin_relative_paths():
    """fetch() is allowed here for exactly one reason: the same-origin relative
    sidecar under ledgers/. Pin the real call site and its two safety options.

    A call site is `fetch(` followed by something other than `)`; the guards
    (`typeof fetch !== 'function'`) and the error text ('this browser has no
    fetch()') are not calls and must not be flagged."""
    txt = sidecar_text()
    calls = list(re.finditer(r"fetch\((?!\s*\))", txt))
    assert calls, "no fetch() call site - the ledger drilldown has no way to load"
    for m in calls:
        head = txt[m.end():m.end() + 40]
        assert re.match(r"""\s*(rel|path|url|['"]ledgers/)""", head), (
            f"fetch() is not being handed a relative path variable: {head!r}")
    assert "credentials: 'same-origin'" in txt, (
        "fetch must not attach credentials to a cross-origin request")
    assert "cache: 'no-store'" in txt, (
        "a cached ledger would be quoted as current evidence after a refresh")


def test_sidecar_names_the_hub_hooks_it_depends_on():
    """The sidecar runs inside the hub's IIFE and reuses rows()/show(). If the
    hub renames them, the fallback must still be there - assert both sides."""
    txt = sidecar_text()
    assert "typeof rows === 'function'" in txt, (
        "sidecar must feature-detect the hub's rows() helper, not assume it")
    assert "#hub tbody tr.row" in txt, "sidecar lost its DOM fallback selector"


# ------------------------------------------------- JS/Python filename parity

@pytest.mark.parametrize("row_id", HOSTILE)
def test_js_safe_name_matches_python_safe_name(row_id):
    """The drilldown fetches ledgers/<safe_name(row_id)>.csv. The Python writer
    (hub_ledger_export.py:124) names the files. If these disagree, the fetch
    404s and the reader silently gets the truncated inline sample."""
    if not node_available():
        pytest.skip("node not on PATH")
    script = (
        js_safe_name_block()
        + "\nprocess.stdout.write(JSON.stringify(safeName(%r)));\n" % row_id
    )
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, f"node failed on {row_id!r}: {r.stderr}"
    got = json.loads(r.stdout)
    want = py_safe_name(row_id)
    assert got == want, (
        f"safe_name drift for {row_id!r}: python {want!r} != js {got!r}. "
        "Fix the port in tools/strategy_hub_qol_navigator.js to match "
        "tools/hub_ledger_export.py:124.")


def test_python_safe_name_is_the_authority_for_real_hub_row_ids():
    """Every row_id the tool would actually write must be reproducible by the
    JS: spot-check against the committed manifest."""
    man = ROOT / "docs" / "strategy_hub" / "ledgers" / "manifest.json"
    if not man.is_file():
        pytest.skip("sidecar manifest not present in this checkout")
    payload = json.loads(man.read_text(encoding="utf-8"))
    row_ids = [k for k in payload.get("row_id", {})]
    assert len(row_ids) > 100, f"manifest looks truncated: {len(row_ids)} rows"
    for rid in row_ids[:40]:
        assert py_safe_name(rid) == payload["row_id"][rid]["file"][:-4] or \
            py_safe_name(rid) + ".csv" == payload["row_id"][rid]["file"], (
                f"manifest file for {rid!r} disagrees with safe_name()")


# ------------------------------------------------------------ fixture freshness

def test_committed_fixture_contains_the_current_sidecar():
    """tests/hub-qol-navigator.spec.ts drives tests/fixtures/hub_qol_fixture.html,
    which inlines the sidecar exactly the way strategy_hub.py:4444 does. If the
    JS changes and the fixture is not regenerated (one command:
    python3 tests/fixtures/make_hub_qol_fixture.py), the spec would test an old
    copy of the code and pass. This test is what stops that."""
    assert FIXTURE.is_file(), f"missing {FIXTURE}"
    fix = FIXTURE.read_text(encoding="utf-8")
    txt = sidecar_text()
    assert txt in fix, (
        "tests/fixtures/hub_qol_fixture.html does not contain the current "
        "tools/strategy_hub_qol_navigator.js - regenerate with: "
        "python3 tests/fixtures/make_hub_qol_fixture.py")


def test_fixture_reproduces_the_markup_contract_the_sidecar_reads():
    """If the hub's markup changes, both the sidecar and the fixture must change.
    The fixture asserts the contract the sidecar depends on, so a real page
    change shows up as a failing spec rather than a working spec on a stale page."""
    fix = FIXTURE.read_text(encoding="utf-8")
    for needle in ('<nav id="tabs"', "data-t=", 'class="tp"', 'id="tp-',
                   '<table id="hub"', "tr class='row'", "data-detail=",
                   'class="tldr"', "drow"):
        assert needle in fix, f"fixture lost the contract marker {needle!r}"


def test_fixture_ships_its_own_ledgers_and_manifest():
    """The fixture fetches ledgers/<id>.csv. Those must exist under
    tests/fixtures/ledgers/ - NOT under docs/strategy_hub/ledgers/, which is a
    committed audit artefact set that tests must never write to."""
    assert FIX_LEDGERS.is_dir(), "tests/fixtures/ledgers/ missing"
    csvs = sorted(p.name for p in FIX_LEDGERS.glob("*.csv"))
    assert csvs, "no fixture ledger CSVs"
    man = json.loads((FIX_LEDGERS / "manifest.json").read_text(encoding="utf-8"))
    for rid, rec in man["row_id"].items():
        assert (FIX_LEDGERS / rec["file"]).is_file(), f"manifest points at {rec['file']}"
        assert rec["file"] == py_safe_name(rid) + ".csv", (
            f"fixture manifest names {rec['file']} for {rid!r}, "
            f"but safe_name says {py_safe_name(rid)}.csv")


def test_sidecar_has_a_version_string_a_reader_can_quote():
    txt = sidecar_text()
    assert re.search(r"version:\s*'\d{4}-\d{2}-\d{2}\.\d+'", txt), (
        "sidecar needs a dated version so a bug report can name what was live")
