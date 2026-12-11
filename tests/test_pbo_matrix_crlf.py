"""CRLF acceptance for the PBO matrix sha256 (Windows checkout defect).

The artifact records the sha256 of the LF matrix it wrote. `core.autocrlf=true`
rewrites that CSV to CRLF on checkout, so a raw-bytes comparison reported
"sha256 mismatch against the retained matrix" for a matrix nobody changed and
blocked every local (Windows) full render. Gate and writer now hash
newline-normalised content; a genuine content edit must still fail.
"""
import hashlib
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import pbo_gate
from tools import pbo_cscv_artifact

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB_ART = os.path.join(REPO, "docs", "strategy_hub", "pbo_cscv.json")


def _lf_sha(payload: bytes) -> str:
    return hashlib.sha256(payload.replace(b"\r\n", b"\n")).hexdigest()


def _copy_artifact(tmp_path):
    src_dir = os.path.dirname(HUB_ART)
    art = json.load(open(HUB_ART, encoding="utf-8"))
    mp = tmp_path / "pbo_cscv_matrix.csv"
    shutil.copyfile(os.path.join(src_dir, "pbo_cscv_matrix.csv"), mp)
    ap = tmp_path / "pbo_cscv.json"
    ap.write_text(json.dumps(art), encoding="utf-8")
    return ap, mp


def test_crlf_matrix_still_validates(tmp_path):
    ap, mp = _copy_artifact(tmp_path)
    raw = mp.read_bytes()
    mp.write_bytes(raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    art, errs = pbo_gate.load_valid(str(ap))
    assert errs == [], errs
    assert art is not None


def test_content_change_fails(tmp_path):
    ap, mp = _copy_artifact(tmp_path)
    raw = mp.read_bytes().replace(b"\r\n", b"\n")
    head, sep, tail = raw.partition(b"\n")
    mp.write_bytes(head + sep + b"0" + tail)
    art, errs = pbo_gate.load_valid(str(ap))
    assert art is None
    assert any("sha256 mismatch" in e for e in errs), errs


def test_writer_records_normalised_sha(tmp_path):
    rows = [
        {"id": "A", "evidence": {"trades": [
            {"entry_date": "2016-01-04", "exit_date": "2016-01-08", "net_pct": 1.0},
            {"entry_date": "2016-02-01", "exit_date": "2016-02-05", "net_pct": -0.5},
        ]}},
        {"id": "B", "evidence": {"trades": [
            {"entry_date": "2016-01-05", "exit_date": "2016-01-09", "net_pct": -0.2},
            {"entry_date": "2016-03-01", "exit_date": "2016-03-04", "net_pct": 0.4},
        ]}},
    ]
    ap = str(tmp_path / "pbo_cscv.json")
    mp = str(tmp_path / "pbo_cscv_matrix.csv")
    art, _, _ = pbo_cscv_artifact.write_artifact(rows, ap, mp, min_trades=1)
    assert art["matrix"]["sha256"] == _lf_sha(open(mp, "rb").read())
    data = open(mp, "rb").read()
    open(mp, "wb").write(data.replace(b"\n", b"\r\n"))
    # The gate's hash sees through the checkout's CRLF rewrite.
    assert pbo_gate._file_sha256_lf(mp) == art["matrix"]["sha256"]
