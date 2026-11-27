# sensor-qc-pipeline

Quality control and traceable reporting for time-stamped sensor data, in Python.

It reads a CSV of sensor readings, checks it step by step, and writes a short
report in which every number can be traced back. Nothing is removed or changed
silently: each removed, blanked or flagged reading is listed with the reason.
All thresholds live in a settings file, not in the code.

It also helps when a language model drafts the text: the report and any draft
are checked against a fact sheet, and every number that is not in it is listed.

## What it does

1. It reads the CSV and renames columns to channel names. Rows with a timestamp
   that cannot be read are skipped, values that are not numbers become missing,
   and duplicate reading IDs are removed. All three are logged. If the file holds
   several sensors, you choose one with `--sensor`.
2. It drops the first reading after a restart (a gap longer than a set time),
   because sensors need time to settle.
3. It blanks values a sensor cannot produce, channel by channel.
4. It flags, but keeps, values far from the median of a centred time window
   (for example 2 hours). The test is a robust z-score based on the median
   absolute deviation (MAD). Because the window is set in minutes, readings on
   two sides of a long gap are never compared. When the MAD is 0 (a flat signal),
   the mean absolute deviation is used instead, so a spike in a flat signal is
   still found. A minimum spread per channel stops tiny changes from being flagged.
5. It averages the readings onto fixed time steps. Only short gaps inside the
   series are filled, never at the start or end, and every filled value is marked.
6. It keeps the monitoring window (for example working hours) and computes the
   daily coverage from measured values only. Filled values do not count. A day
   gets a mean only if it meets the coverage rule. Public reference values can be
   added for comparison.
7. It writes `facts.json` with every number, `report.md` built only from it,
   and `llm_brief.md` with instructions for a language-model summary.

It also measures the typical time between readings. If it differs from
`interval_minutes` in the settings by more than 10%, the run prints a warning
and the report lists it.

## Install and run

Python 3.11 or newer, with pandas and numpy.

```
pip install -r requirements.txt
python examples/make_example_data.py
python -m sensorqc run examples/indoor_air_example.csv --config examples/indoor_air_example.toml --out examples/output
```

For a file with several sensors, set `sensor_id` (the column name) under
`[input]` in the settings and add `--sensor <id>` to the command.

Outputs in the folder given with `--out`:

| File | Content |
|---|---|
| `exclusion_log.csv` | every removed, blanked or flagged reading, with step, reason, channel, ID, time and value |
| `cleaned_grid.csv` | the regular time series, with a `_filled` column per channel |
| `daily.csv` | coverage, validity and daily mean per channel and day |
| `facts.json` | all numbers of the run, plus SHA256 of the input and the settings |
| `report.md` | a readable report built only from `facts.json` |
| `llm_brief.md` | instructions and facts for a language-model summary |

## Check a text against the facts

```
python -m sensorqc check draft.md examples/output/facts.json
python -m sensorqc check draft.md examples/output/facts.json --strict
```

It prints every number or date in `draft.md` that cannot be traced to `facts.json`
and exits with code 1 if there is any. By default rounding is allowed: 25.04
supports "25.0" and "25". With `--strict`, a number must appear exactly as in the
facts. Digits inside names such as PM2.5 or CO2 are ignored.

## Settings

See `examples/indoor_air_example.toml`. The example uses invented data and the WHO
Air Quality Guidelines 2021 (24-hour values for PM2.5 and PM10) as reference values.
The settings file is checked before the run, and the error names any missing or
wrong value.

The anomaly settings work together. A value is flagged when its distance from
the local median is more than `anomaly_threshold` times the spread. The spread is
never smaller than `anomaly_min_scale` for that channel, so the smallest change
that can be flagged is `anomaly_threshold` x `anomaly_min_scale` (80 ppm of CO2 in
the example). Plausible ranges, the threshold and the minimum spread depend on the
sensor and the site. Set them from the sensor's datasheet and check the exclusion
log before trusting a run.

## Tests

```
python -m unittest discover -s tests -t .
```

The expected values in the tests are worked out by hand from small inputs.

I also ran version 0.2.0 on real data from two indoor air-quality sensors
(10-minute readings over two to three weeks; the data cannot be shared) and
compared it with an earlier script of mine on the same files. The valid days and
the daily means were the same or nearly the same. Coverage was lower, because
filled values no longer count. Without a minimum spread, the time window flagged
more small CO2 changes than before. This is why `anomaly_min_scale` exists.

## Limits

- Daily means are simple means of the regular grid within the window.
- Anomaly flags are statistical; they show where to look, not what is wrong.
- The number check finds numbers that are not in the facts. It does not check
  whether a sentence uses a correct number in a wrong way, so a person still reads the text.

## Changes

See `CHANGELOG.md`.

## Author and licence

Masoud Salehi. It grew out of my work on indoor air-quality sensor data. MIT licence, see `LICENSE`.
To cite it, see `CITATION.cff`.
