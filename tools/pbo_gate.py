#!/usr/bin/env python3
"""PBO hard gate for the strategy hub's promotion ladder.

The ladder in tools/strategy_hub.py can promote a row to CANDIDATE on backtest
evidence. DSR is already binding there (a row below DSR_THRESHOLD is demoted).
PBO is not, and cannot be assumed: PBO needs CSCV splits of a retained
trial-return matrix, which this repo does not keep. An unavailable gate is a
FAILED gate, so every row that claims CANDIDATE/FORWARD/PROVEN is capped at
OBSERVE unless docs/strategy_hub/pbo_cscv.json validates and passes.

Artifact contract (docs/DSR_PBO_CONTRACT.md in antigravity_review_Nov192026 is
the definition of record):

    {"schema": "pbo-cscv/v1", "method": "...CSCV...", "threshold": 0.05,
     "n_splits": 16, "pbo": 0.03, "selected_by_split": ["ID", ...],
     "config_ids": ["ID", ...],
     "matrix": {"path": "...", "sha256": "<64 hex>", "rows": T, "cols": N},
     "splits": [{"ranks_oos": {"ID": 0.7, ...}}, ...]}

The reported pbo must equal the recomputed fraction of splits in which the
selected configuration ranks below the out-of-sample median, and the rank
output must not be degenerate (a 0/1 verdict carries no rank information and is
failed validation, not a passing score). 1 - DSR is never read as PBO.
"""
from __future__ import annotations

import hashlib
import json
import os
import re

HURDLE_PBO = 0.05
HURDLE_DSR = 0.95
GATED_STATUSES = ("PROVEN", "FORWARD", "CANDIDATE")
RESEARCH_ONLY = "OBSERVE"
MIN_SPLITS = 8
SHA64 = re.compile(r"^[0-9a-f]{64}$")


def _file_sha256_lf(path):
    """sha256 over newline-normalised bytes (see tools/pbo_cscv_artifact.py).

    The artifact hashes the LF content it wrote; a Windows checkout rewrites the
    CSV to CRLF, so hashing raw working bytes fails a matrix nobody changed.
    """
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def default_path():
    return os.environ.get("PBO_CSCV_PATH") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "docs", "strategy_hub", "pbo_cscv.json")


def load_valid(path=None):
    """Return (artifact, errors). artifact is None unless every check passes."""
    path = path or default_path()
    errs = []
    if not os.path.exists(path):
        return None, ["pbo_unavailable: no CSCV artifact at %s" % path]
    try:
        with open(path, encoding="utf-8") as fh:
            art = json.load(fh)
    except (ValueError, OSError) as exc:
        return None, ["pbo_unreadable: %s" % exc]
    if art.get("schema") != "pbo-cscv/v1":
        errs.append("pbo_schema: expected pbo-cscv/v1")
    if "cscv" not in str(art.get("method") or "").lower():
        errs.append("pbo_method: method must name CSCV")
    if not _num(art.get("threshold")) or abs(float(art["threshold"]) - HURDLE_PBO) > 1e-9:
        errs.append("pbo_threshold: must be the pre-declared %.2f" % HURDLE_PBO)
    pbo = art.get("pbo")
    if not _num(pbo) or not 0.0 <= float(pbo) <= 1.0:
        errs.append("pbo_value: pbo must be a probability in [0,1]")
    n = art.get("n_splits")
    splits = art.get("splits") or []
    if not isinstance(n, int) or n < MIN_SPLITS:
        errs.append("pbo_splits: n_splits must be an integer >= %d" % MIN_SPLITS)
    if not isinstance(splits, list) or not splits:
        errs.append("pbo_splits: splits[] missing")
        splits = []
    if isinstance(n, int) and len(splits) != n:
        errs.append("pbo_splits: len(splits) != n_splits")
    sel = art.get("selected_by_split")
    if not isinstance(sel, list) or len(sel) != len(splits):
        errs.append("pbo_selected: selected_by_split[] missing or misaligned")
        sel = []
    matrix = art.get("matrix") if isinstance(art.get("matrix"), dict) else {}
    sha = str(matrix.get("sha256") or "").lower()
    if not SHA64.match(sha):
        errs.append("pbo_matrix: matrix.sha256 missing or malformed")
    rel = matrix.get("path")
    if rel:
        # The path inside the artifact may be repo-relative or artifact-relative;
        # accept every plausible anchor and verify the one that exists. A missing
        # matrix is a failed gate, never a skipped check.
        art_dir = os.path.dirname(os.path.abspath(path))
        cands = [rel] if os.path.isabs(rel) else [
            os.path.join(base, rel) for base in
            (os.path.dirname(os.path.dirname(art_dir)),   # repo root
             os.path.dirname(art_dir),                    # docs/
             art_dir)]                                    # beside the artifact
        mpath = next((c for c in cands if os.path.exists(c)), None)
        if mpath is None:
            errs.append("pbo_matrix: matrix file %r not found" % rel)
        elif _file_sha256_lf(mpath) != sha:
            errs.append("pbo_matrix: sha256 mismatch against the retained matrix")

    ranks, seen = [], set()
    for i, sp in enumerate(splits):
        r = (sp or {}).get("ranks_oos")
        if not isinstance(r, dict) or not r:
            errs.append("pbo_splits: split %d has no ranks_oos" % i)
            continue
        bad = [k for k, v in r.items() if not _num(v) or not 0.0 <= float(v) <= 1.0]
        if bad:
            errs.append("pbo_splits: split %d has non-probability ranks" % i)
            continue
        ranks.append({str(k): float(v) for k, v in r.items()})
        if i < len(sel) and str(sel[i]) in ranks[-1]:
            seen.add(round(ranks[-1][str(sel[i])], 12))
    if ranks and sel and len(ranks) == len(sel) and _num(pbo):
        below = sum(1 for r, s in zip(ranks, sel) if r.get(str(s)) is not None and r[str(s)] < 0.5)
        if abs(below / float(len(ranks)) - float(pbo)) > 1e-6:
            errs.append("pbo_value: reported pbo does not equal the recomputed split fraction")
        interior = [v for v in seen if 0.0 < v < 1.0]
        if len(seen) < 3 or not interior:
            errs.append("pbo_degenerate: binary rank output is failed validation")
    if errs:
        return None, errs
    art["_ranks"] = ranks
    art["_pbo"] = float(pbo)
    return art, []


def row_pbo(art, row_id):
    """Fraction of splits in which this row ranked below the OOS median."""
    if not art:
        return None
    rid = str(row_id)
    have = [r[rid] for r in art["_ranks"] if rid in r]
    if not have:
        return None
    return sum(1 for v in have if v < 0.5) / float(len(have))


def apply(rows, dsr_by_id=None, artifact=None):
    """Cap every ungated claim at OBSERVE. Returns (rows, demoted, errors)."""
    art, errs = (artifact, []) if artifact is not None else load_valid()
    demoted = []
    for r in rows:
        st = str(r.get("status") or "").upper()
        if st not in GATED_STATUSES:
            continue
        reasons = []
        dsr = None
        if dsr_by_id is not None:
            dsr = dsr_by_id.get(str(r.get("id")))
            if dsr is None:
                reasons.append("dsr_unavailable")
            elif float(dsr) < HURDLE_DSR:
                reasons.append("dsr %.4f < %.2f" % (float(dsr), HURDLE_DSR))
        rp = row_pbo(art, r.get("id"))
        if art is None:
            reasons.append("pbo_unavailable: " + "; ".join(errs)[:200])
        elif rp is None:
            reasons.append("pbo: row absent from the CSCV matrix")
        elif rp > HURDLE_PBO or art["_pbo"] > HURDLE_PBO:
            reasons.append("pbo above %.2f" % HURDLE_PBO)
        if not reasons:
            continue
        r["status_before_pbo_gate"] = r.get("status")
        r["status"] = RESEARCH_ONLY
        r["status_source"] = "pbo-dsr hard gate: " + "; ".join(reasons)
        r["status_note"] = ("capped at %s: CANDIDATE and above require PBO <= %.2f and "
                            "DSR >= %.2f; PBO is not 1-DSR and unavailable is failed"
                            % (RESEARCH_ONLY, HURDLE_PBO, HURDLE_DSR))
        r["gate_reasons"] = reasons
        demoted.append(str(r.get("id")))
    return rows, demoted, errs
