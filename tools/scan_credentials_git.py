#!/usr/bin/env python3
"""scan_credentials_git.py - stop credentials being committed, and find the ones
that already were.

Three modes, one set of rules:

  --staged            what a pre-commit hook runs: staged paths + staged content
  (default, local)    this repo's tracked files and every path in its history
  --github OWNER      every repo's default-branch tree via the gh CLI

Why name-first: the files that leak are the ones nobody meant to track, and their
names are stable (`dbpasses.txt`, `.gh_cred_tmp`, `readcred.ps1`). Content is
read only for high-signal token shapes, and a match is reported by PATH - never
by value. File contents are never printed, so running this cannot leak further.

Exit 1 when anything is found, so it works as a CI gate.

  python3 tools/scan_credentials_git.py --staged
  python3 tools/scan_credentials_git.py --since 2026-01-01
  python3 tools/scan_credentials_git.py --github eltonaguiar
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- names that must never be committed -------------------------------------
# Matched against the basename, case-insensitively.
BAD_NAMES = [
    r"^dbpass(es|word)?s?(\.txt)?(\.bak[^/]*)?$",
    r"^\.gh_cred_tmp$",
    r"^gh_cred.*",
    r"^readcred\.ps1$",
    r"^get_gh_token\.ps1$",
    r"^extract_dbpass\.py$",
    r"^get_dbpass\.py$",
    # Any .env variant is a credential file. The old list enumerated `.env` and
    # `.env.{local,prod,production}`, so `favcreators/docs/api/.env.events` and its
    # public twin - a full EVENTS_MYSQL_* block with a real password - were tracked
    # in the public repo from 2026-12-17 and this scanner said nothing on any of its
    # three modes. OK_NAME_RE below still exempts .example/.sample/.template/.dist,
    # so the pattern people are supposed to use is unaffected.
    r"^\.env(\.[a-z0-9_.-]+)?$",
    r"^id_(rsa|dsa|ecdsa|ed25519)$",
    r"^.*\.(pem|p12|pfx|keystore|jks)$",
    r"^(credentials|secrets)\.(json|ya?ml|ini|txt)$",
    r"^\.netrc$",
    r"^\.pgpass$",
]
BAD_RE = re.compile("|".join("(?:%s)" % p for p in BAD_NAMES), re.I)

# Explicitly fine: placeholders and samples are the pattern we WANT people to use.
OK_NAME_RE = re.compile(r"(\.example|\.sample|\.template|\.dist|_sample)$", re.I)

# High-signal secret shapes. Deliberately narrow: a false positive that blocks a
# push is worse than a name match, and the names above catch the real cases.
SECRET_PATTERNS = [
    (r"-----BEGIN (RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----", "private key block"),
    (r"\bgh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"\bgithub_pat_[A-Za-z0-9_]{30,}", "GitHub fine-grained PAT"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key id"),
    (r"\bsk-(ant-|or-|proj-)?[A-Za-z0-9_\-]{24,}", "API secret key (sk-)"),
    (r"\bxox[baprs]-[A-Za-z0-9\-]{10,}", "Slack token"),
    (r"(?i)\b(postgres|postgresql|mysql|mongodb(?:\+srv)?)://[^\s:@/]+:[^\s:@/]{6,}@",
     "database URL with inline password"),
    # Password assignments are matched by PASSWORD_ASSIGN_RE below: they need
    # more than a regex hit to tell a literal value from code that builds one.
]
SECRET_RES = [(re.compile(p), label) for p, label in SECRET_PATTERNS]


# A literal on the right-hand side only. `const password =
# form.querySelector(".pw").value` is a DOM read, not a credential.
# The quoted branch allows neither quote type inside, so a shell/PHP/JS
# concatenation like  lines.append('MYSQL_PASSWORD="' + db_pass + '"')
# never matches: the character after the opening quote is the other quote.
# The bare branch is a token at end of line (dotenv, INI).
PASSWORD_ASSIGN_RE = re.compile(
    r"(?i)(password|passwd|pwd)\s*[=:]\s*(?:"
    r"(?P<q>['\"])(?P<quoted>[^'\"]{8,})(?P=q)"
    r"|(?P<bare>[A-Za-z0-9_\-!@#$%^&*]{8,})\s*$)")
# Code that builds a value, not a value itself: a quoted expression, not a
# literal. These shapes come from real main-tree lines that the old regex
# matched and that blocked every commit staging them (2026-12-24):
#   lines.append('MYSQL_PASSWORD="' + db_pass + '"')   -> ' + db_pass + '
#   "DB_STOCKS_PASSWORD=" + q(stocks_pw) + "\n" +      ->  + q(stocks_pw) + 
#   password: "{{ secrets.DB_PASSWORD }}"             -> {{ secrets.DB_PASSWORD }}
#   password = "abcdefghij" + suffix                   -> followed by +
_CODE_IN_QUOTED_RE = re.compile(
    r"(?:^|\s)\+|(?:\+)(?:\s|$)|[{}]|[A-Za-z_]\w*\s*\(|\$[({A-Za-z_]")
# What immediately follows the closing quote: an operator means the string is
# one fragment of an expression, e.g. `password = "abcdefghij" + suffix`.
_AFTER_QUOTED_RE = re.compile(r"^\s*(?:\+|\.|\)|%|\|)")


def _password_assignment_match(line):
    """True when `line` assigns a literal password, not code building one."""
    for m in PASSWORD_ASSIGN_RE.finditer(line):
        if m.group("quoted") is None:
            return True
        if _CODE_IN_QUOTED_RE.search(m.group("quoted")):
            continue
        if _AFTER_QUOTED_RE.match(line[m.end():]):
            continue
        return True
    return False


def scan_line(line):
    """Return the label of the first secret shape on `line`, or None."""
    for rex, label in SECRET_RES:
        if rex.search(line):
            return label
    if _password_assignment_match(line):
        return "password assignment"
    return None

# A line containing any of these is a placeholder, not a secret.
PLACEHOLDER_RE = re.compile(
    r"(\byour[-_ ][a-z]+|replace[-_ ]?me|changeme|x{8,}|\*{4,}|"
    r"placeholder|example|<[^>]{2,40}>|\.\.\.|redacted|dummy|fake|test[-_]?key|"
    r"\$\{?[A-Z_]+\}?)", re.I)

# Files too large or too binary to worth scanning by content.
MAX_BYTES = 512 * 1024
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


def run(args, cwd=None, timeout=120):
    try:
        # errors="replace": `git show :<path>` returns whatever bytes the blob
        # holds. Staging a merge that carries a non-UTF-8 artefact (or any
        # committed binary) made text=True raise UnicodeDecodeError and crashed
        # the pre-commit hook, so no commit could be made at all (2026-12-06).
        # Replacement characters cannot spell a secret, so decoding never widens
        # what this scanner accepts — it only stops the scan aborting.
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                           errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout


def bad_path(path):
    base = path.rstrip("/").split("/")[-1]
    if OK_NAME_RE.search(base):
        return False
    # Vendored CA bundles and installed packages are certificate stores, not
    # secrets. certifi's cacert.pem is the public root set - flagging it makes
    # the scanner cry wolf on every Python venv.
    norm = path.replace("\\", "/").lower()
    if "site-packages/" in norm or "dist-packages/" in norm:
        return False
    if base.lower() in ("cacert.pem", "ca-bundle.crt", "ca-certificates.crt"):
        return False
    return bool(BAD_RE.match(base))


def scan_text(text, path):
    """Return [(path, label)] for high-signal secrets. Values never leave here."""
    hits = []
    for i, line in enumerate(text.splitlines()):
        if len(line) > 4000:
            continue
        if PLACEHOLDER_RE.search(line):
            continue
        label = scan_line(line)
        if label:
            hits.append((path, "%s (line %d)" % (label, i + 1)))
    return hits


# --------------------------------------------------------------------------- #
# modes
# --------------------------------------------------------------------------- #
def mode_staged():
    files = [f for f in run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]).splitlines() if f]
    findings = []
    for f in files:
        if bad_path(f):
            findings.append((f, "sensitive filename"))
            continue
        if os.path.splitext(f)[1].lower() in {".png", ".jpg", ".jpeg", ".gif", ".zip", ".gz", ".pdf", ".pyc"}:
            continue
        blob = run(["git", "show", ":%s" % f])
        if blob and len(blob) <= MAX_BYTES:
            findings.extend(scan_text(blob, f))
    return findings


def mode_local(since=""):
    findings = []
    tracked = [f for f in run(["git", "ls-files"]).splitlines() if f]
    for f in tracked:
        if bad_path(f):
            findings.append((f, "sensitive filename (tracked now)"))
    # every path that ever existed in this repo's history
    log_args = ["git", "log", "--all", "--name-only", "--pretty=format:"]
    if since:
        log_args.insert(2, "--since=%s" % since)
    seen = set()
    for line in run(log_args, timeout=300).splitlines():
        line = line.strip()
        if not line or line in seen:
            continue
        seen.add(line)
        if bad_path(line):
            findings.append((line, "sensitive filename (in history)"))
    # content: only tracked files, skip binaries and huge files
    grep = run(["git", "grep", "-I", "-l", "-E",
                r"BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}"])
    for f in grep.splitlines():
        f = f.strip()
        if f and not bad_path(f):
            findings.append((f, "secret-shaped content in a tracked file"))
    return findings


def gh(args):
    return run(["gh"] + args, timeout=90)


def mode_github(owner, limit=0):
    repos = []
    for line in gh(["repo", "list", owner, "--limit", "400", "--json", "name,isPrivate,pushedAt",
                    "--jq", '.[] | "\\(.name)\\t\\(.isPrivate)\\t\\(.pushedAt)"']).splitlines():
        p = line.split("\t")
        if len(p) >= 3:
            repos.append((p[0], p[1], p[2]))
    if limit:
        repos = repos[:limit]
    findings = []

    def check(item):
        name, private, pushed = item
        meta = json.loads(gh(["api", "repos/%s/%s" % (owner, name)]) or "{}")
        branch = meta.get("default_branch") or "main"
        tree = json.loads(gh(["api", "repos/%s/%s/git/trees/%s?recursive=1" % (owner, name, branch)]) or "{}")
        out = []
        for e in tree.get("tree") or []:
            p = e.get("path") or ""
            if not bad_path(p):
                continue
            verdict = "sensitive filename on %s" % branch
            # A sensitive NAME with placeholder-only values is the pattern we ask
            # people to use, not a leak. Read the file before alarming on it.
            body = gh(["api", "repos/%s/%s/contents/%s?ref=%s" % (owner, name, p, branch)])
            try:
                import base64
                txt = base64.b64decode(json.loads(body)["content"]).decode("utf-8", "replace")
                vals = [l.split("=", 1)[1].strip() for l in txt.splitlines()
                        if "=" in l and not l.strip().startswith("#")]
                if vals and all(PLACEHOLDER_RE.search(v) or len(v) < 8 for v in vals):
                    verdict = "placeholder-only (ok) on %s" % branch
            except Exception:
                pass
            out.append((name, p, verdict, private))
        return out

    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(check, repos):
            findings.extend(res)
    return findings, len(repos)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--staged", action="store_true", help="check what is staged (pre-commit)")
    ap.add_argument("--since", default="", help="limit local history scan, e.g. 2026-01-01")
    ap.add_argument("--github", default="", metavar="OWNER", help="scan every repo's default branch")
    ap.add_argument("--limit", type=int, default=0, help="cap repos in --github mode")
    a = ap.parse_args()

    if a.staged:
        f = mode_staged()
        if f:
            print("BLOCKED - staged content contains credentials:\n")
            for path, why in f:
                print("  %-60s %s" % (path, why))
            print("\nRemove it from the commit:  git restore --staged <path>")
            print("If it is already committed, rotate the credential - history edits are"
                  " not a rotation.")
            return 1
        print("pre-commit: no credential paths or secret shapes staged")
        return 0

    if a.github:
        f, n = mode_github(a.github, a.limit)
        print("scanned %d repo(s) under %s (default branches)" % (n, a.github))
        if not f:
            print("no sensitive filenames reachable from a ref")
            return 0
        print("\n%d finding(s):" % len(f))
        for repo, path, why, private in sorted(f):
            print("  %-38s %-46s %-12s %s" % (repo, path, "private" if private == "true" else "PUBLIC", why))
        print("\nNote: this sees only what a ref can reach. An orphan commit"
              " (no branch, fetched by SHA) is invisible to the API by design -"
              " purging those needs GitHub Support or a repo delete/recreate.")
        return 1

    f = mode_local(a.since)
    if not f:
        print("no credential paths in this repo's working tree or history")
        return 0
    print("%d finding(s) in %s:" % (len(f), REPO))
    for path, why in sorted(set(f)):
        print("  %-64s %s" % (path, why))
    print("\nHistory findings are still readable by SHA after the file is deleted."
          "\nRotate the credential first; then purge (filter-repo) and ask GitHub to gc.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
