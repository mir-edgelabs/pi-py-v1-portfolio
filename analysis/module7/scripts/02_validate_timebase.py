from pathlib import Path
import pandas as pd

mod7_dir = Path(__file__).resolve().parent.parent
baseline_file = mod7_dir / "derived" / "pipy_normal_baseline.csv"

df = pd.read_csv(baseline_file)
df["runtime_time"] = pd.to_datetime(df["runtime_time"])

intervals = df["runtime_time"].diff().dt.total_seconds().dropna()

print("ROWS:", len(df))
print("TIME ORDERED:", df["runtime_time"].is_monotonic_increasing)
print("DUPLICATE TIMESTAMPS:", df["runtime_time"].duplicated().sum())
print("MEDIAN INTERVAL (sec):", intervals.median())
print("MAX INTERVAL (sec):", intervals.max())
print("INTERVALS > 10 sec:", (intervals > 10).sum())
print("INTERVALS > 60 sec:", (intervals > 60).sum())

print("\nLARGEST INTERVALS:")
print(intervals.nlargest(5).to_string())