"""
Brain Pi hardware, each behind a small interface with a sim version (--sim runs on a laptop).
Real hardware libraries are imported inside the real classes only.

  buttons.py    green / red SparkFun Qwiic LED buttons     poll() -> ["green"], set_leds(green, red)
  gesture.py    APDS-9960 wave-to-wake + ambient light     poll() -> ["wave"], ambient() -> int | None
  speaker.py    USB speaker, piper voice                   say(text), chime()
  backlight.py  touchscreen backlight                       on(), off(), level(percent)
"""
