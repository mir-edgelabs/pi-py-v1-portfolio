
"""Pi-Py MOD 9B — GPIO17 cooling fan actuator."""

import re
import shutil
import subprocess


class ActuatorError(RuntimeError):
    pass


class FanActuator:
    def __init__(self, gpio=17):
        self.gpio = gpio
        self.pinctrl = shutil.which("pinctrl")

        if not self.pinctrl:
            raise ActuatorError("pinctrl utility not found")

        self.enabled = None

        # Initialize hardware to the safe OFF state.
        self.set_enabled(False)

    def set_enabled(self, enabled):
        enabled = bool(enabled)
        level = "dh" if enabled else "dl"
        expected = "hi" if enabled else "lo"

        try:
            subprocess.run(
                [self.pinctrl, "set", str(self.gpio), "op", level],
                check=True,
                capture_output=True,
                text=True,
                timeout=3,
            )

            result = subprocess.run(
                [self.pinctrl, "get", str(self.gpio)],
                check=True,
                capture_output=True,
                text=True,
                timeout=3,
            )

        except (subprocess.SubprocessError, OSError) as exc:
            self.enabled = None
            raise ActuatorError(f"GPIO command failed: {exc}") from exc

        pattern = rf"^{re.escape(str(self.gpio))}:\s+op\b.*\|\s+{expected}\b"

        if not re.search(pattern, result.stdout, re.MULTILINE):
            self.enabled = None
            raise ActuatorError(
                f"GPIO verification failed: {result.stdout.strip()}"
            )

        self.enabled = enabled
        return self.enabled

    def shutdown(self):
        self.set_enabled(False)

