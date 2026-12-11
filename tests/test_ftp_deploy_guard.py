# -*- coding: utf-8 -*-
"""Tests for tools.ftp_deploy_guard (stdlib only, no network)."""

import os
import socket
import ssl
import unittest

from tools import ftp_deploy_guard as g


class MissingCredentialTests(unittest.TestCase):
    def test_all_present(self):
        got = g.require_env(["A", "B"], env={"A": "x", "B": "y"})
        self.assertEqual(got, {"A": "x", "B": "y"})

    def test_empty_string_counts_as_missing(self):
        with self.assertRaises(g.MissingCredentialError) as cm:
            g.require_env(["A", "B", "C"], env={"A": "x", "B": "  ", "C": ""})
        self.assertEqual(cm.exception.names, ("B", "C"))

    def test_message_never_contains_values(self):
        with self.assertRaises(g.MissingCredentialError) as cm:
            g.require_env(["TOKEN"], env={})
        msg = str(cm.exception)
        self.assertIn("TOKEN", msg)
        self.assertIn("never printed", msg)


class ClassifyTests(unittest.TestCase):
    def test_dns(self):
        self.assertEqual(g.classify(socket.gaierror(-2, "Name or service not known")), g.DNS)

    def test_connect_timeout(self):
        self.assertEqual(g.classify(socket.timeout("timed out"), "connect"), g.CONNECT_TIMEOUT)

    def test_banner_timeout_is_distinguished_from_connect_timeout(self):
        self.assertEqual(g.classify(TimeoutError("timed out"), "login"), g.BANNER_TIMEOUT)

    def test_refused(self):
        self.assertEqual(g.classify(ConnectionRefusedError(111, "refused")), g.CONNECT_REFUSED)

    def test_tls(self):
        self.assertEqual(g.classify(ssl.SSLError("certificate verify failed")), g.TLS)

    def test_auth_530(self):
        e = g.ftplib.error_perm("530 Login incorrect.")
        self.assertEqual(g.classify(e), g.AUTH)
        self.assertFalse(g.is_retryable(g.AUTH))

    def test_permission_550(self):
        self.assertEqual(g.classify(g.ftplib.error_perm("550 Permission denied")), g.PERMISSION)

    def test_data_channel_425(self):
        self.assertEqual(g.classify(g.ftplib.error_perm("425 Can't open data connection")), g.DATA_CHANNEL)

    def test_transient_421(self):
        cat = g.classify(g.ftplib.error_temp("421 Too many connections"))
        self.assertEqual(cat, g.TRANSIENT)
        self.assertTrue(g.is_retryable(cat))

    def test_unicode_error_with_code_in_text(self):
        self.assertEqual(g.classify(RuntimeError("552 Disk quota exceeded")), g.UNKNOWN)
        self.assertEqual(g.classify(g.ftplib.error_perm("552 Disk quota exceeded")), g.STORAGE)

    def test_unknown_is_retryable_but_flagged(self):
        cat = g.classify(ValueError("weird"))
        self.assertEqual(cat, g.UNKNOWN)
        self.assertTrue(g.is_retryable(cat))


class FormatTests(unittest.TestCase):
    def test_failure_line_is_greppable_and_value_free(self):
        e = g.ftplib.error_perm("530 Login incorrect for user secret-user")
        line = g.format_failure(e, phase="login", attempt=1, of=4)
        self.assertIn("category=auth_error", line)
        self.assertIn("phase=login", line)
        self.assertIn("retryable=no", line)
        self.assertIn("attempt 1/4", line)

    def test_describe_shape(self):
        d = g.describe(socket.timeout("t"), "transfer")
        self.assertEqual(d["category"], g.DATA_CHANNEL)
        self.assertTrue(d["retryable"])
        self.assertIn("hint", d)


if __name__ == "__main__":
    unittest.main()

