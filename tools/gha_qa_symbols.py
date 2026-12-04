#!/usr/bin/env python3
"""gha_qa_symbols.py — offline symbol-resolution auditor for this estate.

THE OPERATOR'S QUESTION
    "we have some symbol lookups, is it failing and if so why. is it looking up
     a crypto against a stocks database, or getting the slightly incorrect
     symbol name"

This tool answers that with COUNTS, not hypotheses. It never guesses and it never
invents a symbol: every symbol it reports was read out of a file on disk.

THREE THINGS IT MEASURES
  1. SOURCES      which symbols each data source actually contains, and in what
                  spelling (`BTCUSDT` vs `BTC/USDT` vs `BTC-USD`).
  2. RESOLUTION   for each naming convention, how many probe symbols would FAIL
                  to resolve against each source. A crypto instrument asked of an
                  ETF price cache is 100% failure by construction — that is the
                  "crypto against a stocks database" defect, quantified.
  3. ROUTING      where the source chooses a datasource for a symbol, and whether
                  the choice depends on the instrument's ASSET CLASS (correct) or
                  on the shape of the string / a hardcoded default / a cross-class
                  fallback (the defect).

  CAT-A  asset-class-aware routing      (`asset_class ==`, `is_crypto` guard)
  CAT-B  symbol-shape heuristic         (`endswith("USDT")`, `"-USD" in s`, `len(s)`)
  CAT-C  hardcoded/unconditional        (provider called with no class guard)
  CAT-D  cross-class fallback           (crypto provider fails -> stock provider)

EXIT CODES
    0 no findings        1 findings        2 could not complete        3 nothing to check

USAGE
    python3 tools/gha_qa_symbols.py audit   --json --out reports/symbols.json
    python3 tools/gha_qa_symbols.py sources
    python3 tools/gha_qa_symbols.py routing --max-sites 30

Offline by design: no network, no DB writes, no pip installs. If a source is
unreadable the tool says so and continues with what it has.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# SOURCE REGISTRY — every place that holds a symbol universe on disk.
# `asset_class` is what the source CLAIMS to hold; the audit checks that claim.
# ---------------------------------------------------------------------------
SOURCES: List[Dict[str, Any]] = [
    {
        "name": "crypto_data.db:klines.pair",
        "kind": "sqlite",
        "path": "crypto_data.db",
        "query": "SELECT DISTINCT pair FROM klines",
        "asset_class": "crypto",
        "role": "crypto OHLCV store",
    },
    {
        "name": "portfolios/price_cache.json",
        "kind": "json_keys",
        "path": "portfolios/price_cache.json",
        "asset_class": "equity/etf",
        "role": "portfolio price cache (ETF tickers)",
    },
    {
        "name": "reports/forward_price_cache.json",
        "kind": "json_keys",
        "path": "reports/forward_price_cache.json",
        "asset_class": "equity/etf",
        "role": "forward-validation price cache (ETF/commodity tickers)",
    },
    {
        "name": "portfolio_tracker/data/symbol_report_*.json",
        "kind": "glob_json_keys",
        "path": "portfolio_tracker/data/symbol_report_*.json",
        "asset_class": "crypto",
        "role": "per-symbol reports (filename-encoded symbols)",
        "symbol_from_filename": True,
    },
    {
        # This one carries a STORED asset_class next to the symbol, so the tool
        # can compare the tag against the spelling instead of trusting either.
        "name": "audit_trail/audit_trail.db:pick_lifecycle_log.symbol",
        "kind": "sqlite_tagged",
        "path": "audit_trail/audit_trail.db",
        "query": ("SELECT symbol, asset_class, COUNT(*) FROM pick_lifecycle_log "
                  "WHERE symbol IS NOT NULL GROUP BY symbol, asset_class"),
        "asset_class": "mixed",
        "role": "pick lifecycle log (6 mixed symbol formats, tagged asset_class)",
    },
    {
        "name": "data/live_picks.db:live_picks.symbol",
        "kind": "sqlite",
        "path": "data/live_picks.db",
        "query": "SELECT DISTINCT symbol FROM live_picks WHERE symbol IS NOT NULL",
        "asset_class": "mixed",
        "role": "live picks DB (mixed classes)",
    },
    {
        "name": "incubator/forward_test.db",
        "kind": "sqlite",
        "path": "incubator/forward_test.db",
        "query": "SELECT DISTINCT symbol FROM forward_signals WHERE symbol IS NOT NULL",
        "asset_class": "crypto",
        "role": "forward-test results",
    },
    {
        "name": "alpha_engine/config.py:CRYPTO_SYMBOLS",
        "kind": "python_dict_keys",
        "path": "alpha_engine/config.py",
        "symbol": "CRYPTO_SYMBOLS",
        "asset_class": "crypto",
        "role": "declared crypto universe (yfinance BASE-USD form + remaps)",
    },
]

# Known crypto bases (not exhaustive — used only to CLASSIFY, never to invent).
CRYPTO_BASES = set("""
BTC ETH USDT USDC BNB SOL XRP ADA DOGE TRX AVAX DOT MATIC POL LINK LTC BCH XLM
ATOM ETC FIL APT ARB OP SUI SEI TIA INJ NEAR AAVE UNI MKR CRV SAND MANA GRT IMX
RNDR RENDER FET AGIX OCEAN TAO WLD JUP PYTH JTO WIF BONK PEPE SHIB FLOKI MEME
ORDI STX RUNE KSM DASH ZEC XMR EOS NEO IOTA ALGO VET HBAR THETA FTM ROSE CFX
KAVA KNC SNX COMP YFI ZRX BAT ENJ CHZ GALA AXS SLP APE GMT LDO EIGEN ENA ONDO
PENDLE ETHERFI ETHFI W BTCTOKEN WBTC PAXG XAUT USDE FDUSD RLUSD PYUSD TUSD
BANANA BANANAS31 ASTER HYPE VIRTUAL TURBO MUBARAK PNUT ACT GOAT AI16Z
""".split())

QUOTE_ASSETS = ["USDT", "USDC", "FDUSD", "BUSD", "TUSD", "RLUSD", "USD1", "PYUSD",
                "DAI", "USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD",
                "BTC", "ETH", "BNB", "TRY", "BRL"]
# Stablecoin quotes are unambiguous even when the base is one character
# (S/USDT). Fiat/yahoo suffixes are not (ABNB would parse as A + BNB).
STABLE_QUOTES = {"USDT", "USDC", "FDUSD", "BUSD", "TUSD", "USD1", "RLUSD", "PYUSD", "DAI"}

CRYPTO_QUOTES = {"USDT", "USDC", "FDUSD", "BUSD", "TUSD", "RLUSD", "USD1", "PYUSD",
                 "DAI", "BTC", "ETH", "BNB"}
FIAT = {"USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD", "CNY", "HKD",
        "SEK", "NOK", "MXN", "INR", "TRY", "BRL", "ZAR", "SGD"}

SEPARATORS = ("/", "-", "_", ":")

# ---------------------------------------------------------------------------
# ROUTING RULES — each classifier is a claim about code shape. Counted, listed
# with file:line, never summarised into a story.
# ---------------------------------------------------------------------------
ASSET_CLASS_GUARD = re.compile(
    r"\b(asset_class|assetclass|is_crypto|is_stock|is_equity|instrument_type|"
    r"security_type|is_forex|is_fx|market_type|klass)\b", re.I)

SHAPE_HEURISTIC = re.compile(
    r"""(?:\.endswith\(\s*["'](?:USDT|USDC|USD|BUSD|-USD|/USDT|=F|=X)["']\s*\)"""
    r"""|["'](?:USDT|USDC|BUSD)["']\s+in\s+\w"""
    r"""|["']-USD["']\s+in\s+\w"""
    r"""|["']/["']\s+in\s+\w*(?:sym|symbol|ticker|pair)"""
    r"""|\blen\(\s*\w*(?:sym|symbol|ticker)\w*\s*\)\s*[<>=]"""
    r"""|\b\w*(?:sym|symbol|ticker)\w*\.isupper\(\)"""
    r"""|\b\w*(?:sym|symbol|ticker)\w*\.isalpha\(\))""",
    re.I)

PROVIDER_SITES = re.compile(
    r"""(\byfinance\b|\byf\.(?:download|Ticker)\b|\bTicker\(\s*[a-zA-Z_]"""
    r"""|\bpolygon\b|\bfinnhub\b|\balpha_vantage\b|\bAlphaVantage\b"""
    r"""|\btiingo\b|\bfinancialmodelingprep\b|\bFMP\b|\bcoingecko\b"""
    r"""|\bpycoingecko\b|\bccxt\b|\bbinance\b|BINANCE|\bBybit\b|\bokx\b"""
    r"""|\bkraken\b|\bcoinbase\b|\bTwelveData\b|\bIEX\b|\bstooq\b)""")

# A provider CALL, not a mention. Imports, comments, log strings and bare words
# are excluded by the call-form requirement and by is_noise_line() below.
PROVIDER_CALL = re.compile(
    r"""(?:\byf\.(?:download|Ticker)\b|\byfinance\.(?:download|Ticker)\b"""
    r"""|\bTicker\(\s*[A-Za-z_"'f]"""
    r"""|\bccxt\.\w+\(|\.fetch_ohlcv\(|\.fetch_ticker\(|\.fetch_tickers\("""
    r"""|\b(?:binance|bybit|okx|kraken|coinbase|bitget|kucoin|kucoinfutures)\.(?:Client|client|fetch|get|Public|Spot|Futures)\w*"""
    r"""|\b(?:RESTClient|RESTClientAsync)\(|Client\(\s*(?:api_key|apikey|key|API_KEY)"""
    r"""|\b(?:polygon|finnhub|tiingo|alpha_vantage|fmp|financialmodelingprep|twelvedata|stooq)\.\w+\("""
    r"""|\brequests\.(?:get|post)\([^\n]*(?:binance|yahoo|coingecko|cryptocompare|polygon|finnhub)"""
    r"""|\burlopen\([^\n]*(?:binance|yahoo|coingecko))""")

SYMBOL_VAR = re.compile(r"\b\w*(?:sym|symbol|ticker|pair|tkr)\w*\b", re.I)

NOISE_LINE = re.compile(
    r"""^\s*(?:#|//|/\*|\*|import\s|from\s+\w+\s+import\s|print\(|logging\.|logger\.|"""
    r"""log\.|console\.|echo\s|puts\s|sys\.stdout)""")

FALLBACK_SITE = re.compile(
    r"""\bexcept\b[^\n]*:|\bfallback\b|\btry_next\b|\bfall[_ ]?back\b""", re.I)


# Message strings the code prints when a symbol does not resolve. These are what
# E4_SYMBOL_LOOKUP in tools/gha_qa.py is trying to catch in CI logs.
RESOLVE_MESSAGE = re.compile(
    r"""["'][^"']*(?:[Qq]uote not found|[Ss]ymbol.{0,30}not found|"""
    r"""[Nn]o data.{0,20}for|[Cc]ould not (?:fetch|resolve|look ?up)|"""
    r"""[Uu]nresolved|[Ii]nvalid (?:symbol|ticker)|[Uu]nknown (?:symbol|ticker)|"""
    r"""[Nn]o klines|[Ee]mpty (?:price|ohlcv))[^"']*["']""")

SKIP_DIRS = {".git", "node_modules", ".worktrees", ".venv", "venv", "__pycache__",
             ".scratch", "bestiejob", "bestiejob-buffy", "dist", "build",
             ".mypy_cache", ".pytest_cache", "reports_backup_pre_h266patch"}
CODE_SUFFIXES = {".py", ".js", ".ts", ".php", ".sh"}


# ---------------------------------------------------------------------------
# NAMING CONVENTIONS
# ---------------------------------------------------------------------------
def split_symbol(sym: str) -> Tuple[str, Optional[str]]:
    """Return (base, quote) for any spelling seen in this estate."""
    s = str(sym).strip().upper()
    s = re.sub(r"\.(US|L|TO|V|AX|HK|T|DE|PA|F)$", "", s)   # exchange suffixes
    s = s.replace("=F", "").replace("=X", "")
    if not s:
        return "", None
    for sep in SEPARATORS:
        if sep in s:
            parts = [p for p in s.split(sep) if p]
            if len(parts) >= 2:
                return parts[0], parts[1]
            if len(parts) == 1:
                return parts[0], None
    # concatenated form: strip the longest matching quote suffix
    for q in sorted(QUOTE_ASSETS, key=len, reverse=True):
        if s.endswith(q) and len(s) > len(q):
            base = s[: -len(q)]
            # A 1-character remainder is far more likely an equity ticker that
            # happens to end in a quote name (ABNB = Airbnb, not A + BNB) —
            # unless the quote is a stablecoin, which no equity ticker ends in.
            if len(base) < 2 and q not in STABLE_QUOTES:
                continue
            return base, q
    return s, None


def spell(sym: str, convention: str) -> str:
    base, quote = split_symbol(sym)
    q = quote or "USDT"
    if convention == "asis":
        return str(sym).upper()
    if convention == "slash":
        return f"{base}/{q}"
    if convention == "concat":
        return f"{base}{q}"
    if convention == "dash_quote":
        return f"{base}-{q}"
    if convention == "dash_usd":
        return f"{base}-USD"
    if convention == "bare":
        return base
    return str(sym).upper()


CONVENTIONS = ["asis", "slash", "concat", "dash_quote", "dash_usd", "bare"]


def classify_asset(sym: str) -> str:
    """crypto | fiat_pair | equity/etf | unknown — from the symbol string alone."""
    raw = re.sub(r"[/\-_]", "", str(sym).upper().strip())
    # Permissive pre-check: a string ending in a stablecoin/fiat-crypto quote IS
    # a crypto pair even when its base is a single character (C/USDT, WUSDT).
    # split_symbol deliberately refuses to strip those, because that is also how
    # equity tickers look (ABNB).
    mq = re.match(r"^(.*?)(USDT|USDC|FDUSD|BUSD|TUSD|USD1)$", raw)
    if mq and mq.group(1):
        b = mq.group(1)
        return "fiat_pair" if (b in FIAT and b != mq.group(2)) else "crypto"

    base, quote = split_symbol(sym)
    if quote:
        if quote in CRYPTO_QUOTES:
            # a fiat base against a crypto quote is an FX pair stored in the
            # wrong place (AUD/USDT), not a crypto instrument.
            if base in FIAT and base != quote:
                return "fiat_pair"
            return "crypto"
        if quote in FIAT:
            if base in FIAT:
                return "fiat_pair"
            if base in CRYPTO_BASES:
                return "crypto"
            # `BASE-USD` is this estate's yfinance crypto convention; equities
            # never carry a -USD suffix here. Treat it as crypto unless the base
            # is a known fiat.
            if quote == "USD" and base and base not in FIAT and re.fullmatch(r"[A-Z0-9]{1,10}", base):
                return "crypto"
            return "unknown_pair"
    if base in CRYPTO_BASES:
        return "crypto"
    if base in FIAT:
        return "fiat_pair"
    if re.fullmatch(r"[A-Z]{1,5}", base or ""):
        return "equity/etf"
    return "unknown"


# ---------------------------------------------------------------------------
# ENUMERATION
# ---------------------------------------------------------------------------
def load_source(src: Dict[str, Any], root: Path) -> Dict[str, Any]:
    out = {"name": src["name"], "kind": src["kind"], "path": src["path"],
           "asset_class": src["asset_class"], "role": src.get("role"),
           "symbols": [], "ok": False, "error": None}
    p = root / src["path"]
    try:
        if src["kind"] == "sqlite":
            if not p.exists():
                out["error"] = f"missing: {src['path']}"
                return out
            conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
            rows = conn.execute(src["query"]).fetchall()
            conn.close()
            out["symbols"] = sorted({str(r[0]) for r in rows if r and r[0] is not None})
            out["query"] = src["query"]
        elif src["kind"] == "json_keys":
            if not p.exists():
                out["error"] = f"missing: {src['path']}"
                return out
            data = json.loads(p.read_text())
            keys: List[str] = []
            if isinstance(data, dict):
                # accept either {SYM: ...} or {something: {SYM: ...}}
                keys = [k for k in data.keys() if isinstance(k, str)]
                if len(keys) < 3:
                    for v in data.values():
                        if isinstance(v, dict):
                            keys.extend(k for k in v.keys() if isinstance(k, str))
            out["symbols"] = sorted({k for k in keys if re.fullmatch(r"[A-Za-z0-9./_\-=]{1,15}", k)})
        elif src["kind"] == "sqlite_tagged":
            if not p.exists():
                out["error"] = f"missing: {src['path']}"
                return out
            conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
            rows = conn.execute(src["query"]).fetchall()
            conn.close()
            tagged = [{"symbol": str(r[0]), "asset_class": (str(r[1]) if r[1] else ""),
                       "rows": int(r[2] or 0)} for r in rows]
            out["tagged"] = tagged
            out["symbols"] = sorted({t["symbol"] for t in tagged})
            out["query"] = src["query"]
        elif src["kind"] == "python_dict_keys":
            if not p.exists():
                out["error"] = f"missing: {src['path']}"
                return out
            text = p.read_text(errors="replace")
            var = src["symbol"]
            import ast
            keys: List[str] = []
            decl_line = None
            try:
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    targets, value = [], None
                    if isinstance(node, ast.Assign):
                        targets, value = node.targets, node.value
                    elif isinstance(node, ast.AnnAssign):
                        targets, value = [node.target], node.value
                    if not isinstance(value, ast.Dict):
                        continue
                    names = [t.id for t in targets if isinstance(t, ast.Name)]
                    if var not in names:
                        continue
                    # only TOP-LEVEL keys: ast.Dict.keys are exactly those
                    keys = [k.value for k in value.keys
                            if isinstance(k, ast.Constant) and isinstance(k.value, str)]
                    decl_line = getattr(node, "lineno", None)
                    break
            except SyntaxError as exc:
                out["error"] = f"could not parse {src['path']}: {exc}"
                return out
            if not keys:
                out["error"] = f"{var} not found (or not a literal dict) in {src['path']}"
                return out
            out["symbols"] = sorted(set(keys))
            out["declaration"] = f"{src['path']}:{decl_line}"
        elif src["kind"] == "glob_json_keys":
            files = sorted(root.glob(src["path"]))
            if not files:
                out["error"] = f"no files match: {src['path']}"
                return out
            syms: Set[str] = set()
            for f in files:
                if src.get("symbol_from_filename"):
                    m = re.search(r"symbol_report_([A-Za-z0-9]+)\.json", f.name)
                    if m:
                        syms.add(m.group(1))
            out["symbols"] = sorted(syms)
            out["files"] = len(files)
        out["ok"] = True
    except sqlite3.OperationalError as exc:
        out["error"] = f"sqlite: {exc} (locked/corrupt; fell back to caches only)"
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    out["count"] = len(out["symbols"])
    out["sample"] = out["symbols"][:12]
    return out


def instrument_index(source: Dict[str, Any]) -> Dict[Tuple[str, Optional[str]], List[str]]:
    idx: Dict[Tuple[str, Optional[str]], List[str]] = defaultdict(list)
    for s in source["symbols"]:
        idx[split_symbol(s)].append(s)
    return idx


# ---------------------------------------------------------------------------
# RESOLUTION MATRIX
# ---------------------------------------------------------------------------
def resolution_matrix(sources: List[Dict[str, Any]],
                      probe_source: Dict[str, Any]) -> Dict[str, Any]:
    """For each target source x naming convention: how many probe instruments fail?

    "Fails to resolve" is literal: the exact string we would look up is not a key
    the target source contains. No fuzzy matching, because fuzzy matching is how
    you get a BTC quote from a BYND row.
    """
    probe = probe_source["symbols"]
    matrix: Dict[str, Dict[str, Any]] = {}
    for tgt in sources:
        if not tgt["ok"] or tgt["name"] == probe_source["name"]:
            continue
        keys = {s.upper() for s in tgt["symbols"]}
        keys_norm = {re.sub(r"[/\-_]", "", k) for k in keys}
        col: Dict[str, Any] = {}
        for conv in CONVENTIONS:
            attempted = [spell(s, conv) for s in probe]
            misses = [a for a in attempted if a.upper() not in keys
                      and re.sub(r"[/\-_]", "", a.upper()) not in keys_norm]
            col[conv] = {
                "attempted": len(attempted),
                "unresolved": len(misses),
                "unresolved_pct": round(100.0 * len(misses) / max(1, len(attempted)), 1),
                "examples": sorted(set(misses))[:8],
            }
        matrix[tgt["name"]] = col
    return matrix


def attempt_resolution(source_symbols: Set[str], probe: Iterable[str]) -> Dict[str, Any]:
    keys = {s.upper() for s in source_symbols}
    keys_norm = {re.sub(r"[/\-_]", "", k) for k in keys}
    hit, miss = [], []
    for p in probe:
        (hit if (p.upper() in keys or re.sub(r"[/\-_]", "", p.upper()) in keys_norm)
         else miss).append(p)
    return {"resolved": len(hit), "unresolved": len(miss),
            "unresolved_examples": sorted(set(miss))[:10],
            "resolved_examples": sorted(set(hit))[:5]}


# ---------------------------------------------------------------------------
# ROUTING AUDIT
# ---------------------------------------------------------------------------
def iter_code_files(root: Path, limit: int = 20000) -> Iterable[Path]:
    n = 0
    for p in root.rglob("*"):
        if n >= limit:
            return
        if not p.is_file() or p.suffix not in CODE_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        try:
            if p.stat().st_size > 3_000_000:
                continue
        except OSError:
            continue
        n += 1
        yield p


def audit_routing(root: Path, max_sites: int = 25) -> Dict[str, Any]:
    cats: Counter = Counter()
    cat_files: Set[Tuple[str, str]] = set()
    cat_sites: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    messages: List[Dict[str, Any]] = []
    files_scanned = 0

    for path in iter_code_files(root):
        try:
            text = path.read_text(errors="replace")
        except Exception:
            continue
        if not any(t in text for t in ("yfinance", "binance", "coingecko", "ccxt",
                                       "polygon", "finnhub", "Ticker(", "symbol",
                                       "ticker")):
            continue
        files_scanned += 1
        lines = text.splitlines()
        rel = str(path.relative_to(root))
        for i, line in enumerate(lines):
            if NOISE_LINE.match(line) or line.lstrip().startswith("#"):
                continue
            if RESOLVE_MESSAGE.search(line):
                messages.append({"file": rel, "line": i + 1,
                                 "message": RESOLVE_MESSAGE.search(line).group(0)[:160]})
            # --- CAT-B: shape heuristic ---------------------------------
            if SHAPE_HEURISTIC.search(line):
                cats["CAT-B"] += 1
                cat_files.add(("CAT-B", rel))
                if not any(ASSET_CLASS_GUARD.search(lines[j])
                           for j in range(max(0, i - 10), i + 1)):
                    cats["CAT-B_UNGUARDED"] += 1
                if len(cat_sites["CAT-B"]) < max_sites * 3:
                    cat_sites["CAT-B"].append({
                        "file": rel, "line": i + 1, "code": line.strip()[:180],
                        "guard_within_10_lines": bool(
                            any(ASSET_CLASS_GUARD.search(lines[j])
                                for j in range(max(0, i - 10), i + 1)))})
                continue
            # --- provider CALL sites ------------------------------------
            if not PROVIDER_CALL.search(line):
                continue
            cats["PROVIDER_CALLS"] += 1
            cat_files.add(("PROVIDER_CALLS", rel))
            carries_symbol = bool(SYMBOL_VAR.search(line))
            if carries_symbol:
                cats["PROVIDER_CALLS_WITH_SYMBOL"] += 1
            window_back = "\n".join(lines[max(0, i - 12): i + 1])
            guarded = bool(ASSET_CLASS_GUARD.search(window_back))
            window_fb = "\n".join(lines[max(0, i - 12): i + 12])
            other_provider = bool(PROVIDER_CALL.search(window_fb.replace(line, "", 1)))
            # Cross-class fallback = provider A was called, then an `except`
            # appeared, and now provider B is being called. That is the pattern
            # that turns a crypto failure into a stock-database lookup.
            nearby_except = False
            last_provider_before = -1
            last_except = -1
            for j in range(max(0, i - 20), i):
                if PROVIDER_CALL.search(lines[j]):
                    last_provider_before = j
                if re.match(r"\s*except\b", lines[j]):
                    last_except = j
            nearby_except = last_provider_before >= 0 and last_except > last_provider_before
            if guarded:
                cats["CAT-A"] += 1
                cat_files.add(("CAT-A", rel))
                if len(cat_sites["CAT-A"]) < max_sites:
                    cat_sites["CAT-A"].append({"file": rel, "line": i + 1,
                                               "code": line.strip()[:180]})
            elif nearby_except and other_provider:
                cats["CAT-D"] += 1
                cat_files.add(("CAT-D", rel))
                if len(cat_sites["CAT-D"]) < max_sites:
                    cat_sites["CAT-D"].append({"file": rel, "line": i + 1,
                                               "code": line.strip()[:180],
                                               "why": "provider call inside/near try-except "
                                                      "with another provider in the window"})
            else:
                cats["CAT-C"] += 1
                cat_files.add(("CAT-C", rel))
                if len(cat_sites["CAT-C"]) < max_sites * 2:
                    cat_sites["CAT-C"].append({"file": rel, "line": i + 1,
                                               "code": line.strip()[:180],
                                               "carries_symbol": carries_symbol})
    return {
        "files_scanned": files_scanned,
        "counts": dict(cats),
        "files_by_category": {k: len({f for c, f in cat_files if c == k})
                              for k in ("CAT-A", "CAT-B", "CAT-C", "CAT-D",
                                        "PROVIDER_CALLS")},
        "sites": {k: v[:max_sites] for k, v in cat_sites.items()},
        "resolve_messages": messages[:60],
        "resolve_message_count": len(messages),
        "definitions": {
            "CAT-A": "provider call with an asset-class guard in the preceding 12 lines",
            "CAT-B": "datasource decision keyed on the SHAPE of the symbol string",
            "CAT-C": "provider call with no asset-class guard nearby",
            "CAT-D": "provider call inside/near a try-except that contains another provider",
            "PROVIDER_CALLS": "call-form matches (imports/comments/log lines excluded)",
        },
    }


# ---------------------------------------------------------------------------
# SUBCOMMANDS
# ---------------------------------------------------------------------------
def cmd_sources(args) -> Tuple[Dict[str, Any], int]:
    root = Path(args.root).resolve()
    loaded = [load_source(s, root) for s in SOURCES]
    for s in loaded:
        s.pop("symbols", None) if not args.with_symbols else None
    payload = {"tool": "gha_qa_symbols.py", "subcommand": "sources",
               "generated_at": now_iso(), "root": str(root), "sources": loaded}
    ok = [s for s in loaded if s["ok"]]
    code = 3 if not ok else (1 if len(ok) < len(loaded) else 0)
    return payload, code


def cmd_routing(args) -> Tuple[Dict[str, Any], int]:
    root = Path(args.root).resolve()
    routing = audit_routing(root, max_sites=args.max_sites)
    payload = {"tool": "gha_qa_symbols.py", "subcommand": "routing",
               "generated_at": now_iso(), "root": str(root), **routing}
    n_bad = routing["counts"].get("CAT-B", 0) + routing["counts"].get("CAT-C", 0) \
        + routing["counts"].get("CAT-D", 0)
    code = 3 if routing["files_scanned"] == 0 else (1 if n_bad else 0)
    return payload, code


def cmd_audit(args) -> Tuple[Dict[str, Any], int]:
    root = Path(args.root).resolve()
    loaded = [load_source(s, root) for s in SOURCES]
    payload: Dict[str, Any] = {
        "tool": "gha_qa_symbols.py", "subcommand": "audit",
        "generated_at": now_iso(), "root": str(root),
        "method": "offline enumeration of on-disk symbol universes; no network",
        "sources": [{k: v for k, v in s.items() if k != "symbols"} for s in loaded],
        "findings": [],
    }
    ok = [s for s in loaded if s["ok"] and s["symbols"]]
    if not ok:
        payload["error"] = ("no symbol source could be read; nothing to audit "
                            f"({len(loaded)} attempted)")
        return payload, 2

    # 1. spelling multiplicity within each source -------------------------
    per_source = {}
    for s in ok:
        idx = instrument_index(s)
        multi = {k: v for k, v in idx.items() if len(v) > 1}
        per_source[s["name"]] = {
            "distinct_strings": len(s["symbols"]),
            "distinct_instruments": len(idx),
            "instruments_with_multiple_spellings": len(multi),
            "redundancy_pct": round(100.0 * (len(s["symbols"]) - len(idx))
                                    / max(1, len(s["symbols"])), 1),
            "examples": [{"instrument": f"{k[0]}/{k[1]}" if k[1] else k[0],
                          "spellings": v}
                         for k, v in sorted(multi.items())[:10]],
        }
    payload["spelling_multiplicity"] = per_source

    # 2. asset-class contamination inside each source ---------------------
    contamination = {}
    for s in ok:
        if s["asset_class"] == "mixed":
            continue  # a mixed store cannot be contaminated by definition
        dist = Counter(classify_asset(x) for x in s["symbols"])
        foreign = {cls: n for cls, n in dist.items()
                   if cls != s["asset_class"] and cls != "unknown"}
        examples = {}
        for cls in foreign:
            examples[cls] = sorted({x for x in s["symbols"]
                                    if classify_asset(x) == cls})[:8]
        contamination[s["name"]] = {
            "declared": s["asset_class"],
            "observed": dict(dist),
            "cross_class_symbols": sum(foreign.values()),
            "cross_class_pct": round(100.0 * sum(foreign.values())
                                     / max(1, len(s["symbols"])), 1),
            "examples": examples,
        }
    payload["asset_class_contamination"] = contamination

    # 3. resolution matrix: crypto universe probed against equity caches --
    crypto_src = next((s for s in ok if s["asset_class"] == "crypto"), None)
    equity_srcs = [s for s in ok if s["asset_class"] == "equity/etf"]
    matrix = {}
    if crypto_src:
        matrix["probe=crypto vs targets"] = resolution_matrix(ok, crypto_src)
        payload["probe_source"] = crypto_src["name"]
        payload["probe_universe_size"] = len(crypto_src["symbols"])
    # reverse direction: equity universe against the crypto store
    for es in equity_srcs[:1]:
        payload["reverse_matrix"] = {
            "probe": es["name"],
            "target": crypto_src["name"] if crypto_src else None,
            "per_convention": {
                conv: attempt_resolution(
                    set(crypto_src["symbols"]) if crypto_src else set(),
                    [spell(x, conv) for x in es["symbols"]])
                for conv in ("asis", "slash", "concat", "dash_usd")
            } if crypto_src else {},
        }
    payload["resolution_matrix"] = matrix

    # 4. provider FORMAT compatibility (the "slightly incorrect symbol name")
    payload["provider_formats"] = provider_format_audit(ok)

    # 5. stored asset_class vs spelling ("crypto tagged as equity")
    tag_src = next((s for s in ok if s.get("tagged")), None)
    if tag_src:
        payload["stored_tag_mismatch"] = tag_mismatch_audit(tag_src)

    # 6. routing sites ----------------------------------------------------
    routing = audit_routing(root, max_sites=args.max_sites)
    payload["routing"] = routing

    # 5. findings (counts -> scored facts) --------------------------------
    F = payload["findings"]

    def add(kind, severity, detail, evidence=None):
        F.append({"kind": kind, "severity": severity, "detail": detail,
                  "evidence": evidence})

    for name, m in per_source.items():
        if m["instruments_with_multiple_spellings"]:
            add("MULTI_SPELLING", "S2",
                f"{name}: {m['instruments_with_multiple_spellings']} instruments stored "
                f"under >1 spelling ({m['distinct_strings']} strings for "
                f"{m['distinct_instruments']} instruments, "
                f"{m['redundancy_pct']}% redundancy)",
                m["examples"][:3])
    for name, c in contamination.items():
        if c["cross_class_symbols"]:
            add("CROSS_CLASS_STORAGE", "S2",
                f"{name} declares '{c['declared']}' but contains "
                f"{c['cross_class_symbols']} symbols of another class "
                f"({c['cross_class_pct']}%): {list(c['examples'].keys())}",
                {k: v[:3] for k, v in c["examples"].items()})
    equity_targets = {e["name"] for e in equity_srcs}
    for target, cols in matrix.get("probe=crypto vs targets", {}).items():
        if target not in equity_targets:
            continue  # a mixed store is reported in the matrix, not as a defect
        worst = min(cols.items(), key=lambda kv: kv[1]["unresolved_pct"])
        best = max(cols.items(), key=lambda kv: kv[1]["unresolved_pct"])
        if best[1]["unresolved_pct"] >= 99.0:
            add("CRYPTO_VS_STOCK_DB", "S1",
                f"{len(crypto_src['symbols'])} crypto symbols probed against "
                f"{target}: best convention '{worst[0]}' still fails "
                f"{worst[1]['unresolved_pct']}% "
                f"({best[1]['unresolved']} of {best[1]['attempted']} at worst). "
                f"A crypto symbol looked up here cannot resolve.",
                best[1]["examples"][:5])
    counts = routing.get("counts", {})

    pf = payload.get("provider_formats", {})
    for store, info in (pf.get("stores") or {}).items():
        for prov, unusable in (info.get("unusable_on") or {}).items():
            if unusable:
                add("FORMAT_INCOMPATIBLE", "S1",
                    f"{store}: {unusable} of {info['strings']} stored symbols are in a "
                    f"form {prov} does not accept "
                    f"({100.0 * unusable / max(1, info['strings']):.1f}%)",
                    {"by_form": info["by_form"],
                     "examples": (info.get("examples_unusable_on_binance")
                                  if prov == "binance_rest"
                                  else info.get("examples_unusable_on_yfinance"))})
    dvs = pf.get("declared_vs_stored")
    if dvs and dvs["declared_but_absent_from_store"]:
        add("DECLARED_NOT_STORED", "S2",
            f"{dvs['declared_source']} declares {dvs['declared_symbols']} symbols but "
            f"{dvs['declared_but_absent_from_store']} have no row in the crypto store "
            f"under any spelling", dvs["examples"])

    tm = payload.get("stored_tag_mismatch")
    if tm and tm["mismatched_symbols"]:
        add("ASSET_CLASS_TAG_MISMATCH", "S1",
            f"{tm['source']}: {tm['mismatched_symbols']} symbols carry a stored "
            f"asset_class that contradicts their spelling, affecting "
            f"{tm['rows_affected']} rows ({tm['pct_rows_affected']}%)",
            tm["examples"][:8])

    for cat, why in (("CAT-C", "provider chosen with no asset-class guard"),
                     ("CAT-D", "provider call in a try/except next to another "
                               "provider (cross-class fallback risk)"),
                     ("CAT-B", "datasource decided by the SHAPE of the symbol string")):
        if counts.get(cat):
            add("ROUTING_" + cat, "S1" if cat in ("CAT-B", "CAT-D") else "S2",
                f"{counts[cat]} site(s) in {routing.get('files_by_category', {}).get(cat, '?')} "
                f"file(s) where {why}",
                (routing["sites"].get(cat) or [])[:5])
    if routing.get("resolve_message_count"):
        add("RESOLVE_MESSAGES", "S3",
            f"{routing['resolve_message_count']} call site(s) emit a symbol-resolution "
            f"failure message — these are the strings E4 in gha_qa.py greps for",
            routing["resolve_messages"][:6])

    payload["summary"] = {
        "sources_read": len(ok),
        "sources_failed": len(loaded) - len(ok),
        "route_sites": counts,
        "findings": len(F),
        "S1": sum(1 for f in F if f["severity"] == "S1"),
        "S2": sum(1 for f in F if f["severity"] == "S2"),
    }
    code = 1 if F else 0
    if any(not s["ok"] for s in loaded):
        code = max(code, 1) if F else 1
    return payload, code


def symbol_form(sym: str) -> str:
    s = str(sym)
    if "/" in s:
        return "slash"
    if "-" in s:
        return "dash"
    if "=" in s:
        return "yahoo_suffix"
    base, quote = split_symbol(s)
    if quote:
        return "concat"
    return "bare"


# What each provider will actually accept as a ticker. Used to turn "wrong
# spelling" into a number: how many instruments cannot be requested at all.
PROVIDER_FORMATS = {
    "binance_rest": {
        "accepts": {"concat"},
        "quotes": {"USDT", "USDC", "FDUSD", "BUSD", "TUSD", "BTC", "ETH", "BNB"},
        "note": "Binance spot tickers are concatenated (BTCUSDT); 'BTC/USDT' and "
                "'BTC-USD' are not tickers on /api/v3",
    },
    "yfinance_crypto": {
        "accepts": {"dash"},
        "quotes": {"USD"},
        "note": "yfinance serves crypto as BASE-USD (BTC-USD); 'BTCUSDT' and "
                "'BTC/USDT' do not resolve",
    },
}


def provider_format_audit(sources: List[Dict[str, Any]]) -> Dict[str, Any]:
    crypto_store = next((s for s in sources if s["name"].startswith("crypto_data.db")), None)
    yf_universe = next((s for s in sources if "CRYPTO_SYMBOLS" in s["name"]), None)
    out: Dict[str, Any] = {
        # sets are not JSON-serialisable; expose a stable view
        "providers": {k: {"accepts": sorted(v["accepts"]),
                          "quotes": sorted(v["quotes"]), "note": v["note"]}
                      for k, v in PROVIDER_FORMATS.items()},
        "stores": {}}

    if crypto_store and crypto_store["ok"]:
        forms = Counter(symbol_form(s) for s in crypto_store["symbols"])
        instruments = instrument_index(crypto_store)
        out["stores"]["crypto_data.db"] = {
            "strings": len(crypto_store["symbols"]),
            "instruments": len(instruments),
            "by_form": dict(forms),
            "unusable_on": {
                # a form the provider does not accept is an outright miss
                prov: sum(n for form, n in forms.items() if form not in spec["accepts"])
                for prov, spec in PROVIDER_FORMATS.items()
            },
            "examples_unusable_on_yfinance": [
                s for s in crypto_store["symbols"] if symbol_form(s) == "concat"][:5],
            "examples_unusable_on_binance": [
                s for s in crypto_store["symbols"] if symbol_form(s) == "slash"][:5],
        }

    if yf_universe and yf_universe["ok"] and crypto_store and crypto_store["ok"]:
        store_bases = {split_symbol(s)[0] for s in crypto_store["symbols"]}
        missing = sorted({s for s in yf_universe["symbols"]
                          if split_symbol(s)[0] not in store_bases})
        out["declared_vs_stored"] = {
            "declared_source": yf_universe["name"],
            "declared_symbols": len(yf_universe["symbols"]),
            "stored_instruments": len(store_bases),
            "declared_but_absent_from_store": len(missing),
            "examples": missing[:10],
        }
    return out


TAG_TO_CLASS = {"CRYPTO": "crypto", "EQUITY": "equity/etf", "ETF": "equity/etf",
                "STOCK": "equity/etf", "BOND": "bond", "FOREX": "fiat_pair",
                "FX": "fiat_pair", "COMMODITY": "commodity"}


def tag_mismatch_audit(source: Dict[str, Any]) -> Dict[str, Any]:
    """Find symbols whose STORED asset_class contradicts their spelling.

    Only unambiguous contradictions are counted — a bare 1-3 letter ticker could
    legitimately be either an equity or a crypto base, so those are reported
    separately as 'ambiguous' and never as findings.
    """
    tagged = source.get("tagged") or []
    mis: List[Dict[str, Any]] = []
    ambiguous = 0
    for t in tagged:
        sym = t["symbol"]
        tag = (t["asset_class"] or "").upper()
        base, quote = split_symbol(sym)
        shape = classify_asset(sym)
        reason = None
        if not tag:
            reason = None  # untagged is a different defect, counted below
        elif tag in ("EQUITY", "ETF", "STOCK", "BOND") and (
                (quote in CRYPTO_QUOTES) or shape == "crypto" and quote in CRYPTO_QUOTES):
            reason = f"tagged {tag} but is a crypto pair ({quote} quote)"
        elif tag == "CRYPTO" and sym.endswith("=X"):
            reason = "tagged CRYPTO but is a Yahoo FX symbol (=X suffix)"
        elif tag == "CRYPTO" and shape == "fiat_pair":
            reason = f"tagged CRYPTO but both legs are fiat ({base}/{quote})"
        elif tag == "CRYPTO" and re.fullmatch(r"[A-Z]{1,5}", base or "") and shape == "equity/etf":
            ambiguous += 1
        if reason:
            mis.append({"symbol": sym, "tag": tag, "rows": t["rows"],
                        "shape_class": shape, "reason": reason})
    rows_affected = sum(m["rows"] for m in mis)
    return {
        "source": source["name"],
        "rows_tagged": sum(t["rows"] for t in tagged),
        "symbols_tagged": len(tagged),
        "untagged_symbols": sum(1 for t in tagged if not t["asset_class"]),
        "mismatched_symbols": len(mis),
        "rows_affected": rows_affected,
        "pct_rows_affected": round(100.0 * rows_affected
                                   / max(1, sum(t["rows"] for t in tagged)), 2),
        "ambiguous_bare_tickers": ambiguous,
        "examples": sorted(mis, key=lambda x: -x["rows"])[:15],
    }





def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def emit(payload: Dict[str, Any], args) -> None:
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(payload, indent=2, default=list))
        print(f"[out] wrote {args.out}", file=sys.stderr)
    if args.json:
        print(json.dumps(payload, indent=2, default=list))
        return
    sub = payload.get("subcommand")
    if sub == "sources":
        for s in payload["sources"]:
            flag = "OK " if s["ok"] else "ERR"
            print(f"[{flag}] {s['name']} ({s['asset_class']}): {s.get('count', 0)} symbols"
                  + (f"  {s['error']}" if s["error"] else ""))
            if s.get("sample"):
                print(f"       sample: {s['sample'][:8]}")
    elif sub == "routing":
        print(f"files scanned: {payload['files_scanned']}")
        print(f"routing categories: {payload['counts']}")
        for cat in ("CAT-B", "CAT-D", "CAT-C"):
            for s in (payload["sites"].get(cat) or [])[:6]:
                print(f"  {cat} {s['file']}:{s['line']}  {s['code'][:110]}")
    else:
        if payload.get("error"):
            print(f"ERROR: {payload['error']}")
            return
        for name, m in payload["spelling_multiplicity"].items():
            print(f"{name}: {m['distinct_strings']} strings / "
                  f"{m['distinct_instruments']} instruments "
                  f"({m['instruments_with_multiple_spellings']} multi-spelled, "
                  f"{m['redundancy_pct']}% redundant)")
        print()
        for name, c in payload["asset_class_contamination"].items():
            print(f"{name}: declares {c['declared']}, observed {c['observed']} "
                  f"-> {c['cross_class_symbols']} cross-class ({c['cross_class_pct']}%)")
        print()
        mat = payload.get("resolution_matrix", {}).get("probe=crypto vs targets", {})
        for target, cols in mat.items():
            print(f"crypto probe -> {target}")
            for conv, c in cols.items():
                print(f"  {conv:10s} unresolved {c['unresolved']:4d}/{c['attempted']:4d} "
                      f"({c['unresolved_pct']:5.1f}%)  e.g. {c['examples'][:3]}")
        print()
        print(f"routing: {payload['routing']['counts']} "
              f"({payload['routing']['files_scanned']} files scanned)")
        print()
        for f in payload["findings"]:
            print(f"[{f['severity']}] {f['kind']}: {f['detail'][:200]}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="gha_qa_symbols.py",
        description="Offline symbol-resolution auditor (crypto vs stocks DB, "
                    "wrong spelling, routing by shape instead of asset class).",
        epilog="Exit: 0 clean | 1 findings | 2 could not complete | 3 nothing to check")
    p.add_argument("--root", default=str(REPO_ROOT), help="repo root (default: this repo)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--out")
    p.add_argument("--max-sites", type=int, default=25)
    sub = p.add_subparsers(dest="cmd")
    over = argparse.ArgumentParser(add_help=False)
    over.add_argument("--root", default=argparse.SUPPRESS)
    over.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    over.add_argument("--out", default=argparse.SUPPRESS)
    over.add_argument("--max-sites", type=int, default=argparse.SUPPRESS)
    for name, fn in (("audit", cmd_audit), ("sources", cmd_sources),
                     ("routing", cmd_routing)):
        sp = sub.add_parser(name, parents=[over])
        if name == "sources":
            sp.add_argument("--with-symbols", action="store_true",
                            default=False, help="include the full symbol list")
        sp.set_defaults(func=fn)
    args = p.parse_args(argv)
    if not getattr(args, "func", None):
        args.func = cmd_audit
        args.with_symbols = False
    if not hasattr(args, "with_symbols"):
        args.with_symbols = False
    try:
        payload, code = args.func(args)
    except KeyboardInterrupt:
        return 2
    emit(payload, args)
    return code


if __name__ == "__main__":
    sys.exit(main())
