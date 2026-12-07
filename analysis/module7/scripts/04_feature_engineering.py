from pathlib import Path
import pandas as pd

mod7_dir = Path(__file__).resolve().parent.parent
baseline_file = mod7_dir / "derived" / "pipy_normal_baseline.csv"
output_file = mod7_dir / "derived" / "pipy_mod8_features.csv"

df = pd.read_csv(baseline_file)
df["runtime_time"] = pd.to_datetime(df["runtime_time"])

# Preserve chronological order
df = df.sort_values("runtime_time").reset_index(drop=True)

# 1. Sensor agreement
df["temp_delta_c"] = df["temp1_c"] - df["temp2_c"]

# 2. Actual elapsed time between samples
dt_seconds = df["runtime_time"].diff().dt.total_seconds()

# Temperature rate of change using real timestamp spacing
df["temp1_rate_c_per_min"] = (
    df["temp1_c"].diff() / dt_seconds * 60
)

# 3–4. Time-based 60-second rolling behavior
rolling_source = df.set_index("runtime_time")

df["temp1_mean_60s"] = (
    rolling_source["temp1_c"]
    .rolling("60s", min_periods=1)
    .mean()
    .to_numpy()
)

df["temp1_std_60s"] = (
    rolling_source["temp1_c"]
    .rolling("60s", min_periods=2)
    .std()
    .to_numpy()
)

# First row has no previous observation, so rate/std cannot be calculated.
# Remove only that row rather than inventing values.
features = df.iloc[1:].copy()

feature_cols = [
    "temp_delta_c",
    "temp1_rate_c_per_min",
    "temp1_mean_60s",
    "temp1_std_60s"
]

assert features[feature_cols].isna().sum().sum() == 0

features.to_csv(output_file, index=False)

print("INPUT BASELINE ROWS:", len(df))
print("FEATURE ROWS:", len(features))
print("\nENGINEERED FEATURES:")
print(feature_cols)

print("\nFEATURE SUMMARY:")
print(features[feature_cols].describe().round(4).to_string())

print("\nMISSING FEATURE VALUES:")
print(features[feature_cols].isna().sum().to_string())

print("\nOUTPUT:", output_file)
print("PASS: MOD 8 feature dataset created.")