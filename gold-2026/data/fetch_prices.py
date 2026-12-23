"""Pull daily closes since 2008 for international gold, USD/INR, the larger NSE gold ETFs
and the Nifty, and cache the JSON. The gold ETFs' last 5 years come from NSE (src/marketdata/nse.py)
and their older closes from Yahoo; gold, USD/INR and the Nifty come from Yahoo Finance's chart API.

Usage: python gold-2026/data/fetch_prices.py [--refresh]
Raw responses go to .cache/yahoo/<ticker>.json (gitignored); analyse.py reads them.
"""

import datetime as dt
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT / "src" / "marketdata") not in sys.path:
    sys.path.insert(0, str(ROOT / "src" / "marketdata"))
import marketdata as MD  # shared Yahoo fetcher with retries (src/marketdata/marketdata.py)
import nse  # NSE first, Yahoo for the rest, in Yahoo's JSON shape (src/marketdata/nse.py)
CACHE = ROOT / ".cache" / "yahoo"
START = dt.datetime(2008, 1, 1, tzinfo=dt.timezone.utc)
TICKERS = [
    "GC=F",          # COMEX gold futures, USD/oz (continuous front month)
    "INR=X",         # USD/INR
    "GOLDBEES.NS",   # Nippon India ETF Gold BeES (Mar 2007, the oldest and largest)
    "SETFGOLD.NS",   # SBI Gold ETF
    "GOLD1.NS",      # Kotak Gold ETF
    "HDFCGOLD.NS",   # HDFC Gold ETF (Yahoo history only from Jun 2023)
    "GOLDIETF.NS",   # ICICI Prudential Gold ETF (Yahoo history only from Dec 2023)
    "^NSEI",         # Nifty 50, price only
]


def fetch(ticker):
    if ticker.endswith(".NS"):
        return nse.chart_json(ticker, START, fill="always")
    return MD.chart_json(ticker, START, events="div|split")


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    for t in TICKERS:
        out = CACHE / f"{t}.json"
        if out.exists() and "--refresh" not in sys.argv:
            continue
        try:
            out.write_text(json.dumps(fetch(t)))
            print("ok  ", t)
        except Exception as e:
            print("FAIL", t, e)
        time.sleep(0.4)


if __name__ == "__main__":
    main()
