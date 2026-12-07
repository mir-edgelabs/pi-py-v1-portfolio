from collections import deque
from pathlib import Path
from statistics import mean, stdev
import json
import math
import time


CONDITION_CALIBRATING = "CALIBRATING"
CONDITION_NORMAL = "NORMAL"
CONDITION_WARNING = "WARNING"
CONDITION_ANOMALOUS = "ANOMALOUS"


class ConditionEngine:
    """
    Pi-Py MOD 8 condition-intelligence engine.

    Important architecture rule:
    This module provides NON-LATCHING condition intelligence.

    It does NOT:
    - enter deterministic FAULT
    - clear deterministic FAULT
    - control cooling
    - override the runtime state machine
    """

    def __init__(self, calibration_file):
        calibration_file = Path(calibration_file)

        with calibration_file.open(
            "r",
            encoding="utf-8"
        ) as f:
            cfg = json.load(f)

        # ----------------------------------------------------
        # Frozen MOD 8 calibration
        # ----------------------------------------------------

        self.delta_std = float(
            cfg["temp_delta_std"]
        )

        self.rate_mean = float(
            cfg["temp1_rate_mean"]
        )

        self.rate_std = float(
            cfg["temp1_rate_std"]
        )

        self.std60_mean = float(
            cfg["temp1_std60_mean"]
        )

        self.std60_std = float(
            cfg["temp1_std60_std"]
        )

        self.warning_threshold = float(
            cfg["warning_threshold"]
        )

        self.anomalous_threshold = float(
            cfg["anomalous_threshold"]
        )

        self.feature_z_threshold = float(
            cfg["feature_z_threshold"]
        )

        self.persistence_rows = int(
            cfg["persistence_rows"]
        )

        self.calibration_target = int(
            cfg["delta_session_calibration_samples"]
        )

        # ----------------------------------------------------
        # Runtime state
        # ----------------------------------------------------

        self.delta_calibration_samples = []

        self.delta_center = None
        self.calibrated = False

        self.previous_temp1 = None
        self.previous_time = None

        # Rolling TEMP1 history:
        # (monotonic_time, temp1)
        self.temp1_history = deque()

        self.anomalous_run = 0

        self.condition_state = CONDITION_CALIBRATING


    @staticmethod
    def _finite(value):
        return (
            value is not None
            and isinstance(value, (int, float))
            and math.isfinite(value)
        )


    def _rolling_std_60s(self):
        values = [
            value
            for _, value in self.temp1_history
        ]

        if len(values) < 2:
            return None

        # statistics.stdev uses sample standard deviation,
        # matching pandas Series.std() / rolling std ddof=1.
        return stdev(values)


    def _result_template(self):
        return {
            "condition_state": self.condition_state,

            "calibrated": self.calibrated,

            "calibration_samples": len(
                self.delta_calibration_samples
            ),

            "calibration_target": self.calibration_target,

            "delta_center": self.delta_center,

            "temp_delta_c": None,

            "temp1_rate_c_per_min": None,

            "temp1_std_60s": None,

            "delta_abs_z": None,
            "rate_abs_z": None,
            "std60_abs_z": None,

            "condition_score": None,

            "features_over_2z": 0,

            "anomalous_candidate": False,

            "persistence_count": self.anomalous_run,
        }


    def update(
        self,
        temp1,
        temp2,
        now_monotonic=None,
        calibration_allowed=True,
    ):
        """
        Process one live sensor sample.

        calibration_allowed should normally be True only when
        deterministic runtime health is acceptable for learning
        the same-session TEMP1-TEMP2 relationship.
        """

        result = self._result_template()

        if not (
            self._finite(temp1)
            and self._finite(temp2)
        ):
            return result

        if now_monotonic is None:
            now_monotonic = time.monotonic()

        temp1 = float(temp1)
        temp2 = float(temp2)

        # ----------------------------------------------------
        # FEATURE 1 — SENSOR DISAGREEMENT
        # ----------------------------------------------------

        temp_delta_c = temp1 - temp2

        result["temp_delta_c"] = temp_delta_c

        # ----------------------------------------------------
        # FEATURE 2 — TEMP1 RATE
        # ----------------------------------------------------

        temp1_rate = None

        if (
            self.previous_temp1 is not None
            and self.previous_time is not None
        ):
            dt_seconds = (
                now_monotonic
                - self.previous_time
            )

            if dt_seconds > 0:
                temp1_rate = (
                    (temp1 - self.previous_temp1)
                    / dt_seconds
                    * 60.0
                )

        self.previous_temp1 = temp1
        self.previous_time = now_monotonic

        result[
            "temp1_rate_c_per_min"
        ] = temp1_rate

        # ----------------------------------------------------
        # FEATURE 3 — TEMP1 60-SECOND VARIABILITY
        # ----------------------------------------------------

        self.temp1_history.append(
            (now_monotonic, temp1)
        )

        cutoff = now_monotonic - 60.0

        # Pandas time rolling window excludes the left boundary.
        while (
            self.temp1_history
            and self.temp1_history[0][0] <= cutoff
        ):
            self.temp1_history.popleft()

        temp1_std_60s = self._rolling_std_60s()

        result[
            "temp1_std_60s"
        ] = temp1_std_60s

        # ----------------------------------------------------
        # SAME-SESSION DELTA CALIBRATION
        # ----------------------------------------------------

        if not self.calibrated:

            if calibration_allowed:

                self.delta_calibration_samples.append(
                    temp_delta_c
                )

            if (
                len(self.delta_calibration_samples)
                >= self.calibration_target
            ):
                self.delta_center = mean(
                    self.delta_calibration_samples
                )

                self.calibrated = True

            else:
                self.condition_state = (
                    CONDITION_CALIBRATING
                )

                result.update({
                    "condition_state":
                        self.condition_state,

                    "calibrated":
                        self.calibrated,

                    "calibration_samples":
                        len(
                            self.delta_calibration_samples
                        ),

                    "delta_center":
                        self.delta_center,
                })

                return result

        # ----------------------------------------------------
        # NEED ALL STABLE3 FEATURES BEFORE SCORING
        # ----------------------------------------------------

        if (
            temp1_rate is None
            or temp1_std_60s is None
        ):
            return result

        # ----------------------------------------------------
        # ABSOLUTE Z-SCORES
        # ----------------------------------------------------

        delta_abs_z = abs(
            (
                temp_delta_c
                - self.delta_center
            )
            / self.delta_std
        )

        rate_abs_z = abs(
            (
                temp1_rate
                - self.rate_mean
            )
            / self.rate_std
        )

        std60_abs_z = abs(
            (
                temp1_std_60s
                - self.std60_mean
            )
            / self.std60_std
        )

        result["delta_abs_z"] = delta_abs_z
        result["rate_abs_z"] = rate_abs_z
        result["std60_abs_z"] = std60_abs_z

        # ----------------------------------------------------
        # STABLE3 SCORE
        # ----------------------------------------------------

        condition_score = (
            delta_abs_z
            + rate_abs_z
            + std60_abs_z
        ) / 3.0

        result[
            "condition_score"
        ] = condition_score

        # ----------------------------------------------------
        # MULTI-FEATURE AGREEMENT
        # ----------------------------------------------------

        features_over_2z = sum([
            delta_abs_z
            > self.feature_z_threshold,

            rate_abs_z
            > self.feature_z_threshold,

            std60_abs_z
            > self.feature_z_threshold,
        ])

        result[
            "features_over_2z"
        ] = features_over_2z

        anomalous_candidate = (
            condition_score
            > self.anomalous_threshold

            and

            features_over_2z >= 2
        )

        result[
            "anomalous_candidate"
        ] = anomalous_candidate

        # ----------------------------------------------------
        # FIVE-READING PERSISTENCE
        # ----------------------------------------------------

        if anomalous_candidate:
            self.anomalous_run += 1
        else:
            self.anomalous_run = 0

        # ----------------------------------------------------
        # NON-LATCHING CONDITION STATE
        # ----------------------------------------------------

        if (
            self.anomalous_run
            >= self.persistence_rows
        ):
            self.condition_state = (
                CONDITION_ANOMALOUS
            )

        elif (
            condition_score
            > self.warning_threshold
        ):
            self.condition_state = (
                CONDITION_WARNING
            )

        else:
            self.condition_state = (
                CONDITION_NORMAL
            )

        result.update({
            "condition_state":
                self.condition_state,

            "calibrated":
                self.calibrated,

            "calibration_samples":
                len(
                    self.delta_calibration_samples
                ),

            "delta_center":
                self.delta_center,

            "persistence_count":
                self.anomalous_run,
        })

        return result