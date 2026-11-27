"""Fact sheet of verified numbers, and a check for numbers that are not in it.

The fact sheet (facts.json) is the only source for any text written about a
run, by a person or by a language model. unsupported_numbers() lists every
number or date in a text that cannot be traced to the fact sheet, so an
AI-drafted summary can be checked before anyone reads it.
"""
from __future__ import annotations

import math
import re

import pandas as pd

DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NUMBER = re.compile(r"(?<![\w.])(\d+(?:,\d{3})+(?![\d,])|\d+(?:[.,]\d+)?)(?!\w)")


def _num(x) -> float | None:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return round(float(x), 1)


def build_facts(project: str, daily: pd.DataFrame, log, channels: dict, limits: dict,
                readings_in: int, provenance: dict, median_step: float | None = None,
                warnings: list | None = None) -> dict:
    """Summarise a run in plain numbers.

    channels = {name: {"label": ..., "unit": ...}}; limits = {name: {"value", "source"}}.
    Daily means count only on valid days (days that meet the coverage rule)."""
    entries = log.to_frame()
    whole = entries["channel"] == "all"
    facts = {
        "project": project,
        "period": {"start": daily.index.min().date().isoformat(),
                   "end": daily.index.max().date().isoformat()},
        "days": int(len(daily)),
        "readings": {
            "input": int(readings_in),
            "removed": int(whole.sum()),
            "blanked": int(((~whole) & (entries["step"] != "anomaly")).sum()),
            "flagged": int((entries["step"] == "anomaly").sum()),
            "median_step_minutes": None if median_step is None else round(median_step, 1),
        },
        "warnings": list(warnings or []),
        "channels": {},
        "provenance": dict(provenance),
    }
    for c, meta in channels.items():
        valid = daily[f"{c}_valid"].astype(bool)
        means = daily.loc[valid, f"{c}_mean"]
        info = {
            "label": meta.get("label", c),
            "unit": meta.get("unit", ""),
            "days_valid": int(valid.sum()),
            "mean_of_daily_means": _num(means.mean()) if len(means) else None,
            "min_daily_mean": _num(means.min()) if len(means) else None,
            "max_daily_mean": _num(means.max()) if len(means) else None,
            "mean_coverage_pct": _num(daily[f"{c}_coverage_pct"].mean()),
        }
        if limits and c in limits:
            info["limit"] = limits[c]["value"]
            info["limit_source"] = limits[c].get("source", "")
            info["days_over_limit"] = int(daily[f"{c}_over_limit"].sum())
        facts["channels"][c] = info
    return facts


def _parse(token: str) -> tuple[float, int]:
    """Value and number of decimals of a number written in a text."""
    if re.fullmatch(r"\d+(?:,\d{3})+", token):
        return float(token.replace(",", "")), 0
    token = token.replace(",", ".")
    decimals = len(token.split(".")[1]) if "." in token else 0
    return float(token), decimals


def _collect(obj, numbers: list, dates: set) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _collect(v, numbers, dates)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect(v, numbers, dates)
    elif isinstance(obj, bool) or obj is None:
        return
    elif isinstance(obj, (int, float)):
        if not (isinstance(obj, float) and math.isnan(obj)):
            numbers.append(abs(float(obj)))
    elif isinstance(obj, str):
        dates.update(DATE.findall(obj))
        numbers.extend(_parse(t)[0] for t in NUMBER.findall(DATE.sub(" ", obj)))


def unsupported_numbers(text: str, facts: dict, strict: bool = False) -> list:
    """Numbers and ISO dates in `text` that do not come from `facts`.

    A number is supported when a fact rounds to it at the precision written
    (25.04 supports "25.0" and "25"). With strict=True the number must equal a
    fact exactly, so approximations are listed for a person to check. Digits
    inside names such as PM2.5 or CO2 are ignored."""
    numbers, dates = [], set()
    _collect(facts, numbers, dates)
    bad = [d for d in DATE.findall(text) if d not in dates]
    for token in NUMBER.findall(DATE.sub(" ", text)):
        value, decimals = _parse(token)
        if strict:
            ok = any(abs(f - value) < 1e-9 for f in numbers)
        else:
            ok = any(abs(round(f, decimals) - value) < 1e-9 for f in numbers)
        if not ok:
            bad.append(token)
    return bad
