"""
Tests that run without a camera or the face models.
  cd drsimi_eyes && python3 -m pytest -q
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from face_db import FaceDB  # noqa: E402
from logic import PresenceTracker, Verifier  # noqa: E402

rng = np.random.default_rng(0)


def person(seed):
    """a fake 'identity': a random direction; samples are noisy copies of it"""
    v = np.random.default_rng(seed).normal(size=128)
    return v / np.linalg.norm(v)


def sample(identity, noise=0.08):
    """noisy view of an identity: same-person samples score ~0.5-0.6 (like real SFace), strangers ~0"""
    s = identity + rng.normal(scale=noise, size=128)
    return s / np.linalg.norm(s)


GABI, JACEY, STRANGER = person(1), person(2), person(3)


# ---------------- face DB ----------------
def test_db_match_and_reject(tmp_path):
    db = FaceDB(tmp_path / "faces.npz")
    db.add("Gabi", [sample(GABI) for _ in range(10)])
    db.add("jacey", [sample(JACEY) for _ in range(10)])
    db.save()
    db2 = FaceDB(tmp_path / "faces.npz")           # reload from disk
    assert db2.names() == ["gabi", "jacey"]
    name, score = db2.best_match(sample(GABI))
    assert name == "gabi" and score > config.MATCH_THRESHOLD
    name, _ = db2.best_match(sample(JACEY))
    assert name == "jacey"
    name, score = db2.best_match(sample(STRANGER))
    assert name is None and score < config.MATCH_THRESHOLD


def test_db_add_more_and_remove(tmp_path):
    db = FaceDB(tmp_path / "f.npz")
    assert db.add("gabi", [sample(GABI)] * 3) == 3
    assert db.add("GABI ", [sample(GABI)] * 2) == 5     # same user, case/space-insensitive
    assert db.remove("gabi") and not db.remove("gabi")
    assert db.best_match(sample(GABI)) == (None, 0.0)


# ---------------- verifier ----------------
def test_verify_success_needs_consecutive_frames():
    v = Verifier(confirm_frames=3)
    v.start("1", "gabi", 10, now=0)
    assert v.update(("gabi", 0.6), True, 0.1) is None
    assert v.update((None, 0.2), True, 0.2) is None      # streak broken
    assert v.update(("gabi", 0.6), True, 0.3) is None
    assert v.update(("gabi", 0.7), True, 0.4) is None
    r = v.update(("gabi", 0.65), True, 0.5)
    assert r["verified"] and r["user"] == "gabi" and r["reason"] == "ok" and r["score"] == 0.7
    assert not v.active


@pytest.mark.parametrize("frames,reason,user", [
    ([None] * 5, "no_face", None),
    ([(None, 0.2)] * 5, "unknown_face", None),
    ([("jacey", 0.8)] * 5, "wrong_user", "jacey"),
])
def test_verify_failures(frames, reason, user):
    v = Verifier(confirm_frames=3)
    v.start("7", "gabi", 1.0, now=0)
    r = None
    for i, m in enumerate(frames):
        r = v.update(m, m is not None, now=0.3 * (i + 1))
        if r:
            break
    assert r and not r["verified"] and r["reason"] == reason and r["user"] == user


def test_verify_any_user():
    v = Verifier(confirm_frames=2)
    v.start("x", None, 5, now=0)
    v.update(("jacey", 0.5), True, 0.1)
    r = v.update(("jacey", 0.5), True, 0.2)
    assert r["verified"] and r["user"] == "jacey"


# ---------------- presence ----------------
def test_presence_debounce():
    p = PresenceTracker(on_frames=2, off_s=3)
    assert p.update(1, 0.0) is None            # one frame is not enough
    assert p.update(1, 0.25) is True
    assert p.update(0, 1.0) is None            # brief look-away is ignored
    assert p.update(1, 1.5) is None
    assert p.update(0, 2.0) is None
    assert p.update(0, 4.6) is False           # gone for 3+ s


# ---------------- Eyes service with fake camera / engine / MQTT ----------------
class FakeFace:
    def __init__(self, ident): self.ident, self.box, self.size, self.score = ident, (0, 0, 100, 100), 100, 0.9


class FakeEngine:
    def __init__(self): self.scene = []          # list of identities in front of the camera
    def detect(self, frame): return [FakeFace(i) for i in self.scene]
    def embed(self, frame, face): return sample(face.ident)


class FakeCamera:
    def read(self, timeout=2.0): return np.zeros((480, 640, 3), np.uint8)
    def close(self): pass


class FakeClient:
    def __init__(self): self.sent = []
    def publish(self, topic, payload, qos=0, retain=False): self.sent.append((topic, json.loads(payload), retain))


def make_eyes(tmp_path):
    from eyes import Eyes
    db = FaceDB(tmp_path / "f.npz")
    db.add("gabi", [sample(GABI) for _ in range(10)])
    db.add("jacey", [sample(JACEY) for _ in range(10)])
    eng, cli = FakeEngine(), FakeClient()
    return Eyes(eng, FakeCamera(), db, client=cli), eng, cli


def topics(cli, t): return [p for (tp, p, r) in cli.sent if tp == t]


def test_eyes_full_flow(tmp_path):
    eyes, eng, cli = make_eyes(tmp_path)
    t = 0.0
    eyes.step(t)
    assert topics(cli, config.TOPIC_PRESENCE) == []
    # Gabi walks up -> presence on
    eng.scene = [GABI]
    for _ in range(3):
        t += 0.25; eyes.step(t)
    assert topics(cli, config.TOPIC_PRESENCE)[-1]["present"] is True
    assert topics(cli, config.TOPIC_SEEN)[0]["user"] == "gabi"
    # brain asks to verify gabi
    eyes.requests.put({"request_id": "r1", "user": "gabi", "timeout_s": 5})
    res = None
    for _ in range(10):
        t += 0.1
        res = eyes.step(t) or res
        if res: break
    assert res["verified"] and res["user"] == "gabi" and res["request_id"] == "r1"
    assert topics(cli, config.TOPIC_VERIFY_RES)[-1]["verified"] is True
    # wrong person in front for a gabi request
    eng.scene = [JACEY]
    eyes.requests.put({"request_id": "r2", "user": "gabi", "timeout_s": 1})
    for _ in range(15):
        t += 0.1; eyes.step(t)
    r2 = topics(cli, config.TOPIC_VERIFY_RES)[-1]
    assert r2["request_id"] == "r2" and not r2["verified"] and r2["reason"] == "wrong_user"
    # stranger, then nobody
    eng.scene = [STRANGER]
    eyes.requests.put({"request_id": "r3", "user": None, "timeout_s": 1})
    for _ in range(15):
        t += 0.1; eyes.step(t)
    assert topics(cli, config.TOPIC_VERIFY_RES)[-1]["reason"] == "unknown_face"
    eng.scene = []
    for _ in range(25):
        t += 0.25; eyes.step(t)
    assert topics(cli, config.TOPIC_PRESENCE)[-1]["present"] is False


def test_eyes_rejects_bad_requests(tmp_path):
    eyes, eng, cli = make_eyes(tmp_path)
    eyes.requests.put({"request_id": "a", "user": "edmond"})
    eyes.step(0.0)
    assert topics(cli, config.TOPIC_VERIFY_RES)[-1]["reason"] == "not_enrolled"
    eyes.requests.put({"request_id": "b", "user": "gabi", "timeout_s": 5})
    eyes.requests.put({"request_id": "c", "user": "gabi"})
    eyes.step(0.1)
    assert topics(cli, config.TOPIC_VERIFY_RES)[-1] == {**topics(cli, config.TOPIC_VERIFY_RES)[-1], "request_id": "c", "reason": "busy"}
    eyes.requests.put({"request_id": "b", "cancel": True})
    eyes.step(0.2)
    assert not eyes.verifier.active
