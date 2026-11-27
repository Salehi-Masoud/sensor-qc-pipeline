"""End-to-end tests: settings file, full run and command line."""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

from sensorqc.config import ConfigError, load_config
from sensorqc.facts import unsupported_numbers
from sensorqc.pipeline import run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG = textwrap.dedent("""
    [project]
    name = "Test room"

    [input]
    timestamp = "Time"
    reading_id = "ID"
    timestamp_format = "%Y-%m-%d %H:%M:%S"
    interval_minutes = 60

    [input.channels]
    "PM 2.5" = "pm25"

    [qc]
    warmup_gap_minutes = 0
    anomaly_window_minutes = 300
    anomaly_threshold = 5.0
    max_gap_minutes = 60
    min_coverage_pct = 70

    [qc.range.pm25]
    min = 0
    max = 1000

    [window]
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    start = "08:00"
    end = "12:00"

    [channels.pm25]
    label = "PM2.5"
    unit = "µg/m³"

    [limits.pm25]
    value = 15
    source = "WHO 2021, 24-hour guideline"
""")

CSV = textwrap.dedent("""\
    Time,ID,PM 2.5
    2026-01-05 08:00:00,a,10
    2026-01-05 09:00:00,b,12
    2026-01-05 10:00:00,c,2000
    2026-01-05 11:00:00,d,14
    2026-01-06 08:00:00,e,20
    2026-01-06 09:00:00,f,22
    2026-01-06 10:00:00,g,18
    2026-01-06 11:00:00,h,20
""")


def write(folder, name, text):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


class ConfigTests(unittest.TestCase):
    def test_missing_setting_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "c.toml", CONFIG.replace("interval_minutes = 60\n", ""))
            with self.assertRaisesRegex(ConfigError, "interval_minutes"):
                load_config(path)

    def test_window_must_end_after_it_starts(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "c.toml", CONFIG.replace('end = "12:00"', 'end = "07:00"'))
            with self.assertRaisesRegex(ConfigError, "window"):
                load_config(path)


class RunTests(unittest.TestCase):
    def test_full_run_writes_traceable_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            csv = write(d, "data.csv", CSV)
            cfg = write(d, "c.toml", CONFIG)
            out = os.path.join(d, "out")
            facts = run(csv, cfg, out)
            for name in ("exclusion_log.csv", "cleaned_grid.csv", "daily.csv",
                         "facts.json", "report.md", "llm_brief.md"):
                self.assertTrue(os.path.exists(os.path.join(out, name)), name)
            # 2000 is blanked; day 1 keeps 3 of 4 measured values (75%), day 2 all 4
            self.assertEqual(facts["readings"], {"input": 8, "removed": 0, "blanked": 1,
                                                 "flagged": 0, "median_step_minutes": 60.0})
            pm = facts["channels"]["pm25"]
            self.assertEqual(pm["days_valid"], 2)
            self.assertEqual(pm["days_over_limit"], 1)      # day 2 mean = 20
            self.assertEqual(len(facts["provenance"]["input_sha256"]), 64)
            with open(os.path.join(out, "report.md"), encoding="utf-8") as f:
                self.assertEqual(unsupported_numbers(f.read(), facts), [])


class CommandLineTests(unittest.TestCase):
    def check(self, text):
        with tempfile.TemporaryDirectory() as d:
            facts = write(d, "facts.json", json.dumps({"channels": {"pm25": {"mean": 16.0}}}))
            draft = write(d, "draft.md", text)
            return subprocess.run([sys.executable, "-m", "sensorqc", "check", draft, facts],
                                  cwd=ROOT, capture_output=True, text=True)

    def test_check_fails_on_an_invented_number(self):
        result = self.check("The mean was 19 µg/m³.")
        self.assertEqual(result.returncode, 1)
        self.assertIn("19", result.stdout)

    def test_check_passes_on_a_supported_text(self):
        self.assertEqual(self.check("The mean was 16 µg/m³.").returncode, 0)


if __name__ == "__main__":
    unittest.main()
