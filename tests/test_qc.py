"""Tests for ingestion and the quality-control steps.

Every expected value is written by hand from the small inputs below.
"""
import io
import math
import unittest

import pandas as pd

from sensorqc.qc import (ExclusionLog, check_range, drop_warmup,
                         flag_anomalies, read_csv, to_grid)


def frame(times, **channels):
    """Small helper: a DataFrame with timestamps and channel columns."""
    df = pd.DataFrame({"timestamp": pd.to_datetime(times)})
    for name, values in channels.items():
        df[name] = pd.Series(values, dtype="float64")
    df["reading_id"] = [f"r{i}" for i in range(len(df))]
    return df


class ReadCsvTests(unittest.TestCase):
    COLUMNS = {"timestamp": "Time", "reading_id": "Reading ID",
               "channels": {"PM 2.5": "pm25", "CO2": "co2"}}

    def test_columns_are_renamed_and_rows_sorted_by_time(self):
        text = ("Time,Reading ID,PM 2.5,CO2\n"
                "2026-01-01 08:10:00,b,12,500\n"
                "2026-01-01 08:00:00,a,10,480\n")
        log = ExclusionLog()
        df = read_csv(io.StringIO(text), self.COLUMNS, "%Y-%m-%d %H:%M:%S", log)
        self.assertEqual(list(df.columns), ["timestamp", "reading_id", "pm25", "co2"])
        self.assertEqual(list(df["reading_id"]), ["a", "b"])
        self.assertEqual(list(df["pm25"]), [10.0, 12.0])

    def test_missing_column_is_named_in_the_error(self):
        text = "Time,Reading ID,PM 2.5\n2026-01-01 08:00:00,a,10\n"
        with self.assertRaisesRegex(ValueError, "CO2"):
            read_csv(io.StringIO(text), self.COLUMNS, "%Y-%m-%d %H:%M:%S", ExclusionLog())

    def test_duplicate_readings_are_logged_not_silently_dropped(self):
        text = ("Time,Reading ID,PM 2.5,CO2\n"
                "2026-01-01 08:00:00,a,10,480\n"
                "2026-01-01 08:00:00,a,10,480\n"
                "2026-01-01 08:10:00,b,12,500\n")
        log = ExclusionLog()
        df = read_csv(io.StringIO(text), self.COLUMNS, "%Y-%m-%d %H:%M:%S", log)
        self.assertEqual(len(df), 2)
        rec = log.to_frame()
        self.assertEqual(len(rec), 1)
        self.assertEqual(rec.iloc[0]["reason"], "duplicate reading")
        self.assertEqual(rec.iloc[0]["reading_id"], "a")

    def test_non_numeric_value_becomes_missing_and_is_logged(self):
        text = ("Time,Reading ID,PM 2.5,CO2\n"
                "2026-01-01 08:00:00,a,n/a,480\n")
        log = ExclusionLog()
        df = read_csv(io.StringIO(text), self.COLUMNS, "%Y-%m-%d %H:%M:%S", log)
        self.assertTrue(math.isnan(df.loc[0, "pm25"]))
        self.assertEqual(df.loc[0, "co2"], 480.0)
        rec = log.to_frame()
        self.assertEqual(list(rec["channel"]), ["pm25"])
        self.assertEqual(list(rec["reason"]), ["not a number"])


class WarmupTests(unittest.TestCase):
    def test_first_reading_and_first_after_a_long_gap_are_dropped(self):
        df = frame(["2026-01-01 08:00", "2026-01-01 08:10", "2026-01-01 08:20",
                    "2026-01-01 09:00", "2026-01-01 09:10"], pm25=[1, 2, 3, 4, 5])
        log = ExclusionLog()
        out = drop_warmup(df, gap_minutes=15, log=log)
        self.assertEqual(list(out["pm25"]), [2.0, 3.0, 5.0])
        self.assertEqual(list(log.to_frame()["timestamp"].dt.strftime("%H:%M")),
                         ["08:00", "09:00"])

    def test_zero_gap_turns_the_rule_off(self):
        df = frame(["2026-01-01 08:00", "2026-01-01 09:00"], pm25=[1, 2])
        log = ExclusionLog()
        out = drop_warmup(df, gap_minutes=0, log=log)
        self.assertEqual(len(out), 2)
        self.assertEqual(len(log.to_frame()), 0)


class RangeTests(unittest.TestCase):
    def test_only_the_bad_value_is_blanked_and_its_value_is_logged(self):
        df = frame(["2026-01-01 08:00", "2026-01-01 08:10", "2026-01-01 08:20"],
                   pm25=[5, 2000, 7], co2=[500, 600, 700])
        log = ExclusionLog()
        out = check_range(df, {"pm25": (0, 1000)}, log)
        self.assertTrue(math.isnan(out.loc[1, "pm25"]))
        self.assertEqual(list(out["co2"]), [500.0, 600.0, 700.0])
        rec = log.to_frame()
        self.assertEqual(list(rec["channel"]), ["pm25"])
        self.assertEqual(list(rec["value"]), [2000.0])

    def test_input_frame_is_not_changed(self):
        df = frame(["2026-01-01 08:00"], pm25=[2000])
        check_range(df, {"pm25": (0, 1000)}, ExclusionLog())
        self.assertEqual(df.loc[0, "pm25"], 2000.0)


class AnomalyTests(unittest.TestCase):
    def test_spike_is_flagged_and_kept(self):
        values = [10, 11, 10, 12, 11, 10, 300, 11, 10, 12, 11, 10]
        times = pd.date_range("2026-01-01 08:00", periods=len(values), freq="10min")
        df = frame(times, pm25=values)
        log = ExclusionLog()
        out = flag_anomalies(df, ["pm25"], window_minutes=50, threshold=5.0, log=log)
        self.assertEqual(list(out.index[out["pm25_flag"]]), [6])
        self.assertEqual(out.loc[6, "pm25"], 300.0)
        self.assertEqual(len(log.to_frame()), 1)

    def test_flat_series_is_never_flagged(self):
        times = pd.date_range("2026-01-01 08:00", periods=10, freq="10min")
        out = flag_anomalies(frame(times, pm25=[10] * 10), ["pm25"], 50, 5.0, ExclusionLog())
        self.assertFalse(out["pm25_flag"].any())


class GridTests(unittest.TestCase):
    def test_only_short_inside_gaps_are_filled(self):
        # pm25 has a 1-step gap at 08:20 and a 3-step gap 08:40-09:00
        df = frame(["2026-01-01 08:00", "2026-01-01 08:10", "2026-01-01 08:30",
                    "2026-01-01 09:10", "2026-01-01 09:20"],
                   pm25=[0, 10, 30, 70, 80], co2=[400, 410, 430, 470, None])
        out = to_grid(df, ["pm25", "co2"], interval_minutes=10, max_gap_minutes=10)
        at = lambda hhmm: pd.Timestamp(f"2026-01-01 {hhmm}")
        self.assertEqual(out.loc[at("08:20"), "pm25"], 20.0)
        self.assertTrue(out.loc[at("08:20"), "pm25_filled"])
        for hhmm in ("08:40", "08:50", "09:00"):
            self.assertTrue(math.isnan(out.loc[at(hhmm), "pm25"]), hhmm)
            self.assertFalse(out.loc[at(hhmm), "pm25_filled"], hhmm)
        # a gap at the end is never filled
        self.assertTrue(math.isnan(out.loc[at("09:20"), "co2"]))
        self.assertFalse(out.loc[at("09:20"), "co2_filled"])

    def test_readings_in_the_same_interval_are_averaged(self):
        df = frame(["2026-01-01 08:01", "2026-01-01 08:04"], pm25=[10, 20])
        out = to_grid(df, ["pm25"], interval_minutes=10, max_gap_minutes=10)
        self.assertEqual(out.loc[pd.Timestamp("2026-01-01 08:00"), "pm25"], 15.0)


if __name__ == "__main__":
    unittest.main()
