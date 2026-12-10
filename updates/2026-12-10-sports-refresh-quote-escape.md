# My #1974 broke the shell quoting — fixed here

**Date:** 2026-12-10

## What I got wrong

#1974 changed the error branch of the odds fetch to:

```python
print('::error title=odds fetch failed::' + str(d.get("error","unknown")))
```

That line lives inside a `python3 -c "…"` **double-quoted shell string**, so the `"` characters end the
shell string mid-statement. Every other occurrence in that file escapes them as `\"`; I did not.

The YAML still parsed, and I shipped it reporting "embedded python compiles" — but the compile check had
been run on the **YAML-escaped** text, not on what the shell would actually receive. The check was
measuring the wrong string.

## Fix

```python
print('::error title=odds fetch failed::' + str(d.get(\"error\",\"unknown\")))
```

## Verification that actually matches reality

Extract the python, apply the shell's own unescaping (`\"` → `"`), then compile **that**:

```
python compiles as the shell sees it: YES
yaml parses: ok, 41 steps
```

## Lesson

When a script is embedded in YAML inside a shell string, validating the YAML is not validating the
script. The check has to reproduce the shell's quoting rules — the same class of mistake as reading the
echoed `run:` block as if it were runtime output.
