"""Green / red buttons with built-in LEDs (SparkFun Qwiic Button, `pip install sparkfun-qwiic-button`)."""
import queue

MODES = ("off", "on", "pulse")


class SimButtons:
    """press() comes from the keyboard or the brain/sim/button MQTT topic"""
    def __init__(self, log):
        self.log, self._q, self.leds = log, queue.Queue(), {"green": "off", "red": "off"}

    def press(self, name: str):
        if name in ("green", "red"):
            self._q.put(name)

    def poll(self) -> list:
        out = []
        while not self._q.empty():
            out.append(self._q.get_nowait())
        return out

    def set_leds(self, green: str, red: str):
        if (green, red) != (self.leds["green"], self.leds["red"]):
            self.leds = {"green": green, "red": red}
            self.log(f"LEDs  green={green}  red={red}")

    def close(self):
        pass


class QwiicButtons:
    """NOT YET TESTED ON HARDWARE. Both buttons ship as 0x6F: change the red one first, e.g.
         python3 -c "import qwiic_button as q; b=q.QwiicButton(0x6F); b.begin(); b.set_I2C_address(0x6E)"
       (with only the red button plugged in)."""
    def __init__(self, log, green_addr: int, red_addr: int, brightness: int = 120):
        import qwiic_button
        self.log, self.brightness = log, brightness
        self.b = {"green": qwiic_button.QwiicButton(green_addr), "red": qwiic_button.QwiicButton(red_addr)}
        for name, addr in (("green", green_addr), ("red", red_addr)):
            if not self.b[name].begin():
                raise RuntimeError(f"{name} button not found at {hex(addr)}. Check the Qwiic cable, "
                                   f"and that the two buttons have different addresses (i2cdetect -y 1).")
            self.b[name].clear_event_bits()
        self.leds = {}
        self.set_leds("off", "off")

    def poll(self) -> list:
        out = []
        for name, b in self.b.items():
            if b.has_button_been_clicked():
                b.clear_event_bits()
                out.append(name)
        return out

    def set_leds(self, green: str, red: str):
        for name, mode in (("green", green), ("red", red)):
            if self.leds.get(name) == mode:
                continue
            b = self.b[name]
            if mode == "on":
                b.LED_on(self.brightness)
            elif mode == "pulse":
                b.LED_config(self.brightness, 1000, 500)
            else:
                b.LED_off()
            self.leds[name] = mode

    def close(self):
        self.set_leds("off", "off")
