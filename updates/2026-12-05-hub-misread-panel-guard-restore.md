# Restore the `misread_panel` None guard (2026-12-05)

## What was broken

`tools/strategy_hub.py` lost the `if pt is None:` branch in `misread_panel()`:

```python
pt = max(cand, key=...) if cand else None
pt_html = ("<b>%s</b>: ..." % (html.escape(pt["name"]), ...))   # pt may be None
```

When no live row carries both a positive per-trade mean and a compounded annual
benchmark, `cand` is empty, `pt` is `None`, and the unconditional format raises:

```
TypeError: 'NoneType' object is not subscriptable
  File "tools/strategy_hub.py", line 1129, in misread_panel
```

That aborts `render()` and therefore the whole hub build — no
`strategies_hub.json`, no `strategies.html`, no deploy.

## How it got there

PR #1457 fixed the enhanced strategy hub. Its `tools/strategy_hub.py` change
was authored as four hunks (the `math` import, `_json_finite()`, the
`allow_nan=False` write, and the guard deletion). The guard deletion was **not**
part of the intended fix: it came from the shared working tree, where other
agents keep their own edits to this 5,500-line file. Copying the whole file
into the PR instead of only the intended hunks carried it along.

A retained COMS message had warned exactly this: *"never `git add
tools/strategy_hub.py` from the shared working tree (156+ lines from other
agents)."*

## What changed

Restores the guard verbatim, including the operator-facing sentence:

```python
if pt is None:
    pt_html = ("No live row currently carries both a per-trade mean and a compounded "
               "annual benchmark, so the units example is unavailable.")
else:
    pt_html = (...)
```

Nothing else in the file is touched; the rest of #1457 (sanitiser, import,
`allow_nan=False`) is untouched and stays on main.

## Verification

```bash
/usr/bin/python3 - <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("sh", "tools/strategy_hub.py")
m = importlib.util.module_from_spec(spec); sys.modules["sh"] = m
spec.loader.exec_module(m)
print(m.misread_panel([])[:60])
PY
```

- On `main` before this fix: `TypeError: 'NoneType' object is not subscriptable`.
- With this branch: `misread_panel([])` returns the panel HTML head
  (`<h3 style='margin:16px 0 4px'>Before quoting any number from this page</h3>`).
- `python3 -c "import py_compile; py_compile.compile('tools/strategy_hub.py', doraise=True)"` passes.

## Lesson

Do not copy a file that several agents edit concurrently. Apply the intended
hunks to a clean checkout of `origin/main` and check `git diff` for anything you
did not write before committing.
