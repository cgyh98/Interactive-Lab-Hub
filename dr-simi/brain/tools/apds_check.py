#!/usr/bin/env python3
"""
Guided test of the APDS-9960 (wave-to-wake + ambient light) on the brain Pi.
The speaker tells you what to do; at the end it prints proximity / light per step.

  sudo systemctl stop drsimi-brain       # the brain holds the sensor; free it first
  python3 tools/apds_check.py            # library defaults (what the brain uses today)
  python3 tools/apds_check.py --boost    # max LED boost (300 %) + max proximity gain (8x)
  sudo systemctl start drsimi-brain

Steps (8 s each): wave at 15 cm, 10 cm, 5 cm, then cover the sensor.
Compare the numbers with WAVE_PROXIMITY and AMBIENT_DARK / AMBIENT_BRIGHT in config.py.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))      # brain/
import config  # noqa: E402

ADDR = 0x39
REG_CONTROL, REG_CONFIG2 = 0x8F, 0x90      # PGAIN = CONTROL bits 3:2, LED_BOOST = CONFIG2 bits 5:4
STEPS = [("15 cm", "Wave at fifteen centimeters"), ("10 cm", "Now ten centimeters"),
         ("5 cm", "Now five centimeters"), ("covered", "Now cover the sensor")]


def boost():
    from smbus2 import SMBus
    with SMBus(1) as bus:
        bus.write_byte_data(ADDR, REG_CONTROL, bus.read_byte_data(ADDR, REG_CONTROL) | 0b1100)
        bus.write_byte_data(ADDR, REG_CONFIG2, bus.read_byte_data(ADDR, REG_CONFIG2) | 0b110000)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--boost", action="store_true", help="max LED boost + proximity gain")
    ap.add_argument("--step-s", type=float, default=8.0)
    a = ap.parse_args()

    import board
    from adafruit_apds9960.apds9960 import APDS9960
    from devices.speaker import Speaker

    speaker = Speaker(lambda m: None, config.TTS_ENGINE, config.PIPER_VOICE, config.AUDIO_DEVICE, config.SPEECH_SPEED)
    s = APDS9960(board.I2C())
    s.enable_proximity = True
    s.enable_color = True
    if a.boost:
        boost()

    speaker.chime()
    time.sleep(2)
    data = {}
    for name, cue in STEPS:
        speaker.say(cue)
        end = time.monotonic() + a.step_s
        while time.monotonic() < end:
            data.setdefault(name, []).append((s.proximity, s.color_data[3]))
            time.sleep(0.1)
    speaker.say("Done, thanks")

    th = config.WAVE_PROXIMITY
    print(f"{'step':8s} {'prox max':>8s} {'median':>6s} {f'>{th} (wave)':>12s}   light min..max")
    for name, rows in data.items():
        prox = sorted(p for p, _ in rows)
        light = [c for _, c in rows]
        print(f"{name:8s} {prox[-1]:8d} {prox[len(prox) // 2]:6d} {sum(p > th for p in prox):5d} of {len(prox):<4d}"
              f"   {min(light)}..{max(light)}")
    time.sleep(2)
    speaker.close()


if __name__ == "__main__":
    main()
