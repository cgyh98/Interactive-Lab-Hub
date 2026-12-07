"""
Dr. Simi "hands" Pi — settings. Broker / topic prefix come from DRSIMI_* (see dr-simi/.env.example).
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent

# ---------------- gates: PCA9685 channel -> (LOAD angle, DROP angle) ----------------
# Calibrated by Jacey on the real gates (her code/dr_simi_config.py, 2026-12-06).
# gate number = PCA9685 channel = the "gate" in brain/schedule.json. Gate 0 is the left tube.
#   LOAD = pocket under the tube, DROP = pocket over the exit.
# Re-calibrate with code/calibrate.py on the hands Pi; don't change these without testing on the hardware.
SERVOS = {
    0: (0, 90),
    1: (1, 90),     # LOAD 1: this servo buzzed at 0 deg. DROP 90 (Jacey had 58; changed 2026-12-07 by Gabriela)
    2: (0, 90),
}
PULSE_MIN_US, PULSE_MAX_US = 500, 2400   # SG90 / Miuzei MS18
ACTUATION_RANGE = 180
PCA9685_CHANNELS = 16

# ---------------- dispense motion ----------------
# Copied from Jacey's demo_dr_simi.py (2026-12-07), proven on the hardware. About 7 s per pill.
MOVE_WAIT = 0.7
LOAD_SHAKES = 3        # small wiggles at the load position (0 = off), helps a pill drop flat into the pocket
DROP_SHAKES = 3        # wiggles at the drop position (0 = off), helps it fall out
SHAKE_DEG = 8          # how far each wiggle goes, in degrees
SHAKE_WAIT = 0.12      # seconds per wiggle half-step
LOAD_HOLD = 0.6        # pause at LOAD after wiggling, so the next pill can drop into the pocket
DROP_HOLD = 1.2        # pause at DROP after shaking, so the pill has time to fall out
APPROACH_OFFSET = 12   # stop this many degrees before DROP ...
APPROACH_SHAKES = 3    # ... and rock back and forth this many times (0 = off)
APPROACH_DEG = 6       # how far each rock goes back, in degrees

MAX_PILLS_PER_GATE = 10      # refuse bigger requests (a typo shouldn't empty a tube)
SIM_SECONDS_PER_PILL = 1.0   # --sim: pretend each pill takes this long

# ---------------- MQTT ----------------
sys.path.insert(0, str(BASE.parent))      # dr-simi/, for shared/
from shared.settings import mqtt_settings  # noqa: E402

MQTT = mqtt_settings()
CLIENT_ID = "drsimi-hands"
