import json
import os
from datetime import datetime
from pathlib import Path

import streamlit as st
import pandas as pd
from streamlit_autorefresh import st_autorefresh

st.set_page_config(
    page_title="Pi-Py Dashboard",
    layout="wide"
)

st.title("Pi-Py Industrial Telemetry Dashboard")
st.caption(
    "Autonomous edge control, live telemetry, fault intelligence, "
    "remote command execution, and optional centralized TCP monitoring"
)

# -------------------------------------------------
# MOD 6.5 REMOTE COMMAND & CONTROL PATHS
# -------------------------------------------------

BASE_DIR = Path("/home/pi/pipy_deployment")
DATA_DIR = BASE_DIR / "data"
COMMAND_DIR = BASE_DIR / "commands"

TELEMETRY_FILE = DATA_DIR / "pipy_deployment_data.csv"

RUNTIME_STATUS_FILE = DATA_DIR / "runtime_status.json"
COMMAND_REQUEST_FILE = COMMAND_DIR / "command_request.txt"
COMMAND_STATUS_FILE = COMMAND_DIR / "command_status.json"
COMMAND_HISTORY_FILE = COMMAND_DIR / "command_history.log"


def read_json_file(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as input_file:
            payload = json.load(input_file)
        return payload if isinstance(payload, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def write_command(command: str) -> tuple[bool, str]:
    try:
        COMMAND_DIR.mkdir(parents=True, exist_ok=True)

        existing_command = ""
        if COMMAND_REQUEST_FILE.exists():
            existing_command = COMMAND_REQUEST_FILE.read_text(
                encoding="utf-8"
            ).strip()

        if existing_command:
            return (
                False,
                f"Command channel busy with: {existing_command}",
            )

        temporary_file = COMMAND_REQUEST_FILE.with_suffix(".tmp")
        temporary_file.write_text(
            command.strip().upper(),
            encoding="utf-8",
        )
        os.replace(temporary_file, COMMAND_REQUEST_FILE)

        return True, f"Command submitted: {command.strip().upper()}"

    except OSError as error:
        return False, f"Could not submit command: {error}"


def load_command_history(max_lines: int = 25) -> list[str]:
    try:
        lines = COMMAND_HISTORY_FILE.read_text(
            encoding="utf-8"
        ).splitlines()
        return lines[-max_lines:]
    except (FileNotFoundError, OSError):
        return []


def runtime_status_age_seconds(runtime_status: dict):
    timestamp = runtime_status.get("timestamp")
    if not timestamp:
        return None

    try:
        status_time = datetime.fromisoformat(timestamp)
        return max(
            0.0,
            (datetime.now() - status_time).total_seconds(),
        )
    except (TypeError, ValueError):
        return None

# Refresh every 1 seconds
st_autorefresh(interval=1000, key="datarefresh")

# -------------------------------------------------
# MOD 6.5 RUNTIME STATUS + INDUSTRIAL HMI CONTROLS
# -------------------------------------------------

runtime_status = read_json_file(RUNTIME_STATUS_FILE)
command_status = read_json_file(COMMAND_STATUS_FILE)

runtime_age = runtime_status_age_seconds(runtime_status)
runtime_online = bool(runtime_status.get("runtime_online"))

if runtime_age is None or runtime_age > 8:
    runtime_online = False

runtime_state = runtime_status.get("state", "UNKNOWN")
runtime_fault = runtime_status.get("active_fault")
runtime_cooling = bool(runtime_status.get("cooling_on"))
runtime_mode = runtime_status.get("operating_mode", "UNKNOWN")
tcp_enabled = bool(runtime_status.get("tcp_enabled"))
tcp_connected = bool(runtime_status.get("tcp_connected"))
central_server = runtime_status.get("central_server", "Not reported")
simulations = runtime_status.get("simulations", {})

if runtime_online:
    st.success(
        f"RUNTIME ONLINE — MODE: {runtime_mode} — STATE: {runtime_state}"
    )
else:
    st.error(
        "RUNTIME OFFLINE OR STATUS STALE — verify pipy.service"
    )

if runtime_fault:
    st.error(f"ACTIVE RUNTIME FAULT: {runtime_fault}")
elif runtime_state == "COOLING":
    st.info("CONTROL STATE: COOLING")
elif runtime_state == "IDLE":
    st.success("CONTROL STATE: IDLE / HEALTHY")
else:
    st.warning(f"CONTROL STATE: {runtime_state}")

st.subheader("System Overview")

overview_col1, overview_col2, overview_col3, overview_col4, overview_col5 = (
    st.columns(5)
)

overview_col1.metric(
    "Runtime",
    "ONLINE" if runtime_online else "OFFLINE",
)
overview_col2.metric("Control State", runtime_state)
overview_col3.metric(
    "Cooling Output",
    "ON" if runtime_cooling else "OFF",
)
overview_col4.metric(
    "TCP Link",
    "CONNECTED" if tcp_connected else "LOCAL / DISCONNECTED",
)
overview_col5.metric("Operating Mode", runtime_mode)

if tcp_enabled:
    st.caption(
        f"Central server: {central_server} | "
        f"TCP monitoring: "
        f"{'connected' if tcp_connected else 'temporarily unavailable'}"
    )
else:
    st.caption("TCP monitoring is disabled in LOCAL mode.")

st.divider()
st.subheader("Remote Command & Control")
st.caption(
    "Commands are executed by pipy_runtime.py. "
    "The runtime remains authoritative for safety."
)

diagnostic_tab, control_tab, simulation_tab, history_tab = st.tabs(
    [
        "Diagnostics",
        "Runtime Control",
        "Fault Injection",
        "Command History",
    ]
)

with diagnostic_tab:
    diagnostic_col1, diagnostic_col2, diagnostic_col3 = st.columns(3)

    with diagnostic_col1:
        if st.button(
            "Test Communication",
            use_container_width=True,
            disabled=not runtime_online,
        ):
            success, message = write_command("PING")
            if success:
                st.success(message)
            else:
                st.warning(message)

    with diagnostic_col2:
        if st.button(
            "Reconnect Central Server",
            use_container_width=True,
            disabled=not runtime_online or not tcp_enabled,
        ):
            success, message = write_command("RECONNECT_SERVER")
            if success:
                st.success(message)
            else:
                st.warning(message)

    with diagnostic_col3:
        if st.button(
            "Refresh Dashboard",
            use_container_width=True,
        ):
            st.rerun()

with control_tab:
    st.warning(
        "Clear Fault is accepted only after the physical or simulated "
        "fault source has been removed."
    )

    control_col1, control_col2 = st.columns(2)

    with control_col1:
        if st.button(
            "Clear Fault / Operator Reset",
            use_container_width=True,
            disabled=not runtime_online,
        ):
            success, message = write_command("CLEAR_FAULT")
            if success:
                st.info(message)
            else:
                st.warning(message)

    with control_col2:
        restart_confirmed = st.checkbox(
            "I understand the runtime will briefly stop",
            key="restart_runtime_confirmation",
        )

        if st.button(
            "Restart Runtime",
            use_container_width=True,
            disabled=not runtime_online or not restart_confirmed,
        ):
            success, message = write_command("RESTART_RUNTIME")
            if success:
                st.warning(
                    message
                    + ". systemd must use Restart=always "
                    "or Restart=on-failure."
                )
            else:
                st.warning(message)

with simulation_tab:
    st.warning(
        "Engineering test controls intentionally modify sensor behavior. "
        "Disable the simulation before clearing the fault."
    )

    sim_bad_temp1 = bool(simulations.get("bad_temp1"))
    sim_stuck_temp2 = bool(simulations.get("stuck_temp2"))
    sim_heartbeat_drop = bool(simulations.get("heartbeat_drop"))

    sim_status_col1, sim_status_col2, sim_status_col3 = st.columns(3)
    sim_status_col1.metric(
        "TEMP1 Out-of-Range",
        "ENABLED" if sim_bad_temp1 else "DISABLED",
    )
    sim_status_col2.metric(
        "TEMP2 Stuck",
        "ENABLED" if sim_stuck_temp2 else "DISABLED",
    )
    sim_status_col3.metric(
        "TCP Heartbeat Drop",
        "ENABLED" if sim_heartbeat_drop else "DISABLED",
    )

    sim_col1, sim_col2, sim_col3 = st.columns(3)

    with sim_col1:
        command = (
            "DISABLE_SIM_BAD_TEMP1"
            if sim_bad_temp1
            else "ENABLE_SIM_BAD_TEMP1"
        )
        label = (
            "Disable TEMP1 Fault"
            if sim_bad_temp1
            else "Enable TEMP1 Out-of-Range"
        )
        if st.button(
            label,
            use_container_width=True,
            disabled=not runtime_online,
        ):
            success, message = write_command(command)
            if success:
                st.info(message)
            else:
                st.warning(message)

    with sim_col2:
        command = (
            "DISABLE_SIM_STUCK_TEMP2"
            if sim_stuck_temp2
            else "ENABLE_SIM_STUCK_TEMP2"
        )
        label = (
            "Disable TEMP2 Stuck"
            if sim_stuck_temp2
            else "Enable TEMP2 Stuck"
        )
        if st.button(
            label,
            use_container_width=True,
            disabled=not runtime_online,
        ):
            success, message = write_command(command)
            if success:
                st.info(message)
            else:
                st.warning(message)

    with sim_col3:
        command = (
            "DISABLE_SIM_HEARTBEAT_DROP"
            if sim_heartbeat_drop
            else "ENABLE_SIM_HEARTBEAT_DROP"
        )
        label = (
            "Restore TCP Heartbeat"
            if sim_heartbeat_drop
            else "Drop TCP Heartbeat"
        )
        if st.button(
            label,
            use_container_width=True,
            disabled=not runtime_online or not tcp_enabled,
        ):
            success, message = write_command(command)
            if success:
                st.info(message)
            else:
                st.warning(message)

    if st.button(
        "Disable All Simulations",
        use_container_width=True,
        disabled=not runtime_online,
    ):
        success, message = write_command("DISABLE_ALL_SIMULATIONS")
        if success:
            st.success(message)
        else:
            st.warning(message)

with history_tab:
    if command_status:
        result = command_status.get("result", "UNKNOWN")
        command = command_status.get("command", "UNKNOWN")
        message = command_status.get("message", "")
        timestamp = command_status.get("timestamp", "")

        if result == "SUCCESS":
            st.success(f"Last command: {command} — {result}")
        else:
            st.warning(f"Last command: {command} — {result}")

        st.write(f"**Execution time:** {timestamp}")
        st.write(f"**Runtime response:** {message}")
    else:
        st.info("No command execution result is available yet.")

    history_lines = load_command_history()
    if history_lines:
        history_records = []

        for line in reversed(history_lines):
            parts = [part.strip() for part in line.split("|", 3)]

            while len(parts) < 4:
                parts.append("")

            history_records.append(
                {
                    "Timestamp": parts[0],
                    "Command": parts[1],
                    "Result": parts[2],
                    "Message": parts[3],
                }
            )

        st.dataframe(
            pd.DataFrame(history_records),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("Command history is currently empty.")

st.divider()
st.subheader("Live Telemetry & Anomaly Intelligence")

# -------------------------------------------------
# SYSTEM THRESHOLDS
# -------------------------------------------------

COOL_ON_TEMP = 28.0
TEMP_HIGH_WARNING = 32.0
PRESS_LOW = 900.0
PRESS_HIGH = 1100.0

# -------------------------------------------------
# MOD 8 ANOMALY THRESHOLDS
# -------------------------------------------------

TEMP_JUMP_LIMIT = 5.0
PRESS_JUMP_LIMIT = 100.0
ANOMALY_WINDOW_ROWS = 5

# Real sensors can remain stable for a long time.
# Use a longer window and only detect an exactly frozen value.
STUCK_WINDOW_ROWS = 20
STUCK_CHANGE_LIMIT = 0.001


try:
    # -------------------------------------------------
    # LOAD CSV SAFELY
    # -------------------------------------------------

    # Some older rows may contain five fields because humidity
    # was previously written into telemetry_log.csv.
    # The dashboard only reads the first four required fields.
    df = pd.read_csv(
        TELEMETRY_FILE,
        header=0,
        names=["Time", "TEMP1", "TEMP2", "PRESS", "HUMIDITY"],
        usecols=[0, 1, 2, 3, 4],
        on_bad_lines="skip"
    )

    # Keep only the latest 50 readings
    df = df.tail(50).copy()

    # Convert sensor columns to numeric values
    df["TEMP1"] = pd.to_numeric(
        df["TEMP1"],
        errors="coerce"
    )

    df["TEMP2"] = pd.to_numeric(
        df["TEMP2"],
        errors="coerce"
    )

    df["PRESS"] = pd.to_numeric(
        df["PRESS"],
        errors="coerce"
    )

    # Remove invalid or incomplete rows
    df = df.dropna(
        subset=["Time", "TEMP1", "TEMP2", "PRESS"]
    )

    if df.empty:
        st.warning("Waiting for valid telemetry data...")
        st.stop()

    # -------------------------------------------------
    # LATEST VALUES
    # -------------------------------------------------

    latest_time = df["Time"].iloc[-1]
    latest_temp1 = df["TEMP1"].iloc[-1]
    latest_temp2 = df["TEMP2"].iloc[-1]
    latest_press = df["PRESS"].iloc[-1]

    max_temp = max(
        latest_temp1,
        latest_temp2
    )

    # -------------------------------------------------
    # SYSTEM STATE
    # -------------------------------------------------

    if (
        max_temp >= TEMP_HIGH_WARNING
        or latest_press < PRESS_LOW
        or latest_press > PRESS_HIGH
    ):
        system_status = "FAULT"

    elif max_temp > COOL_ON_TEMP:
        system_status = "COOLING"

    else:
        system_status = "NORMAL"

    # -------------------------------------------------
    # ANOMALY DETECTION
    # -------------------------------------------------

    anomaly_reasons = []

    recent_df = df.tail(
        ANOMALY_WINDOW_ROWS
    )

    temp1_jump = (
        recent_df["TEMP1"]
        .diff()
        .abs()
        .max()
    )

    temp2_jump = (
        recent_df["TEMP2"]
        .diff()
        .abs()
        .max()
    )

    press_jump = (
        recent_df["PRESS"]
        .diff()
        .abs()
        .max()
    )

    if (
        pd.notna(temp1_jump)
        and temp1_jump > TEMP_JUMP_LIMIT
    ):
        anomaly_reasons.append(
            "TEMP1 sudden jump in recent window"
        )

    if (
        pd.notna(temp2_jump)
        and temp2_jump > TEMP_JUMP_LIMIT
    ):
        anomaly_reasons.append(
            "TEMP2 sudden jump in recent window"
        )

    if (
        pd.notna(press_jump)
        and press_jump > PRESS_JUMP_LIMIT
    ):
        anomaly_reasons.append(
            "Pressure sudden jump in recent window"
        )

    # -------------------------------------------------
    # HARDWARE-SAFE STUCK SENSOR DETECTION
    # -------------------------------------------------

    stuck_df = df.tail(
        STUCK_WINDOW_ROWS
    )

    if len(stuck_df) >= STUCK_WINDOW_ROWS:
        temp1_range = (
            stuck_df["TEMP1"].max()
            - stuck_df["TEMP1"].min()
        )

        temp2_range = (
            stuck_df["TEMP2"].max()
            - stuck_df["TEMP2"].min()
        )

        # Only detect an almost perfectly frozen temperature.
        # Pressure is excluded because stable indoor pressure
        # is normal and should not trigger a stuck fault.
        if temp1_range < STUCK_CHANGE_LIMIT:
            anomaly_reasons.append(
                "TEMP1 stuck / no variation"
            )

        if temp2_range < STUCK_CHANGE_LIMIT:
            anomaly_reasons.append(
                "TEMP2 stuck / no variation"
            )

    anomaly_status = (
        "ANOMALY"
        if anomaly_reasons
        else "NORMAL"
    )

    # -------------------------------------------------
    # STATUS BANNERS
    # -------------------------------------------------

    if system_status == "NORMAL":
        st.success(
            "TELEMETRY HEALTH : NORMAL"
        )

    elif system_status == "COOLING":
        st.info(
            "TELEMETRY HEALTH : ELEVATED TEMPRATURE "
        )

    else:
        st.error(
            "TELEMETRY HEALTH : WARNING CONDITION"
        )

    if anomaly_status == "NORMAL":
        st.success(
            "ANOMALY STATUS: NORMAL"
        )

    else:
        st.error(
            "ANOMALY DETECTED"
        )

        for reason in anomaly_reasons:
            st.write(f"- {reason}")

    # -------------------------------------------------
    # METRICS
    # -------------------------------------------------

    col1, col2, col3, col4, col5 = st.columns(5)

    col1.metric(
        "Latest TEMP1",
        f"{latest_temp1:.2f} °C"
    )

    col2.metric(
        "Latest TEMP2",
        f"{latest_temp2:.2f} °C"
    )

    col3.metric(
        "Latest PRESS",
        f"{latest_press:.2f} hPa"
    )

    col4.metric(
        "System State",
        system_status
    )

    col5.metric(
        "Anomaly State",
        anomaly_status
    )

    st.write(
        f"Last Update: {latest_time}"
    )

    # -------------------------------------------------
    # WARNINGS
    # -------------------------------------------------

    if max_temp >= TEMP_HIGH_WARNING:
        st.warning(
            f"Temperature warning: "
            f"TEMP_MAX = {max_temp:.2f} °C"
        )

    if (
        latest_press < PRESS_LOW
        or latest_press > PRESS_HIGH
    ):
        st.warning(
            f"Pressure warning: "
            f"PRESS = {latest_press:.2f} hPa"
        )

    # -------------------------------------------------
    # CHARTS
    # -------------------------------------------------

    chart_df = df.copy()

    chart_df["Time"] = pd.to_datetime(
	chart_df["Time"],
        format="%Y-%m-%dT%H:%M:%S", 
        
        errors="coerce"
    )

    chart_df = chart_df.dropna(
        subset=["Time"]
    )

    chart_df = chart_df.set_index(
        "Time"
    )

    st.subheader(
        "Temperature Trends"
    )

    st.line_chart(
        chart_df[["TEMP1", "TEMP2"]]
    )

    st.subheader(
        "Pressure Trend"
    )

    st.line_chart(
        chart_df["PRESS"]
    )

    st.subheader(
        "Latest Telemetry Data"
    )

    st.dataframe(
        df,
        use_container_width=True
    )

except FileNotFoundError:
    st.warning(
        "Waiting for telemetry_log.csv..."
    )

except pd.errors.EmptyDataError:
    st.warning(
        "telemetry_log.csv is currently empty."
    )

except Exception as error:
    st.error(
        "Dashboard could not load the telemetry data."
    )
    st.exception(error)
