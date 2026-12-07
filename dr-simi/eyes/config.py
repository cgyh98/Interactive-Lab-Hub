"""
Dr. Simi "eyes" Pi — settings.
Edit these values; everything else reads from here.
"""
from pathlib import Path

BASE = Path(__file__).resolve().parent

# ---------------- camera ----------------
CAMERA_INDEX = 0          # /dev/video0 (USB webcam). Try 1 if it doesn't open.
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
CAMERA_FPS = 15           # ask the webcam for this many frames/s (verify needs only a few; fewer = cooler Pi)
CV_THREADS = 2            # CPU cores OpenCV may use (the Pi 5 has 4; the brain, screen and voice need the rest)
ROTATE = 0                # degrees clockwise to turn the picture upright: 0, 90, 180 or 270
                          # (camera mounted sideways / upside down). DRSIMI_EYES_ROTATE in dr-simi/.env overrides it.

# ---------------- models (downloaded on first run) ----------------
MODEL_DIR = BASE / "models"
DETECTOR_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
                "face_detection_yunet/face_detection_yunet_2023mar.onnx")
RECOGNIZER_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
                  "face_recognition_sface/face_recognition_sface_2021dec.onnx")

# ---------------- face detection / recognition ----------------
DETECT_SCORE = 0.8        # YuNet confidence to count as a face
MIN_FACE_PX = 70          # ignore faces smaller than this (too far away)
MATCH_THRESHOLD = 0.40    # SFace cosine similarity to accept a match
                          # (OpenCV suggests 0.363; higher = stricter. Tune it with `python3 enroll.py --test`)
CONFIRM_FRAMES = 3        # same person must match this many frames in a row
VERIFY_TIMEOUT_S = 10.0   # default time to find the user after a verify request

# ---------------- face database ----------------
import os
DB_PATH = Path(os.environ.get("DRSIMI_EYES_DB") or BASE / "data" / "faces.npz")   # embeddings only, no photos are stored
SAMPLES_PER_USER = 15

# ---------------- presence (wake the screen) ----------------
PRESENCE_ON_FRAMES = 2    # face seen in this many frames in a row -> present
PRESENCE_OFF_S = 4.0      # no face for this long -> not present
IDLE_FPS = 2              # processing rate when nobody asked for a verification (low = cooler Pi; verify runs full speed)
ANNOUNCE_SEEN = True      # also say who is in front of the camera (when idle)
ANNOUNCE_EVERY_S = 3.0

# ---------------- MQTT ----------------
# Set with DRSIMI_MQTT_HOST / _PORT / _USERNAME / _PASSWORD / DRSIMI_TOPIC_PREFIX,
# in the environment or in dr-simi/.env (see dr-simi/.env.example).
try:                                     # inside the repo: same settings as every service
    import sys
    sys.path.insert(0, str(BASE.parent))
    from shared.settings import mqtt_settings
    _m = mqtt_settings()
    MQTT_HOST, MQTT_PORT, MQTT_USERNAME, MQTT_PASSWORD, TOPIC_PREFIX = \
        _m.host, _m.port, _m.username, _m.password, _m.prefix
except ImportError:                      # eyes/ copied on its own: plain environment variables
    import os
    MQTT_HOST = os.environ.get("DRSIMI_MQTT_HOST") or "localhost"   # IP of the Pi running the broker
    MQTT_PORT = int(os.environ.get("DRSIMI_MQTT_PORT") or 1883)
    MQTT_USERNAME = os.environ.get("DRSIMI_MQTT_USERNAME") or None
    MQTT_PASSWORD = os.environ.get("DRSIMI_MQTT_PASSWORD") or None
    TOPIC_PREFIX = (os.environ.get("DRSIMI_TOPIC_PREFIX") or "drsimi").strip("/")
MQTT_CLIENT_ID = "drsimi-eyes"

# read after the .env is loaded above
ROTATE = int(os.environ.get("DRSIMI_EYES_ROTATE") or ROTATE) % 360
if ROTATE not in (0, 90, 180, 270):
    raise ValueError(f"DRSIMI_EYES_ROTATE must be 0, 90, 180 or 270 (got {ROTATE})")

TOPIC_VERIFY_REQ = f"{TOPIC_PREFIX}/eyes/verify"   # brain -> eyes
TOPIC_VERIFY_RES = f"{TOPIC_PREFIX}/eyes/result"   # eyes -> brain
TOPIC_PRESENCE = f"{TOPIC_PREFIX}/presence"        # eyes -> brain (retained)
TOPIC_SEEN = f"{TOPIC_PREFIX}/eyes/seen"           # eyes -> brain
TOPIC_STATUS = f"{TOPIC_PREFIX}/eyes/status"       # online / offline (retained)
