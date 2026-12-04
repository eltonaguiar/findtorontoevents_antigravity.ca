# Rise of Claw — critical pack missing warning (S2)

**Date:** 2026-12-04  
**Lane:** theorylab

## Problem

`deploy-riseoftheclaw.yml` uses ~99 `cp … || true` lines. Pages deploy can go green while omitting core Rise of Claw / alpha / regime / hub artifacts.

## Change

After `_site` assembly, check a short critical path list and emit one `::warning` if any are missing. Deploy still proceeds (S2 — optional packs stay soft).

## Verify

Next scheduled/manual Rise of Claw run — annotation present only when packs missing.
