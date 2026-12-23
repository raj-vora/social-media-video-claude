"""Tests for src/marketdata/equibles.py: payout corrections from NSE, the split guard and the fallback. No network."""

import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "marketdata"))

import equibles  # noqa: E402
import marketdata as MD  # noqa: E402
import nse  # noqa: E402


def day(text):
    return dt.date.fromisoformat(text)


class Reconcile(unittest.TestCase):
    def test_nse_amount_wins(self):
        out, changes = equibles.reconcile([(day("2023-11-08"), 4.0)], [(day("2023-11-08"), 2.5)])
        self.assertEqual(out, [(day("2023-11-08"), 2.5)])
        self.assertEqual(changes, [(day("2023-11-08"), 4.0, 2.5)])

    def test_old_amounts_are_only_reported_but_missing_ones_added(self):
        out, changes = equibles.reconcile([(day("2014-07-14"), 0.95)], [(day("2014-07-14"), 1.0), (day("2014-08-13"), 0.45)],
                                          trust_from=day("2021-12-22"))
        self.assertEqual((out, len(changes)), ([(day("2014-07-14"), 0.95), (day("2014-08-13"), 0.45)], 2))

    def test_two_payouts_on_one_day_add_up(self):
        out, changes = equibles.reconcile([(day("2023-08-02"), 30.0)],
                                          [(day("2023-08-02"), 6.0), (day("2023-08-02"), 24.0)])
        self.assertEqual((out, changes), ([(day("2023-08-02"), 30.0)], []))

    def test_payout_missing_on_nse_is_kept(self):
        out, changes = equibles.reconcile([(day("2023-05-31"), 3.0)], [])
        self.assertEqual(out, [(day("2023-05-31"), 3.0)])
        self.assertEqual(len(changes), 1)

    def test_same_payout_on_a_wrong_day_is_not_counted_twice(self):
        out, _ = equibles.reconcile([(day("2026-11-09"), 3.5), (day("2026-11-10"), 3.5)], [(day("2026-11-09"), 3.5)])
        self.assertEqual(out, [(day("2026-11-09"), 3.5)])

    def test_unreadable_nse_text_changes_nothing(self):
        self.assertEqual(equibles.reconcile([(day("2024-01-02"), 5.0)], [(day("2024-01-02"), None)]),
                         ([(day("2024-01-02"), 5.0)], []))


class Chart(unittest.TestCase):
    def run_chart(self, before):
        def get(symbol, what, **params):
            return {"prices": [{"date": "2024-01-05", "close": 50.0, "volume": 1},
                               {"date": "2024-01-04", "close": before, "volume": 1}],
                    "splits": [{"effectiveDate": "2024-01-05", "numerator": 2.0, "denominator": 1.0}],
                    "dividends": [{"exDate": "2024-01-05", "amountPerShare": 1.0}]}[what]
        with mock.patch.object(equibles, "_get", get), \
                mock.patch.object(nse, "corporate_actions", return_value=[]), \
                mock.patch.object(nse, "chart_json", return_value="fallback") as fallback:
            return equibles.chart_json("X.NS", "2024-01-01", log=lambda *a: None), fallback

    def test_restated_history_is_used(self):
        body, fallback = self.run_chart(before=51.0)
        fallback.assert_not_called()
        self.assertEqual(MD.closes(MD.result(body)), [(day("2024-01-04"), 51.0), (day("2024-01-05"), 50.0)])

    def test_history_that_still_jumps_across_a_split_goes_to_nse(self):
        self.assertEqual(self.run_chart(before=102.0)[0], "fallback")

    def test_yahoo_adds_older_closes_when_equibles_starts_late(self):
        def get(symbol, what, **params):
            return [{"date": "2024-01-05", "close": 50.0, "volume": 1}] if what == "prices" else []
        yahoo = {day("2020-01-02"): (30.0, 1), day("2020-01-03"): (30.0, 0), day("2024-01-05"): (50.0, 1)}
        with mock.patch.object(equibles, "_get", get), mock.patch.object(nse, "corporate_actions", return_value=[]), \
                mock.patch.object(nse, "_yahoo_rows", return_value=(yahoo, [])):
            res = MD.result(equibles.chart_json("X.NS", "2020-01-01", log=lambda *a: None))
        self.assertEqual([d for d, _ in MD.closes(res)], [day("2020-01-02"), day("2024-01-05")])


if __name__ == "__main__":
    unittest.main()
