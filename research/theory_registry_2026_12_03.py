#!/usr/bin/env python3
"""Placeholder reconstruction of the pre-registered theory registry.

The original module `research/theory_registry_2026_12_03.py` was never committed
to the repo. What survives is the submitted record: every row that cited it
(102 rows in `docs/strategy_hub/submissions/buffy.json` carrying
`source_doc == "research/theory_registry_2026_12_03.py"`, plus the built hub
artifacts). This placeholder exists so the hub's source_doc integrity pass can
resolve the path. It intentionally registers ZERO theories (`THEORIES = []`)
rather than inventing ~112 rule definitions.

Contract consumed by `tools/strategy_hub.py::load_registry()`:
    import importlib.util
    spec = importlib.util.spec_from_file_location("reg", REGISTRY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.THEORIES
Each entry in THEORIES is a dict with keys used by `seed_self()`:
    id, name, cls (registry bucket -> hub asset class via CLASS_MAP),
    side, rule, hold, req_n, kill (falsifier), and optional data_source.

How to reconstruct the real registry:
  1. Reverse the surviving rows in docs/strategy_hub/submissions/buffy.json where
     source_doc == this path; they preserve id, name, asset_class/bucket, side,
     rule, required_n, falsifier, data_source.
  2. Re-derive the missing mechanical triggers from the original source of
     truth (the 2026-12-03 theory-registry writeup), NOT by guessing.
  3. Replace `THEORIES` with the real list, set `RECONSTRUCTED = False`, and
     delete this docstring's placeholder note.

Status: <uncertain> - this is a reconstruction stub, not the original registry.
"""
from __future__ import annotations

RECONSTRUCTED = True   # <uncertain>: placeholder module, original registry never committed

THEORIES = []          # intentionally empty; see module docstring

__all__ = ["THEORIES", "RECONSTRUCTED"]
