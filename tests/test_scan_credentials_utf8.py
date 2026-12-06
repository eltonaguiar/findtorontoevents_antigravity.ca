"""The pre-commit credential scanner must not die on non-UTF-8 blobs.

2026-12-06: merging origin/main into a branch staged a binary artefact, and
tools/scan_credentials_git.py::run() used text=True with no error handler, so
`git show :<path>` raised UnicodeDecodeError and the pre-commit hook crashed —
making every commit in the repository impossible until it was bypassed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.scan_credentials_git import run  # noqa: E402


def test_run_tolerates_invalid_utf8_output():
    out = run([sys.executable, "-c",
               "import sys; sys.stdout.buffer.write(b'\\x80\\xffsecretish')"])
    assert isinstance(out, str)
    # Undecodable bytes become U+FFFD; the rest of the text still arrives.
    assert "secretish" in out


def test_run_still_returns_normal_output():
    out = run([sys.executable, "-c", "print('hello')"])
    assert out.strip() == "hello"
