# Changes

## 0.2.0

Fixes found in a review and in a test on real sensor data.

- The anomaly window is now set in minutes (`anomaly_window_minutes`), not as a
  number of readings. Before, a window could reach across a long gap, such as a
  night, and compare readings many hours apart.
- When the MAD is 0 (a flat signal), the mean absolute deviation is used, so a
  spike in a flat signal is still flagged. Before, it was never flagged.
- A new optional setting, `anomaly_min_scale`, sets a floor for the spread per channel.
- Rows whose timestamp cannot be read are logged, skipped and counted in the
  input. Before, one such row stopped the whole run with an error.
- An optional `sensor_id` column is read. A file with several sensors stops with
  an error that lists them, until one is chosen with `--sensor`.
- The typical time between readings is measured and reported, with a warning
  when it differs from `interval_minutes` by more than 10%.
- The settings are checked before the run (positive interval, window and
  threshold, coverage between 0 and 100, minimum spreads above 0, known weekday
  names, channels that exist).
- `check --strict` accepts a number only if it matches the facts exactly.
- The exclusion log is built in one step per check, which is faster on large files.

## 0.1.0

First version.
