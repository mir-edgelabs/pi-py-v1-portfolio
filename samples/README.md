# Illustrative Module 7 telemetry

[`module7_telemetry.csv`](module7_telemetry.csv) contains 30 consecutive normal readings and 16 consecutive commissioning-fault readings from the beginning of their respective archived Module 7 datasets. These are separate segments. Each starts at elapsed time zero and keeps the original spacing between readings.

Temperatures are in degrees Celsius, pressure is in hectopascals, and humidity is in percent. The CSV retains the observed state, fault label, and cooling flag. Absolute timestamps, connectivity, and operating-mode fields were removed.

This 46-row sample illustrates the telemetry and state fields. The original data-engineering and calibration workflows used substantially larger records. The excerpt is intended for inspection and portfolio illustration.
