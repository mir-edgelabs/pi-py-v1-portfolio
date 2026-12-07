# Telemetry and sample data

The runtime samples on a nominal two-second interval. It appends sensor readings to the dashboard CSV and the headered hardware CSV. Status JSON carries the current controller state, condition score, and cooling-policy advice. The command channel has separate request, result, and history files.

| Hardware CSV field | Meaning | In the sample |
|---|---|---|
| `runtime_time` | Runtime-local ISO-format timestamp | Replaced by `elapsed_s`, measured from the start of each segment. |
| `temp1_c` | DS18B20 probe temperature, °C | Yes |
| `temp2_c` | BME280 temperature, °C | Yes |
| `pressure_hpa` | BME280 pressure, hPa | Yes |
| `humidity_percent` | BME280 relative humidity, % | Yes |
| `state` | Runtime state, `IDLE`, `COOLING`, or `FAULT` | Yes |
| `active_fault` | Runtime fault label, blank when none is reported | Yes |
| `cooling_on` | Runtime cooling output state | Yes |
| `tcp_connected` | Optional TCP transport state | Omitted |
| `operating_mode` | Configured runtime communication mode | Omitted |

The dashboard CSV uses the first five fields in the same order. See [deployment](deployment.md) for initialization of its header. The dashboard also calculates simple telemetry alerts. Use the runtime state and fault in status JSON as the authority for control decisions.

The [46-row Module 7 sample](../samples/module7_telemetry.csv) adds a `segment` column to distinguish two independently timed windows. It is smaller than the qualified datasets used for the original feature engineering and calibration. The [Module 7 pipeline](../analysis/README.md#module-7-data-engineering) documents the original inputs and acceptance checks.
