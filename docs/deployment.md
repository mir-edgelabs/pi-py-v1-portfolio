# Raspberry Pi deployment walkthrough

The repository includes [baseline systemd units](../deployment/systemd/) for the runtime and dashboard. The November 2026 records establish scoped V1 operation. They do not independently identify the final installed unit bytes. Treat the units as deployment templates and apply local settings only on the target Pi.

1. **Prepare the Pi and hardware.** Use Raspberry Pi OS with systemd, Python 3 compatible with the pinned packages, and `pinctrl`. Enable 1-Wire and I²C, and check both sensor readings before enabling fan control. Use the GPIO line and BME280 address configured in [the runtime](../app/pipy_runtime.py). Use a MOSFET and fan supply suitable for the load, with a shared ground and an OFF-safe gate state. The block diagram is available in [architecture](architecture.md).
2. **Prepare the application directory.** Copy the runtime, dashboard, actuator, condition engine, cooling policy, and calibration JSON into the target `app/` directory. Confirm the configured base directory in both programs matches the intended layout. Give the service account access to the sensors, GPIO, application directory, and writable `data/`, `logs/`, and `commands/` directories.
3. **Install the Python dependencies.** A Pi virtual environment can install [the requirements](../requirements.txt) with `python -m pip install -r requirements.txt` from the repo root using its activated interpreter. The baseline runtime unit invokes system Python and the baseline dashboard unit invokes a virtual-environment Streamlit executable. In the local copies of the units, point each `ExecStart` at the environment where its dependencies are installed.
4. **Prepare the dashboard CSV.** On a fresh deployment, before starting the runtime, initialize the dashboard CSV with the header below. The runtime appends rows and the dashboard expects a header. Preserve any existing telemetry file. The runtime initializes the separate hardware CSV itself.

   ```text
   runtime_time,temp1_c,temp2_c,pressure_hpa,humidity_percent
   ```

   The file is `data/pipy_deployment_data.csv` relative to the configured base directory. See the [telemetry schema](telemetry.md).

5. **Configure and enable the services.** Review `User`, `WorkingDirectory`, and `ExecStart` in both local unit files. Scope the dashboard bind and network access to trusted operators before starting it. Leave `PIPY_9C_POLICY_MODE` unset or explicitly `SHADOW`. Leave the optional `PIPY_CENTRAL_SERVER_HOST` unset unless a central server is part of the deployment. Install the two locally configured unit files in the systemd unit directory, then run:

   ```sh
   sudo systemctl daemon-reload
   sudo systemctl enable --now pipy.service pipy-dashboard.service
   systemctl status pipy.service pipy-dashboard.service
   ```

6. **Check an ordinary startup.** Confirm both services are active, the status timestamp advances, and both sensor temperatures, pressure, and humidity appear. Check that runtime state agrees with the current readings and fault status, and that the cooling policy reports `SHADOW` in runtime status. A cool and healthy bench should report `IDLE` with the fan off. The dashboard's communication check can verify the command round trip without requesting fan action. Review service logs locally if a startup check fails.
