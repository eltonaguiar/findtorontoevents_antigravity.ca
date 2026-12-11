"""Lightweight wall-clock timings for the production scan."""

from contextlib import contextmanager
from time import monotonic


def _report(message):
    try:
        print(message, flush=True)
    except (OSError, ValueError):
        pass


@contextmanager
def timed_phase(name):
    start = monotonic()
    status = "failed"
    try:
        yield
        status = "ok"
    finally:
        _report(f"[PHASE TIMING] {name}: {monotonic() - start:.2f}s status={status}")


class PhaseTimer:
    def __init__(self):
        self.start = monotonic()

    def mark(self, name):
        now = monotonic()
        _report(f"[PHASE TIMING] {name}: {now - self.start:.2f}s")
        self.start = now
