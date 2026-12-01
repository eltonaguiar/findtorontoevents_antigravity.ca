#!/usr/bin/env python3
"""Rate-limited logger warnings for high-volume per-symbol diagnostics.

FUP-39: promote actionable per-symbol rejections to WARNING without flooding logs.
One warning per (logger, key) per cooldown; suppressed count is reported on the next emit.
"""
import logging, time
from typing import Any

_DEFAULT_COOLDOWN = 300.0
_STATE: dict[tuple[int, str], tuple[float, int]] = {}

def rate_limited_warning(logger: logging.Logger, key: str, msg: str, *args: Any,
                         cooldown: float = _DEFAULT_COOLDOWN) -> bool:
    now = time.monotonic()
    k = (id(logger), key)
    last, suppressed = _STATE.get(k, (-1e9, 0))
    if now - last >= cooldown:
        if suppressed:
            logger.warning(msg + " (+%d suppressed in last %.0fs)", *args, suppressed, cooldown)
        else:
            logger.warning(msg, *args)
        _STATE[k] = (now, 0)
        return True
    _STATE[k] = (last, suppressed + 1)
    return False

def _self_test() -> int:
    import io
    buf = io.StringIO(); h = logging.StreamHandler(buf)
    lg = logging.getLogger("fup39-selftest"); lg.addHandler(h); lg.setLevel(logging.WARNING)
    _STATE.clear()
    assert rate_limited_warning(lg, "no_symbol", "Pick rejected: no symbol %s", "X") is True
    assert rate_limited_warning(lg, "no_symbol", "Pick rejected: no symbol %s", "Y") is False
    lg.removeHandler(h)
    assert buf.getvalue().count("Pick rejected: no symbol X") == 1, buf.getvalue()
    print("selftest OK: 2 calls -> 1 warning")
    return 0

if __name__ == "__main__":
    raise SystemExit(_self_test())
