# CI — npm ci ECONNRESET retries

**Date:** 2026-12-04  
**Lane:** theorylab

## Problem

`ci.yml` `npm ci` failed tip CI on transient registry resets (run `47229480205`, `Error: read ECONNRESET`).

## Change

Both Install dependencies steps (lint + build jobs) retry `npm ci` up to 3 times with 15s/30s/45s backoff and emit `::warning` per retry.

## Verify

Next CI run that hits a flaky registry should recover; persistent registry outage still fails after 3 attempts.
