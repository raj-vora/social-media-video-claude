"""Yahoo Finance chart API, shared by every series (dividend, ex-dividend, gold, InvIT).

  chart_json(symbol, period1, period2=None, events="div|split")  raw JSON, retried on rate limits and server errors
  cached_chart(symbol, cache_dir, period1, period2=None, refresh=False)  same, cached as <cache_dir>/<symbol>.json
  closes(chart_result)            [(date, close)] from one chart result, skipping empty closes
  dividends(chart_result)         [(date, amount)] from the dividend events, when they were requested

The raw JSON is stored exactly as Yahoo returns it, so the analysis scripts that read .cache/yahoo/*.json keep working.
Rate limits: Yahoo answers HTTP 429 (and sometimes 5xx). Each retry waits longer (20 s, 40 s, ... capped at 5 min),
and a successful fetch is followed by a short pause so batches stay under the limit. Set YAHOO_MIN_GAP to change the pause.

Run this file to see one symbol: python3 src/marketdata/marketdata.py GOLDBEES.NS
"""

import datetime as dt
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={p1}&period2={p2}&interval=1d&events={events}"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36")
RETRY_CODES = {429, 500, 502, 503, 504}
MIN_GAP = float(os.environ.get("YAHOO_MIN_GAP", "0.4"))  # seconds between successful fetches in one process
_last_fetch = [0.0]


class MarketDataError(RuntimeError):
    pass


def _epoch(value):
    """Accept a datetime, a date, or an epoch number (seconds)."""
    if isinstance(value, dt.datetime):
        return int(value.timestamp())
    if isinstance(value, dt.date):
        return int(dt.datetime(value.year, value.month, value.day, tzinfo=dt.timezone.utc).timestamp())
    return int(value)


def chart_json(symbol, period1, period2=None, events="div|split", retries=6, backoff=20, log=print):
    """One chart request, returned as parsed JSON. Retries rate limits and server errors with a growing wait."""
    p1 = _epoch(period1)
    p2 = _epoch(period2) if period2 is not None else int(time.time())
    url = URL.format(symbol=urllib.parse.quote(symbol), p1=p1, p2=p2,
                     events=urllib.parse.quote(events, safe=""))
    for attempt in range(retries + 1):
        wait = min(backoff * 2 ** attempt, 300)
        gap = MIN_GAP - (time.time() - _last_fetch[0])
        if gap > 0:
            time.sleep(gap)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.load(r)
            _last_fetch[0] = time.time()
            if not body.get("chart", {}).get("result"):
                err = body.get("chart", {}).get("error")
                raise MarketDataError(f"{symbol}: no chart result ({err})")
            return body
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_CODES or attempt == retries:
                raise MarketDataError(f"{symbol}: HTTP {e.code} after {attempt + 1} tries") from e
            log(f"  {symbol}: HTTP {e.code}, waiting {wait}s (try {attempt + 1}/{retries})")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == retries:
                raise MarketDataError(f"{symbol}: {e} after {attempt + 1} tries") from e
            log(f"  {symbol}: {e}, waiting {wait}s (try {attempt + 1}/{retries})")
        time.sleep(wait)
    raise MarketDataError(f"{symbol}: gave up")  # not reached


def cached_chart(symbol, cache_dir, period1, period2=None, refresh=False, **kw):
    """The chart JSON, from <cache_dir>/<symbol>.json when it is there (unless refresh), else fetched and saved."""
    path = pathlib.Path(cache_dir) / f"{symbol}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    body = chart_json(symbol, period1, period2, **kw)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(body), encoding="utf-8")
    os.replace(tmp, path)
    return body


def result(body):
    """The first chart result of a parsed response."""
    return body["chart"]["result"][0]


def closes(chart_result):
    """[(date, close)] for every trading day with a close, in order."""
    ts = chart_result.get("timestamp") or []
    cl = (chart_result.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
    return [(dt.datetime.fromtimestamp(t, dt.timezone.utc).date(), c) for t, c in zip(ts, cl) if c is not None]


def dividends(chart_result):
    """[(date, amount)] from the dividend events, when the request asked for them."""
    divs = (chart_result.get("events") or {}).get("dividends") or {}
    return [(dt.datetime.fromtimestamp(int(t), dt.timezone.utc).date(), v["amount"]) for t, v in sorted(divs.items(), key=lambda kv: int(kv[0]))]


if __name__ == "__main__":
    sym = sys.argv[1] if len(sys.argv) > 1 else "GOLDBEES.NS"
    body = chart_json(sym, dt.date(2026, 1, 1))
    r = result(body)
    c = closes(r)
    print(sym, len(c), "closes; last", c[-1] if c else None, "; dividends", len(dividends(r)))
