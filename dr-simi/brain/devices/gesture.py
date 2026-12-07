"""APDS-9960: proximity for wave-to-wake, ambient light for screen brightness
(`pip install adafruit-circuitpython-apds9960`). Swipe gestures are a bonus, not used yet."""
import queue
import time


class SimGesture:
    def __init__(self, log):
        self.log, self._q = log, queue.Queue()

    def wave(self):
        self._q.put("wave")

    def poll(self) -> list:
        out = []
        while not self._q.empty():
            out.append(self._q.get_nowait())
        return out

    def ambient(self):
        return None

    def close(self):
        pass


class Apds9960:
    """Qwiic address 0x39 (fixed). Tested 2026-12-06: ambient light works; with the library defaults
    proximity only reacts when the sensor is covered (1-3 at 5 cm), so a wave won't wake the screen yet.
    Check it with tools/apds_check.py (--boost tries max LED boost + gain).
    DROPPED 2026-12-07 (see CLAUDE.md §2b): the brain Pi runs `--sim gesture`; kept for a possible comeback."""
    def __init__(self, log, threshold: int = 40, cooldown_s: float = 1.5):
        import board
        from adafruit_apds9960.apds9960 import APDS9960
        self.log, self.threshold, self.cooldown = log, threshold, cooldown_s
        self.s = APDS9960(board.I2C())
        self.s.enable_proximity = True
        self.s.enable_color = True
        self._near, self._last = False, 0.0

    def poll(self) -> list:
        near = self.s.proximity >= self.threshold
        out = []
        if near and not self._near and time.monotonic() - self._last >= self.cooldown:
            self._last = time.monotonic()
            out.append("wave")
        self._near = near
        return out

    def ambient(self):
        if not self.s.color_data_ready:
            return None
        return self.s.color_data[3]          # clear channel

    def close(self):
        pass
