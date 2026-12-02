# Print the traceback when forward-observations ingestion fails

**Date:** 2026-12-02
**File:** `alpha_engine/forward_observations_ingest.py`

`forward-observations-ingest.yml` has been flapping (5 of its last 10 runs) with:

```
ERROR: ingestion unavailable (TypeError: str.replace() takes no keyword arguments)
##[error]Process completed with exit code 3.
```

No frame, no file, no line. The handler printed only the exception type and message, so the
failure has been undebuggable since it appeared.

It also does not reproduce locally: `ingest()` over pymysql succeeds here, while the workflow
passes `--source-url "$FORWARD_READ_URL"` and takes the `HttpReader` path. A bug that only
exists on one of the two read paths cannot be found by reading the other one.

The handler now prints the last 8 frames of the traceback before returning 3. Nothing is
swallowed — the exit code and the `ERROR:` line are unchanged — the failure just names
itself. Verified with `py_compile`.
