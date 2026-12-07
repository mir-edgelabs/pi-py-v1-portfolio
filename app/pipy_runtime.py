#!/usr/bin/env python3
"""
Pi-Py unified edge runtime.

Core design:
- Local sensor acquisition, control, fault intelligence, CSV logging, and
  dashboard-command handling always remain active.
- Optional TCP communication provides centralized monitoring without making
  local machine protection dependent on the network.
- In AUTO mode, the runtime connects when the central server is available and
  continues autonomous operation when it is not.

Recommended deployment path:
    /home/pi/pipy_deployment/app/pipy_runtime.py
"""

import csv
import glob
import json
import os
import socket
import time
import signal
from datetime import datetime
from pathlib import Path
from typing import Optional

import board
import adafruit_bme280.basic as adafruit_bme280

from pipy_condition import ConditionEngine
from pipy_actuator import FanActuator
from pipy_cooling_policy import CoolingDecisionSupervisor


# =============================================================================
# OPERATING MODE AND TCP CONFIGURATION
# =============================================================================

# LOCAL  = no TCP connection attempts
# SERVER = keep retrying the central server while local control continues
# AUTO   = same resilient behavior as SERVER; recommended for deployment
OPERATING_MODE = "AUTO"

CENTRAL_SERVER_HOST = os.getenv("PIPY_CENTRAL_SERVER_HOST", "").strip()
CENTRAL_SERVER_PORT = 5000
TCP_CONNECT_TIMEOUT_SEC = 2.0
TCP_RETRY_INTERVAL_SEC = 5.0
TCP_RECEIVE_TIMEOUT_SEC = 0.01
HEARTBEAT_SEND_INTERVAL_SEC = 2.0


# =============================================================================
# DEPLOYMENT PATHS
# =============================================================================

BASE_DIR = Path("/home/pi/pipy_deployment")
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
COMMAND_DIR = BASE_DIR / "commands"

DASHBOARD_CSV_FILE = DATA_DIR / "pipy_deployment_data.csv"
FULL_CSV_FILE = DATA_DIR / "pipy_deployment_hardware_data.csv"
STATE_HISTORY_FILE = LOG_DIR / "state_history.log"
RUNTIME_LOG_FILE = LOG_DIR / "pipy_runtime.log"

COMMAND_REQUEST_FILE = COMMAND_DIR / "command_request.txt"
COMMAND_HISTORY_FILE = COMMAND_DIR / "command_history.log"
COMMAND_STATUS_FILE = COMMAND_DIR / "command_status.json"
RUNTIME_STATUS_FILE = DATA_DIR / "runtime_status.json"
FAULT_LATCH_FILE = DATA_DIR / "fault_latch.json"

CONDITION_CALIBRATION_FILE = (
    BASE_DIR / "app" / "8.8B_Edge_Condition_Calibration.json"
)


# =============================================================================
# CONTROL AND FAULT SETTINGS
# =============================================================================

SAMPLE_INTERVAL_SEC = 2.0

COOL_ON_TEMP = 28.0
COOL_OFF_TEMP = 24.0

TELEMETRY_STALE_TIMEOUT_SEC = 12.0
AUTO_RECOVERY_STABLE_SEC = 5.0

TEMP2_STUCK_TIMEOUT_SEC = 600.0
TEMP2_STUCK_EPSILON = 0.005

VALID_RANGES = {
    "TEMP1": (-20.0, 80.0),
    "TEMP2": (-20.0, 80.0),
    "PRESS": (800.0, 1200.0),
    "HUMIDITY": (0.0, 100.0),
}

STATE_IDLE = "IDLE"
STATE_COOLING = "COOLING"
STATE_FAULT = "FAULT"

AUTO_RECOVER = False


# =============================================================================
# RUNTIME SIMULATION FLAGS
# =============================================================================

SIM_HEARTBEAT_DROP = False
SIM_BAD_TEMP1 = False
SIM_STUCK_TEMP2 = False


# =============================================================================
# GENERAL HELPERS
# =============================================================================

def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def ensure_directories() -> None:
    for directory in (DATA_DIR, LOG_DIR, COMMAND_DIR):
        directory.mkdir(parents=True, exist_ok=True)

    COMMAND_REQUEST_FILE.touch(exist_ok=True)
    COMMAND_HISTORY_FILE.touch(exist_ok=True)


def append_line(path: Path, message: str) -> None:
    with path.open("a", encoding="utf-8") as output_file:
        output_file.write(message + "\n")


def runtime_log(message: str) -> None:
    line = f"{now_iso()} | {message}"
    print(line, flush=True)
    append_line(RUNTIME_LOG_FILE, line)


def state_log(message: str) -> None:
    line = f"{now_iso()} | {message}"
    append_line(STATE_HISTORY_FILE, line)
    runtime_log(message)


def atomic_write_json(path: Path, payload: dict) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    with temporary_path.open("w", encoding="utf-8") as output_file:
        json.dump(payload, output_file, indent=2)
    os.replace(temporary_path, path)


def create_full_csv_if_needed() -> None:
    if not FULL_CSV_FILE.exists() or FULL_CSV_FILE.stat().st_size == 0:
        with FULL_CSV_FILE.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(
                [
                    "runtime_time",
                    "temp1_c",
                    "temp2_c",
                    "pressure_hpa",
                    "humidity_percent",
                    "state",
                    "active_fault",
                    "cooling_on",
                    "tcp_connected",
                    "operating_mode",
                ]
            )


def save_telemetry(
    timestamp: str,
    temp1,
    temp2,
    pressure,
    humidity,
    state: str,
    active_fault: Optional[str],
    cooling_on: bool,
    tcp_connected: bool,
) -> None:
    # Keep the first five fields compatible with the existing Streamlit
    # dashboard, which reads Time, TEMP1, TEMP2, PRESS, and ignores extras.
    with DASHBOARD_CSV_FILE.open("a", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow([timestamp, temp1, temp2, pressure, humidity])

    with FULL_CSV_FILE.open("a", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(
            [
                timestamp,
                temp1,
                temp2,
                pressure,
                humidity,
                state,
                active_fault or "",
                cooling_on,
                tcp_connected,
                OPERATING_MODE,
            ]
        )


# =============================================================================
# SENSOR ACQUISITION
# =============================================================================

def find_ds18b20_device() -> str:
    device_folders = glob.glob("/sys/bus/w1/devices/28-*")

    if not device_folders:
        raise RuntimeError(
            "DS18B20 not detected. Check wiring and run: "
            "ls /sys/bus/w1/devices/"
        )

    return os.path.join(device_folders[0], "w1_slave")


def read_ds18b20(device_file: str) -> Optional[float]:
    try:
        with open(device_file, "r", encoding="utf-8") as sensor_file:
            lines = sensor_file.readlines()

        if not lines or not lines[0].strip().endswith("YES"):
            return None

        if len(lines) < 2 or "t=" not in lines[1]:
            return None

        temp_string = lines[1].split("t=", 1)[1]
        return float(temp_string) / 1000.0

    except (OSError, ValueError, IndexError):
        return None


# =============================================================================
# OPTIONAL TCP CLIENT
# =============================================================================

class OptionalTcpClient:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.socket: Optional[socket.socket] = None
        self.receive_buffer = ""
        self.last_connect_attempt = 0.0
        self.last_heartbeat_sent = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self.host) and OPERATING_MODE.upper() in {"AUTO", "SERVER"}

    @property
    def connected(self) -> bool:
        return self.socket is not None

    def connect_if_due(self) -> None:
        if not self.enabled or self.connected:
            return

        now = time.monotonic()
        if now - self.last_connect_attempt < TCP_RETRY_INTERVAL_SEC:
            return

        self.last_connect_attempt = now

        candidate = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        candidate.settimeout(TCP_CONNECT_TIMEOUT_SEC)

        try:
            candidate.connect((self.host, self.port))
            candidate.settimeout(TCP_RECEIVE_TIMEOUT_SEC)
            self.socket = candidate
            self.receive_buffer = ""
            runtime_log(
                f"TCP CONNECTED -> {self.host}:{self.port}"
            )
        except OSError as error:
            candidate.close()
            runtime_log(
                f"TCP unavailable; local operation continues ({error})"
            )

    def disconnect(self, reason: str) -> None:
        if self.socket is not None:
            try:
                self.socket.close()
            except OSError:
                pass

        self.socket = None
        self.receive_buffer = ""
        runtime_log(f"TCP DISCONNECTED -> {reason}")

    def send_line(self, message: str) -> bool:
        if self.socket is None:
            return False

        try:
            self.socket.sendall((message + "\n").encode("utf-8"))
            return True
        except OSError as error:
            self.disconnect(str(error))
            return False

    def send_heartbeat_if_due(self) -> None:
        if not self.connected or SIM_HEARTBEAT_DROP:
            return

        now = time.monotonic()
        if now - self.last_heartbeat_sent >= HEARTBEAT_SEND_INTERVAL_SEC:
            if self.send_line("TOOL_ALIVE"):
                self.last_heartbeat_sent = now

    def receive_lines(self) -> list[str]:
        if self.socket is None:
            return []

        received_lines: list[str] = []

        try:
            data = self.socket.recv(4096)

            if not data:
                self.disconnect("central server closed the connection")
                return received_lines

            self.receive_buffer += data.decode(
                "utf-8",
                errors="replace",
            )

        except socket.timeout:
            return received_lines

        except OSError as error:
            self.disconnect(str(error))
            return received_lines

        while "\n" in self.receive_buffer:
            line, self.receive_buffer = self.receive_buffer.split("\n", 1)
            line = line.strip()

            if line:
                received_lines.append(line)

        return received_lines

    def close(self) -> None:
        if self.socket is not None:
            try:
                self.socket.close()
            except OSError:
                pass
        self.socket = None


# =============================================================================
# UNIFIED EDGE CONTROLLER
# =============================================================================

class PiPyRuntime:
    def __init__(self) -> None:
        # MOD 9B: command GPIO17 OFF before initializing sensors or files.
        # If a prior process ended unexpectedly, do not leave the output ON
        # while sensor initialization or condition calibration is attempted.
        self.fan = FanActuator(gpio=17)
        ensure_directories()
        create_full_csv_if_needed()

        self.device_file = find_ds18b20_device()

        self.i2c = board.I2C()
        self.bme280 = adafruit_bme280.Adafruit_BME280_I2C(
            self.i2c,
            address=0x76,
        )

        self.tcp = OptionalTcpClient(
            CENTRAL_SERVER_HOST,
            CENTRAL_SERVER_PORT,
        )

        self.state = STATE_IDLE
        self.cooling_on = False
        self.active_fault: Optional[str] = None
        self.fault_counts: dict[str, int] = {}

        self.healthy_since: Optional[float] = None
        self.last_successful_sample_monotonic = 0.0

        self.temp2_reference_value: Optional[float] = None
        self.temp2_unchanged_since: Optional[float] = None
        self.simulated_stuck_temp2_value: Optional[float] = None

        self.latest_sensors: dict[str, Optional[float]] = {
            "TEMP1": None,
            "TEMP2": None,
            "PRESS": None,
            "HUMIDITY": None,
        }

        self.last_command = ""
        self.last_command_result = ""
        self.stop_requested = False

        # MOD 8.8 condition-intelligence layer.
        #
        # This layer is intentionally non-latching and does NOT
        # control deterministic FAULT or cooling authority.
        self.condition_engine = ConditionEngine(
            CONDITION_CALIBRATION_FILE
        )

        self.latest_condition = {
            "condition_state": "CALIBRATING",
            "calibrated": False,
            "condition_score": None,
        }

        # MOD 9C: shadow-only by default. Active early cooling is a separate
        # onsite validation gate; never enable it through this file transfer.
        mode = os.getenv("PIPY_9C_POLICY_MODE", "SHADOW").strip().upper()
        self.cooling_policy_mode = mode if mode in {"SHADOW", "ACTIVE"} else "SHADOW"
        self.cooling_policy = CoolingDecisionSupervisor()
        self.cooling_policy_last_shadow_ready = False
        self.latest_cooling_advice = {
            "policy_mode": self.cooling_policy_mode,
            "proposed_action": "NONE",
            "trigger_ready": False,
            "reason": "STARTUP",
        }

        self.restore_persistent_fault_latch()

    # -------------------------------------------------------------------------
    # Persistent fault-latch helpers
    # -------------------------------------------------------------------------

    def persist_fault_latch(self, reason: str) -> None:
        payload = {
            "latched": True,
            "active_fault": reason,
            "latched_at": now_iso(),
        }

        temp_file = FAULT_LATCH_FILE.with_suffix(".tmp")

        with temp_file.open("w", encoding="utf-8") as file:
            json.dump(payload, file, indent=2)

        os.replace(temp_file, FAULT_LATCH_FILE)

    def restore_persistent_fault_latch(self) -> None:
        if not FAULT_LATCH_FILE.exists():
            return

        try:
            payload = json.loads(
                FAULT_LATCH_FILE.read_text(encoding="utf-8")
            )
            reason = payload.get("active_fault")

            if not reason:
                raise ValueError("persistent fault reason missing")

        except (OSError, ValueError, json.JSONDecodeError):
            reason = "PERSISTED_FAULT_STATE_INVALID"

        self.active_fault = reason
        self.state = STATE_FAULT

        runtime_log(
            f"PERSISTENT FAULT RESTORED -> {reason}"
        )

    def remove_persistent_fault_latch(self) -> bool:
        try:
            FAULT_LATCH_FILE.unlink(missing_ok=True)
            return True
        except OSError as exc:
            runtime_log(
                f"FAILED TO REMOVE PERSISTENT FAULT LATCH -> {exc}"
            )
            return False

    # -------------------------------------------------------------------------
    # Health and state-machine helpers
    # -------------------------------------------------------------------------

    def transition_to(self, new_state: str, reason: str) -> None:
        if new_state == self.state:
            return

        previous_state = self.state
        self.state = new_state

        state_log(
            f"STATE {previous_state} -> {new_state} | {reason}"
        )

    def set_cooling(self, enabled: bool, source: str) -> bool:
        # MOD 9B: Deterministic safety authorizes physical cooling.
        if enabled:
            faults = self.current_faults()
            if (
                self.state == STATE_FAULT
                or self.active_fault is not None
                or faults
            ):
                runtime_log(
                    f"COOLING ON REJECTED | source={source} "
                    f"| faults={sorted(faults)} "
                    f"| active_fault={self.active_fault}"
                )
                return False

        unchanged = (enabled == self.cooling_on)

        # MOD 9B: Command hardware before updating software state.
        try:
            self.fan.set_enabled(enabled)

        except Exception as exc:
            runtime_log(
                f"ACTUATOR COMMAND FAILED | source={source} "
                f"| requested={enabled} | error={exc}"
            )

            # Best-effort recovery: command GPIO17 LOW.
            try:
                self.fan.shutdown()
                runtime_log(
                    "ACTUATOR RECOVERY -> GPIO17 LOW VERIFIED"
                )
            except Exception as recovery_error:
                runtime_log(
                    f"CRITICAL: ACTUATOR OFF UNCONFIRMED "
                    f"| error={recovery_error}"
                )

            # Stop runtime rather than reporting false success.
            raise

        if unchanged:
            return True

        self.cooling_on = enabled
        status = "ON" if enabled else "OFF"

        runtime_log(
            f"COOLING {status} | source={source}"
        )

        if self.tcp.connected:
            self.tcp.send_line(f"STATUS:COOLING={status}")

        return True

    def required_sensor_data_present(self) -> bool:
        return all(
            self.latest_sensors[name] is not None
            for name in ("TEMP1", "TEMP2", "PRESS", "HUMIDITY")
        )

    def sensors_in_valid_range(self) -> bool:
        for sensor_name, limits in VALID_RANGES.items():
            sensor_value = self.latest_sensors.get(sensor_name)

            if sensor_value is None:
                return False

            low_limit, high_limit = limits
            if not low_limit <= sensor_value <= high_limit:
                return False

        return True

    def telemetry_fresh(self) -> bool:
        if self.last_successful_sample_monotonic == 0.0:
            return False

        age = (
            time.monotonic()
            - self.last_successful_sample_monotonic
        )

        return age <= TELEMETRY_STALE_TIMEOUT_SEC

    def temp2_is_stuck(self) -> bool:
        if (
            self.temp2_reference_value is None
            or self.temp2_unchanged_since is None
        ):
            return False

        unchanged_duration = (
            time.monotonic()
            - self.temp2_unchanged_since
        )

        return unchanged_duration >= TEMP2_STUCK_TIMEOUT_SEC

    def health_ok_for_recovery(self) -> bool:
        return (
            self.telemetry_fresh()
            and self.required_sensor_data_present()
            and self.sensors_in_valid_range()
            and not self.temp2_is_stuck()
        )

    def current_faults(self) -> set[str]:
        faults: set[str] = set()

        if not self.telemetry_fresh():
            faults.add("TELEMETRY_STALE")

        if not self.required_sensor_data_present():
            faults.add("SENSOR_DATA_MISSING")

        if (
            self.required_sensor_data_present()
            and not self.sensors_in_valid_range()
        ):
            faults.add("SENSOR_OUT_OF_RANGE")

        if self.temp2_is_stuck():
            faults.add("SENSOR_STUCK_TEMP2")

        return faults

    @staticmethod
    def select_fault(faults: set[str]) -> Optional[str]:
        priority_order = (
            "SENSOR_OUT_OF_RANGE",
            "SENSOR_STUCK_TEMP2",
            "SENSOR_DATA_MISSING",
            "TELEMETRY_STALE",
        )

        for fault_name in priority_order:
            if fault_name in faults:
                return fault_name

        return None

    def enter_fault(self, reason: str) -> None:
        # Prevent a shutdown-triggered partial read from creating a new
        # persistent latch. Normal-operation FAULT handling is unchanged.
        # run()'s finally block commands physical OFF on shutdown.
        if self.stop_requested:
            return
        self.healthy_since = None
        new_fault = self.active_fault != reason

        if new_fault:
            self.active_fault = reason
            self.fault_counts[reason] = (
                self.fault_counts.get(reason, 0) + 1
            )

        # OFF is attempted even if state logging or latch persistence fails.
        # transition_to sets the in-memory state before logging the transition.
        try:
            self.transition_to(STATE_FAULT, f"fault={reason}")
            if new_fault:
                # Persistent latching can still fail on filesystem errors.
                # If it does, OFF is nevertheless attempted in finally and
                # the exception stops the runtime for investigation.
                self.persist_fault_latch(reason)
                runtime_log(
                    f"FAULT ACTIVE -> {reason} "
                    f"(count={self.fault_counts[reason]})"
                )

                if self.tcp.connected:
                    self.tcp.send_line(f"FAULT:{reason}")
        finally:
            # Always attempt physical OFF, even if persistence/logging fails.
            self.set_cooling(False, "fault interlock")

    def clear_fault_if_healthy(
        self,
        source: str,
        automatic: bool = False,
    ) -> tuple[bool, str]:
        if self.state != STATE_FAULT:
            return False, "Reset ignored: runtime is not in FAULT"

        if not self.health_ok_for_recovery():
            return False, "Reset rejected: fault source is still active"

        if not self.remove_persistent_fault_latch():
            return False, "Reset rejected: persistent fault latch could not be cleared"

        previous_fault = self.active_fault
        self.active_fault = None
        self.healthy_since = None

        recovery_type = "AUTO RECOVERY" if automatic else "OPERATOR RESET"

        self.transition_to(
            STATE_IDLE,
            f"{recovery_type}; cleared={previous_fault}; source={source}",
        )

        return True, f"{recovery_type} accepted"

    def evaluate_control_logic(self) -> None:
        # MOD 9C shutdown-race guard: a stopping process must not turn an
        # incomplete, in-flight sensor sample into a persistent FAULT.
        # Normal runtime sensor faults retain their existing authority.
        if self.stop_requested:
            return
        faults = self.current_faults()
        if self.stop_requested:
            return
        selected_fault = self.select_fault(faults)

        if selected_fault:
            self.enter_fault(selected_fault)
            return

        if self.state == STATE_FAULT:
            if AUTO_RECOVER and self.health_ok_for_recovery():
                if self.healthy_since is None:
                    self.healthy_since = time.monotonic()
                    runtime_log(
                        "Recovery health window started"
                    )

                healthy_duration = (
                    time.monotonic()
                    - self.healthy_since
                )

                if healthy_duration >= AUTO_RECOVERY_STABLE_SEC:
                    accepted, message = self.clear_fault_if_healthy(
                        source="local autonomous controller",
                        automatic=True,
                    )
                    runtime_log(message)
                    if not accepted:
                        self.healthy_since = None
            else:
                self.healthy_since = None

            return

        self.healthy_since = None

        temperatures = [
            self.latest_sensors[name]
            for name in ("TEMP1", "TEMP2")
            if self.latest_sensors[name] is not None
        ]

        if not temperatures:
            return

        maximum_temperature = max(temperatures)

        if (
            self.state == STATE_IDLE
            and maximum_temperature > COOL_ON_TEMP
        ):
            if self.set_cooling(True, "local temperature threshold"):
                self.transition_to(
                    STATE_COOLING,
                    f"TEMP_MAX={maximum_temperature:.2f} > {COOL_ON_TEMP:.2f}",
                )

        elif (
            self.state == STATE_COOLING
            and maximum_temperature < COOL_OFF_TEMP
        ):
            self.set_cooling(False, "local temperature hysteresis")
            self.transition_to(
                STATE_IDLE,
                f"TEMP_MAX={maximum_temperature:.2f} < {COOL_OFF_TEMP:.2f}",
            )

    def evaluate_condition_cooling(self) -> None:
        """Optional, bounded 9C assistance AFTER 9B deterministic evaluation.

        The deterministic controller runs first on the current sensor sample.
        The MOD 8 condition engine then scores that same sample. Only after
        both steps may this supervisor advise early cooling. Default SHADOW
        mode never actuates GPIO.
        """
        advice = self.cooling_policy.evaluate(
            state=self.state,
            active_fault=self.active_fault,
            faults=self.current_faults(),
            temp1=self.latest_sensors.get("TEMP1"),
            temp2=self.latest_sensors.get("TEMP2"),
            condition=self.latest_condition,
        )
        advice["policy_mode"] = self.cooling_policy_mode
        advice["action_taken"] = "NONE"
        self.latest_cooling_advice = advice

        if self.cooling_policy_mode == "SHADOW":
            # Log once on each transition into 'ready' to limit log noise.
            if advice["trigger_ready"] and not self.cooling_policy_last_shadow_ready:
                runtime_log(
                    "MOD9C SHADOW | early cooling would be eligible "
                    f"| TEMP1={self.latest_sensors['TEMP1']} "
                    f"| trend={self.latest_condition.get('temp1_rate_c_per_min')}"
                )
            self.cooling_policy_last_shadow_ready = advice["trigger_ready"]
            return

        if advice["trigger_ready"]:
            # Existing 9B set_cooling() checks deterministic safety again.
            accepted = self.set_cooling(True, "MOD9C bounded condition assist")
            if accepted:
                self.transition_to(
                    STATE_COOLING,
                    "MOD9C bounded condition-informed early cooling",
                )
                advice["action_taken"] = "EARLY_COOLING_ON"

    # -------------------------------------------------------------------------
    # Sensor reading and simulation
    # -------------------------------------------------------------------------

    def update_temp2_stuck_tracking(self, temp2: float) -> None:
        now = time.monotonic()

        if self.temp2_reference_value is None:
            self.temp2_reference_value = temp2
            self.temp2_unchanged_since = now
            return

        if abs(temp2 - self.temp2_reference_value) > TEMP2_STUCK_EPSILON:
            self.temp2_reference_value = temp2
            self.temp2_unchanged_since = now

    def read_sensor_sample(self) -> dict[str, Optional[float]]:
        real_temp1 = read_ds18b20(self.device_file)

        try:
            bme_temp = float(self.bme280.temperature)
            bme_press = float(self.bme280.pressure)
            bme_humidity = float(self.bme280.relative_humidity)
        except (OSError, RuntimeError, ValueError):
            bme_temp = None
            bme_press = None
            bme_humidity = None

        if SIM_BAD_TEMP1:
            temp1 = 999.0
        else:
            temp1 = real_temp1

        if SIM_STUCK_TEMP2 and bme_temp is not None:
            if self.simulated_stuck_temp2_value is None:
                self.simulated_stuck_temp2_value = bme_temp
            temp2 = self.simulated_stuck_temp2_value
        else:
            temp2 = bme_temp
            self.simulated_stuck_temp2_value = None

        sample = {
            "TEMP1": round(temp1, 2) if temp1 is not None else None,
            "TEMP2": round(temp2, 2) if temp2 is not None else None,
            "PRESS": (
                round(bme_press, 2)
                if bme_press is not None
                else None
            ),
            "HUMIDITY": (
                round(bme_humidity, 2)
                if bme_humidity is not None
                else None
            ),
        }

        self.latest_sensors.update(sample)

        if sample["TEMP2"] is not None:
            self.update_temp2_stuck_tracking(sample["TEMP2"])

        if all(value is not None for value in sample.values()):
            self.last_successful_sample_monotonic = time.monotonic()

        return sample

    # -------------------------------------------------------------------------
    # Dashboard command channel
    # -------------------------------------------------------------------------

    def write_command_result(
        self,
        command: str,
        success: bool,
        message: str,
    ) -> None:
        result = "SUCCESS" if success else "REJECTED"
        timestamp = now_iso()

        history_line = (
            f"{timestamp} | {command} | {result} | {message}"
        )
        append_line(COMMAND_HISTORY_FILE, history_line)

        payload = {
            "timestamp": timestamp,
            "command": command,
            "result": result,
            "message": message,
        }
        atomic_write_json(COMMAND_STATUS_FILE, payload)

        self.last_command = command
        self.last_command_result = f"{result}: {message}"

        runtime_log(
            f"COMMAND {command} -> {result} | {message}"
        )

    def read_pending_command(self) -> Optional[str]:
        try:
            command = COMMAND_REQUEST_FILE.read_text(
                encoding="utf-8"
            ).strip()
        except OSError as error:
            runtime_log(f"Command read failed: {error}")
            return None

        if not command:
            return None

        # Clear immediately so the command cannot be executed repeatedly.
        try:
            COMMAND_REQUEST_FILE.write_text(
                "",
                encoding="utf-8",
            )
        except OSError as error:
            runtime_log(f"Command clear failed: {error}")
            return None

        return command.upper()

    def process_dashboard_command(self) -> None:
        global SIM_HEARTBEAT_DROP
        global SIM_BAD_TEMP1
        global SIM_STUCK_TEMP2

        command = self.read_pending_command()

        if command is None:
            return

        if command in {"PING", "TEST_COMMUNICATION"}:
            self.write_command_result(
                command,
                True,
                "Runtime communication healthy",
            )

        elif command in {"CLEAR_FAULT", "OP_RESET", "RESET"}:
            accepted, message = self.clear_fault_if_healthy(
                source="local dashboard",
                automatic=False,
            )
            self.write_command_result(
                command,
                accepted,
                message,
            )

        elif command == "ENABLE_SIM_BAD_TEMP1":
            SIM_BAD_TEMP1 = True
            self.write_command_result(
                command,
                True,
                "TEMP1 out-of-range simulation enabled",
            )

        elif command == "DISABLE_SIM_BAD_TEMP1":
            SIM_BAD_TEMP1 = False
            self.write_command_result(
                command,
                True,
                "TEMP1 out-of-range simulation disabled",
            )

        elif command == "ENABLE_SIM_STUCK_TEMP2":
            SIM_STUCK_TEMP2 = True
            self.simulated_stuck_temp2_value = None
            self.write_command_result(
                command,
                True,
                "TEMP2 stuck simulation enabled",
            )

        elif command == "DISABLE_SIM_STUCK_TEMP2":
            SIM_STUCK_TEMP2 = False
            self.simulated_stuck_temp2_value = None
            self.temp2_reference_value = None
            self.temp2_unchanged_since = None
            self.write_command_result(
                command,
                True,
                "TEMP2 stuck simulation disabled",
            )

        elif command == "ENABLE_SIM_HEARTBEAT_DROP":
            SIM_HEARTBEAT_DROP = True
            self.write_command_result(
                command,
                True,
                "TCP heartbeat-drop simulation enabled",
            )

        elif command == "DISABLE_SIM_HEARTBEAT_DROP":
            SIM_HEARTBEAT_DROP = False
            self.write_command_result(
                command,
                True,
                "TCP heartbeat-drop simulation disabled",
            )

        elif command == "DISABLE_ALL_SIMULATIONS":
            SIM_HEARTBEAT_DROP = False
            SIM_BAD_TEMP1 = False
            SIM_STUCK_TEMP2 = False
            self.simulated_stuck_temp2_value = None
            self.temp2_reference_value = None
            self.temp2_unchanged_since = None
            self.write_command_result(
                command,
                True,
                "All runtime simulations disabled",
            )

        elif command == "RECONNECT_SERVER":
            self.tcp.disconnect("manual reconnect requested")
            self.tcp.last_connect_attempt = 0.0
            self.write_command_result(
                command,
                True,
                "Central-server reconnect requested",
            )

        elif command == "RESTART_RUNTIME":
            self.write_command_result(
                command,
                True,
                "Runtime exiting for systemd restart",
            )
            self.stop_requested = True

        else:
            self.write_command_result(
                command,
                False,
                "Unknown or unsupported command",
            )

    # -------------------------------------------------------------------------
    # Central-server protocol
    # -------------------------------------------------------------------------

    def send_tcp_telemetry(self, sample: dict[str, Optional[float]]) -> None:
        if not self.tcp.connected:
            return

        if any(value is None for value in sample.values()):
            return

        timestamp = datetime.now().strftime("%H:%M:%S")

        message = (
            f"TEMP1={sample['TEMP1']:.2f} "
            f"TEMP2={sample['TEMP2']:.2f} "
            f"PRESS={sample['PRESS']:.2f} "
            f"HUMIDITY={sample['HUMIDITY']:.2f} "
            f"STATE={self.state} "
            f"FAULT={self.active_fault or 'NONE'} "
            f"TS={timestamp}"
        )

        self.tcp.send_line(message)

    def process_server_messages(self) -> None:
        for message in self.tcp.receive_lines():
            runtime_log(f"TCP RECEIVED -> {message}")

            if message == "CMD:COOLING_ON":
                if self.state == STATE_FAULT:
                    self.tcp.send_line(
                        "ACK:CMD_REJECTED:COOLING_ON:LOCAL_FAULT"
                    )
                else:
                    # Preserve the original client/server command protocol.
                    # Local protection still remains authoritative.
                    accepted = self.set_cooling(
                        True,
                        "central supervisory command",
                    )
                    if accepted:
                        if self.state == STATE_IDLE:
                            self.transition_to(
                                STATE_COOLING,
                                "central supervisory command",
                            )
                        self.tcp.send_line("ACK:CMD:COOLING_ON")
                    else:
                        self.tcp.send_line(
                            "ACK:CMD_REJECTED:COOLING_ON:LOCAL_INTERLOCK"
                        )

            elif message == "CMD:COOLING_OFF":
                # MOD 9B: Local thermal protection overrides remote OFF.
                faults = self.current_faults()
                t1 = self.latest_sensors["TEMP1"]
                t2 = self.latest_sensors["TEMP2"]

                reject_off = (
                    self.state != STATE_FAULT
                    and (
                        bool(faults)
                        or t1 is None
                        or t2 is None
                        or max(t1, t2) >= COOL_OFF_TEMP
                    )
                )

                if reject_off:
                    runtime_log(
                        "REMOTE COOLING OFF REJECTED "
                        "| local cooling interlock"
                    )
                    self.tcp.send_line(
                        "ACK:CMD_REJECTED:COOLING_OFF:LOCAL_INTERLOCK"
                    )
                else:
                    self.set_cooling(
                        False,
                        "central supervisory command",
                    )
                    if self.state == STATE_COOLING:
                        self.transition_to(
                            STATE_IDLE,
                            "central supervisory command",
                        )
                    self.tcp.send_line("ACK:CMD:COOLING_OFF")

            elif message.startswith("FAULT:"):
                self.tcp.send_line("ACK:" + message)

            elif message == "ACK:OP_RESET_ACCEPTED":
                runtime_log(
                    "Central server accepted OP reset"
                )

    # -------------------------------------------------------------------------
    # Runtime status and main loop
    # -------------------------------------------------------------------------

    def write_runtime_status(self) -> None:
        payload = {
            "timestamp": now_iso(),
            "runtime_online": True,
            "operating_mode": OPERATING_MODE,
            "state": self.state,
            "cooling_on": self.cooling_on,
            "active_fault": self.active_fault,
            "fault_counts": self.fault_counts,
            "tcp_enabled": self.tcp.enabled,
            "tcp_connected": self.tcp.connected,
            "central_server": (
                f"{CENTRAL_SERVER_HOST}:{CENTRAL_SERVER_PORT}"
            ),
            "simulations": {
                "heartbeat_drop": SIM_HEARTBEAT_DROP,
                "bad_temp1": SIM_BAD_TEMP1,
                "stuck_temp2": SIM_STUCK_TEMP2,
            },
            "latest_sensors": self.latest_sensors,
            "condition": self.latest_condition,
            "cooling_policy": self.latest_cooling_advice,
            "last_command": self.last_command,
            "last_command_result": self.last_command_result,
        }

        atomic_write_json(RUNTIME_STATUS_FILE, payload)

    def run(self) -> None:
        runtime_log("=" * 70)
        runtime_log("PI-PY UNIFIED EDGE RUNTIME STARTING")
        runtime_log(f"Operating mode: {OPERATING_MODE}")
        runtime_log(f"DS18B20 detected at: {self.device_file}")
        runtime_log("BME280 connected over I2C")
        runtime_log(f"Local CSV: {DASHBOARD_CSV_FILE}")
        runtime_log(
            f"Central server: "
            f"{CENTRAL_SERVER_HOST}:{CENTRAL_SERVER_PORT}"
        )
        runtime_log("=" * 70)

        next_sample_time = 0.0

        try:
            while not self.stop_requested:
                self.process_dashboard_command()
                # An operator RESTART_RUNTIME command may set stop_requested.
                if self.stop_requested:
                    break

                self.tcp.connect_if_due()
                self.tcp.send_heartbeat_if_due()
                self.process_server_messages()
                if self.stop_requested:
                    break

                now = time.monotonic()

                if now >= next_sample_time:
                    if self.stop_requested:
                        break
                    sample_timestamp = now_iso()
                    sample = self.read_sensor_sample()
                    # SIGTERM may arrive while DS18B20/I2C acquisition is in
                    # progress. Discard that sample instead of fault-latching
                    # incomplete data during an authorized service stop.
                    if self.stop_requested:
                        runtime_log("SHUTDOWN: in-flight sensor sample discarded")
                        break

                    self.evaluate_control_logic()
                    if self.stop_requested:
                        break

                    # -------------------------------------------------
                    # MOD 8.8 NON-LATCHING CONDITION INTELLIGENCE
                    # -------------------------------------------------
                    #
                    # Deterministic control/fault evaluation happens
                    # first and remains authoritative.
                    #
                    # Same-session delta calibration is learned only
                    # from deterministically healthy sensor operation.
                    calibration_allowed = (
                        self.state != STATE_FAULT
                        and self.active_fault is None
                        and self.required_sensor_data_present()
                        and self.sensors_in_valid_range()
                    )

                    self.latest_condition = (
                        self.condition_engine.update(
                            temp1=sample["TEMP1"],
                            temp2=sample["TEMP2"],
                            now_monotonic=now,
                            calibration_allowed=calibration_allowed,
                        )
                    )

                    # MOD 9C: advisory / optional bounded early cooling.
                    # Called after FAULT/threshold evaluation and MOD 8 scoring.
                    self.evaluate_condition_cooling()

                    save_telemetry(
                        timestamp=sample_timestamp,
                        temp1=sample["TEMP1"],
                        temp2=sample["TEMP2"],
                        pressure=sample["PRESS"],
                        humidity=sample["HUMIDITY"],
                        state=self.state,
                        active_fault=self.active_fault,
                        cooling_on=self.cooling_on,
                        tcp_connected=self.tcp.connected,
                    )

                    self.send_tcp_telemetry(sample)
                    self.write_runtime_status()

                    runtime_log(
                        f"TELEMETRY | "
                        f"TEMP1={sample['TEMP1']} C | "
                        f"TEMP2={sample['TEMP2']} C | "
                        f"PRESS={sample['PRESS']} hPa | "
                        f"HUMIDITY={sample['HUMIDITY']}% | "
                        f"STATE={self.state} | "
                        f"FAULT={self.active_fault or 'NONE'} | "
                        f"CONDITION={self.latest_condition['condition_state']} | "
                        f"TCP={'CONNECTED' if self.tcp.connected else 'LOCAL'}"
                    )

                    next_sample_time = now + SAMPLE_INTERVAL_SEC

                time.sleep(0.05)

        except KeyboardInterrupt:
            runtime_log("Runtime stopped safely by user")

        finally:
            # MOD 9B: Attempt safe physical actuator shutdown.
            try:
                self.fan.shutdown()
                self.cooling_on = False
                runtime_log("ACTUATOR SHUTDOWN -> GPIO17 LOW")
            except Exception as exc:
                runtime_log(
                    f"ACTUATOR SHUTDOWN FAILED -> {exc}"
                )

            self.tcp.close()

            shutdown_payload = {
                "timestamp": now_iso(),
                "runtime_online": False,
                "state": self.state,
                "active_fault": self.active_fault,
                "message": "Runtime stopped",
            }
            atomic_write_json(
                RUNTIME_STATUS_FILE,
                shutdown_payload,
            )

            runtime_log("PI-PY unified edge runtime stopped")


def main() -> None:
    runtime = PiPyRuntime()

    # MOD 9B: Handle systemd SIGTERM gracefully.
    def handle_sigterm(signum, frame):
        runtime.stop_requested = True

    signal.signal(signal.SIGTERM, handle_sigterm)

    runtime.run()


if __name__ == "__main__":
    main()
