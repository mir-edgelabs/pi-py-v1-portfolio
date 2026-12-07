# Scoped V1 validation results

This page summarizes archived observations with identifiers and operational details omitted. The [evidence index](README.md) connects the derivatives to their original records. The November 27, 2026 closure covers a personal engineering demonstrator.

## Normal operation

The Module 6.5 healthy dashboard capture shows the runtime online in `IDLE`. The final Module 9G status record independently reports both services active, current telemetry, controller `IDLE`, no active deterministic fault, fan output off, a calibrated condition layer, and policy mode `SHADOW`.

## Physical fan and policy

| Archived check | Observed result |
|---|---|
| Module 9B deterministic hysteresis | Fan ON recorded at 28.25°C and fan OFF at 23.94°C. |
| Module 9C `SHADOW` trial | Eight early-cooling recommendations across 174 samples. The policy issued no actuator action. Deterministic cooling remained available. |
| Module 9C supervised `ACTIVE` pilot | Physical fan starts observed at 27.56°C, 27.94°C, and 26.31°C. The operator restored `SHADOW` afterward. |

The actuator verifies the commanded GPIO output. Independent motor speed or airflow feedback was outside the scoped demonstration.

## Fault latch and recovery

| Archived check | Observed response |
|---|---|
| Simulated out-of-range sensor input during a supervised trial | The deterministic runtime entered `FAULT` and stopped the fan. |
| Reset requested while the source remained active | The runtime rejected the reset. |
| Fault source removed | The controller remained latched in `FAULT`. |
| Healthy readings followed by operator reset | The runtime accepted reset and returned to `IDLE`. |

The reset rejection is documented in Module 8.8I and Module 6.5. Fan shutdown and latch recovery are also covered by the later Module 9B/9F records. The table combines observations across those checkpoints.

## Module 7 data pipeline

The qualified handoff recorded 310,157 normal readings, 53 commissioning-fault readings, and 310,156 feature rows. The [illustrative CSV](../../samples/module7_telemetry.csv) exposes the sensor units and state fields on a relative time base. It serves as a preview of the [pipeline](../../analysis/README.md#module-7-data-engineering).

## Condition intelligence

The Module 8.8H live disturbance record contains 94 `NORMAL`, 90 `WARNING`, and 154 `ANOMALOUS` observations. The condition layer flagged the developing disturbance and returned toward `NORMAL` after it was removed. The archived analysis recorded zero violations of deterministic control authority during warning and anomalous observations. The Module 8.8I simulated fault separately exercised deterministic latching and reset rejection while the condition layer remained observational.

## Digital twin

| Separate probe trial | Holdout observations | Temperature RMSE |
|---|---:|---:|
| Fan off | 13 | 0.07413°C |
| Fan on | 15 | 0.08676°C |

The first-order model was fit on recorded probe trajectories and assessed against separate trials using frozen fit parameters and each trial's measured starting conditions. The result describes this probe and tested conditions. Six exploratory fan-off/on recordings did not establish a cooling-performance advantage. The closure covers neither equipment-scale thermal modeling nor independent safety certification.
