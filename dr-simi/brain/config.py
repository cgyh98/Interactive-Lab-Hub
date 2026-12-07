"""
Dr. Simi "brain" Pi — settings. Broker / topic prefix come from DRSIMI_* (see dr-simi/.env.example).
"""
from pathlib import Path

BASE = Path(__file__).resolve().parent
SCHEDULE_PATH = BASE / "schedule.json"
SETTINGS_PATH = BASE / "settings.json"     # changed from the touchscreen (git-ignored)

# ---------------- dose flow (seconds) ----------------
VERIFY_TIMEOUT_S = 10      # eyes gets this long to find the user (brain waits +5 s for the answer)
CONFIRM_TIMEOUT_S = 60     # verified but green not pressed -> back to "dose due" (verify again)
REMIND_EVERY_S = 60        # repeat the spoken reminder while a dose is waiting
SNOOZE_S = 5 * 60          # red button = remind me later
MISSED_AFTER_S = 30 * 60   # no dose taken this long after it was due -> missed
DONE_SHOW_S = 8            # how long the "done" / "missed" screen stays up
SECONDS_PER_PILL = 8       # hands timeout = pills * this + HANDS_MARGIN_S (Jacey's gate motion: ~6.9 s/pill)
HANDS_MARGIN_S = 5

# ---------------- screen ----------------
SCREEN_SLEEP_S = 120       # backlight off after this long idle with nobody around
BACKLIGHT_MIN, BACKLIGHT_MAX = 15, 100      # % ; auto-brightness from the APDS-9960 ambient light
AMBIENT_DARK, AMBIENT_BRIGHT = 20, 2000     # APDS clear-channel readings mapped to MIN..MAX

# ---------------- buttons (SparkFun Qwiic LED buttons) ----------------
GREEN_BUTTON_ADDR = 0x6F   # factory default
RED_BUTTON_ADDR = 0x6E     # change one button to this with the SparkFun library (see README)
BUTTON_BRIGHTNESS = 120    # 0-255

# ---------------- gesture (APDS-9960) ----------------
WAVE_PROXIMITY = 40        # 0-255; a hand ~10-20 cm away reads well above this
WAVE_COOLDOWN_S = 1.5

# ---------------- speaker (USB) / voice ----------------
TTS_ENGINE = "piper"       # piper -> espeak-ng -> just print, whichever works first
SPEECH_SPEED = 1.2         # 1.0 = the voice's normal pace; 1.2 = 20 % faster (0.5 - 2.0)
PIPER_VOICE = BASE / "voices" / "en_US-amy-medium.onnx"
PIPER_VOICE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx"
AUDIO_DEVICE = None        # aplay -D device, e.g. "plughw:CARD=Device,DEV=0" (None = system default)
