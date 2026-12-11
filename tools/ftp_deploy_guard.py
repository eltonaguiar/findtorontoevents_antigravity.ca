# -*- coding: utf-8 -*-
"""ftp_deploy_guard.py -- stage-specific FTP diagnostics and safe failure.

Why this exists
---------------
The torontoevent.net / findtorontoevents.ca deploy steps each wrap the whole FTP
session in one except Exception that retries anything four times. Every FTP
failure class therefore looks identical in the log ("attempt N failed") and the
two cases that must never be retried -- a rejected login and a certificate
failure -- burn the full retry budget and end in the same place as a genuine
network blink.

This module classifies the failure stage, says whether it is retryable, and
refuses to invent a successful deploy when the credentials are simply absent.
It prints variable *names* only, never values.

Pure stdlib; import-safe from a workflow step or from tests.
"""

from __future__ import annotations

import ftplib
import os
import re
import socket
import ssl
from typing import Iterable, Mapping

# Failure categories. Keep these stable: they are grepped in CI logs.
DNS = "dns_error"
CONNECT_TIMEOUT = "connect_timeout"
CONNECT_REFUSED = "connect_refused"
CONNECT_RESET = "connect_reset"
BANNER_TIMEOUT = "banner_timeout"
TLS = "tls_error"
AUTH = "auth_error"
PERMISSION = "permission_error"
DATA_CHANNEL = "data_channel_error"
PROTOCOL = "protocol_error"
STORAGE = "storage_error"
TRANSIENT = "transient_server_error"
UNKNOWN = "unknown_error"

RETRYABLE = {
    DNS: True,          # once: a resolver outage is usually short
    CONNECT_TIMEOUT: True,
    CONNECT_REFUSED: True,
    CONNECT_RESET: True,
    BANNER_TIMEOUT: True,
    TLS: False,         # a bad certificate does not fix itself
    AUTH: False,        # a rejected login does not fix itself
    PERMISSION: False,
    DATA_CHANNEL: True,
    PROTOCOL: False,
    STORAGE: False,
    TRANSIENT: True,
    UNKNOWN: True,
}

HINTS = {
    DNS: "name did not resolve - check the host value and the runner resolver",
    CONNECT_TIMEOUT: "no TCP handshake - egress or host-side filtering, not credentials",
    CONNECT_REFUSED: "host refused the port - wrong port or service down",
    CONNECT_RESET: "peer closed the connection mid-session",
    BANNER_TIMEOUT: "TCP opened but no 220 banner - wrong port, or a proxy intercepting",
    TLS: "TLS negotiated badly - certificate/CA problem, do not retry",
    AUTH: "login rejected - credential problem, do not retry",
    PERMISSION: "logged in but the account may not write that path",
    DATA_CHANNEL: "control channel fine, transfer channel failed - passive-mode/port range",
    PROTOCOL: "server replied in an unexpected shape",
    STORAGE: "server refused the write (quota/space)",
    TRANSIENT: "server reported a temporary condition",
    UNKNOWN: "unclassified - see exception type and message",
}

_CODE_RE = re.compile(r"\b(\d{3})\b")


class MissingCredentialError(RuntimeError):
    """One or more mandatory deployment credentials are not configured."""

    def __init__(self, names: Iterable[str]):
        self.names = tuple(names)
        super().__init__(
            "missing FTP credentials: " + ", ".join(self.names) +
            " (values are never printed)"
        )


def require_env(names: Iterable[str], env: Mapping[str, str] | None = None) -> dict:
    """Return {name: value} or raise MissingCredentialError naming what is absent.

    A GitHub Actions secret that does not exist resolves to the empty string, so
    "set but empty" and "not set" are the same failure and are reported the same.
    """
    env = os.environ if env is None else env
    missing = [n for n in names if not str(env.get(n, "")).strip()]
    if missing:
        raise MissingCredentialError(missing)
    return {n: str(env[n]).strip() for n in names}


def _code_of(exc: BaseException):
    code = getattr(exc, "args", None)
    if code and isinstance(code[0], int):
        return code[0]
    text = " ".join(str(a) for a in getattr(exc, "args", ()) or ())
    m = _CODE_RE.search(text)
    return int(m.group(1)) if m else None


def classify(exc: BaseException, phase: str | None = None) -> str:
    """Map an exception (+ where it happened) to one of the category constants.

    phase is one of "connect", "login", "transfer"; it only breaks ties for
    exceptions that carry no code, e.g. a bare timeout during the banner read.
    """
    if isinstance(exc, MissingCredentialError):
        return AUTH
    if isinstance(exc, socket.gaierror):
        return DNS
    if isinstance(exc, ssl.SSLError) or isinstance(exc, ssl.CertificateError):
        return TLS
    if isinstance(exc, ftplib.error_perm):
        code = _code_of(exc)
        if code in (530, 532):
            return AUTH
        if code in (550, 553):
            return PERMISSION
        if code == 552:
            return STORAGE
        if code in (425, 426, 522):
            return DATA_CHANNEL
        return PERMISSION if phase == "transfer" else PROTOCOL
    if isinstance(exc, ftplib.error_temp):
        code = _code_of(exc)
        if code in (425, 426, 522):
            return DATA_CHANNEL
        return TRANSIENT
    if isinstance(exc, ftplib.error_proto):
        return PROTOCOL
    if isinstance(exc, ftplib.error_reply):
        return PROTOCOL
    if isinstance(exc, (socket.timeout, TimeoutError)):
        if phase == "transfer":
            return DATA_CHANNEL
        return BANNER_TIMEOUT if phase == "login" else CONNECT_TIMEOUT
    if isinstance(exc, ConnectionRefusedError):
        return CONNECT_REFUSED
    if isinstance(exc, (ConnectionResetError, BrokenPipeError, EOFError)):
        return CONNECT_RESET
    if isinstance(exc, OSError):
        if exc.errno in (111,):
            return CONNECT_REFUSED
        if exc.errno in (110, 60):
            return CONNECT_TIMEOUT
        if exc.errno in (104, 32, 54):
            return CONNECT_RESET
    return UNKNOWN


def is_retryable(category: str) -> bool:
    return RETRYABLE.get(category, True)


def describe(exc: BaseException, phase: str | None = None) -> dict:
    """Structured, log-ready description. Never includes credentials."""
    category = classify(exc, phase)
    return {
        "category": category,
        "retryable": is_retryable(category),
        "hint": HINTS.get(category, HINTS[UNKNOWN]),
        "phase": phase or "unknown",
        "exc_type": type(exc).__name__,
        "code": _code_of(exc),
    }


def format_failure(exc: BaseException, phase: str | None = None,
                   attempt: int | None = None, of: int | None = None) -> str:
    d = describe(exc, phase)
    where = f"attempt {attempt}/{of} " if attempt and of else ""
    return (
        f"FTP {where}failed: category={d['category']} phase={d['phase']} "
        f"retryable={'yes' if d['retryable'] else 'no'} "
        f"exc={d['exc_type']} code={d['code']} :: {d['hint']} :: {exc}"
    )

