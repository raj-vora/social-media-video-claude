"""Tests for src/marketdata/nse.py: reading payouts, the bond guard, split adjustment and filling from Yahoo.

No network: NSE's two calls and Yahoo's rows are replaced with small hand-made ones.
"""

import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "marketdata"))

import marketdata as MD  # noqa: E402
import nse  # noqa: E402


def day(text):
    return dt.date.fromisoformat(text)


def action(ex, kind, purpose, factor=1.0):
    return {"exDate": ex, "actionType": kind, "purpose": purpose, "adjustmentFactor": factor}


def chart(raw, gaps=(), actions=(), yahoo=None, yahoo_divs=(), start="2024-01-01", **kw):
    raw = {day(d): v for d, v in raw.items()}
    yahoo_call = mock.Mock(return_value=(
        {day(d): c if isinstance(c, tuple) else (c, 1) for d, c in (yahoo or {}).items()}, list(yahoo_divs)))
    with mock.patch.object(nse, "history", return_value=(raw, [day(g) for g in gaps])), \
            mock.patch.object(nse, "corporate_actions", return_value=list(actions)), \
            mock.patch.object(nse, "_yahoo_rows", yahoo_call):
        res = MD.result(nse.chart_json("X.NS", start, log=lambda *a: None, **kw))
    return dict(MD.closes(res)), MD.dividends(res), yahoo_call


class Payout(unittest.TestCase):
    def test_real_wordings(self):
        for text, want in {
            "Interim Dividend - Re 0.50 Per Share": 0.5,
            "Interim Dividend - Rs  150 Per Share": 150,
            "Annual General Meeting/Dividend - Rs 5.08 Per Share": 5.08,
            "Dividend - Rs 6.75 Per Share /Special Dividend - Rs 2.75 Per Share": 9.5,
            "Final Dividend - Rs  194/ Special Dividend - Rs 183 Per Share": 377,
            "Interim Dividend - Rs 8 Per Share Special Dividend - Rs 67 Per Share": 75,
            "Dividend - Rs 106 Per Share Special Dividend 243 Per Share": 349,
            "Special Dividend - Rs 193 Per Sh": 193,
            "Dividend-Rs.8.50 Per Share (Including Special Dividend Of Rs.2/- Per Share).": 8.5,
        }.items():
            self.assertEqual(nse.payout(text), want, text)

    def test_unsafe_wordings_are_refused(self):
        for text in ("Interim Dividend", "Annual General Meeting", "Bonus 1:4",
                     "Distribution - Rs 3 Per Unit Consists Of Interest- Rs 1.78 Per Unit/Total Dividend - Re 0.45 Per Unit"):
            self.assertIsNone(nse.payout(text), text)


class ShareFactor(unittest.TestCase):
    def test_nse_factor_is_kept_or_corrected(self):
        for kind, text, given, want in (
                ("BONUS", "Bonus 1:4", 0.8, 0.8),
                ("BONUS", "Scheme Of Arrangement - Bonus Debentures 1:1", 0.5, 1.0),
                ("BONUS", "Bonus 1:1 / Face Value Split - From Rs 10/- Per Share To Rs 5/- Per Share", 0.5, 0.25),
                ("DIVIDEND", "Dividend - Rs 5 Per Share", 1.0, 1.0)):
            self.assertAlmostEqual(nse.share_factor(action("2024-01-02", kind, text, given)), want, msg=text)


class History(unittest.TestCase):
    def test_bond_rows_become_gaps(self):
        reply = {"data": [{"date": "2024-03-19", "series": "EQ", "close": 380.0, "volume": 5},
                          {"date": "2024-03-20", "series": "N8", "close": 1300.0, "volume": 5}], "next_end_date": None}
        with mock.patch.object(nse._eod, "call", return_value=reply), \
                mock.patch.object(nse, "WINDOW", dt.timedelta(days=36500)):
            rows, gaps = nse.history("PFC.NS", "2024-03-01", "2024-03-20")
        self.assertEqual(list(rows), [day("2024-03-19")])
        self.assertEqual(gaps, [day("2024-03-20")])

    def test_only_nse_listings(self):
        for symbol in ("^BSESN", "GC=F", "ROADSTAR.BO"):
            with self.assertRaises(nse.NSEError):
                nse.nse_symbol(symbol)


class Chart(unittest.TestCase):
    def test_nse_alone_when_it_covers_everything(self):
        closes, divs, yahoo = chart({"2024-01-02": (100.0, 1, "EQ"), "2024-01-03": (101.0, 1, "EQ")},
                                    actions=[action("2024-01-03", "DIVIDEND", "Dividend - Rs 2 Per Share")])
        yahoo.assert_not_called()
        self.assertEqual(closes[day("2024-01-03")], 101.0)
        self.assertEqual(divs, [(day("2024-01-03"), 2.0)])

    def test_bonus_adjusts_earlier_closes_and_payouts(self):
        closes, divs, _ = chart({"2024-01-02": (100.0, 1, "EQ"), "2024-01-05": (50.0, 1, "EQ")},
                                actions=[action("2024-01-05", "BONUS", "Bonus 1:1", 0.5),
                                         action("2024-01-05", "DIVIDEND", "Dividend - Rs 5 Per Share")])
        self.assertEqual(closes, {day("2024-01-02"): 50.0, day("2024-01-05"): 50.0})
        self.assertEqual(divs, [(day("2024-01-05"), 2.5)])

    def test_yahoo_fills_bond_days_and_older_days_but_not_holidays(self):
        closes, _, _ = chart({"2024-02-01": (100.0, 1, "EQ"), "2024-02-06": (104.0, 1, "EQ")}, gaps=["2024-02-02"],
                             yahoo={"2024-01-02": 90.0, "2024-02-01": 100.0, "2024-02-02": 101.0,
                                    "2024-02-05": (101.0, 0), "2024-02-06": 104.0, "2024-02-07": 105.0})
        self.assertEqual([str(d) for d in closes], ["2024-01-02", "2024-02-01", "2024-02-02", "2024-02-06"])

    def test_newest_day_from_yahoo_only_when_asked(self):
        raw, yahoo = {"2024-01-02": (100.0, 1, "EQ")}, {"2024-01-02": 100.0, "2024-01-03": 101.0}
        self.assertNotIn(day("2024-01-03"), chart(raw, yahoo=yahoo)[0])
        self.assertIn(day("2024-01-03"), chart(raw, yahoo=yahoo, fill="always")[0])

    def test_demerger_uses_yahoo_closes(self):
        closes, _, _ = chart({"2024-01-02": (100.0, 1, "EQ"), "2024-01-05": (90.0, 1, "EQ")},
                             actions=[action("2024-01-05", "OTHER", "Demerger")],
                             yahoo={"2024-01-02": 91.0, "2024-01-05": 90.0})
        self.assertEqual(closes[day("2024-01-02")], 91.0)

    def test_trust_payouts_come_from_yahoo(self):
        _, divs, _ = chart({"2024-01-02": (90.0, 1, "IV")}, yahoo={"2024-01-02": 90.0},
                           yahoo_divs=[(day("2024-01-02"), 3.0)])
        self.assertEqual(divs, [(day("2024-01-02"), 3.0)])


if __name__ == "__main__":
    unittest.main()
