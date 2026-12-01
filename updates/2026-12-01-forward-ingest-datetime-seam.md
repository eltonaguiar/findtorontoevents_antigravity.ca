# forward-observations-ingest: the HTTP reader returned strings where pymysql returned datetimes

## What was broken

With the WAF and the database credential both fixed, the ingest reached the row
builder and failed instantly:

```
ERROR: ingestion unavailable (TypeError: str.replace() takes no keyword arguments)
```

`tools/stamp_entry_conditions.features()` does

```python
entry_ms = int(pick["opened_at"].replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
```

which assumes `opened_at` is a `datetime`. pymysql returned one. The HTTP reader
returns whatever `mysql_fetch_assoc` produced and JSON carried — a **string** — so
`str.replace()` was called with a keyword argument and raised.

The reader's own module docstring claimed timestamps "are parsed by the ingest's own
`_ms`/`_iso` helpers". That is true for the ingest module and false for the stamper,
which is the code that actually consumes `opened_at`.

## The fix

`tools/db_http_reader.py` now converts `opened_at` to an aware UTC datetime as rows
come off the wire (`_DATETIME_COLS`, `_dt`), restoring the type contract pymysql
provided. Naive timestamps are treated as UTC, which is what the pymysql path
effectively did.

## Verified

- `pytest tests/test_db_http_reader_datetime.py` — 5 passed.
- Epoch equality check: `2026-12-01T09:00:00+00:00` and `2026-12-01 09:00:00` both
  map to `1796115600000`, so the conversion does not shift the entry window.
