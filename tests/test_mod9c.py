"""Hardware-isolated MOD 9C software tests. No GPIO, systemd, or data writes."""
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))

# Never import live Pi board drivers in local/remote software validation.
sys.modules["board"] = types.ModuleType("board")
sys.modules["board"].I2C = Mock(name="I2C")
pkg = types.ModuleType("adafruit_bme280")
basic = types.ModuleType("adafruit_bme280.basic")
basic.Adafruit_BME280_I2C = Mock(name="Adafruit_BME280_I2C")
sys.modules["adafruit_bme280"] = pkg
sys.modules["adafruit_bme280.basic"] = basic
pkg.basic = basic

import pipy_runtime as runtime_module
from pipy_cooling_policy import CoolingDecisionSupervisor


def healthy_condition(**kw):
    data = dict(
        calibrated=True, condition_state="WARNING", condition_score=4.0,
        temp1_rate_c_per_min=1.0,
    )
    data.update(kw)
    return data


def evaluate(policy=None, **overrides):
    policy = policy or CoolingDecisionSupervisor()
    args = dict(state="IDLE", active_fault=None, faults=set(),
                temp1=26.8, temp2=20.0, condition=healthy_condition())
    args.update(overrides)
    return policy.evaluate(**args)


class PolicyRules(unittest.TestCase):
    def test_default_no_command(self):
        self.assertEqual(evaluate()["proposed_action"], "NONE")

    def test_below_26_blocked(self):
        self.assertFalse(evaluate(temp1=25.99)["eligible"])

    def test_at_26_is_eligible(self):
        self.assertTrue(evaluate(temp1=26.0)["eligible"])

    def test_at_28_cannot_precool(self):
        self.assertFalse(evaluate(temp1=28.0)["eligible"])

    def test_above_28_cannot_precool(self):
        self.assertFalse(evaluate(temp1=29.0)["eligible"])

    def test_second_sensor_at_28_blocked(self):
        self.assertFalse(evaluate(temp2=28.0)["eligible"])

    def test_second_sensor_near_28_allowed(self):
        self.assertTrue(evaluate(temp2=27.99)["eligible"])

    def test_temp1_none_blocked(self):
        self.assertFalse(evaluate(temp1=None)["eligible"])

    def test_temp1_nan_blocked(self):
        self.assertFalse(evaluate(temp1=float("nan"))["eligible"])

    def test_temp2_infinite_blocked(self):
        self.assertFalse(evaluate(temp2=float("inf"))["eligible"])

    def test_fault_state_blocked(self):
        self.assertFalse(evaluate(state="FAULT")["eligible"])

    def test_cooling_state_blocked(self):
        self.assertFalse(evaluate(state="COOLING")["eligible"])

    def test_active_latch_blocked(self):
        self.assertFalse(evaluate(active_fault="SENSOR_OUT_OF_RANGE")["eligible"])

    def test_current_fault_blocked(self):
        self.assertFalse(evaluate(faults={"TELEMETRY_STALE"})["eligible"])

    def test_not_calibrated_blocked(self):
        self.assertFalse(evaluate(condition=healthy_condition(calibrated=False))["eligible"])

    def test_normal_is_not_precool_authority(self):
        self.assertFalse(evaluate(condition=healthy_condition(condition_state="NORMAL"))["eligible"])

    def test_calibrating_is_not_precool_authority(self):
        self.assertFalse(evaluate(condition=healthy_condition(condition_state="CALIBRATING"))["eligible"])

    def test_anomalous_is_eligible_if_other_checks_pass(self):
        self.assertTrue(evaluate(condition=healthy_condition(condition_state="ANOMALOUS"))["eligible"])

    def test_missing_score_blocked(self):
        self.assertFalse(evaluate(condition=healthy_condition(condition_score=None))["eligible"])

    def test_nonfinite_score_blocked(self):
        self.assertFalse(evaluate(condition=healthy_condition(condition_score=float("inf")))["eligible"])

    def test_missing_rate_blocked(self):
        self.assertFalse(evaluate(condition=healthy_condition(temp1_rate_c_per_min=None))["eligible"])

    def test_negative_rate_blocked(self):
        self.assertFalse(evaluate(condition=healthy_condition(temp1_rate_c_per_min=-2))["eligible"])

    def test_below_rate_threshold_blocked(self):
        self.assertFalse(evaluate(condition=healthy_condition(temp1_rate_c_per_min=0.49))["eligible"])

    def test_at_rate_threshold_eligible(self):
        self.assertTrue(evaluate(condition=healthy_condition(temp1_rate_c_per_min=0.5))["eligible"])

    def test_three_eligible_samples_required(self):
        p = CoolingDecisionSupervisor()
        self.assertFalse(evaluate(p)["trigger_ready"])
        self.assertFalse(evaluate(p)["trigger_ready"])
        third = evaluate(p)
        self.assertTrue(third["trigger_ready"])
        self.assertEqual(third["eligible_samples"], 3)

    def test_interruption_resets_persistence(self):
        p = CoolingDecisionSupervisor()
        evaluate(p)
        evaluate(p)
        self.assertFalse(evaluate(p, state="FAULT")["trigger_ready"])
        self.assertEqual(evaluate(p)["eligible_samples"], 1)


class RuntimeIntegration(unittest.TestCase):
    def make_runtime(self, mode="SHADOW", condition=None):
        r = runtime_module.PiPyRuntime.__new__(runtime_module.PiPyRuntime)
        r.state = "IDLE"
        r.cooling_on = False
        r.active_fault = None
        r.current_faults = lambda: set()
        r.latest_sensors = {"TEMP1": 26.8, "TEMP2": 20.0,
                            "PRESS": 1016.0, "HUMIDITY": 40.0}
        r.latest_condition = condition or healthy_condition()
        r.fan = Mock()
        r.tcp = Mock()
        r.tcp.connected = False
        r.cooling_policy = CoolingDecisionSupervisor()
        r.cooling_policy_mode = mode
        r.cooling_policy_last_shadow_ready = False
        r.latest_cooling_advice = {}
        r.healthy_since = None
        r.stop_requested = False
        return r

    def test_shadow_never_issues_gpio_even_if_ready(self):
        r = self.make_runtime()
        with patch.object(runtime_module, "runtime_log"):
            for _ in range(4):
                r.evaluate_condition_cooling()
        r.fan.set_enabled.assert_not_called()
        self.assertEqual(r.state, "IDLE")
        self.assertTrue(r.latest_cooling_advice["trigger_ready"])

    def test_shadow_logs_one_ready_edge(self):
        r = self.make_runtime()
        with patch.object(runtime_module, "runtime_log") as logs:
            for _ in range(6):
                r.evaluate_condition_cooling()
        self.assertEqual(logs.call_count, 1)

    def test_active_early_cooling_after_three(self):
        r = self.make_runtime(mode="ACTIVE")
        with patch.object(runtime_module, "runtime_log"), patch.object(runtime_module, "state_log"):
            r.evaluate_condition_cooling()
            r.evaluate_condition_cooling()
            r.fan.set_enabled.assert_not_called()
            r.evaluate_condition_cooling()
        r.fan.set_enabled.assert_called_once_with(True)
        self.assertEqual(r.state, "COOLING")
        self.assertTrue(r.cooling_on)
        self.assertEqual(r.latest_cooling_advice["action_taken"], "EARLY_COOLING_ON")

    def test_active_fails_safe_if_faults_present(self):
        r = self.make_runtime(mode="ACTIVE")
        r.current_faults = lambda: {"SENSOR_OUT_OF_RANGE"}
        with patch.object(runtime_module, "runtime_log"):
            for _ in range(4):
                r.evaluate_condition_cooling()
        r.fan.set_enabled.assert_not_called()
        self.assertEqual(r.state, "IDLE")

    def test_active_rejected_driver_does_not_change_state(self):
        r = self.make_runtime(mode="ACTIVE")
        r.set_cooling = Mock(return_value=False)
        with patch.object(runtime_module, "runtime_log"):
            for _ in range(3):
                r.evaluate_condition_cooling()
        self.assertEqual(r.state, "IDLE")
        self.assertEqual(r.latest_cooling_advice["action_taken"], "NONE")

    def test_9b_threshold_still_activates_at_28_plus(self):
        r = self.make_runtime()
        r.latest_sensors["TEMP1"] = 28.2
        with patch.object(runtime_module, "runtime_log"), patch.object(runtime_module, "state_log"):
            r.evaluate_control_logic()
        r.fan.set_enabled.assert_called_once_with(True)
        self.assertEqual(r.state, "COOLING")

    def test_9b_hysteresis_still_turns_off_below_24(self):
        r = self.make_runtime()
        r.state = "COOLING"
        r.cooling_on = True
        r.latest_sensors["TEMP1"] = 23.9
        r.latest_sensors["TEMP2"] = 20.0
        with patch.object(runtime_module, "runtime_log"), patch.object(runtime_module, "state_log"):
            r.evaluate_control_logic()
        r.fan.set_enabled.assert_called_once_with(False)
        self.assertEqual(r.state, "IDLE")

    def test_existing_fault_override_still_commands_off(self):
        r = self.make_runtime()
        r.state = "COOLING"
        r.cooling_on = True
        r.fault_counts = {}
        r.persist_fault_latch = Mock()
        with patch.object(runtime_module, "runtime_log"), patch.object(runtime_module, "state_log"):
            r.enter_fault("SENSOR_OUT_OF_RANGE")
        self.assertEqual(r.state, "FAULT")
        self.assertFalse(r.cooling_on)
        r.fan.set_enabled.assert_called_once_with(False)
        r.persist_fault_latch.assert_called_once_with("SENSOR_OUT_OF_RANGE")

    def test_invalid_environment_mode_falls_back_to_shadow(self):
        # Construct runtime with all hardware I/O / file writes mocked out.
        r = runtime_module.PiPyRuntime.__new__(runtime_module.PiPyRuntime)
        with patch.dict(os.environ, {"PIPY_9C_POLICY_MODE": "mistyped"}), \
             patch.object(runtime_module, "FanActuator") as actuator, \
             patch.object(runtime_module, "ensure_directories"), \
             patch.object(runtime_module, "create_full_csv_if_needed"), \
             patch.object(runtime_module, "find_ds18b20_device", return_value="fake"), \
             patch.object(runtime_module, "ConditionEngine"), \
             patch.object(runtime_module.PiPyRuntime, "restore_persistent_fault_latch"):
            runtime_module.PiPyRuntime.__init__(r)
        self.assertEqual(r.cooling_policy_mode, "SHADOW")
        actuator.assert_called_once_with(gpio=17)

    def test_runtime_status_exposes_policy_without_disk_write(self):
        r = self.make_runtime()
        r.fault_counts = {}
        r.tcp.enabled = True
        r.tcp.connected = False
        r.last_command = ""
        r.last_command_result = ""
        r.latest_cooling_advice = {"policy_mode": "SHADOW", "proposed_action": "NONE"}
        with patch.object(runtime_module, "atomic_write_json") as write:
            r.write_runtime_status()
        self.assertEqual(write.call_args.args[1]["cooling_policy"]["policy_mode"], "SHADOW")

    def test_code_runs_9b_then_condition_then_9c_before_save(self):
        source = (APP / "pipy_runtime.py").read_text()
        loop = source[source.index("    def run(self)"):]
        self.assertLess(loop.index("self.evaluate_control_logic()"),
                        loop.index("self.condition_engine.update("))
        self.assertLess(loop.index("self.condition_engine.update("),
                        loop.index("self.evaluate_condition_cooling()"))
        self.assertLess(loop.index("self.evaluate_condition_cooling()"),
                        loop.index("save_telemetry("))


class ShutdownRaceRegression(unittest.TestCase):
    """No real GPIO, sensors, network or filesystem I/O is used."""

    def build_runtime(self):
        r = runtime_module.PiPyRuntime.__new__(runtime_module.PiPyRuntime)
        r.stop_requested = False
        r.state = "IDLE"
        r.active_fault = None
        r.device_file = "mock-ds18b20"
        r.fan = Mock()
        r.tcp = Mock()
        r.tcp.connected = False
        r.process_dashboard_command = Mock()
        r.process_server_messages = Mock()
        r.read_sensor_sample = Mock()
        r.evaluate_control_logic = Mock()
        r.evaluate_condition_cooling = Mock()
        r.condition_engine = Mock()
        return r

    def test_sigterm_during_acquisition_discards_partial_sample(self):
        r = self.build_runtime()
        def interrupted_read():
            r.stop_requested = True  # Simulates SIGTERM during a sensor read.
            return {"TEMP1": None, "TEMP2": 20.0, "PRESS": 1019.0,
                    "HUMIDITY": 55.0}
        r.read_sensor_sample.side_effect = interrupted_read
        with patch.object(runtime_module, "runtime_log"), \
             patch.object(runtime_module, "atomic_write_json"), \
             patch.object(runtime_module, "save_telemetry") as save:
            r.run()
        r.evaluate_control_logic.assert_not_called()
        r.evaluate_condition_cooling.assert_not_called()
        save.assert_not_called()
        r.fan.shutdown.assert_called_once()

    def test_operator_restart_does_not_take_another_sensor_sample(self):
        r = self.build_runtime()
        def request_stop():
            r.stop_requested = True
        r.process_dashboard_command.side_effect = request_stop
        with patch.object(runtime_module, "runtime_log"), \
             patch.object(runtime_module, "atomic_write_json"):
            r.run()
        r.read_sensor_sample.assert_not_called()
        r.evaluate_control_logic.assert_not_called()
        r.fan.shutdown.assert_called_once()

    def test_normal_missing_sensor_still_latches_fault(self):
        r = runtime_module.PiPyRuntime.__new__(runtime_module.PiPyRuntime)
        r.stop_requested = False
        r.state = "IDLE"
        r.cooling_on = False
        r.active_fault = None
        r.fault_counts = {}
        r.healthy_since = None
        r.tcp = Mock()
        r.tcp.connected = False
        r.fan = Mock()
        r.current_faults = Mock(return_value={"SENSOR_DATA_MISSING"})
        r.persist_fault_latch = Mock()
        with patch.object(runtime_module, "runtime_log"), \
             patch.object(runtime_module, "state_log"):
            r.evaluate_control_logic()
        self.assertEqual(r.state, "FAULT")
        self.assertEqual(r.active_fault, "SENSOR_DATA_MISSING")
        r.persist_fault_latch.assert_called_once_with("SENSOR_DATA_MISSING")
        r.fan.set_enabled.assert_called_once_with(False)

    def test_shutdown_skips_new_fault_latch(self):
        r = runtime_module.PiPyRuntime.__new__(runtime_module.PiPyRuntime)
        r.stop_requested = True
        r.state = "IDLE"
        r.active_fault = None
        r.current_faults = Mock(return_value={"SENSOR_DATA_MISSING"})
        r.persist_fault_latch = Mock()
        r.fan = Mock()
        r.evaluate_control_logic()
        r.enter_fault("SENSOR_DATA_MISSING")
        self.assertEqual(r.state, "IDLE")
        r.persist_fault_latch.assert_not_called()
        r.fan.set_enabled.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
