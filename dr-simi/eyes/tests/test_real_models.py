"""
Tests with the REAL face models (run these on the eyes Pi too: they check OpenCV, the models and speed).

  python3 -m pytest -q tests/test_real_models.py -s     # -s prints the timing

Two public test photos from the OpenCV repo (lena.jpg, messi5.jpg) are downloaded to the system temp
folder. They are never saved in the repo. Skipped when the models, the photos or mosquitto aren't available.
To get the models:  python3 -c "import face_engine; face_engine.ensure_models()"
"""
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
import pytest

EYES = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EYES))
import config  # noqa: E402
from face_db import FaceDB  # noqa: E402

cv2 = pytest.importorskip("cv2")

MODELS = [config.MODEL_DIR / "face_detection_yunet_2023mar.onnx",
          config.MODEL_DIR / "face_recognition_sface_2021dec.onnx"]
pytestmark = pytest.mark.skipif(
    not all(p.exists() for p in MODELS),
    reason='face models not downloaded (python3 -c "import face_engine; face_engine.ensure_models()")')

PHOTOS_URL = "https://raw.githubusercontent.com/opencv/opencv/4.x/samples/data/"
CACHE = Path(tempfile.gettempdir()) / "drsimi_eyes_testdata"
PREFIX = "test/drsimi"


# ---------------- fixtures ----------------
@pytest.fixture(scope="module")
def faces():
    """two 'people': lena, and messi (cropped + enlarged so the face is over MIN_FACE_PX)"""
    CACHE.mkdir(exist_ok=True)
    imgs = {}
    for name in ("lena.jpg", "messi5.jpg"):
        p = CACHE / name
        if not p.exists():
            try:
                urllib.request.urlretrieve(PHOTOS_URL + name, p.with_suffix(".part"))
                p.with_suffix(".part").rename(p)
            except OSError as e:
                pytest.skip(f"couldn't download the test photos ({e})")
        imgs[name] = cv2.imread(str(p))
        assert imgs[name] is not None, f"{p} is broken, delete it and rerun"
    messi = cv2.resize(imgs["messi5.jpg"][40:200, 150:330], None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    return {"lena": imgs["lena.jpg"], "messi": messi}


@pytest.fixture(scope="module")
def engine():
    from face_engine import FaceEngine
    return FaceEngine()


def variants(img, n, seed):
    """different 'views' of a photo: small rotation, scale, shift, brightness, mirror"""
    r = np.random.default_rng(seed)
    h, w = img.shape[:2]
    out = []
    for i in range(n):
        m = cv2.getRotationMatrix2D((w / 2, h / 2), r.uniform(-12, 12), r.uniform(0.85, 1.1))
        m[:, 2] += r.uniform(-20, 20, 2)
        v = cv2.warpAffine(img, m, (w, h), borderMode=cv2.BORDER_REFLECT)
        v = cv2.convertScaleAbs(v, alpha=r.uniform(0.7, 1.3), beta=r.uniform(-30, 30))
        out.append(cv2.flip(v, 1) if i % 2 else v)
    return out


def enrolled_db(engine, faces, path):
    db = FaceDB(path)
    for i, (name, img) in enumerate(faces.items()):
        embs = []
        for v in variants(img, 8, seed=i + 1):
            found = engine.detect(v)
            assert found, f"no face found in a {name} enrollment image"
            embs.append(engine.embed(v, found[0]))
        db.add(name, embs)
    db.save()
    return db


# ---------------- recognition with the real models ----------------
def test_real_models_tell_two_people_apart(engine, faces, tmp_path):
    db = enrolled_db(engine, faces, tmp_path / "faces.npz")
    times = []
    for i, (who, img) in enumerate(faces.items()):
        other = next(n for n in faces if n != who)
        for v in variants(img, 5, seed=100 + i):            # views not used for enrollment
            t0 = time.perf_counter()
            found = engine.detect(v)
            emb = engine.embed(v, found[0])
            times.append(time.perf_counter() - t0)
            name, score = db.best_match(emb)
            assert name == who and score >= config.MATCH_THRESHOLD
            assert db.scores(emb)[other] < 0.3
    print(f"\n  detect + embed: {1000 * np.median(times):.0f} ms per frame (median)")


# ---------------- the whole service: broker + eyes.py + verify requests ----------------
def find_mosquitto():
    return shutil.which("mosquitto") or next(
        (p for p in ("/usr/sbin/mosquitto", "/opt/homebrew/sbin/mosquitto", "/usr/local/sbin/mosquitto")
         if os.path.exists(p)), None)


def write_video(path, frame, n=60):
    frame = cv2.resize(frame, (config.FRAME_WIDTH, config.FRAME_HEIGHT))
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30, (frame.shape[1], frame.shape[0]))
    for _ in range(n):
        w.write(frame)
    w.release()


class Brain:
    """a minimal stand-in for the brain Pi: sends verify requests, records everything on the bus"""
    def __init__(self, port):
        import paho.mqtt.client as mqtt
        self.msgs, self.lock = [], threading.Lock()
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="drsimi-test-brain")
        self.c.on_message = self._on_message
        self.c.connect("127.0.0.1", port, 30)
        self.c.subscribe(f"{PREFIX}/#", qos=1)
        self.c.loop_start()

    def _on_message(self, c, u, m):
        with self.lock:
            self.msgs.append((m.topic, m.payload.decode()))

    def seen(self, topic):
        with self.lock:
            return [p for t, p in self.msgs if t == f"{PREFIX}/{topic}"]

    def wait_for(self, cond, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.05)
        return False

    def verify(self, user, timeout_s=3.0):
        rid = os.urandom(4).hex()
        self.c.publish(f"{PREFIX}/eyes/verify", json.dumps({"request_id": rid, "user": user, "timeout_s": timeout_s}), qos=1)
        results = lambda: [r for r in map(json.loads, self.seen("eyes/result")) if r["request_id"] == rid]  # noqa: E731
        assert self.wait_for(results, timeout_s + 5), f"no answer from eyes for {user!r}"
        return results()[0]

    def close(self):
        self.c.loop_stop()
        self.c.disconnect()


def test_eyes_service_end_to_end(engine, faces, tmp_path):
    exe = find_mosquitto()
    if not exe:
        pytest.skip("mosquitto isn't installed (sudo apt install -y mosquitto)")
    db_path = tmp_path / "faces.npz"
    enrolled_db(engine, faces, db_path)
    write_video(tmp_path / "lena.avi", faces["lena"])
    write_video(tmp_path / "empty.avi", np.full((480, 640, 3), 90, np.uint8))

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    (tmp_path / "m.conf").write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\n")
    broker = subprocess.Popen([exe, "-c", str(tmp_path / "m.conf")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    env = {**os.environ, "DRSIMI_MQTT_HOST": "127.0.0.1", "DRSIMI_MQTT_PORT": str(port),
           "DRSIMI_MQTT_USERNAME": "", "DRSIMI_MQTT_PASSWORD": "",
           "DRSIMI_TOPIC_PREFIX": PREFIX, "DRSIMI_EYES_DB": str(db_path), "PYTHONUNBUFFERED": "1"}
    procs, brain = [], None

    def start_eyes(video):
        log = open(tmp_path / f"eyes_{video}.log", "w")
        p = subprocess.Popen([sys.executable, "eyes.py", "--source", str(tmp_path / f"{video}.avi")],
                             cwd=EYES, env=env, stdout=log, stderr=subprocess.STDOUT)
        procs.append(p)
        n = len(brain.seen("eyes/status"))
        assert brain.wait_for(lambda: brain.seen("eyes/status")[n:].count("online"), 30), \
            "eyes.py didn't come online:\n" + (tmp_path / f"eyes_{video}.log").read_text()
        return p

    try:
        time.sleep(0.3)
        brain = Brain(port)
        eyes = start_eyes("lena")
        assert brain.wait_for(lambda: any(json.loads(p)["present"] for p in brain.seen("presence")), 10)

        r = brain.verify("lena")
        assert (r["verified"], r["user"], r["reason"]) == (True, "lena", "ok") and r["score"] >= config.MATCH_THRESHOLD
        r = brain.verify("messi")
        assert (r["verified"], r["user"], r["reason"]) == (False, "lena", "wrong_user")
        r = brain.verify(None)
        assert (r["verified"], r["user"]) == (True, "lena")
        r = brain.verify("edmond")
        assert r["reason"] == "not_enrolled"

        eyes.send_signal(signal.SIGINT)                          # clean stop -> "offline"
        eyes.wait(10)
        assert brain.wait_for(lambda: brain.seen("eyes/status")[-1:] == ["offline"], 5)

        eyes = start_eyes("empty")
        assert brain.verify("lena")["reason"] == "no_face"
        eyes.kill()                                              # crash -> broker sends the last will
        eyes.wait(10)
        assert brain.wait_for(lambda: brain.seen("eyes/status")[-1:] == ["offline"], 5)
    finally:
        if brain:
            brain.close()
        for p in procs:
            if p.poll() is None:
                p.kill()
        broker.terminate()
        broker.wait(5)
