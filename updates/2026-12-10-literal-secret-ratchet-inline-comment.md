# literal-secret ratchet: strip inline YAML comments — the gate was red on main for a false positive

**Date:** 2026-12-10 — 56 false findings, `Literal Secret Ratchet` red on every push.

## What it reported

```
alpha-engine-live.yml  env:DISCORD_WEBHOOK_FRESHPICKS is new and not in the baseline
automated-reporting.yml env:DISCORD_WEBHOOK is new and not in the baseline
clear-channel-command.yml env:DISCORD_BOT_TOKEN is new and not in the baseline
... 56 entries
```

## What the lines actually are

```yaml
DISCORD_WEBHOOK_FRESHPICKS: ""  # Discord delivery disabled 2026-12-10 (owner directive)
```

An **empty** value. The scanner misses it because of how it reads the value:

```python
v = val.strip().strip("\"'")     # '""  # Discord delivery disabled ...' -> '  # Discord delivery ...'
if "${" not in val and len(v) >= 6:   # 30 chars of COMMENT text, so it "is" a literal
```

`strip("\"'")` removes the leading quotes and stops at the space, so the surviving string is the comment body — which is longer than the
6-character threshold. Every `KEY: ""  # note` line in the tree therefore looked like a newly committed credential, and the gate went red on
main for every push after the Discord-disable edits landed.

## Fix

Strip an inline YAML comment before judging the value:

```python
val = re.sub(r"\s+#.*$", "", val)
```

This is the correct reading of YAML (a `#` after whitespace starts a comment and is not part of the value), and it does not weaken the gate: a
real literal followed by a comment still trips it.

## Verification

```
python tools/check_literal_secrets.py --root .
  literal credentials in workflows: 78 (baseline 78)   no new literal credentials      rc=0
python tools/check_literal_secrets.py --self-test
  self-test OK: baseline passes, new/grown/url literals fail, removals reported        rc=0

fixture  DISCORD_WEBHOOK: ""  # delivery disabled     ->  rc 0   (not flagged)
fixture  DISCORD_WEBHOOK: abcdef123  # prod            ->  rc 1   (still flagged)
```

The second fixture is the one that matters: the change must not make a commented literal invisible, and it does not.

## Why not just add 56 entries to the baseline

That would have recorded 56 *empty strings* as approved literal credentials, permanently budgeting them and hiding the same false positive for
every future `KEY: ""  # ...` line. The bug is in the parser, not the tree.
