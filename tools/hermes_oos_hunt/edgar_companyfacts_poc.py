#!/usr/bin/env python3
"""
SEC EDGAR Company Facts PoC — equity quality factors (ROE, profit margin, revenue growth).

Real data only, free/keyless SEC EDGAR APIs:
  * ticker -> CIK map : https://www.sec.gov/files/company_tickers.json
  * company facts      : https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK}.json
    (CIK zero-padded to 10 digits; requires a descriptive User-Agent)

Method:
  * For each concept (net income, revenue, equity) merge candidate us-gaap
    tags (filers switch tags over time, e.g. Revenues ->
    RevenueFromContractWithCustomerExcludingAssessedTax), dedupe by
    (accn, start, end), keep latest filed.
  * Annual trailing values are taken from 10-K / 10-K/A rows grouped by
    fiscal year (end-date year). Revenue growth compares the two most recent
    fiscal years. Equity is the latest point-in-time balance-sheet value.
  * ROE = net income / equity; profit margin = net income / revenue.

Run:  python edgar_companyfacts_poc.py
Writes: results/edgar_quality_metrics.json and results/edgar_quality_metrics.csv
"""
import csv
import json
import os
import sys
import time
import urllib.request

UA = {"User-Agent": "Hermes OOS Hunt equity-quality-poc research@example.com"}
TICKER_LIST_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
TICKERS = ["AAPL", "MSFT", "JPM", "XOM", "PG", "JNJ"]
# For XOM the SEC ticker map now points at "ExxonMobil Holdings Corp" (CIK 2115436),
# a newly organized entity with only a few 10-Q rows. The operating registrant
# "Exxon Mobil Corporation" (CIK 34088) carries the full 10-K history.
ALTERNATE_CIK = {"XOM": 34088}

REVENUE_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "SalesRevenueNet", "TotalRevenues", "TotalRevenue"]
NI_TAGS = ["NetIncomeLoss", "ProfitLoss"]
EQ_TAGS = ["StockholdersEquity",
           "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
           "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterestIncludingStockholdersEquity"]


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.load(resp)


def merged_entries(tags, facts):
    """Merge USD entries across candidate tags; dedupe by (accn,start,end)."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    by_key = {}
    used_tags = set()
    for t in tags:
        for e in gaap.get(t, {}).get("units", {}).get("USD", []):
            accn = e.get("accn", "")
            start = e.get("start", "")
            end = e.get("end", "")
            filed = e.get("filed", "")
            key = (accn, start, end)
            if key not in by_key or filed > by_key[key]["filed"]:
                by_key[key] = {
                    "start": start, "end": end, "val": e.get("val"),
                    "form": e.get("form", ""), "filed": filed,
                }
                used_tags.add(t)
    return list(by_key.values()), ("+".join(sorted(used_tags)) if used_tags else "")


def annual_by_year(entries):
    """Latest 10-K/10-K/A value per fiscal year (end-date year) after dedupe."""
    by_year = {}
    for e in entries:
        if e["form"] not in ("10-K", "10-K/A"):
            continue
        if not e["end"] or e["val"] is None:
            continue
        y = e["end"][:4]
        if y not in by_year or e["filed"] > by_year[y]["filed"]:
            by_year[y] = {"val": e["val"], "end": e["end"], "filed": e["filed"]}
    return by_year


def latest_instant(entries):
    best = None
    for e in entries:
        if not e["end"] or e["val"] is None:
            continue
        if best is None or e["end"] > best["end"]:
            best = {"val": e["val"], "end": e["end"]}
    return best


def main():
    outdir = os.path.join(os.path.dirname(__file__), "results")
    os.makedirs(outdir, exist_ok=True)

    print("Fetching company_tickers.json ...")
    tickers_map = get_json(TICKER_LIST_URL)
    cik_by_ticker = {r["ticker"].upper(): int(r["cik_str"]) for r in tickers_map.values()}

    rows = []
    flags = []

    for tk in TICKERS:
        cik = cik_by_ticker.get(tk)
        if cik is None:
            flags.append(f"{tk}: no CIK in company_tickers.json")
            continue

        print(f"Fetching company facts for {tk} (CIK {cik:010d}) ...")
        facts = get_json(FACTS_URL.format(cik=cik))
        time.sleep(0.15)

        ni_entries, ni_tags = merged_entries(NI_TAGS, facts)
        rev_entries, rev_tags = merged_entries(REVENUE_TAGS, facts)
        eq_entries, eq_tags = merged_entries(EQ_TAGS, facts)

        ni_annual = annual_by_year(ni_entries)
        rev_annual = annual_by_year(rev_entries)
        common_years = sorted(set(ni_annual) & set(rev_annual))

        if not common_years and tk in ALTERNATE_CIK:
            alt = ALTERNATE_CIK[tk]
            print(f"  {tk}: sparse facts at mapped CIK, retrying operating registrant CIK {alt}")
            facts = get_json(FACTS_URL.format(cik=alt))
            time.sleep(0.15)
            ni_entries, ni_tags = merged_entries(NI_TAGS, facts)
            rev_entries, rev_tags = merged_entries(REVENUE_TAGS, facts)
            eq_entries, eq_tags = merged_entries(EQ_TAGS, facts)
            ni_annual = annual_by_year(ni_entries)
            rev_annual = annual_by_year(rev_entries)
            common_years = sorted(set(ni_annual) & set(rev_annual))
            cik = alt

        if not common_years:
            flags.append(f"{tk}: no overlapping 10-K NI/revenue years")
            rows.append({"ticker": tk, "cik": str(cik), "roe": None,
                         "profit_margin": None, "revenue_growth": None,
                         "as_of": "", "data_gap": "no 10-K NI/revenue overlap"})
            continue

        latest_year = common_years[-1]
        ni = ni_annual[latest_year]["val"]
        rev = rev_annual[latest_year]["val"]
        as_of = ni_annual[latest_year]["end"]

        # revenue growth over prior fiscal year
        growth = None
        growth_gap = ""
        if len(common_years) >= 2:
            prev_rev = rev_annual[common_years[-2]]["val"]
            growth = (rev - prev_rev) / prev_rev if prev_rev else None
            if prev_rev == 0:
                growth_gap = "prior-year revenue=0"
        else:
            growth_gap = "only one 10-K year available"

        eq = latest_instant(eq_entries)
        roe = ni / eq["val"] if eq else None
        margin = ni / rev if rev else None

        gaps = []
        if eq is None:
            gaps.append("no StockholdersEquity fact")
        if ni_tags and ni_tags != "NetIncomeLoss":
            gaps.append(f"NI tag(s): {ni_tags}")
        if rev_tags and rev_tags != "Revenues":
            gaps.append(f"revenue tag(s): {rev_tags}")
        if eq_tags and eq_tags not in ("StockholdersEquity", "StockholdersEquity+StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"):
            gaps.append(f"equity tag(s): {eq_tags}")
        if growth_gap:
            gaps.append(growth_gap)
        if tk in ALTERNATE_CIK and cik in ALTERNATE_CIK.values():
            gaps.append("operating registrant CIK used (mapped CIK is Holdings entity)")

        rows.append({
            "ticker": tk,
            "cik": str(cik),
            "roe": round(roe, 4) if roe is not None else None,
            "profit_margin": round(margin, 4) if margin is not None else None,
            "revenue_growth": round(growth, 4) if growth is not None else None,
            "as_of": as_of,
            "equity_as_of": eq["end"] if eq else "",
            "data_gap": "; ".join(gaps) if gaps else "ok",
        })

    # plausibility checks
    for r in rows:
        if r["roe"] is not None and not (-1.0 < r["roe"] < 5.0):
            flags.append(f"{r['ticker']}: ROE {r['roe']} out of (-1,5) band")
        if r["profit_margin"] is not None and not (-0.5 <= r["profit_margin"] <= 0.8):
            flags.append(f"{r['ticker']}: margin {r['profit_margin']} outside -50%..+80%")
        if r["roe"] is None and r["as_of"] == "":
            flags.append(f"{r['ticker']}: gap -> no metrics")
    plausibility = "flagged" if flags else "ok"

    report = {
        "source": "SEC EDGAR Company Facts (data.sec.gov/api/xbrl/companyfacts), us-gaap XBRL annual 10-K + latest balance sheet",
        "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tickers_ok": sum(1 for r in rows if r["roe"] is not None),
        "metrics": [{k: v for k, v in r.items() if k != "equity_as_of"} for r in rows],
        "plausibility": plausibility,
        "flags": flags,
    }
    with open(os.path.join(outdir, "edgar_quality_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    with open(os.path.join(outdir, "edgar_quality_metrics.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ticker", "cik", "roe", "profit_margin",
                                          "revenue_growth", "as_of", "data_gap"])
        w.writeheader()
        for r in rows:
            row = {"ticker": r["ticker"], "cik": r["cik"], "as_of": r["as_of"],
                   "data_gap": r["data_gap"]}
            for k in ("roe", "profit_margin", "revenue_growth"):
                row[k] = "" if r[k] is None else r[k]
            w.writerow(row)

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
