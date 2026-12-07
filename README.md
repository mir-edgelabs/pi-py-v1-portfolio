# Pi-Py Industrial Edge System

Pi-Py V1 is a completed Raspberry Pi industrial-edge demonstrator covering Modules 1–9. It reads two temperature sensors and environmental telemetry, drives a physical fan, latches faults, and lets an operator inspect and reset the controller from a Streamlit dashboard.

## Architecture

The DS18B20 and BME280 feed a Raspberry Pi runtime that owns the `IDLE`, `COOLING`, and `FAULT` states. The runtime controls the fan through GPIO and a MOSFET, writes local telemetry, and validates dashboard command requests. Local control continues without the dashboard or optional TCP server. The condition engine scores recent behavior after deterministic protection runs. In the final `SHADOW` configuration, early-cooling recommendations are recorded without granting the policy fan authority.

See the [architecture and data-flow diagram](docs/architecture.md), [telemetry schema](docs/telemetry.md), and [validation results](docs/evidence/v1-results.md).

## Hardware, software, and deployment

- Raspberry Pi 5 with Raspberry Pi OS, systemd, Python 3, and `pinctrl`.
- DS18B20 on 1-Wire, BME280 on I²C, and a DC fan switched through a suitable MOSFET circuit and power supply.
- The [pinned Python dependencies](requirements.txt) and the [condition calibration JSON](app/8.8B_Edge_Condition_Calibration.json) alongside the runtime.

Follow the [deployment walkthrough](docs/deployment.md) to prepare the Pi, configure the two example units, and check startup in `SHADOW`.

## Modules 1–9

| Module | Completed capability | Source or evidence |
|---|---|---|
| 1 | Periodic sensing loop and simulation | [Runtime](app/pipy_runtime.py) |
| 2 | TCP telemetry and heartbeat | [Unified runtime TCP path](app/pipy_runtime.py) |
| 3 | Local state machine and temperature hysteresis | [Control flow](docs/architecture.md) |
| 4 | Sensor faults, persistent latch, and health-gated reset | [Fault and recovery evidence](docs/evidence/v1-results.md#fault-latch-and-recovery) |
| 5 | DS18B20 and BME280 hardware integration | [Hardware flow](docs/architecture.md) |
| 6 | Standalone systemd deployment and dashboard command channel | [Deployment](docs/deployment.md), [normal operation](docs/evidence/v1-results.md#normal-operation) |
| 7 | Time-base validation, baseline analysis, and feature engineering | [Pipeline](analysis/README.md#module-7-data-engineering), [illustrative sample](samples/README.md) |
| 8 | Calibrated statistical condition monitoring on the Pi | [Engine](app/pipy_condition.py), [recorded response](docs/evidence/v1-results.md#condition-intelligence) |
| 9 | Physical fan, bounded policy, and probe-model validation | [Fan and policy](docs/evidence/v1-results.md#physical-fan-and-policy), [twin results](docs/evidence/v1-results.md#digital-twin) |

The unified runtime supersedes [`pipy_client.py`](app/pipy_client.py). The historical TCP client remains available as a reference.

## Software validation and demo

Run the hardware-isolated MOD 9C regression suite from the repository root:

```sh
python -B -m unittest discover -s tests -p test_mod9c.py -v
```

The suite exercises the cooling policy, fault interlocks, and shutdown races using substitutes for hardware and network dependencies. Follow the [five-minute demo and interview walkthrough](docs/demo.md) to present the system using retained evidence.

## V1 scope

The November 27, 2026 closure covers the personal demonstrator. It records physical fan actuation, fault recovery, and a supervised `ACTIVE` pilot followed by restoration to `SHADOW`. The first-order twin models probe temperature under measured conditions. The exploratory trials did not establish a fan-driven cooling advantage. See the [source provenance](docs/source-provenance.md) for the archive selection and deployment verification limits, and the [evidence index](docs/evidence/README.md) for artifact dispositions.
