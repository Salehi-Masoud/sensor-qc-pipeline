"""Tests for the fact sheet, the number check and the Markdown report."""
import unittest

import pandas as pd

from sensorqc.facts import build_facts, unsupported_numbers
from sensorqc.qc import ExclusionLog
from sensorqc.report import write_markdown


def sample_daily():
    idx = pd.DatetimeIndex(pd.to_datetime(["2026-01-05", "2026-01-06", "2026-01-07"]),
                           name="date")
    return pd.DataFrame({
        "pm25_coverage_pct": [100.0, 50.0, 80.0],
        "pm25_valid": [True, False, True],
        "pm25_mean": [12.0, float("nan"), 18.25],
        "pm25_over_limit": pd.array([False, pd.NA, True], dtype="boolean"),
    }, index=idx)


def sample_log():
    log = ExclusionLog()
    rows = pd.DataFrame({"timestamp": pd.to_datetime(["2026-01-05 08:00",
                                                      "2026-01-05 09:00"]),
                         "reading_id": ["a", "b"], "pm25": [5.0, 2000.0]})
    log.add("warm-up", "first reading after a gap of more than 15 min", rows.iloc[[0]])
    log.add("validity", "outside the plausible range [0, 1000]", rows.iloc[[1]], "pm25")
    return log


CHANNELS = {"pm25": {"label": "PM2.5", "unit": "µg/m³"}}
LIMITS = {"pm25": {"value": 15, "source": "WHO 2021, 24-hour guideline"}}


class FactsTests(unittest.TestCase):
    def setUp(self):
        self.facts = build_facts("Demo", sample_daily(), sample_log(), CHANNELS, LIMITS,
                                 readings_in=40, provenance={"input_sha256": "abc"})

    def test_period_and_day_counts(self):
        self.assertEqual(self.facts["period"], {"start": "2026-01-05", "end": "2026-01-07"})
        self.assertEqual(self.facts["days"], 3)

    def test_channel_summary_uses_valid_days_only(self):
        pm = self.facts["channels"]["pm25"]
        self.assertEqual(pm["days_valid"], 2)
        self.assertEqual(pm["mean_of_daily_means"], 15.1)   # (12.0 + 18.25) / 2 = 15.125
        self.assertEqual(pm["max_daily_mean"], 18.2)        # 18.25 rounds half to even
        self.assertEqual(pm["days_over_limit"], 1)
        self.assertEqual(pm["mean_coverage_pct"], 76.7)    # (100 + 50 + 80) / 3

    def test_log_counts_are_split_by_step(self):
        self.assertEqual(self.facts["readings"],
                         {"input": 40, "removed": 1, "blanked": 1, "flagged": 0,
                          "median_step_minutes": None})


class NumberCheckTests(unittest.TestCase):
    FACTS = {"period": {"start": "2026-01-05", "end": "2026-01-07"},
             "channels": {"pm25": {"mean_of_daily_means": 25.04, "days_valid": 4}}}

    def test_numbers_from_the_facts_pass_even_when_rounded(self):
        text = "The mean was 25.0 µg/m³ (about 25) on 4 valid days."
        self.assertEqual(unsupported_numbers(text, self.FACTS), [])

    def test_an_invented_number_is_reported(self):
        self.assertEqual(unsupported_numbers("The mean was 27 µg/m³.", self.FACTS), ["27"])

    def test_digits_inside_names_are_ignored(self):
        self.assertEqual(unsupported_numbers("PM2.5 and CO2 were measured.", self.FACTS), [])

    def test_dates_must_match_the_facts(self):
        self.assertEqual(unsupported_numbers("From 2026-01-05 to 2026-01-07.", self.FACTS), [])
        self.assertEqual(unsupported_numbers("On 2026-02-01 it rained.", self.FACTS),
                         ["2026-02-01"])


class ReportTests(unittest.TestCase):
    def test_report_contains_no_number_outside_the_facts(self):
        facts = build_facts("Demo", sample_daily(), sample_log(), CHANNELS, LIMITS,
                            readings_in=40, provenance={"input_sha256": "abc"})
        text = write_markdown(facts)
        self.assertIn("PM2.5", text)
        self.assertEqual(unsupported_numbers(text, facts), [])


if __name__ == "__main__":
    unittest.main()
