from pathlib import Path
import pandas as pd

mod7_dir = Path(__file__).resolve().parent.parent
baseline_file = mod7_dir / "derived" / "pipy_normal_baseline.csv"
summary_file = mod7_dir / "derived" / "pipy_baseline_summary.csv"

df = pd.read_csv(baseline_file)
df["runtime_time"] = pd.to_datetime(df["runtime_time"])

sensors = [
    "temp1_c",
    "temp2_c",
    "pressure_hpa",
    "humidity_percent"
]

# Core baseline statistics
summary = df[sensors].agg(
    ["min", "max", "mean", "median", "std"]
).T

summary.to_csv(summary_file)

# TEMP1 vs TEMP2 relationship
temp_delta = df["temp1_c"] - df["temp2_c"]

print("=== NORMAL BASELINE SUMMARY ===")
print(summary.round(3).to_string())

print("\n=== TEMP1 vs TEMP2 ===")
print("Correlation:", round(df["temp1_c"].corr(df["temp2_c"]), 4))
print("Mean delta (TEMP1-TEMP2):", round(temp_delta.mean(), 3), "C")
print("Median delta:", round(temp_delta.median(), 3), "C")
print("Delta std:", round(temp_delta.std(), 3), "C")
print("Min delta:", round(temp_delta.min(), 3), "C")
print("Max delta:", round(temp_delta.max(), 3), "C")

print("\nSUMMARY FILE:", summary_file)
print("PASS: Normal deployment baseline characterized.")
