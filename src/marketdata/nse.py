"""NSE's official MCP servers as a price and payout source, returned in the shape of Yahoo's chart JSON.

  chart_json(symbol, start, dividends_from=None, fill="auto")  one symbol; scripts that read Yahoo's JSON read it as is
  cached_chart(symbol, cache_dir, start, refresh=False, ...)   the same, cached as <cache_dir>/<symbol>.json
  history(symbol, start, end=None)   ({date: (close, volume)}, [dates where NSE gave a bond instead of the share])
  corporate_actions(symbol, start, end=None)   [{"exDate", "actionType", "purpose", "adjustmentFactor"}]
  payout(purpose)                    rupees per share in a corporate action's text, None when it can't be read safely

NSE is used for what it holds, and Yahoo (marketdata.py) fills the rest, never silently: the result's "sources" lists it.
  - Closes: NSE keeps a rolling 5 years, unadjusted. They are split- and bonus-adjusted here, as Yahoo's are.
  - Bond trap: PFC, REC, NTPC, IRFC, HUDCO... also list bonds under the share's symbol, and before mid-May 2024 NSE often
    returns the bond's row for the day. Only share, ETF, trust and SGB series are accepted; the other days are gaps.
  - Yahoo fills days older than NSE's window, gaps, and (fill="always") days NSE has not published yet. A day that is
    only on Yahoo inside NSE's range counts when it traded: Yahoo has zero-volume bars on holidays (15 Jan 2026).
  - Demergers (ITC, Jan 2025) and any other mismatch with Yahoo: the whole price series comes from Yahoo.
  - Trust distributions (InvITs, REITs) come from Yahoo: NSE misses some (4 of PGInvIT's, 2023-24) and words them freely.
NSE's terms (https://www.nseindia.in/nse-mcp) allow informational use, not commercial use.

Symbols are Yahoo's ("GOLDBEES.NS") or NSE's ("GOLDBEES"). Try one: python3 src/marketdata/nse.py PFC.NS 2024-01-01
"""

import datetime as dt
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import marketdata as MD  # noqa: E402

EOD_URL = "https://mcp.nseindia.in/bhavcopy/cm/mcp"
MARKET_OPEN = dt.time(3, 45, tzinfo=dt.timezone.utc)  # 09:15 IST, the timestamp Yahoo gives a daily bar
SHARE_SERIES = {"EQ", "BE", "BZ", "BL", "SM", "ST"}
TRUST_SERIES = {"IV", "RR", "ID"}
GOLD_BOND_SERIES = {"GB"}
ACCEPTED = SHARE_SERIES | TRUST_SERIES | GOLD_BOND_SERIES
RENAMED = {"LTIM": "LTM", "GUJGASLTD": "GUJENERGY"}  # old symbol in our lists -> today's
TOLERANCE = 0.005  # a close this far from Yahoo's counts as a mismatch
RETRIES = 5
WINDOW = dt.timedelta(days=5 * 365)  # NSE also returns some older days, but with weeks missing


class NSEError(RuntimeError):
    pass


class _Client:
    """The few MCP calls needed, over plain HTTP."""

    def __init__(self, url):
        self.url, self.session, self.n = url, None, 0

    def _post(self, method, params=None, notify=False):
        body = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            self.n += 1
            body["id"] = self.n
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "User-Agent": "mcp-client/1.0"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        with urllib.request.urlopen(urllib.request.Request(self.url, json.dumps(body).encode(), headers), timeout=60) as r:
            self.session = r.headers.get("Mcp-Session-Id") or self.session
            text = r.read().decode("utf-8")
        if text.lstrip().startswith("{"):
            return json.loads(text)
        events = [json.loads(line[5:]) for line in text.splitlines() if line.startswith("data:")]
        return events[-1] if events else None

    def call(self, tool, args):
        for attempt in range(RETRIES):
            try:
                if not self.n:
                    self._post("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                              "clientInfo": {"name": "client", "version": "1"}})
                    self._post("notifications/initialized", notify=True)
                reply = self._post("tools/call", {"name": tool, "arguments": args})
                if not reply or "error" in reply or reply["result"].get("isError"):
                    raise NSEError(f"{tool} {args}: {str(reply)[:200]}")
                return json.loads(reply["result"]["content"][0]["text"])
            except (OSError, NSEError, ValueError, KeyError, IndexError) as e:
                self.session, self.n = None, 0  # a new session: the old one may have expired
                if attempt == RETRIES - 1:
                    raise NSEError(f"{tool} {args}: {e}") from e
                time.sleep(3 * (attempt + 1))


_eod = _Client(EOD_URL)


def _date(value):
    if isinstance(value, dt.datetime):
        return value.date()
    return value if isinstance(value, dt.date) else dt.date.fromisoformat(value)


def nse_symbol(symbol):
    if symbol.startswith("^") or "=" in symbol or symbol.endswith(".BO"):
        raise NSEError(f"{symbol} is not an NSE listing")
    plain = symbol.removesuffix(".NS")
    return RENAMED.get(plain, plain)


def history(symbol, start, end=None):
    """Unadjusted closes: {date: (close, volume, series)}, and the dates where NSE returned something else (a bond)."""
    sym, start, end = nse_symbol(symbol), _date(start), _date(end or dt.date.today())
    start = max(start, dt.date.today() - WINDOW)
    rows, gaps = {}, []
    while end >= start:
        d = _eod.call("get_stock_history", {"symbol": sym, "months": 3, "endDate": end.isoformat()})
        if "error" in d:
            if "not found" in d["error"].lower() or rows:
                break
            raise NSEError(f"{sym}: {d['error']}")
        for r in d.get("data", []):
            day = dt.date.fromisoformat(r["date"])
            if day < start:
                continue
            if r["series"] in ACCEPTED and r["close"]:
                rows[day] = (r["close"], r["volume"], r["series"])
            else:
                gaps.append(day)
        nxt = d.get("next_end_date")
        if not nxt or dt.date.fromisoformat(nxt) >= end or (rows or gaps) and not d.get("data"):
            break
        end = dt.date.fromisoformat(nxt)
    return dict(sorted(rows.items())), sorted(set(gaps) - set(rows))


def corporate_actions(symbol, start, end=None):
    """Dividends, splits, bonuses and other events by ex-date. "&" has to be sent as %26 (ARE&M, M&M)."""
    end = _date(end) if end else dt.date.today() + dt.timedelta(days=60)
    d = _eod.call("get_corporate_actions", {"symbol": nse_symbol(symbol).replace("&", "%26"),
                                            "fromDate": _date(start).isoformat(), "toDate": end.isoformat()})
    if "error" in d:
        raise NSEError(f"{symbol}: {d['error']}")
    return d["actions"]


def payout(purpose):
    """Rupees per share: "Dividend - Rs 6.75 Per Share /Special Dividend - Rs 2.75 Per Share" is 9.5.
    None when a dividend is named without an amount that can be read."""
    text = re.sub(r"\(\s*including[^)]*\)", "", re.sub(r"\s+", " ", purpose), flags=re.I)
    if re.search(r"consist|face value|sub-division|bonus", text, re.I):
        return None
    parts = [p for p in re.split(r"/(?!-)|\+|&| and |per sh\w*", text, flags=re.I) if p.strip(" -.")]
    dividend = [bool(re.search(r"dividend|\bdiv\b|special", p, re.I)) for p in parts]
    found = [re.findall(r"\bR[se]\.? ?-? ?(\d+(?:\.\d+)?)", p, re.I) or (re.findall(r"\d+(?:\.\d+)?", p) if is_div else [])
             for p, is_div in zip(parts, dividend)]  # "Special Dividend 243 Per Share" has no Rs
    if not any(dividend) or any(len(n) > 1 or is_div and not n for n, is_div in zip(found, dividend)):
        return None
    return round(sum(float(n[0]) for n in found if n), 4)


def share_factor(action):
    """What a bonus or split multiplies older prices by, 1.0 for anything else. NSE's own adjustmentFactor is wrong for
    bonus debentures (NTPC 2015: no new shares) and for a bonus and a split in one line (Tech Mahindra 2015)."""
    text = action["purpose"]
    if action["actionType"] not in ("SPLIT", "BONUS") or re.search(r"debenture|\bNCD", text, re.I):
        return 1.0
    bonus = re.search(r"bonus\D{0,12}(\d+)\s*:\s*(\d+)", text, re.I)
    split = re.search(r"split.*?R[se]\.?\s*(\d+).*?to\s*R[se]\.?\s*(\d+)", text, re.I)
    if bonus and split:
        new, held = int(bonus[1]), int(bonus[2])
        return held / (new + held) * int(split[2]) / int(split[1])
    return action["adjustmentFactor"] or 1.0


def adjuster(actions):
    """A function giving the factor that puts a day's price on today's share count."""
    today = dt.date.today()
    factors = [(dt.date.fromisoformat(a["exDate"]), share_factor(a)) for a in actions]

    def adjust(day, payout_day=False):
        """A payout sharing its ex-date with a split or bonus is on the old share count (RITES, 20 Sep 2024)."""
        f = 1.0
        for ex, x in factors:
            if ex <= today and (day < ex or payout_day and day == ex):
                f *= x
        return f
    return adjust


def payouts(actions):
    """[(ex-date, split-adjusted rupees, or None when the text has no readable amount)] for a company's dividends."""
    adjust, out = adjuster(actions), []
    for a in actions:
        if a["actionType"] == "DIVIDEND" or re.search("dividend", a["purpose"], re.I):
            ex, amount = dt.date.fromisoformat(a["exDate"]), payout(a["purpose"])
            out.append((ex, None if amount is None else round(amount * adjust(ex, payout_day=True), 4)))
    return out


def _yahoo_rows(symbol, start):
    r = MD.result(MD.chart_json(symbol if symbol.endswith(".NS") else symbol + ".NS", start))
    volumes = (r["indicators"]["quote"][0].get("volume") or [])
    stamps = r.get("timestamp") or []
    vol = {dt.datetime.fromtimestamp(t, dt.timezone.utc).date(): v for t, v in zip(stamps, volumes)}
    return {d: (c, vol.get(d) or 0) for d, c in MD.closes(r)}, MD.dividends(r)


def _mismatch(nse, yahoo):
    """Share of common days on which the two differ by more than TOLERANCE."""
    common = [d for d in nse if d in yahoo]
    off = [d for d in common if abs(nse[d][0] / yahoo[d][0] - 1) > TOLERANCE]
    return len(off) / len(common) if common else 0.0


def chart_json(symbol, start, dividends_from=None, fill="auto", log=print):
    """Yahoo-shaped chart JSON from `start` (payouts from `dividends_from`, default `start`).

    fill="auto" asks Yahoo only when NSE can't cover the request; "always" also adds days NSE has not published yet
    (its end-of-day file can come later than Yahoo's close). The first result's "sources" says what came from where."""
    start = _date(start)
    div_from = _date(dividends_from or start)
    raw, gaps = history(symbol, start)
    actions = corporate_actions(symbol, min(start, div_from))
    notes, why = [], []

    adjust = adjuster(actions)
    rows = {d: (c * adjust(d), v) for d, (c, v, _) in raw.items()}
    trust = any(s in TRUST_SERIES for _, _, s in raw.values())
    demerged = [a["exDate"] for a in actions if re.search(r"demerger|arrangement|spin", a["purpose"], re.I)
                and a["exDate"] >= start.isoformat()]
    if not rows:
        why.append("no NSE closes")
    elif min(rows) > start + dt.timedelta(days=10):
        why.append(f"NSE closes start {min(rows)}")
    if gaps:
        why.append(f"{len(gaps)} days where NSE returned a bond")
    if demerged:
        why.append(f"demerger {demerged[-1]}")
    if fill == "always":
        why.append("newest days")

    divs = None if trust else [x for x in payouts(actions) if x[0] >= div_from]
    if divs and any(amount is None for _, amount in divs):
        why.append("unreadable payout text")
        divs = None
    if divs is None:
        why.append("payouts")

    if why:
        try:
            y_rows, y_divs = _yahoo_rows(symbol, min(start, div_from))
        except MD.MarketDataError as e:
            if not rows or "payouts" in why or demerged or fill != "always" and (gaps or min(rows) > start):
                raise
            log(f"  {symbol}: Yahoo not available ({e}); NSE only")
            y_rows, y_divs = {}, []
        off = _mismatch(rows, y_rows)
        if off > 0.01:
            notes.append(f"closes from Yahoo: {off:.0%} of NSE's differ")
            rows = {d: v for d, v in y_rows.items() if d >= start}
        else:
            first, last = min(rows, default=None), max(rows, default=None)
            extra = {d: v for d, v in y_rows.items() if d >= start and d not in rows and
                     (first is None or d < first or d <= last and v[1] or d > last and fill == "always")}
            if extra:
                notes.append(f"{len(extra)} closes from Yahoo ({min(extra)} to {max(extra)})")
            rows = {**extra, **rows}
        if "payouts" in why:
            divs = [x for x in y_divs if x[0] >= div_from]
            notes.append("payouts from Yahoo")
        log(f"  {symbol}: {'; '.join(why)} -> {'; '.join(notes) or 'nothing taken from Yahoo'}")
    if not rows:
        raise NSEError(f"{symbol}: no closes from NSE or Yahoo since {start}")

    return yahoo_shape(symbol, rows, divs, ["NSE"] + notes)


def yahoo_shape(symbol, rows, divs, sources, splits=()):
    """{date: (close, volume)} and [(date, amount)] as Yahoo's chart JSON, plus where they came from."""
    def stamp(day):
        return int(dt.datetime.combine(day, MARKET_OPEN).timestamp())

    days = sorted(rows)
    events = {str(stamp(d)): {"amount": 0.0, "date": stamp(d)} for d, _ in divs}
    for d, a in divs:  # two payouts can share an ex-date
        events[str(stamp(d))]["amount"] = round(events[str(stamp(d))]["amount"] + a, 4)
    return {"chart": {"error": None, "result": [{
        "meta": {"symbol": symbol, "currency": "INR"}, "sources": sources,
        "timestamp": [stamp(d) for d in days],
        "events": {"dividends": events, "splits": {str(stamp(d)): {"date": stamp(d), "splitRatio": r} for d, r in splits}},
        "indicators": {"quote": [{"close": [rows[d][0] for d in days], "volume": [rows[d][1] for d in days]}]}}]}}


def cached_chart(symbol, cache_dir, start, refresh=False, fetch=chart_json, **kw):
    """chart_json, from <cache_dir>/<symbol>.json when it is there (unless refresh), else fetched and saved."""
    path = pathlib.Path(cache_dir) / f"{symbol}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    body = fetch(symbol, start, **kw)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(body), encoding="utf-8")
    os.replace(tmp, path)
    return body


if __name__ == "__main__":
    sym = sys.argv[1] if len(sys.argv) > 1 else "GOLDBEES.NS"
    res = MD.result(chart_json(sym, sys.argv[2] if len(sys.argv) > 2 else "2026-01-01"))
    c = MD.closes(res)
    print(sym, len(c), "closes", c[0], "to", c[-1], "; payouts", MD.dividends(res)[-6:], "; sources", res["sources"])
