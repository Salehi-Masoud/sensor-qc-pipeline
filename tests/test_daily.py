"""Tests for the monitoring window and the daily table.

2026-01-02 is a Friday, 2026-01-05 a Monday, 2026-01-06 a Tuesday.
"""
import math
import unittest

import pandas as pd

from sensorqc.daily import daily_table, in_window


def grid(times, values, filled=None, channel="pm25"):
    idx = pd.DatetimeIndex(pd.to_datetime(times), name="timestamp")
    g = pd.DataFrame({channel: pd.Series(values, index=idx, dtype="float64")})
    g[f"{channel}_filled"] = filled if filled is not None else [False] * len(values)
    return g


class WindowTests(unittest.TestCase):
    def test_only_working_days_and_hours_are_kept(self):
        times = pd.date_range("2026-01-02 07:00", "2026-01-05 11:00", freq="60min")
        g = grid(times, range(len(times)))
        out = in_window(g, {"days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
                            "start": "08:00", "end": "10:00"})
        self.assertEqual([t.strftime("%a %H:%M") for t in out.index],
                         ["Fri 08:00", "Fri 09:00", "Mon 08:00", "Mon 09:00"])

    def test_no_window_keeps_everything(self):
        g = grid(["2026-01-03 03:00"], [1])
        self.assertEqual(len(in_window(g, None)), 1)


class DailyTableTests(unittest.TestCase):
    WINDOW = {"days": ["Mon", "Tue", "Wed", "Thu", "Fri"], "start": "08:00", "end": "12:00"}

    def test_coverage_counts_measured_values_only(self):
        g = grid(["2026-01-05 08:00", "2026-01-05 09:00", "2026-01-05 10:00",
                  "2026-01-05 11:00"], [10, 20, 30, 40], filled=[False, False, False, True])
        day = daily_table(g, ["pm25"], 60, 70, window=self.WINDOW).iloc[0]
        self.assertEqual(day["pm25_coverage_pct"], 75.0)
        self.assertTrue(day["pm25_valid"])
        self.assertEqual(day["pm25_mean"], 25.0)

    def test_day_below_coverage_gets_no_mean(self):
        g = grid(["2026-01-05 08:00", "2026-01-05 09:00", "2026-01-05 10:00",
                  "2026-01-05 11:00"], [10, 20, None, None])
        day = daily_table(g, ["pm25"], 60, 70, window=self.WINDOW).iloc[0]
        self.assertEqual(day["pm25_coverage_pct"], 50.0)
        self.assertFalse(day["pm25_valid"])
        self.assertTrue(math.isnan(day["pm25_mean"]))

    def test_a_working_day_without_data_is_listed_with_zero_coverage(self):
        g = grid(["2026-01-05 08:00", "2026-01-07 08:00"], [10, 20])
        out = daily_table(g, ["pm25"], 60, 70, window=self.WINDOW)
        self.assertEqual([d.strftime("%a") for d in out.index], ["Mon", "Tue", "Wed"])
        self.assertEqual(out.loc["2026-01-06", "pm25_coverage_pct"], 0.0)

    def test_valid_day_is_compared_with_the_limit(self):
        g = grid(["2026-01-05 08:00", "2026-01-05 09:00", "2026-01-05 10:00",
                  "2026-01-05 11:00"], [10, 20, 30, 40])
        out = daily_table(g, ["pm25"], 60, 70, window=self.WINDOW,
                          limits={"pm25": {"value": 20}})
        self.assertTrue(out.iloc[0]["pm25_over_limit"])

    def test_without_window_a_day_is_24_hours(self):
        times = pd.date_range("2026-01-05 00:00", periods=12, freq="60min")
        out = daily_table(grid(times, [5] * 12), ["pm25"], 60, 70)
        self.assertEqual(out.iloc[0]["pm25_coverage_pct"], 50.0)


if __name__ == "__main__":
    unittest.main()
