"""
Hands service tests: no servo board, no broker.
  cd dr-simi/hands && python3 -m pytest -q
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

HANDS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HANDS))
sys.path.insert(0, str(HANDS.parent))
import config  # noqa: E402
from gates import ServoGate, seconds_per_pill  # noqa: E402
from hands import Hands, parse_once  # noqa: E402
from shared.log import get_logger  # noqa: E402
from shared.mqtt import MqttService  # noqa: E402
from shared.settings import MqttSettings  # noqa: E402


class FakeClient:
    def __init__(self):
        self.sent = []

    def subscribe(self, *a, **k): pass
    def publish(self, topic, payload, qos=0, retain=False): self.sent.append((topic, json.loads(payload)))


class FakeGate:
    def __init__(self, fail_after=None):
        self.pills, self.fail_after = 0, fail_after

    def dispense_one(self):
        if self.fail_after is not None and self.pills >= self.fail_after:
            raise OSError("I2C error")
        self.pills += 1

    def to_load(self): pass
    def release(self): pass


def make(gates=None):
    cli = FakeClient()
    svc = MqttService("hands", MqttSettings(), client=cli, logger=get_logger("hands-test"))
    gates = gates or {0: FakeGate(), 1: FakeGate(), 2: FakeGate()}
    return Hands(gates, svc, svc.log), svc, cli, gates


def sent(cli, sub):
    return [p for t, p in cli.sent if t == f"drsimi/{sub}"]


def test_dispense_publishes_progress_then_result():
    h, svc, cli, gates = make()
    res = h.handle({"request_id": "r1", "items": [{"gate": 0, "count": 1}, {"gate": 2, "count": 2}]})
    assert res == {"request_id": "r1", "ok": True, "error": None,
                   "dispensed": [{"gate": 0, "count": 1}, {"gate": 2, "count": 2}]}
    assert gates[0].pills == 1 and gates[1].pills == 0 and gates[2].pills == 2
    assert [(p["gate"], p["done"], p["total"]) for p in sent(cli, "hands/progress")] == [(0, 1, 1), (2, 1, 2), (2, 2, 2)]
    assert sent(cli, "hands/result") == [res]


def test_bad_requests_are_refused_without_moving():
    h, svc, cli, gates = make()
    for items in ([], None, [{"gate": 5, "count": 1}], [{"gate": 0, "count": 0}],
                  [{"gate": 0, "count": config.MAX_PILLS_PER_GATE + 1}], [{"gate": 0, "count": "2"}]):
        res = h.handle({"request_id": "bad", "items": items})
        assert not res["ok"] and res["error"] and res["dispensed"] == []
    assert all(g.pills == 0 for g in gates.values()) and sent(cli, "hands/progress") == []


def test_failure_reports_what_made_it_out():
    h, svc, cli, gates = make({0: FakeGate(), 1: FakeGate(fail_after=1)})
    res = h.handle({"request_id": "r2", "items": [{"gate": 0, "count": 1}, {"gate": 1, "count": 3}, {"gate": 0, "count": 1}]})
    assert not res["ok"] and "gate 1" in res["error"] and "I2C error" in res["error"]
    assert res["dispensed"] == [{"gate": 0, "count": 1}, {"gate": 1, "count": 1}]
    assert gates[0].pills == 1          # stopped: the last item never ran


def test_requests_over_mqtt_queue_up_in_order():
    h, svc, cli, gates = make()
    h.start()
    for rid in ("a", "b"):
        svc._on_message(None, None, SimpleNamespace(topic="drsimi/hands/dispense",
                        payload=json.dumps({"request_id": rid, "items": [{"gate": 1, "count": 1}]}).encode()))
    h.stop()
    assert [r["request_id"] for r in sent(cli, "hands/result")] == ["a", "b"] and gates[1].pills == 2


class FakeServo:
    def __init__(self):
        self.angles = []

    def set_pulse_width_range(self, lo, hi): self.range = (lo, hi)

    @property
    def angle(self): return self.angles[-1] if self.angles else None

    @angle.setter
    def angle(self, a): self.angles.append(a)


def test_servo_motion_matches_jaceys_calibration():
    for ch, (load, drop) in config.SERVOS.items():
        servo = FakeServo()
        waited = []
        g = ServoGate(servo, ch, load, drop, sleep=waited.append)
        g.dispense_one()
        moves = [a for a in servo.angles if a is not None]
        assert servo.range == (config.PULSE_MIN_US, config.PULSE_MAX_US)
        assert moves[0] == load and drop in moves and moves[-1] == load and servo.angles[-1] is None   # released
        assert min(moves) >= load                    # never pushes past the LOAD end stop
        assert abs(sum(waited) - seconds_per_pill()) < 1e-6
    assert config.SERVOS[1] == (1, 90)               # gate 1: Jacey's LOAD 1, DROP set to 90 by Gabriela


def test_parse_once():
    assert parse_once("1x2") == [{"gate": 1, "count": 2}] and parse_once("0") == [{"gate": 0, "count": 1}]
