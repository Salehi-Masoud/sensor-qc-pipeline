"""Monitoring window and daily summaries.

A day is valid for a channel only if enough MEASURED values exist in the
window: values filled by interpolation do not count towards coverage.
Days that fail the coverage rule get no mean (it would not be defensible).
"""
from __future__ import annotations

import pandas as pd

DAYS = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def in_window(grid: pd.DataFrame, window: dict | None) -> pd.DataFrame:
    """Keep only the timestamps inside the monitoring window
    (listed weekdays, start included, end excluded). None keeps everything."""
    if not window:
        return grid
    days = {DAYS[d] for d in window["days"]}
    minute = grid.index.hour * 60 + grid.index.minute
    keep = (grid.index.dayofweek.isin(days)
            & (minute >= _minutes(window["start"]))
            & (minute < _minutes(window["end"])))
    return grid[keep]


def daily_table(grid: pd.DataFrame, channels: list, interval_minutes: int,
                min_coverage_pct: float, window: dict | None = None,
                limits: dict | None = None) -> pd.DataFrame:
    """One row per day in the period (working days only, if a window is set).

    Columns per channel: <c>_coverage_pct, <c>_valid, <c>_mean and, when a
    limit is given, <c>_over_limit (empty on days without a valid mean)."""
    if window:
        minutes = _minutes(window["end"]) - _minutes(window["start"])
    else:
        minutes = 24 * 60
    expected = minutes / interval_minutes

    dates = pd.date_range(grid.index.min().normalize(), grid.index.max().normalize(),
                          freq="D", name="date")
    if window:
        dates = dates[dates.dayofweek.isin({DAYS[d] for d in window["days"]})]

    g = in_window(grid, window)
    day = g.index.normalize()
    out = pd.DataFrame(index=dates)
    for c in channels:
        measured = g[c].notna() & ~g[f"{c}_filled"].astype(bool)
        count = measured.groupby(day).sum().reindex(dates, fill_value=0)
        coverage = (count / expected * 100).round(1)
        valid = coverage >= min_coverage_pct
        mean = g[c].groupby(day).mean().reindex(dates)
        out[f"{c}_coverage_pct"] = coverage.astype("float64")
        out[f"{c}_valid"] = valid
        out[f"{c}_mean"] = mean.where(valid)
        if limits and c in limits:
            over = (out[f"{c}_mean"] > limits[c]["value"]).astype("boolean")
            out[f"{c}_over_limit"] = over.mask(out[f"{c}_mean"].isna())
    return out
