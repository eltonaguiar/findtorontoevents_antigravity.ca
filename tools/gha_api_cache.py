#!/usr/bin/env python3
"""Conditional HTTP layer for the GHA sweeps: a revalidated request is free.

Why this exists
---------------
`tools/gha_log_sweep.py` asks the API once per workflow for its latest run, then
twice per run (jobs, then logs). At 411 workflows that is ~1,200 calls for a single
pass, which is why a sweep cannot even start on an exhausted token and why the
second pass costs exactly as much as the first.

GitHub does not bill a conditional request that answers `304 Not Modified` against
the primary rate limit. So the cheap design is: store the ETag and the body per
URL, always send `If-None-Match`, and reuse the stored body when the answer is
304. The first pass costs what it costs; every repeat pass is nearly free.

The transport is injected on purpose, so this logic is testable with no network
and no token -- which matters here, because the token is invalid and the quota is
exhausted.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# transport(url, headers) -> (status, body, response_headers)
Transport = Callable[[str, dict[str, str]], "tuple[int, str, dict[str, str]]"]

ACCEPT = "application/vnd.github+json"


@dataclass(frozen=True)
class Result:
    """One fetch. `from_cache` means the server answered 304 and we reused a body."""

    status: int
    body: str
    from_cache: bool


class ConditionalCache:
    """ETag cache over an injectable transport.

    `requests` counts fetches issued; `revalidated` counts the subset answered with
    304 (no quota charged). Keep both so a sweep can report what it actually spent.
    """

    def __init__(
        self,
        path: str | Path,
        transport: Transport,
        store: dict[str, dict[str, str]] | None = None,
    ) -> None:
        self.path = Path(path)
        self.transport = transport
        self._store: dict[str, dict[str, str]] = store if store is not None else self._load()
        self.requests = 0
        self.revalidated = 0

    def _load(self) -> dict[str, dict[str, str]]:
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return loaded if isinstance(loaded, dict) else {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._store, indent=0), encoding="utf-8")

    def get(self, url: str) -> Result:
        self.requests += 1
        entry = self._store.get(url) or {}
        headers = {"Accept": ACCEPT}
        if entry.get("etag"):
            headers["If-None-Match"] = entry["etag"]

        status, body, response_headers = self.transport(url, headers)
        headers_out = {str(k).lower(): str(v) for k, v in (response_headers or {}).items()}

        if status == 304:
            cached = entry.get("body")
            if cached is None:
                # A 304 with nothing cached cannot be answered; the caller has to
                # re-fetch unconditionally rather than believe an empty body.
                return Result(304, "", False)
            self.revalidated += 1
            return Result(304, cached, True)

        etag = headers_out.get("etag")
        if status == 200 and etag:
            self._store[url] = {"etag": etag, "body": body}
        elif status == 200 and not etag:
            # No ETag: caching would be a guess, so drop any stale entry.
            self._store.pop(url, None)
        return Result(status, body, False)


def get_json(cache: ConditionalCache, url: str) -> tuple[int, object | None]:
    """GET + parse JSON, tolerating a cached empty body."""
    result = cache.get(url)
    if not result.body:
        return result.status, None
    try:
        return result.status, json.loads(result.body)
    except json.JSONDecodeError:
        return result.status, None
