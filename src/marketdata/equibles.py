"""Equibles (https://equibles.com) as the price and payout source for listed Indian companies, in Yahoo's JSON shape.

  chart_json(symbol, start, dividends_from=None)              one company; scripts that read Yahoo's JSON read it as is
  cached_chart(symbol, cache_dir, start, refresh=False, ...)   the same, cached as <cache_dir>/<symbol>.json

Closes and payouts are split- and bonus-adjusted, not dividend-adjusted, like Yahoo's. Payouts carry the ex-date.
Yahoo adds older closes where Equibles starts late (Nestle: 2020).
It has no Indian ETFs, InvITs, REITs or SGBs, and no delisted GSPL: those, and any failed request, go to nse.py
(NSE first, then Yahoo), and the result's "sources" says so. Its payouts repeat some of
Yahoo's mistakes (Birlasoft, Nov 2023: Rs 4 for a declared Rs 2.50), so every list is compared with NSE's corporate
actions. For the last 5 years NSE's amount wins; older amounts are kept and the difference
reported, because many are rights-issue adjustments that Equibles makes to closes and payouts alike. A payout only NSE
has is always added. Each one is logged and counted in "sources".

Needs EQUIBLES_API_KEY in the environment or .env. Plus plan: 10,000 requests a day; 12 years of one stock take 8.
Symbols are Yahoo's ("PFC.NS") or NSE's ("PFC"). Try one: python3 src/marketdata/equibles.py PFC.NS 2024-01-01
"""

import datetime as dt
import json
import math
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import marketdata as MD  # noqa: E402
import nse  # noqa: E402

API = "https://api.equibles.com/v1/stocks/{ticker}/{what}"
PAGE = 500
RETRIES = 5
ENV = pathlib.Path(__file__).resolve().parents[2] / ".env"


class EquiblesError(RuntimeError):
    pass


def _key():
    if os.environ.get("EQUIBLES_API_KEY"):
        return os.environ["EQUIBLES_API_KEY"]
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "EQUIBLES_API_KEY" and value.strip():
                return value.strip().strip("\"'")
    raise EquiblesError("EQUIBLES_API_KEY is not set (environment or .env)")


def _get(symbol, what, **params):
    """Every row of a paged list, newest first."""
    ticker = urllib.parse.quote("XNSE:" + nse.nse_symbol(symbol), safe=":")
    rows, key = [], _key()
    while True:
        query = urllib.parse.urlencode({**params, "limit": PAGE, "offset": len(rows)})
        req = urllib.request.Request(API.format(ticker=ticker, what=what) + "?" + query,
                                     headers={"Authorization": "Bearer " + key, "User-Agent": "market-data/1.0"})
        for attempt in range(RETRIES):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    body = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code not in MD.RETRY_CODES or attempt == RETRIES - 1:
                    raise EquiblesError(f"{symbol} {what}: HTTP {e.code}") from e
            except (OSError, ValueError) as e:
                if attempt == RETRIES - 1:
                    raise EquiblesError(f"{symbol} {what}: {e}") from e
            time.sleep(3 * (attempt + 1))
        rows += body["data"]
        if not body["data"] or not body.get("meta", {}).get("hasMore"):
            return rows


def _unadjusted_split(closes, splits):
    """The first split that the closes still jump across, or None. Equibles restates history after a split, with a lag."""
    days = sorted(closes)
    for s in splits:
        day, factor = dt.date.fromisoformat(s["effectiveDate"]), s["numerator"] / s["denominator"]
        before = [d for d in days if d < day]
        after = [d for d in days if d >= day]
        if factor > 0 and factor != 1 and before and after:
            jump = math.log(closes[before[-1]][0] / closes[after[0]][0])
            if abs(jump - math.log(factor)) < abs(jump):
                return s
    return None


def _company(symbol, start, div_from):
    closes = {dt.date.fromisoformat(r["date"]): (r["close"], r["volume"] or 0)
              for r in _get(symbol, "prices", startDate=start.isoformat()) if r["close"]}
    if not closes:
        raise EquiblesError(f"{symbol}: no closes since {start}")
    try:
        splits = _get(symbol, "splits")
    except EquiblesError as e:
        if "HTTP 404" not in str(e):  # 404: the company, whose closes were just read, never had one
            raise
        splits = []
    split = _unadjusted_split(closes, splits)
    if split:
        raise EquiblesError(f"{symbol}: history not yet restated for the split of {split['effectiveDate']}")
    divs = [(dt.date.fromisoformat(r["exDate"]), r["amountPerShare"]) for r in _get(symbol, "dividends")]
    ratios = [(dt.date.fromisoformat(s["effectiveDate"]), f"{s['numerator']:g}:{s['denominator']:g}") for s in splits]
    return closes, sorted(d for d in divs if d[0] >= div_from), sorted(r for r in ratios if r[0] >= start)


def _older_closes(symbol, start, closes, log):
    """Yahoo's traded closes before Equibles' first one, when that is late and the two agree where they overlap."""
    first = min(closes)
    if first <= start + dt.timedelta(days=10):
        return {}
    try:
        rows, _ = nse._yahoo_rows(symbol, start)
    except MD.MarketDataError as e:
        log(f"  {symbol}: closes start {first}; Yahoo not available ({e})")
        return {}
    if nse._mismatch(closes, rows) > 0.01:
        log(f"  {symbol}: closes start {first}; Yahoo's differ, so none added")
        return {}
    return {d: v for d, v in rows.items() if start <= d < first and v[1]}


def chart_json(symbol, start, dividends_from=None, log=print):
    """Yahoo-shaped chart JSON from `start` (payouts from `dividends_from`, default `start`)."""
    start = nse._date(start)
    div_from = nse._date(dividends_from or start)
    try:
        closes, divs, splits = _company(symbol, start, div_from)
    except EquiblesError as e:
        log(f"  {e}; using NSE and Yahoo")
        return nse.chart_json(symbol, start, dividends_from=div_from, log=log)
    sources = ["Equibles"]
    older = _older_closes(symbol, start, closes, log)
    if older:
        closes = {**older, **closes}
        sources.append(f"{len(older)} closes from Yahoo ({min(older)} to {max(older)})")
        log(f"  {symbol}: {sources[-1]}")
    try:
        listed = [x for x in nse.payouts(nse.corporate_actions(symbol, div_from)) if x[0] >= div_from]
        divs, changes = reconcile(divs, listed, trust_from=dt.date.today() - nse.WINDOW)
        for d, ours, theirs in changes:
            log(f"  CHECK {symbol} {d}: Equibles Rs {ours}, NSE Rs {theirs}")
        if changes:
            sources.append(f"{len(changes)} payouts differ on NSE")
    except nse.NSEError as e:
        log(f"  CHECK {symbol}: payouts not compared with NSE ({e})")
        sources.append("payouts not compared with NSE")
    return nse.yahoo_shape(symbol, closes, divs, sources, splits)


def reconcile(ours, theirs, trust_from=dt.date.min):
    """Put the exchange's amounts into [(ex-date, rupees)]. theirs is nse.payouts(): None marks an unreadable amount.
    Returns the corrected list and [(date, ours or None, NSE's or None)]. A payout only we have is kept, and reported,
    unless NSE lists the same amount within 5 days: then it is the same payout on the wrong day.
    Amounts before trust_from are compared but not changed."""
    mine, exchange, unread = {}, {}, set()
    for d, a in ours:
        mine[d] = round(mine.get(d, 0) + a, 4)
    for d, a in theirs:
        if a is None:
            unread.add(d)
        else:
            exchange[d] = round(exchange.get(d, 0) + a, 4)
    out, changes = dict(mine), []
    for d in sorted(set(mine) | set(exchange)):
        if d in unread or abs(mine.get(d, 0) - exchange.get(d, 0)) <= 0.005:
            continue
        changes.append((d, mine.get(d), exchange.get(d)))
        if d < trust_from and d in mine:
            continue
        if d in exchange:
            out[d] = exchange[d]
        elif any(abs((x - d).days) <= 5 and abs(a - mine[d]) <= 0.005 for x, a in exchange.items()):
            del out[d]
    return sorted(out.items()), changes


def cached_chart(symbol, cache_dir, start, refresh=False, **kw):
    """chart_json, from <cache_dir>/<symbol>.json when it is there (unless refresh), else fetched and saved."""
    return nse.cached_chart(symbol, cache_dir, start, refresh=refresh, fetch=chart_json, **kw)


if __name__ == "__main__":
    sym = sys.argv[1] if len(sys.argv) > 1 else "PFC.NS"
    res = MD.result(chart_json(sym, sys.argv[2] if len(sys.argv) > 2 else "2026-01-01"))
    c, paid = MD.closes(res), MD.dividends(res)
    print(sym, len(c), "closes", c[0], "to", c[-1], "; payouts", paid[-6:], "; sources", res["sources"])
