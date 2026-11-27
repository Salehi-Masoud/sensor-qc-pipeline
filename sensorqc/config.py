"""Settings file (TOML). Every threshold lives here, never in the code."""
from __future__ import annotations

import tomllib

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class ConfigError(ValueError):
    """A setting is missing or not valid."""


REQUIRED = {
    "project": ["name"],
    "input": ["timestamp", "timestamp_format", "interval_minutes", "channels"],
    "qc": ["warmup_gap_minutes", "anomaly_window_minutes", "anomaly_threshold",
           "max_gap_minutes", "min_coverage_pct"],
}


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def load_config(path: str) -> dict:
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    for section, keys in REQUIRED.items():
        if section not in cfg:
            raise ConfigError(f"Missing section [{section}] in {path}")
        for key in keys:
            if key not in cfg[section]:
                raise ConfigError(f"Missing setting '{key}' in [{section}] of {path}")

    inp, qc = cfg["input"], cfg["qc"]
    if inp["interval_minutes"] <= 0:
        raise ConfigError("[input] interval_minutes must be greater than 0")
    if not 0 <= qc["min_coverage_pct"] <= 100:
        raise ConfigError("[qc] min_coverage_pct must be between 0 and 100")
    if qc["anomaly_window_minutes"] <= 0 or qc["anomaly_threshold"] <= 0:
        raise ConfigError("[qc] anomaly_window_minutes and anomaly_threshold must be greater than 0")

    channels = list(inp["channels"].values())
    for name in qc.get("anomaly_channels", []):
        if name not in channels:
            raise ConfigError(f"[qc] anomaly_channels: '{name}' is not a channel in [input.channels]")
    for name, value in qc.get("anomaly_min_scale", {}).items():
        if name not in channels:
            raise ConfigError(f"[qc.anomaly_min_scale]: '{name}' is not a channel in [input.channels]")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ConfigError(f"[qc.anomaly_min_scale]: {name} must be a number above 0")
    for name, rng in qc.get("range", {}).items():
        if name not in channels:
            raise ConfigError(f"[qc.range.{name}]: '{name}' is not a channel in [input.channels]")
        if rng["min"] >= rng["max"]:
            raise ConfigError(f"[qc.range.{name}]: min must be lower than max")

    window = cfg.get("window")
    if window:
        for key in ("days", "start", "end"):
            if key not in window:
                raise ConfigError(f"Missing setting '{key}' in [window] of {path}")
        unknown = [d for d in window["days"] if d not in DAYS]
        if unknown:
            raise ConfigError(f"[window] days: {unknown} not understood; use {DAYS}")
        if _minutes(window["end"]) <= _minutes(window["start"]):
            raise ConfigError("[window]: end must be later than start")

    for name, limit in cfg.get("limits", {}).items():
        if name not in channels:
            raise ConfigError(f"[limits.{name}]: '{name}' is not a channel in [input.channels]")
        if "value" not in limit:
            raise ConfigError(f"Missing setting 'value' in [limits.{name}]")
    return cfg
