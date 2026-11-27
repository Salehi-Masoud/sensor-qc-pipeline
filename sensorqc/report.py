"""Markdown report and language-model brief, both built only from facts.json."""
from __future__ import annotations

import json


def _fmt(x, suffix: str = "") -> str:
    return "n/a" if x is None else f"{x}{suffix}"


def write_markdown(facts: dict) -> str:
    p, r = facts["period"], facts["readings"]
    lines = [
        f"# Sensor data quality report: {facts['project']}",
        "",
        f"Period: {p['start']} to {p['end']} ({facts['days']} days in scope).",
        "",
        "## Readings",
        "",
        "| What | Count |",
        "|---|---|",
        f"| Readings in the input file | {r['input']} |",
        f"| Readings removed (warm-up, duplicates) | {r['removed']} |",
        f"| Values blanked (not plausible, not a number) | {r['blanked']} |",
        f"| Values flagged as anomalies (kept) | {r['flagged']} |",
        f"| Typical time between readings | {_fmt(r.get('median_step_minutes'), ' min')} |",
        "",
    ]
    if facts.get("warnings"):
        lines += ["## Warnings", ""] + [f"- {w}" for w in facts["warnings"]] + [""]
    lines += [
        "## Channels",
        "",
        "| Channel | Valid days | Mean of daily means | Lowest / highest daily mean "
        "| Mean coverage | Limit | Days over the limit |",
        "|---|---|---|---|---|---|---|",
    ]
    for info in facts["channels"].values():
        unit = f" {info['unit']}" if info["unit"] else ""
        limit = "none"
        over = "n/a"
        if "limit" in info:
            limit = f"{info['limit']}{unit} ({info['limit_source']})"
            over = str(info["days_over_limit"])
        lines.append(
            f"| {info['label']} | {info['days_valid']} | {_fmt(info['mean_of_daily_means'], unit)} "
            f"| {_fmt(info['min_daily_mean'])} / {_fmt(info['max_daily_mean'])} "
            f"| {_fmt(info['mean_coverage_pct'], '%')} | {limit} | {over} |")
    lines += [
        "",
        "Daily means are reported only for days that meet the coverage rule. "
        "Values filled by interpolation do not count towards coverage. "
        "Every removed, blanked or flagged reading is listed in exclusion_log.csv.",
        "",
        "## Provenance",
        "",
    ]
    for key, value in facts["provenance"].items():
        lines.append(f"- {key.replace('_', ' ')}: {value}")
    return "\n".join(lines) + "\n"


def write_llm_brief(facts: dict) -> str:
    """Instructions for drafting a summary with a language model, followed by
    the fact sheet. The draft must then pass `python -m sensorqc check`."""
    return (
        "# Brief for a language-model summary\n\n"
        "Write a short summary of this sensor data quality run for a "
        "non-specialist reader.\n\n"
        "- Use only the numbers and dates in the JSON below. Do not compute new ones.\n"
        "- Say clearly which days were not valid and why that matters.\n"
        "- Do not judge health effects; compare only with the limits given.\n\n"
        "Check the draft before use:\n\n"
        "    python -m sensorqc check draft.md facts.json\n\n"
        "```json\n" + json.dumps(facts, indent=2, ensure_ascii=False) + "\n```\n"
    )
