# Brief for a language-model summary

Write a short summary of this sensor data quality run for a non-specialist reader.

- Use only the numbers and dates in the JSON below. Do not compute new ones.
- Say clearly which days were not valid and why that matters.
- Do not judge health effects; compare only with the limits given.

Check the draft before use:

    python -m sensorqc check draft.md facts.json

```json
{
  "project": "Example office (synthetic data)",
  "period": {
    "start": "2026-03-02",
    "end": "2026-03-13"
  },
  "days": 10,
  "readings": {
    "input": 1986,
    "removed": 4,
    "blanked": 2,
    "flagged": 6,
    "median_step_minutes": 10.0
  },
  "warnings": [],
  "channels": {
    "pm25": {
      "label": "PM2.5",
      "unit": "µg/m³",
      "days_valid": 9,
      "mean_of_daily_means": 13.0,
      "min_daily_mean": 12.6,
      "max_daily_mean": 13.4,
      "mean_coverage_pct": 94.7,
      "limit": 15,
      "limit_source": "WHO Air Quality Guidelines 2021, 24-hour",
      "days_over_limit": 0
    },
    "pm10": {
      "label": "PM10",
      "unit": "µg/m³",
      "days_valid": 9,
      "mean_of_daily_means": 20.9,
      "min_daily_mean": 20.2,
      "max_daily_mean": 21.5,
      "mean_coverage_pct": 94.8,
      "limit": 45,
      "limit_source": "WHO Air Quality Guidelines 2021, 24-hour",
      "days_over_limit": 0
    },
    "co2": {
      "label": "CO₂",
      "unit": "ppm",
      "days_valid": 9,
      "mean_of_daily_means": 652.0,
      "min_daily_mean": 650.0,
      "max_daily_mean": 655.1,
      "mean_coverage_pct": 94.8
    },
    "temperature": {
      "label": "Temperature",
      "unit": "°C",
      "days_valid": 9,
      "mean_of_daily_means": 22.0,
      "min_daily_mean": 22.0,
      "max_daily_mean": 22.1,
      "mean_coverage_pct": 94.8
    },
    "humidity": {
      "label": "Relative humidity",
      "unit": "%",
      "days_valid": 9,
      "mean_of_daily_means": 44.9,
      "min_daily_mean": 44.3,
      "max_daily_mean": 45.4,
      "mean_coverage_pct": 94.8
    }
  },
  "provenance": {
    "input_sha256": "d4399a587a3649f86b0e84ec5c1644bd8ba56472333c4c99663318d5d3e659ce",
    "config_sha256": "8e45e834ec8d404789f49bb6cea827641ac867c720132fd358eb537f62f81b60",
    "sensorqc_version": "0.2.0"
  }
}
```
