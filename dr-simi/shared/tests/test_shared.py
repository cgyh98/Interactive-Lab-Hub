"""
Tests for dr-simi/shared.  From dr-simi/shared:  python3 -m pytest -q
The last test starts a real Mosquitto on a free port; it's skipped if mosquitto isn't installed.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # dr-simi/
from shared.mqtt import MqttService, decode, new_request_id  # noqa: E402
from shared.settings import MqttSettings, load_env_file, mqtt_settings  # noqa: E402


# ---------------- settings ----------------
def test_defaults():
    s = mqtt_settings(env={})
    assert (s.host, s.port, s.username, s.password, s.prefix) == ("localhost", 1883, None, None, "drsimi")
    assert s.topic("hands", "dispense") == "drsimi/hands/dispense"


def test_from_env_and_class_broker_prefix():
    s = mqtt_settings(env={"DRSIMI_MQTT_HOST": "10.0.0.5", "DRSIMI_MQTT_PORT": "1884",
                           "DRSIMI_MQTT_USERNAME": "u", "DRSIMI_MQTT_PASSWORD": "secret",
                           "DRSIMI_TOPIC_PREFIX": "/IDD/drsimi/"})
    assert (s.host, s.port, s.username) == ("10.0.0.5", 1884, "u")
    assert s.topic("eyes/verify") == "IDD/drsimi/eyes/verify"
    assert "secret" not in repr(s)                     # password never ends up in a log line


def test_bad_port():
    with pytest.raises(ValueError, match="DRSIMI_MQTT_PORT"):
        mqtt_settings(env={"DRSIMI_MQTT_PORT": "abc"})


def test_env_file(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("# comment\n\nDRSIMI_T_HOST=pi.local   # the brain\nexport DRSIMI_T_USER='gabi'\n"
                 "DRSIMI_T_PASS=\"a b#c\"\nDRSIMI_T_SET=from-file\nnot a line\n")
    for k in ("DRSIMI_T_HOST", "DRSIMI_T_USER", "DRSIMI_T_PASS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DRSIMI_T_SET", "from-shell")   # real environment wins
    loaded = load_env_file(f)
    assert loaded == {"DRSIMI_T_HOST": "pi.local", "DRSIMI_T_USER": "gabi", "DRSIMI_T_PASS": "a b#c"}
    assert os.environ["DRSIMI_T_SET"] == "from-shell"
    for k in loaded:
        monkeypatch.delenv(k)
    assert load_env_file(tmp_path / "missing.env") == {}


# ---------------- MqttService with a fake client ----------------
class FakeClient:
    def __init__(self):
        self.subs, self.sent = [], []

    def subscribe(self, topic, qos=0): self.subs.append(topic)
    def publish(self, topic, payload, qos=0, retain=False): self.sent.append((topic, payload, retain))


def msg(topic, payload):
    return SimpleNamespace(topic=topic, payload=payload if isinstance(payload, bytes) else json.dumps(payload).encode())


def make(prefix="drsimi"):
    cli = FakeClient()
    return MqttService("hands", MqttSettings(prefix=prefix), client=cli), cli


def test_connect_subscribes_and_says_online():
    svc, cli = make()
    svc.on("hands/dispense", lambda p, t: None)
    assert cli.subs == []                              # not connected yet
    svc._on_connect(cli, None, None, SimpleNamespace(is_failure=False))
    assert cli.subs == ["drsimi/hands/dispense"]
    assert cli.sent == [("drsimi/hands/status", "online", True)]
    svc.on("hands/ping", lambda p, t: None)            # subscribed right away once connected
    assert cli.subs[-1] == "drsimi/hands/ping"


def test_refused_connection_does_nothing():
    svc, cli = make()
    svc.on("hands/dispense", lambda p, t: None)
    svc._on_connect(cli, None, None, SimpleNamespace(is_failure=True))
    assert not svc.connected and cli.subs == [] and cli.sent == []


def test_messages_are_decoded_and_routed():
    svc, cli = make("IDD/drsimi")
    got = []
    svc.on("hands/dispense", lambda p, t: got.append(("dispense", p, t)))
    svc.on("eyes/+", lambda p, t: got.append(("eyes", p, t)))
    svc._on_message(cli, None, msg("IDD/drsimi/hands/dispense", {"request_id": "t1"}))
    svc._on_message(cli, None, msg("IDD/drsimi/eyes/result", {"verified": True}))
    svc._on_message(cli, None, msg("IDD/drsimi/hands/dispense", b"not json"))     # skipped
    svc._on_message(cli, None, msg("IDD/drsimi/hands/dispense", b"[1, 2]"))       # not an object, skipped
    svc._on_message(cli, None, msg("other/topic", {"x": 1}))                       # no handler
    assert got == [("dispense", {"request_id": "t1"}, "IDD/drsimi/hands/dispense"),
                   ("eyes", {"verified": True}, "IDD/drsimi/eyes/result")]


def test_raw_text_handlers():
    svc, cli = make()
    got = []
    svc.on("eyes/status", lambda p, t: got.append(p), raw=True)
    svc._on_message(cli, None, msg("drsimi/eyes/status", b"offline"))
    assert got == ["offline"]


def test_handler_crash_doesnt_kill_the_service():
    svc, cli = make()
    svc.on("hands/dispense", lambda p, t: 1 / 0)
    svc._on_message(cli, None, msg("drsimi/hands/dispense", {}))   # logged, no exception


def test_publish_json_and_plain_strings():
    svc, cli = make()
    svc.publish("hands/result", {"ok": True}, retain=True)
    svc.publish("hands/status", "online")
    assert cli.sent == [("drsimi/hands/result", '{"ok": true}', True), ("drsimi/hands/status", "online", False)]


def test_helpers():
    assert decode(b"") == {} and decode(b"\xff") is None and decode(b'"x"') is None
    a, b = new_request_id(), new_request_id()
    assert len(a) == 8 and a != b


# ---------------- end to end with a real broker ----------------
@pytest.fixture
def broker(tmp_path):
    exe = shutil.which("mosquitto") or next((p for p in ("/opt/homebrew/sbin/mosquitto", "/usr/local/sbin/mosquitto",
                                                         "/usr/sbin/mosquitto") if os.path.exists(p)), None)
    if not exe:
        pytest.skip("mosquitto isn't installed")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    conf = tmp_path / "m.conf"
    conf.write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\n")
    proc = subprocess.Popen([exe, "-c", str(conf)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.05)
    yield MqttSettings(host="127.0.0.1", port=port, prefix="test/drsimi")
    proc.terminate()
    proc.wait(timeout=5)


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_two_services_talk_over_a_real_broker(broker):
    hands, brain = MqttService("hands", broker), MqttService("brain", broker)
    got, statuses = [], []
    done = threading.Event()
    hands.on("hands/dispense", lambda p, t: hands.publish("hands/result", {"request_id": p["request_id"], "ok": True}))
    brain.on("hands/result", lambda p, t: (got.append(p), done.set()))
    # status is a plain string, so watch it with a raw callback
    brain.client.message_callback_add("test/drsimi/hands/status", lambda c, u, m: statuses.append(m.payload.decode()))
    hands.start(); brain.start()
    try:
        assert wait_for(lambda: hands.connected and brain.connected)
        brain.client.subscribe("test/drsimi/hands/status", qos=1)
        assert wait_for(lambda: "online" in statuses)          # retained "online"
        brain.publish("hands/dispense", {"request_id": "t1", "items": []})
        assert done.wait(5) and got == [{"request_id": "t1", "ok": True}]
        hands.stop()
        assert wait_for(lambda: statuses[-1:] == ["offline"])
    finally:
        hands.stop(); brain.stop()
