"""Touchscreen backlight via /sys/class/backlight (the Hosyond DSI panel)."""
from pathlib import Path


class SimBacklight:
    def __init__(self, log):
        self.log, self.is_on, self.percent = log, True, 100

    def on(self):
        if not self.is_on:
            self.is_on = True
            self.log("screen on")

    def off(self):
        if self.is_on:
            self.is_on = False
            self.log("screen off")

    def level(self, percent: int):
        self.percent = percent


class SysfsBacklight:
    """NOT YET TESTED ON HARDWARE. Needs write access to /sys/class/backlight/*/brightness
    (scripts/ will add a udev rule; until then run the brain with sudo or skip it)."""
    def __init__(self, log):
        devs = sorted(Path("/sys/class/backlight").glob("*"))
        if not devs:
            raise RuntimeError("no backlight in /sys/class/backlight (is the DSI screen connected?)")
        self.dev, self.log = devs[0], log
        self.max = int((self.dev / "max_brightness").read_text())
        self.is_on, self.percent = True, 100

    def _write(self, value: int):
        (self.dev / "brightness").write_text(str(value))

    def on(self):
        self.is_on = True
        self._write(round(self.max * self.percent / 100))

    def off(self):
        self.is_on = False
        self._write(0)

    def level(self, percent: int):
        self.percent = max(1, min(100, percent))
        if self.is_on:
            self.on()
