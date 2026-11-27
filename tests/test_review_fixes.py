"""Tests for the problems found in the review of version 0.1.0.

Each test names the problem it guards against. Expected values are worked out by hand.
"""
import io
import math
import os
import tempfile
import textwrap
import unittest

import pandas as pd

from sensorqc.config import ConfigError, load_config
from sensorqc.facts import unsupported_numbers
from sensorqc.pipeline import run
from sensorqc.qc import ExclusionLog, flag_anomalies, read_csv
from tests.test_pipeline import CONFIG, CSV, write


def series(times, values, name="pm25"):
    df = pd.DataFrame({"timestamp": pd.to_datetime(times), name: pd.Series(values, dtype="float64")})
    df["reading_id"] = [f"r{i}" for i in range(len(df))]
    return df


class AnomalyFixTests(unittest.TestCase):
    def test_spike_in_a_flat_signal_is_flagged(self):
        # problem 1: the MAD of a flat signal is 0, so the spike was never flagged
        values = [10.0] * 11 + [300.0] + [10.0] * 11
        times = pd.date_range("2026-01-01 08:00", periods=len(values), freq="10min")
        out = flag_anomalies(series(times, values), ["pm25"], 120, 5.0, ExclusionLog())
        self.assertEqual(list(out.index[out["pm25_flag"]]), [11])

    def test_level_change_across_a_long_gap_is_not_flagged(self):
        # problem 2: a window counted in readings compared values from hours apart
        before = pd.date_range("2026-01-01 08:00", periods=6, freq="10min")
        after = pd.date_range("2026-01-01 15:00", periods=6, freq="10min")
        df = series(list(before) + list(after),
                    [10, 11, 10, 9, 10, 11, 50, 51, 50, 49, 50, 51])
        out = flag_anomalies(df, ["pm25"], 60, 5.0, ExclusionLog())
        self.assertFalse(out["pm25_flag"].any())

    def test_minimum_scale_stops_flags_on_tiny_changes(self):
        values = [10.0] * 11 + [11.0] + [10.0] * 11
        times = pd.date_range("2026-01-01 08:00", periods=len(values), freq="10min")
        out = flag_anomalies(series(times, values), ["pm25"], 120, 5.0, ExclusionLog(),
                             min_scale={"pm25": 1.0})
        self.assertFalse(out["pm25_flag"].any())


class ReadFixTests(unittest.TestCase):
    COLUMNS = {"timestamp": "Time", "reading_id": "ID", "channels": {"PM": "pm25"}}

    def test_bad_timestamp_is_logged_and_skipped(self):
        # problem 5: one bad timestamp stopped the whole run
        text = "Time,ID,PM\n2026-01-01 08:00:00,a,10\nnot a date,b,11\n2026-01-01 08:10:00,c,12\n"
        log = ExclusionLog()
        df = read_csv(io.StringIO(text), self.COLUMNS, "%Y-%m-%d %H:%M:%S", log)
        self.assertEqual(list(df["reading_id"]), ["a", "c"])
        rec = log.to_frame()
        self.assertEqual(list(rec["reason"]), ["invalid timestamp"])
        self.assertEqual(list(rec["reading_id"]), ["b"])

    def test_sensor_column_is_kept(self):
        cols = dict(self.COLUMNS, sensor_id="Sensor")
        text = "Time,ID,Sensor,PM\n2026-01-01 08:00:00,a,S1,10\n"
        df = read_csv(io.StringIO(text), cols, "%Y-%m-%d %H:%M:%S", ExclusionLog())
        self.assertEqual(list(df["sensor_id"]), ["S1"])


class ConfigFixTests(unittest.TestCase):
    # problem 6: settings with typos passed the check
    def check(self, old, new, message):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "c.toml", CONFIG.replace(old, new))
            with self.assertRaisesRegex(ConfigError, message):
                load_config(path)

    def test_unknown_weekday(self):
        self.check('"Mon", "Tue"', '"Monday", "Tue"', "Monday")

    def test_anomaly_channel_must_exist(self):
        self.check("min_coverage_pct = 70", 'min_coverage_pct = 70\nanomaly_channels = ["co3"]', "co3")

    def test_coverage_must_be_a_percentage(self):
        self.check("min_coverage_pct = 70", "min_coverage_pct = 170", "min_coverage_pct")

    def test_interval_must_be_positive(self):
        self.check("interval_minutes = 60", "interval_minutes = 0", "interval_minutes")

    def test_minimum_scale_must_be_a_positive_number(self):
        for bad in ('"10"', "-1", "0"):
            with self.subTest(value=bad):
                self.check("[qc.range.pm25]", f"[qc.anomaly_min_scale]\npm25 = {bad}\n\n[qc.range.pm25]",
                           "anomaly_min_scale")


class RunFixTests(unittest.TestCase):
    def test_step_different_from_the_settings_gives_a_warning(self):
        # problem 3: the real sampling step was never checked
        with tempfile.TemporaryDirectory() as d:
            csv = write(d, "data.csv", CSV)
            cfg = write(d, "c.toml", CONFIG.replace("interval_minutes = 60", "interval_minutes = 30")
                        .replace("max_gap_minutes = 60", "max_gap_minutes = 30"))
            facts = run(csv, cfg, os.path.join(d, "out"))
            self.assertEqual(facts["readings"]["median_step_minutes"], 60.0)
            self.assertEqual(len(facts["warnings"]), 1)
            self.assertIn("30", facts["warnings"][0])

    def test_matching_step_gives_no_warning(self):
        with tempfile.TemporaryDirectory() as d:
            facts = run(write(d, "data.csv", CSV), write(d, "c.toml", CONFIG), os.path.join(d, "o"))
            self.assertEqual(facts["warnings"], [])

    def test_several_sensors_need_a_choice(self):
        # problem 4: readings of several sensors were mixed into one series
        rows = ["Time,ID,Sensor,PM 2.5"]
        for i, l in enumerate(CSV.splitlines()[1:]):
            t, rid, pm = l.split(",")
            rows.append(f"{t},{rid},{'S1' if i < 4 else 'S2'},{pm}")
        cfg = CONFIG.replace('reading_id = "ID"', 'reading_id = "ID"\nsensor_id = "Sensor"')
        with tempfile.TemporaryDirectory() as d:
            csv = write(d, "data.csv", "\n".join(rows) + "\n")
            c = write(d, "c.toml", cfg)
            with self.assertRaisesRegex(ValueError, "S1.*S2|S2.*S1"):
                run(csv, c, os.path.join(d, "out"))
            facts = run(csv, c, os.path.join(d, "out2"), sensor="S2")
            self.assertEqual(facts["readings"]["input"], 4)


class StrictCheckTests(unittest.TestCase):
    def test_strict_check_wants_the_exact_number(self):
        facts = {"x": 43.9}
        self.assertEqual(unsupported_numbers("about 44", facts), [])
        self.assertEqual(unsupported_numbers("about 44", facts, strict=True), ["44"])


if __name__ == "__main__":
    unittest.main()
