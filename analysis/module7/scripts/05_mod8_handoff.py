from pathlib import Path
import hashlib
import pandas as pd

mod7_dir = Path(__file__).resolve().parent.parent
derived = mod7_dir / "derived"

baseline_file = derived / "pipy_normal_baseline.csv"
fault_file = derived / "pipy_commissioning_fault.csv"
features_file = derived / "pipy_mod8_features.csv"
handoff_file = derived / "MOD7_to_MOD8_HANDOFF.txt"

RAW_SHA256 = "80F48EF9DF54DD1A591DB8FB870CBAB8007C88AF6597F6C2AF862AC73B8E4699"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


baseline = pd.read_csv(baseline_file)
fault = pd.read_csv(fault_file)
features = pd.read_csv(features_file)

baseline["runtime_time"] = pd.to_datetime(baseline["runtime_time"])
fault["runtime_time"] = pd.to_datetime(fault["runtime_time"])

# Final MOD 7 acceptance checks
assert len(baseline) == 310157
assert len(fault) == 53
assert len(features) == 310156
assert baseline["active_fault"].isna().all()
assert (fault["state"] == "FAULT").all()

feature_names = [
    "temp_delta_c",
    "temp1_rate_c_per_min",
    "temp1_mean_60s",
    "temp1_std_60s",
]

assert all(col in features.columns for col in feature_names)
assert features[feature_names].isna().sum().sum() == 0

handoff = f"""
PI-PY MOD 7 -> MOD 8 DATA HANDOFF
=================================

RAW SOURCE
----------
Dataset: pipy_deployment_hardware_data.csv
SHA256: {RAW_SHA256}
Raw source remains immutable.

QUALIFIED NORMAL BASELINE
-------------------------
File: pipy_normal_baseline.csv
Rows: {len(baseline)}
Range: {baseline['runtime_time'].min()} -> {baseline['runtime_time'].max()}

COMMISSIONING / FAULT EVIDENCE
------------------------------
File: pipy_commissioning_fault.csv
Rows: {len(fault)}
Range: {fault['runtime_time'].min()} -> {fault['runtime_time'].max()}
Fault label: SENSOR_OUT_OF_RANGE

MOD 8 FEATURE DATASET
---------------------
File: pipy_mod8_features.csv
Rows: {len(features)}

Engineered features:
- temp_delta_c
- temp1_rate_c_per_min
- temp1_mean_60s
- temp1_std_60s

TIMEBASE QUALIFICATION
----------------------
Median sample interval: 3 seconds
Maximum observed baseline gap: 15 seconds
Gaps >60 seconds: 0

KNOWN DATA HANDLING NOTE
------------------------
The first baseline row is excluded from the MOD 8 feature dataset
because rate-of-change / rolling variability require prior observations.

No interpolation was applied to the isolated 15-second gap.

DERIVED DATASET HASHES
----------------------
Normal baseline:
{sha256(baseline_file)}

Commissioning fault:
{sha256(fault_file)}

MOD 8 features:
{sha256(features_file)}

STATUS
------
MOD 7 V1 data-engineering handoff: PASS
"""

handoff_file.write_text(handoff.strip(), encoding="utf-8")

print(handoff)
print("\nHANDOFF FILE:", handoff_file)
print("\nPASS: MOD 7 handoff package validated and frozen for MOD 8.")