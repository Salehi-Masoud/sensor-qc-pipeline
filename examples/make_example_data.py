"""Create a synthetic indoor-air dataset with typical data problems.

All values are invented (fixed random seed). Two weeks at 10-minute steps,
with a duplicate reading, a non-numeric value, an impossible value, a spike,
a short gap, a long outage and a restart.

    python examples/make_example_data.py
"""
import os

import numpy as np
import pandas as pd

rng = np.random.default_rng(42)
times = pd.date_range("2026-03-02 00:00", "2026-03-15 23:50", freq="10min")
hour = times.hour + times.minute / 60
occupied = (times.dayofweek < 5) & (hour >= 8) & (hour < 18)

co2 = 430 + occupied * (350 * np.sin(np.clip((hour - 8) / 10, 0, 1) * np.pi)) \
    + rng.normal(0, 15, len(times))
pm25 = 6 + 4 * occupied + rng.gamma(2.0, 1.5, len(times))
pm10 = pm25 * 1.6 + rng.normal(0, 1, len(times))
temp = 20 + 2 * occupied + rng.normal(0, 0.3, len(times))
rh = 45 + rng.normal(0, 3, len(times))

df = pd.DataFrame({
    "Time": times.strftime("%Y-%m-%d %H:%M:%S"),
    "Reading ID": [f"R{i:05d}" for i in range(len(times))],
    "PM 2.5": pm25.round(1), "PM 10": pm10.round(1), "CO2": co2.round(0),
    "Temperature": temp.round(1), "Humidity": rh.round(1),
}).astype({"PM 2.5": object})

df.loc[300, "PM 2.5"] = "n/a"                    # not a number
df.loc[500, "PM 2.5"] = 5000.0                   # outside the plausible range
df.loc[700, "CO2"] = df.loc[700, "CO2"] + 900    # spike
df = df.drop(index=[900])                        # short gap (10 minutes)
outage = (times >= "2026-03-10 11:00") & (times < "2026-03-10 16:00")
df = df[~outage[df.index]]                       # long outage: day not valid
df = pd.concat([df, df.iloc[[100]]])             # duplicate reading

here = os.path.dirname(os.path.abspath(__file__))
df.to_csv(os.path.join(here, "indoor_air_example.csv"), index=False)
print(f"Wrote {len(df)} rows to examples/indoor_air_example.csv")
