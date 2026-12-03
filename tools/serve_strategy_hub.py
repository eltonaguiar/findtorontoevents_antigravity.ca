#!/usr/bin/env python3
"""Serve the strategy hub AND the source files it links to, from one port.

Why this exists: every strategy row now links to the code that implements it, so the
server has to reach two places at once — docs/strategy_hub/ for the page, and the repo
root for /code/<path>. Plain `python3 -m http.server` can only serve one directory.

  /                     -> docs/strategy_hub/index.html (redirects to the hub)
  /<file>               -> docs/strategy_hub/<file>
  /code/<repo path>     -> <repo root>/<repo path>   (read-only, escape-proof)

PAPER ONLY. Reads local files; binds 0.0.0.0 so the LAN (including the Windows box)
can reach it.
"""
from __future__ import annotations

import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(ROOT, "docs", "strategy_hub")
TEXT_EXT = (".py", ".json", ".md", ".yaml", ".yml", ".txt", ".csv", ".html", ".js", ".sql")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HUB, **kw)

    def _serve_code(self, path: str) -> bool:
        rel = os.path.normpath(unquote(path))
        if rel.startswith("..") or os.path.isabs(rel):
            self.send_error(403, "path escapes the repo")
            return True
        full = os.path.join(ROOT, rel)
        real = os.path.realpath(full)
        if not real.startswith(os.path.realpath(ROOT) + os.sep):
            self.send_error(403, "path escapes the repo")
            return True
        if not os.path.isfile(real):
            self.send_error(404, "no such file")
            return True
        if not real.lower().endswith(TEXT_EXT):
            self.send_error(415, "not a text file")
            return True
        try:
            with open(real, "rb") as fh:
                body = fh.read()
        except OSError as e:
            self.send_error(500, str(e))
            return True
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)
        return True

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/code/"):
            self._serve_code(path[len("/code/"):])
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
    print(f"Strategy Hub   -> http://localhost:{port}/")
    print(f"Source (read)  -> http://localhost:{port}/code/tools/theory_lab.py")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
