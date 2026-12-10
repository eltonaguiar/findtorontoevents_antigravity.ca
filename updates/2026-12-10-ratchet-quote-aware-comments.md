# literal-secret ratchet: quote-aware comment stripping (fixes a false negative I introduced)

**Date:** 2026-12-10. Regression from #2060, found by an adversarial cross-review.

## The bug

#2060 fixed a false **positive** by stripping inline YAML comments before judging a value:

```python
val = re.sub(r"\s+#.*$", "", val)
```

That is not YAML-aware. A `#` inside a quoted value is literal text, so this silently truncated real credentials:

| workflow line | old behaviour | should be |
|---|---|---|
| `REAL_SECRET: "abc #def"` | value becomes `abc` (3 chars) → **not flagged** | flagged |
| `REAL_SECRET: 'abc #def'` | same → **not flagged** | flagged |
| `REAL_SECRET: abc #def` | `abc` → not flagged | not flagged (unquoted `#` *is* a YAML comment) |

So I traded a noisy gate for a **blind** one in exactly the case the gate exists for. Reproduced against the real tool with a fixture directory
before touching anything: `rc=0` on a line containing an obvious credential.

## The fix

Parse the value the way YAML does:

```python
def _value_part(val):
    v = val.strip()
    if v[:1] in ('"', "'"):
        end = v.find(v[0], 1)
        return v[1:end] if end != -1 else v[1:]   # '#' inside quotes is literal
    m = re.search(r"\s+#", v)
    return v[:m.start()] if m else v              # unquoted: ' #' starts a comment
```

## Verification

```
quoted  "abc #def"            flagged=True   PASS
single  'abc #def'            flagged=True   PASS
value + trailing comment      flagged=True   PASS
empty + comment (old bug)     flagged=False  PASS
no-space hash abc#def         flagged=True   PASS
gate on main                  78/78, rc 0
```

Three cases added to `--self-test` so this cannot regress quietly, and the new test was **proved to bite**: reinstating the buggy one-liner makes
`--self-test` exit 1 with `a credential containing ' #' inside quotes was not flagged`.

## Note on the review that found it

The bypass report was correct on this point and wrong on two others (it read a stale tree and reported the PHP 5.2 shim and this tool's baseline as
absent/mismatched; both are present on `main`). Verified each claim separately rather than accepting the verdict wholesale.
