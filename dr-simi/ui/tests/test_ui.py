"""Screen app: brain messages reach the page, taps become brain/command (no broker, no browser needed)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

UI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UI))
sys.path.insert(0, str(UI.parent))
from app import create_app  # noqa: E402
from shared.log import get_logger  # noqa: E402
from shared.mqtt import MqttService  # noqa: E402
from shared.settings import MqttSettings  # noqa: E402


class FakeClient:
    def __init__(self):
        self.sent = []

    def subscribe(self, *a, **k): pass
    def publish(self, topic, payload, qos=0, retain=False): self.sent.append((topic, json.loads(payload)))


def setup():
    cli = FakeClient()
    svc = MqttService("ui", MqttSettings(), client=cli, logger=get_logger("ui-test"))
    app, socketio = create_app(svc)
    return app, socketio, svc, cli


def mqtt_in(svc, sub, payload):
    data = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
    svc._on_message(None, None, SimpleNamespace(topic=f"drsimi/{sub}", payload=data))


def names(received):
    return [(r["name"], r["args"][0]) for r in received]


def test_page_and_assets_load():
    app, *_ = setup()
    c = app.test_client()
    page = c.get("/")
    assert page.status_code == 200 and b"socket.io.min.js" in page.data and b"app.js" in page.data
    for f in ("/static/app.js", "/static/style.css", "/static/vendor/socket.io.min.js"):
        assert c.get(f).status_code == 200, f


def test_new_screen_gets_the_latest_state_then_live_updates():
    app, socketio, svc, cli = setup()
    mqtt_in(svc, "brain/state", {"state": "IDLE"})
    mqtt_in(svc, "brain/settings", {"demo": False, "snooze_min": 5})
    mqtt_in(svc, "brain/status", "online")
    client = socketio.test_client(app)
    got = dict(names(client.get_received()))
    assert got["state"] == {"state": "IDLE"} and got["settings"]["snooze_min"] == 5 and got["brain_status"] == "online"
    mqtt_in(svc, "brain/state", {"state": "DOSE_DUE"})
    assert names(client.get_received()) == [("state", {"state": "DOSE_DUE"})]


def test_taps_become_brain_commands_and_junk_is_ignored():
    app, socketio, svc, cli = setup()
    client = socketio.test_client(app)
    client.emit("command", {"cmd": "snooze"})
    client.emit("command", {"cmd": "settings", "snooze_min": 10})
    client.emit("command", {"cmd": "demo_dose", "user": "gabi"})
    client.emit("command", {"cmd": "dispense"})                 # not allowed from the screen
    client.emit("command", "nonsense")
    assert [p for t, p in cli.sent if t == "drsimi/brain/command"] == [{"cmd": "snooze"}, {"cmd": "settings", "snooze_min": 10},
                                                                         {"cmd": "demo_dose", "user": "gabi"}]
