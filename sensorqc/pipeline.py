"""One full run: read, check, summarise and write traceable outputs."""
from __future__ import annotations

import hashlib
import json
import os

from . import __version__
from .config import load_config
from .daily import daily_table
from .facts import build_facts
from .qc import (ExclusionLog, check_range, drop_warmup, flag_anomalies, median_step_minutes,
                 read_csv, to_grid)
from .report import write_llm_brief, write_markdown


def _sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def run(csv_path: str, config_path: str, out_dir: str, sensor: str | None = None) -> dict:
    """Run the whole pipeline and write six files to out_dir:
    exclusion_log.csv, cleaned_grid.csv, daily.csv, facts.json, report.md,
    llm_brief.md. Returns the fact sheet."""
    cfg = load_config(config_path)
    inp, qc = cfg["input"], cfg["qc"]
    channels = list(inp["channels"].values())

    log = ExclusionLog()
    columns = {"timestamp": inp["timestamp"], "reading_id": inp.get("reading_id"),
               "sensor_id": inp.get("sensor_id"), "channels": inp["channels"]}
    df = read_csv(csv_path, columns, inp["timestamp_format"], log, sensor=sensor)
    skipped = int(log.to_frame()["reason"].isin(["duplicate reading", "invalid timestamp"]).sum())
    readings_in = len(df) + skipped

    warnings = []
    step = median_step_minutes(df)
    interval = inp["interval_minutes"]
    if step is not None and abs(step - interval) > 0.10 * interval:
        warnings.append(f"The readings arrive about every {step:.1f} min, but the settings say "
                        f"{interval} min. Coverage and gap filling use {interval} min; "
                        "set interval_minutes to the real step.")

    df = drop_warmup(df, qc["warmup_gap_minutes"], log)
    ranges = {c: (r["min"], r["max"]) for c, r in qc.get("range", {}).items()}
    df = check_range(df, ranges, log)
    df = flag_anomalies(df, qc.get("anomaly_channels", channels), qc["anomaly_window_minutes"],
                        qc["anomaly_threshold"], log, qc.get("anomaly_min_scale"))
    grid = to_grid(df, channels, inp["interval_minutes"], qc["max_gap_minutes"])
    daily = daily_table(grid, channels, inp["interval_minutes"], qc["min_coverage_pct"],
                        window=cfg.get("window"), limits=cfg.get("limits"))

    meta = {c: cfg.get("channels", {}).get(c, {"label": c}) for c in channels}
    provenance = {"input_sha256": _sha256(csv_path),
                  "config_sha256": _sha256(config_path),
                  "sensorqc_version": __version__}
    facts = build_facts(cfg["project"]["name"], daily, log, meta, cfg.get("limits", {}),
                        readings_in, provenance, step, warnings)

    os.makedirs(out_dir, exist_ok=True)
    log.to_frame().to_csv(os.path.join(out_dir, "exclusion_log.csv"), index=False)
    grid.to_csv(os.path.join(out_dir, "cleaned_grid.csv"))
    daily.to_csv(os.path.join(out_dir, "daily.csv"))
    with open(os.path.join(out_dir, "facts.json"), "w", encoding="utf-8") as f:
        json.dump(facts, f, indent=2, ensure_ascii=False)
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(write_markdown(facts))
    with open(os.path.join(out_dir, "llm_brief.md"), "w", encoding="utf-8") as f:
        f.write(write_llm_brief(facts))
    return facts
