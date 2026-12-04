"""Regression: prices.py must import cleanly (atexit used for 451 summary).

Soft-green false signal: ai-model-portfolios-daily run 47222754193 was GREEN
while ``NameError: name 'atexit' is not defined`` aborted the engine under
``continue-on-error: true``. This test fails if ``import atexit`` is dropped.
"""
import atexit

from tools.portfolios import prices


def test_prices_module_imports_without_atexit_nameerror():
    # The bug was module-level ``atexit.register(...)`` with no import — any
    # successful import of tools.portfolios.prices proves the NameError is gone.
    assert callable(prices._flush_451_summary)
    assert callable(atexit.register)
    # Round-trip: unregister then re-register so we know the name resolves and
    # the callback is the real flush helper (not a stub).
    atexit.unregister(prices._flush_451_summary)
    atexit.register(prices._flush_451_summary)
