"""Ingestion and quality control of time-stamped sensor readings.

Nothing is dropped or changed silently: every removed, blanked or flagged
reading is written to an ExclusionLog with its step, reason, channel,
reading id, timestamp and value.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LOG_COLUMNS = ["step", "reason", "channel", "reading_id", "timestamp", "value"]


class ExclusionLog:
    """Audit trail of every reading removed, blanked or flagged."""

    def __init__(self):
        self._parts = []

    def add(self, step: str, reason: str, rows: pd.DataFrame, channel: str = "all") -> None:
        if rows.empty:
            return
        n = len(rows)
        self._parts.append(pd.DataFrame({
            "step": [step] * n,
            "reason": [reason] * n,
            "channel": [channel] * n,
            "reading_id": rows["reading_id"].to_numpy() if "reading_id" in rows else [""] * n,
            "timestamp": rows["timestamp"].to_numpy(),
            "value": (pd.to_numeric(rows[channel], errors="coerce").to_numpy()
                      if channel in rows.columns else np.full(n, np.nan)),
        }))

    def to_frame(self) -> pd.DataFrame:
        if not self._parts:
            return pd.DataFrame(columns=LOG_COLUMNS)
        df = pd.concat(self._parts, ignore_index=True)
        return df.sort_values("timestamp", kind="stable", na_position="first").reset_index(drop=True)

    def counts(self) -> pd.DataFrame:
        df = self.to_frame()
        if df.empty:
            return pd.DataFrame(columns=["step", "reason", "channel", "count"])
        return df.groupby(["step", "reason", "channel"]).size().reset_index(name="count")


def read_csv(source, columns: dict, timestamp_format: str, log: ExclusionLog,
             sensor: str | None = None) -> pd.DataFrame:
    """Read a CSV of readings into canonical columns.

    columns = {"timestamp": <csv name>, "reading_id": <optional>, "sensor_id": <optional>,
               "channels": {<csv name>: <channel name>, ...}}
    If the file holds several sensors, `sensor` must name the one to use.
    Rows whose timestamp cannot be read, values that are not numbers and
    duplicate reading ids are logged; the first two are skipped or blanked,
    duplicates keep their first row."""
    raw = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    raw.columns = [c.strip() for c in raw.columns]

    id_col, sensor_col = columns.get("reading_id"), columns.get("sensor_id")
    needed = ([columns["timestamp"]] + [c for c in (id_col, sensor_col) if c]
              + list(columns["channels"]))
    missing = [c for c in needed if c not in raw.columns]
    if missing:
        raise ValueError(f"Missing column(s) in the CSV: {missing}. Found: {list(raw.columns)}")

    if sensor_col:
        found = sorted(raw[sensor_col].str.strip().unique())
        if sensor is not None:
            if sensor not in found:
                raise ValueError(f"Sensor '{sensor}' is not in the file. Sensors found: {found}")
            raw = raw[raw[sensor_col].str.strip() == sensor].reset_index(drop=True)
        elif len(found) > 1:
            raise ValueError(f"The file holds {len(found)} sensors: {found}. "
                             "Choose one with --sensor.")

    df = pd.DataFrame({"timestamp": pd.to_datetime(raw[columns["timestamp"]].str.strip(),
                                                   format=timestamp_format, errors="coerce")})
    if id_col:
        df["reading_id"] = raw[id_col].str.strip()
    if sensor_col:
        df["sensor_id"] = raw[sensor_col].str.strip()

    bad_time = df["timestamp"].isna()
    if bad_time.any():
        log.add("ingest", "invalid timestamp", df[bad_time])

    for csv_name, channel in columns["channels"].items():
        text = raw[csv_name].str.strip()
        values = pd.to_numeric(text, errors="coerce")
        df[channel] = values.astype("float64")
        not_number = values.isna() & (text != "") & ~bad_time
        if not_number.any():
            log.add("ingest", "not a number", df.loc[not_number], channel)

    df = df[~bad_time].sort_values("timestamp", kind="stable").reset_index(drop=True)
    if id_col:
        dup = df["reading_id"].duplicated(keep="first")
        if dup.any():
            log.add("ingest", "duplicate reading", df[dup])
            df = df[~dup].reset_index(drop=True)
    return df


def median_step_minutes(df: pd.DataFrame) -> float | None:
    """Typical time between readings, from the data itself."""
    steps = df["timestamp"].diff().dt.total_seconds().dropna() / 60.0
    return None if steps.empty else float(steps.median())


def drop_warmup(df: pd.DataFrame, gap_minutes: float, log: ExclusionLog) -> pd.DataFrame:
    """Remove the first reading of the file and the first reading after any
    gap longer than gap_minutes (a restart: sensors need time to settle).
    gap_minutes <= 0 turns the rule off."""
    if gap_minutes <= 0:
        return df.copy()
    gaps = df["timestamp"].diff().dt.total_seconds() / 60.0
    drop = gaps.isna() | (gaps > gap_minutes)
    log.add("warm-up", f"first reading after a gap of more than {gap_minutes:g} min", df[drop])
    return df[~drop].reset_index(drop=True)


def check_range(df: pd.DataFrame, ranges: dict, log: ExclusionLog) -> pd.DataFrame:
    """Blank (set to missing) values outside the plausible range of each
    channel. The rest of the row is kept, because other channels may be fine."""
    out = df.copy()
    for channel, (low, high) in ranges.items():
        bad = (out[channel] < low) | (out[channel] > high)
        if bad.any():
            log.add("validity", f"outside the plausible range [{low:g}, {high:g}]",
                    out[bad], channel)
            out.loc[bad, channel] = np.nan
    return out


def flag_anomalies(df: pd.DataFrame, channels: list, window_minutes: float, threshold: float,
                   log: ExclusionLog, min_scale: dict | None = None) -> pd.DataFrame:
    """Flag statistical anomalies with a robust z-score; flagged values are kept.

    The centre is the median of a centred time window (window_minutes long),
    so readings separated by a long gap are never compared. The scale is
    1.4826 x MAD; when the MAD is 0 (a flat signal), 1.2533 x the mean
    absolute deviation is used instead, so a single spike in a flat signal is
    still found. min_scale[channel] sets a floor (for example the sensor's
    resolution), so tiny changes are not flagged. A column <channel>_flag is added."""
    out = df.copy()
    window = f"{window_minutes:g}min"
    for channel in channels:
        s = out.set_index("timestamp")[channel]
        med = s.rolling(window, center=True, min_periods=3).median()
        dev = (s - med).abs()
        mad = dev.rolling(window, center=True, min_periods=3).median()
        mean_ad = dev.rolling(window, center=True, min_periods=3).mean()
        scale = (1.4826 * mad).where(mad > 0, 1.2533 * mean_ad)
        if min_scale and channel in min_scale:
            scale = scale.clip(lower=min_scale[channel])
        z = dev / scale.where(scale > 0)
        flag = (z > threshold).fillna(False).to_numpy()
        out[f"{channel}_flag"] = flag
        if flag.any():
            log.add("anomaly", "statistical anomaly (value kept)", out[flag], channel)
    return out


def to_grid(df: pd.DataFrame, channels: list, interval_minutes: int,
            max_gap_minutes: float) -> pd.DataFrame:
    """Average readings onto a regular time grid and fill only short gaps.

    A run of missing grid points is filled by linear interpolation only when
    it has valid points on both sides and lasts at most max_gap_minutes.
    Gaps at the start or end are never filled. A column <channel>_filled
    marks every filled value."""
    grid = df.set_index("timestamp")[channels].resample(f"{interval_minutes}min").mean()
    for channel in channels:
        s = grid[channel]
        interpolated = s.interpolate(method="time", limit_area="inside")
        missing = s.isna()
        run = (missing != missing.shift()).cumsum()
        run_length = missing.groupby(run).transform("sum")
        fill = missing & interpolated.notna() & (run_length * interval_minutes <= max_gap_minutes)
        grid[channel] = s.where(~fill, interpolated)
        grid[f"{channel}_filled"] = fill
    return grid
