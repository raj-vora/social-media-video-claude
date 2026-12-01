"""Pull 10+ years of daily closes, dividend and split events for the dividend-stock
universe from Yahoo Finance's public chart API, and cache the raw JSON.

Usage: python dividend-income-2026/data/fetch_dividends.py [--refresh]
Raw responses go to .cache/yahoo/<ticker>.json (gitignored); analyse.py reads them.
"""

import datetime as dt
import json
import pathlib
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT / "src" / "marketdata") not in sys.path:
    sys.path.insert(0, str(ROOT / "src" / "marketdata"))
import marketdata as MD  # shared Yahoo fetcher with retries (src/marketdata/marketdata.py)
CACHE = ROOT / ".cache" / "yahoo"
UNIVERSE = pathlib.Path(__file__).with_name("universe.json")
START = dt.datetime(2014, 1, 1, tzinfo=dt.timezone.utc)


def fetch(ticker):
    return MD.chart_json(ticker, START, events="div|split")


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    tickers = [s["ticker"] for s in json.loads(UNIVERSE.read_text())]
    for t in tickers:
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
