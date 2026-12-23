"""Pull 10+ years of daily closes, dividend and split events for the dividend-stock
universe from Equibles (src/marketdata/equibles.py), and cache them in Yahoo's JSON shape.

Usage: python dividend-income-2026/data/fetch_dividends.py [--refresh]
They go to .cache/equibles/<ticker>.json (gitignored); analyse.py reads them. A CHECK line names each payout
where Equibles and NSE differ; NSE's amount is used, so confirm it in the company's filing before quoting it. The Nov 2026 videos
used Yahoo, whose files are still in .cache/yahoo/.
"""

import datetime as dt
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT / "src" / "marketdata") not in sys.path:
    sys.path.insert(0, str(ROOT / "src" / "marketdata"))
import equibles  # company closes and payouts, in Yahoo's JSON shape (src/marketdata/equibles.py)
import marketdata as MD  # readers for that shape
CACHE = ROOT / ".cache" / "equibles"
UNIVERSE = pathlib.Path(__file__).with_name("universe.json")
START = dt.datetime(2014, 1, 1, tzinfo=dt.timezone.utc)


def fetch(ticker):
    return equibles.chart_json(ticker, START)


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    tickers = [s["ticker"] for s in json.loads(UNIVERSE.read_text())]
    for t in tickers:
        out = CACHE / f"{t}.json"
        if out.exists() and "--refresh" not in sys.argv:
            continue
        try:
            body = fetch(t)
            out.write_text(json.dumps(body))
            print("ok  ", t, MD.result(body)["sources"])
        except Exception as e:
            print("FAIL", t, e)


if __name__ == "__main__":
    main()
