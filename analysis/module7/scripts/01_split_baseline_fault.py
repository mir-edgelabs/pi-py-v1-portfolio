from pathlib import Path
import hashlib
import pandas as pd

# MOD 7 working directory
mod7_dir = Path(__file__).resolve().parent.parent

# Immutable raw source
raw_file = (
    mod7_dir.parent.parent
    / "Pipy_Telemetrydata"
    / "Pipy_9days_deployed_data_preMOD7"
    / "pipy_deployment_hardware_data.csv"
)

derived_dir = mod7_dir / "derived"

EXPECTED_SHA256 = "80F48EF9DF54DD1A591DB8FB870CBAB8007C88AF6597F6C2AF862AC73B8E4699"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


# Verify source identity before processing
actual_hash = sha256_file(raw_file)

if actual_hash != EXPECTED_SHA256:
    raise RuntimeError("RAW DATASET HASH MISMATCH — processing stopped.")

# Read raw dataset
df = pd.read_csv(raw_file, low_memory=False)
df["runtime_time"] = pd.to_datetime(df["runtime_time"])

# Reproducible segmentation
baseline = df[df["active_fault"].isna()].copy()
fault = df[df["active_fault"].notna()].copy()

# Expected DCE-qualified counts
assert len(df) == 310210
assert len(baseline) == 310157
assert len(fault) == 53
assert (fault["state"] == "FAULT").all()

# Write derived outputs only
baseline_file = derived_dir / "pipy_normal_baseline.csv"
fault_file = derived_dir / "pipy_commissioning_fault.csv"

baseline.to_csv(baseline_file, index=False)
fault.to_csv(fault_file, index=False)

print("SOURCE SHA256:", actual_hash)
print("RAW ROWS:", len(df))
print("BASELINE ROWS:", len(baseline))
print("FAULT ROWS:", len(fault))
print("BASELINE RANGE:", baseline["runtime_time"].min(), "->", baseline["runtime_time"].max())
print("FAULT RANGE:", fault["runtime_time"].min(), "->", fault["runtime_time"].max())
print("PASS: Derived datasets created without modifying raw source.")