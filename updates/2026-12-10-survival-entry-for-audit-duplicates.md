# Adding the missing survival entry for PR #1864

`fixes/survival_manifest.json` exists so a merged fix that silently disappears fails CI, and its own maintenance rule says
the entry belongs in the **same PR** as the fix. PR #1864 shipped `--audit-duplicates` without one. This adds it:

| field | value |
|---|---|
| id | `audit-duplicates-report` |
| path | `alpha_engine/mysql_trading_sync.py` |
| must_contain | `def ghost_clusters(`, `def audit_duplicates(`, `--audit-duplicates` |
| validated_run | `null` - the probe was a fake cursor, not a live run |

The `validated_run: null` is deliberate and follows the precedent set for the polymarket entry: the evidence is
`py_compile` plus a fake-cursor probe, and the SQL has not been executed against live MySQL from this host. Writing a
plausible-looking run id here would make the survival check look stronger than the evidence behind the fix.

Worth noting the rule caught itself: the gate cannot detect a fix that was never listed, so the only mechanism that
notices a missing entry is the person adding the fix. That is a real limit of a manifest-based gate and the reason the
entry is being added now rather than "later".
