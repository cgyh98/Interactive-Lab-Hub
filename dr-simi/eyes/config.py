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
ROTATE_180 = False        # set True if the camera is mounted upside down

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
DB_PATH = BASE / "data" / "faces.npz"   # embeddings only, no photos are stored
SAMPLES_PER_USER = 15

# ---------------- presence (wake the screen) ----------------
PRESENCE_ON_FRAMES = 2    # face seen in this many frames in a row -> present
PRESENCE_OFF_S = 4.0      # no face for this long -> not present
IDLE_FPS = 4              # processing rate when nobody asked for a verification
ANNOUNCE_SEEN = True      # also say who is in front of the camera (when idle)
ANNOUNCE_EVERY_S = 3.0

# ---------------- MQTT ----------------
MQTT_HOST = "localhost"   # IP of the Pi running the broker (e.g. the brain Pi)
MQTT_PORT = 1883
MQTT_CLIENT_ID = "drsimi-eyes"
TOPIC_PREFIX = "drsimi"

TOPIC_VERIFY_REQ = f"{TOPIC_PREFIX}/eyes/verify"   # brain -> eyes
TOPIC_VERIFY_RES = f"{TOPIC_PREFIX}/eyes/result"   # eyes -> brain
TOPIC_PRESENCE = f"{TOPIC_PREFIX}/presence"        # eyes -> brain (retained)
TOPIC_SEEN = f"{TOPIC_PREFIX}/eyes/seen"           # eyes -> brain
TOPIC_STATUS = f"{TOPIC_PREFIX}/eyes/status"       # online / offline (retained)
