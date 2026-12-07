"""
The brain loop with sim devices: first with a fake MQTT client, then end to end with a real Mosquitto,
brain.py --sim --demo and tools/sim_devices.py as separate processes (skipped if mosquitto isn't installed).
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

BRAIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BRAIN))
sys.path.insert(0, str(BRAIN.parent))
import state_machine as sm  # noqa: E402
from brain import Brain, make_devices  # noqa: E402
from schedule import Schedule  # noqa: E402
from shared.log import get_logger  # noqa: E402
from shared.mqtt import MqttService  # noqa: E402
from shared.settings import MqttSettings  # noqa: E402

SCHEDULE = Schedule.from_dict({
    "users": {"gabi": {"name": "Gabi"}},
    "meds": [{"name": "Vitamin D", "user": "gabi", "gate": 0, "pills": 1, "times": ["08:00"]},
             {"name": "Iron", "user": "gabi", "gate": 1, "pills": 2, "times": ["08:00"]}],
    "demo": [{"after_s": 5, "user": "gabi", "meds": ["Vitamin D", "Iron"]}],
})


class FakeClient:
    def __init__(self):
        self.sent = []

    def subscribe(self, *a, **k): pass
    def publish(self, topic, payload, qos=0, retain=False): self.sent.append((topic, json.loads(payload)))


def make_brain(schedule=SCHEDULE, settings_path=None):
    cli = FakeClient()
    log = get_logger("brain-test")
    svc = MqttService("brain", MqttSettings(), client=cli, logger=log)
    dev = make_devices({"buttons", "gesture", "speaker", "backlight"}, lambda m: None)
    return Brain(schedule, dev, svc, demo=True, now=0.0, sim={"buttons", "gesture"},
                 settings_path=settings_path), svc, cli


def deliver(svc, sub, payload):
    data = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
    svc._on_message(None, None, SimpleNamespace(topic=f"drsimi/{sub}", payload=data))


def sent(cli, topic):
    return [p for t, p in cli.sent if t == f"drsimi/{topic}"]


def test_brain_loop_with_sim_devices():
    b, svc, cli = make_brain()
    deliver(svc, "presence", {"present": True, "faces": 1})
    deliver(svc, "eyes/status", "online")
    b.step(1.0)
    assert sent(cli, "brain/state")[-1]["state"] == "IDLE" and b.services["eyes"] == "online"
    assert sent(cli, "brain/state")[-1]["next_dose"]["dose_id"] == "demo1-gabi"
    chimes = []
    b.dev["speaker"].chime = lambda: chimes.append(1)
    b.step(5.0)                                            # demo dose at +5 s, gabi already in view
    assert chimes == [1]
    req = sent(cli, "eyes/verify")[-1]
    assert req["user"] == "gabi" and b.machine.state == sm.VERIFYING
    deliver(svc, "eyes/result", {"request_id": req["request_id"], "verified": True, "user": "gabi", "reason": "ok"})
    b.step(6.0)
    assert b.dev["buttons"].leds == {"green": "on", "red": "off"}
    deliver(svc, "brain/sim/button", {"button": "green"})     # same path as the touchscreen / keyboard
    b.step(7.0)
    disp = sent(cli, "hands/dispense")[-1]
    assert disp["items"] == [{"gate": 0, "count": 1}, {"gate": 1, "count": 2}]
    deliver(svc, "hands/result", {"request_id": disp["request_id"], "ok": True, "dispensed": disp["items"], "error": None})
    b.step(8.0)
    log = sent(cli, "brain/log")[-1]
    assert log["event"] == "dose_taken" and log["dose_id"] == "demo1-gabi" and "time" in log
    states = [s["state"] for s in sent(cli, "brain/state")]
    assert states[-4:] == ["VERIFYING", "AWAIT_CONFIRM", "DISPENSING", "DONE"]


def test_screen_sleeps_when_nobody_is_around():
    b, svc, cli = make_brain(Schedule(SCHEDULE.users, SCHEDULE.meds, demo=[]))     # no doses coming
    b.step(1.0)
    assert b.dev["backlight"].is_on
    b.step(200.0)                                          # > SCREEN_SLEEP_S, nobody there
    assert not b.dev["backlight"].is_on
    b.dev["gesture"].wave()
    b.step(201.0)
    assert b.dev["backlight"].is_on


def test_touch_commands_today_and_settings(tmp_path):
    b, svc, cli = make_brain(settings_path=tmp_path / "settings.json")
    deliver(svc, "presence", {"present": True, "faces": 1})
    b.step(1.0)
    assert sent(cli, "brain/settings")[-1] == {"demo": True, "snooze_min": 5}
    assert [(d["dose_id"], d["status"]) for d in sent(cli, "brain/today")[-1]["doses"]] == [("demo1-gabi", "upcoming")]
    b.step(5.0)
    assert sent(cli, "brain/today")[-1]["doses"][0]["status"] == "now"
    deliver(svc, "brain/command", {"cmd": "snooze"})                 # touch "Snooze" = red button
    b.step(5.5)
    assert b.machine.state == sm.SNOOZED and sent(cli, "brain/today")[-1]["doses"][0]["status"] == "snoozed"
    deliver(svc, "brain/command", {"cmd": "settings", "snooze_min": 99})
    b.step(6.0)
    assert sent(cli, "brain/settings")[-1]["snooze_min"] == 30 and b.machine.t.snooze_s == 1800
    assert json.loads((tmp_path / "settings.json").read_text())["snooze_min"] == 30   # survives a restart
    deliver(svc, "brain/command", {"cmd": "settings", "demo": False})
    b.step(7.0)
    assert sent(cli, "brain/today")[-1]["demo"] is False
    b2, svc2, cli2 = make_brain(settings_path=tmp_path / "settings.json")
    assert b2.settings["snooze_min"] == 30


def test_start_demo_from_the_screen():
    b, svc, cli = make_brain(Schedule(SCHEDULE.users, SCHEDULE.meds, demo=[]))     # nothing scheduled soon
    b.step(1.0)
    people = sent(cli, "brain/today")[-1]["people"]
    assert people == [{"user": "gabi", "name": "Gabi", "meds": [{"name": "Vitamin D", "pills": 1, "color": "#cccccc"},
                                                                 {"name": "Iron", "pills": 2, "color": "#cccccc"}]}]
    deliver(svc, "brain/command", {"cmd": "demo_dose", "user": "nobody"})          # unknown: ignored
    b.step(2.0)
    assert b.machine.state == sm.IDLE
    deliver(svc, "brain/command", {"cmd": "demo_dose", "user": "gabi"})
    b.step(3.0)
    assert b.machine.state == sm.DOSE_DUE and b.machine.dose.user == "gabi"          # reminder on, waiting for her face
    assert b.machine.dose.items() == [{"gate": 0, "count": 1}, {"gate": 1, "count": 2}]
    deliver(svc, "brain/command", {"cmd": "demo_dose", "user": "gabi"})          # a second tap waits its turn
    b.step(4.0)
    assert len(b.machine.queue) == 1


def test_touch_retry_after_failed_verify():
    b, svc, cli = make_brain()
    deliver(svc, "presence", {"present": True, "faces": 1})
    b.step(5.0)
    req = sent(cli, "eyes/verify")[-1]
    deliver(svc, "eyes/result", {"request_id": req["request_id"], "verified": False, "reason": "no_face"})
    b.step(6.0)
    assert b.machine.state == sm.VERIFY_FAILED
    deliver(svc, "brain/command", {"cmd": "retry"})
    b.step(7.0)
    assert b.machine.state == sm.VERIFYING and sent(cli, "eyes/verify")[-1]["request_id"] != req["request_id"]


# ---------------- end to end ----------------
def find_mosquitto():
    return shutil.which("mosquitto") or next(
        (p for p in ("/usr/sbin/mosquitto", "/opt/homebrew/sbin/mosquitto", "/usr/local/sbin/mosquitto")
         if os.path.exists(p)), None)


@pytest.fixture
def broker(tmp_path):
    exe = find_mosquitto()
    if not exe:
        pytest.skip("mosquitto isn't installed")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    (tmp_path / "m.conf").write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\n")
    proc = subprocess.Popen([exe, "-c", str(tmp_path / "m.conf")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    yield port
    proc.terminate()
    proc.wait(5)


def test_end_to_end_demo_dose(broker, tmp_path):
    import paho.mqtt.client as mqtt
    env = {**os.environ, "DRSIMI_MQTT_HOST": "127.0.0.1", "DRSIMI_MQTT_PORT": str(broker), "DRSIMI_TOPIC_PREFIX": "e2e",
           "DRSIMI_MQTT_USERNAME": "", "DRSIMI_MQTT_PASSWORD": "", "PYTHONUNBUFFERED": "1"}
    msgs, lock = [], threading.Lock()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="e2e-watch")
    c.on_message = lambda cl, u, m: (lock.acquire(), msgs.append((m.topic, m.payload.decode())), lock.release())
    c.connect("127.0.0.1", broker)
    c.subscribe("e2e/#", qos=1)
    c.loop_start()

    def seen(topic):
        with lock:
            return [p for t, p in msgs if t == f"e2e/{topic}"]

    def state():
        s = seen("brain/state")
        return json.loads(s[-1])["state"] if s else None

    def wait_for(cond, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.05)
        return False

    logs = {n: open(tmp_path / f"{n}.log", "w") for n in ("devices", "brain")}
    devices = subprocess.Popen([sys.executable, "tools/sim_devices.py", "--pill-s", "0.1", "--verify-s", "0.3"],
                               cwd=BRAIN, env=env, stdout=logs["devices"], stderr=subprocess.STDOUT)
    brain = subprocess.Popen([sys.executable, "brain.py", "--sim", "--demo"],
                             cwd=BRAIN, env=env, stdout=logs["brain"], stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    explain = lambda: "\n".join((tmp_path / f"{n}.log").read_text() for n in logs)  # noqa: E731
    try:
        assert wait_for(lambda: state() == "AWAIT_CONFIRM", 20), explain()      # demo dose at +5 s, fake eyes verifies
        c.publish("e2e/brain/sim/button", json.dumps({"button": "green"}), qos=1)
        assert wait_for(lambda: any(json.loads(p)["event"] == "dose_taken" for p in seen("brain/log")), 15), explain()
        first = Schedule.load(BRAIN / "schedule.json").demo_doses(0)[0]          # the dose brain.py --demo starts with
        assert len(seen("hands/progress")) == first.pills()                     # one progress message per pill
        assert wait_for(lambda: state() == "IDLE", 15), explain()
        assert "online" in seen("brain/status")
    finally:
        for p in (brain, devices):
            p.terminate()
            p.wait(10)
        c.loop_stop()
        c.disconnect()
    assert seen("brain/status")[-1] == "offline"
