# Sensor data quality report: Example office (synthetic data)

Period: 2026-03-02 to 2026-03-13 (10 days in scope).

## Readings

| What | Count |
|---|---|
| Readings in the input file | 1986 |
| Readings removed (warm-up, duplicates) | 4 |
| Values blanked (not plausible, not a number) | 2 |
| Values flagged as anomalies (kept) | 6 |
| Typical time between readings | 10.0 min |

## Channels

| Channel | Valid days | Mean of daily means | Lowest / highest daily mean | Mean coverage | Limit | Days over the limit |
|---|---|---|---|---|---|---|
| PM2.5 | 9 | 13.0 µg/m³ | 12.6 / 13.4 | 94.7% | 15 µg/m³ (WHO Air Quality Guidelines 2021, 24-hour) | 0 |
| PM10 | 9 | 20.9 µg/m³ | 20.2 / 21.5 | 94.8% | 45 µg/m³ (WHO Air Quality Guidelines 2021, 24-hour) | 0 |
| CO₂ | 9 | 652.0 ppm | 650.0 / 655.1 | 94.8% | none | n/a |
| Temperature | 9 | 22.0 °C | 22.0 / 22.1 | 94.8% | none | n/a |
| Relative humidity | 9 | 44.9 % | 44.3 / 45.4 | 94.8% | none | n/a |

Daily means are reported only for days that meet the coverage rule. Values filled by interpolation do not count towards coverage. Every removed, blanked or flagged reading is listed in exclusion_log.csv.

## Provenance

- input sha256: d4399a587a3649f86b0e84ec5c1644bd8ba56472333c4c99663318d5d3e659ce
- config sha256: 8e45e834ec8d404789f49bb6cea827641ac867c720132fd358eb537f62f81b60
- sensorqc version: 0.2.0
