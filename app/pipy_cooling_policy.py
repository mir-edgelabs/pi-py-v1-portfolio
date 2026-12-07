"""MOD 9C bounded, condition-informed cooling advice.

This module never writes GPIO, bypasses faults, or alters MOD 8's condition
engine. It can recommend early cooling but cannot execute it.
"""

import math


class CoolingDecisionSupervisor:
    """Observe calibrated thermal trends; require consecutive eligible samples.

    Threshold cooling and fault arbitration remain owned by PiPyRuntime.
    The pilot policy only considers early cooling within [26, 28) C.
    """

    PRECOOL_TEMP_C = 26.0
    NORMAL_ON_TEMP_C = 28.0
    MIN_RISE_C_PER_MIN = 0.5
    PERSISTENCE_SAMPLES = 3

    def __init__(self):
        self.consecutive_eligible = 0

    @staticmethod
    def _finite(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    def evaluate(self, *, state, active_fault, faults, temp1, temp2, condition):
        condition = condition if isinstance(condition, dict) else {}
        advice = {
            "mode": "BOUNDED_CONDITION_ASSIST",
            "eligible": False,
            "trigger_ready": False,
            "eligible_samples": 0,
            "required_samples": self.PERSISTENCE_SAMPLES,
            "proposed_action": "NONE",
            "reason": "NOT_ELIGIBLE",
        }

        if state != "IDLE" or active_fault is not None or bool(faults):
            reason = "FAULT_OR_NON_IDLE"
        elif not (self._finite(temp1) and self._finite(temp2)):
            reason = "INVALID_TEMPERATURE"
        elif not condition.get("calibrated", False):
            reason = "NOT_CALIBRATED"
        elif condition.get("condition_state") not in ("WARNING", "ANOMALOUS"):
            reason = "NO_STATISTICAL_WARNING"
        elif not self._finite(condition.get("condition_score")):
            reason = "INVALID_CONDITION_SCORE"
        elif not self._finite(condition.get("temp1_rate_c_per_min")):
            reason = "INVALID_TREND"
        elif not (self.PRECOOL_TEMP_C <= temp1 < self.NORMAL_ON_TEMP_C):
            reason = "OUTSIDE_BOUNDED_TEMPERATURE_BAND"
        elif temp2 >= self.NORMAL_ON_TEMP_C:
            # The deterministic >28 C threshold should already have control.
            reason = "SECOND_SENSOR_NEEDS_DETERMINISTIC_CONTROL"
        elif condition["temp1_rate_c_per_min"] < self.MIN_RISE_C_PER_MIN:
            reason = "NO_SUSTAINED_RISE"
        else:
            reason = "ELIGIBLE"

        if reason == "ELIGIBLE":
            self.consecutive_eligible += 1
        else:
            self.consecutive_eligible = 0

        ready = self.consecutive_eligible >= self.PERSISTENCE_SAMPLES
        advice.update({
            "eligible": reason == "ELIGIBLE",
            "trigger_ready": ready,
            "eligible_samples": self.consecutive_eligible,
            "proposed_action": "EARLY_COOLING_ON" if ready else "NONE",
            "reason": reason,
        })
        return advice
