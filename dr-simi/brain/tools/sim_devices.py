#!/usr/bin/env python3
"""
Fake eyes + fake hands for testing the brain on a laptop (same MQTT contract as the real Pis).

  python3 tools/sim_devices.py                       # eyes: verifies whoever is asked; hands: 0.5 s per pill
  python3 tools/sim_devices.py --eyes wrong_user     # or no_face, unknown_face, silent (never answers)
  python3 tools/sim_devices.py --hands fail          # or silent
  python3 tools/sim_devices.py --no-hands            # e.g. when JC's real hands service is running

The real eyes (dr-simi/eyes) and the hands service replace these on the Pis.
"""
import argparse
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))      # dr-simi/
from shared.log import get_logger  # noqa: E402
from shared.mqtt import MqttService  # noqa: E402
from shared.settings import mqtt_settings  # noqa: E402


def fake_eyes(settings, mode, present, delay_s):
    svc = MqttService("eyes", settings, logger=get_logger("sim-eyes"), client_id="drsimi-eyes-sim")
    svc.client.on_connect = _chain(svc.client.on_connect,
                                   lambda: svc.publish("presence", {"present": present, "faces": int(present)}, retain=True))

    def on_verify(req, topic):
        if req.get("cancel") or mode == "silent":
            return
        rid, user = req.get("request_id"), req.get("user")

        def answer():
            time.sleep(delay_s)
            ok = mode == "ok"
            res = {"request_id": rid, "verified": ok, "user": user if ok else ("someone" if mode == "wrong_user" else None),
                   "expected": user, "score": 0.8 if ok else 0.0, "reason": "ok" if ok else mode, "seconds": delay_s}
            svc.log.info(f"verify {user}: {res['reason']}")
            svc.publish("eyes/result", res)
        threading.Thread(target=answer, daemon=True).start()

    svc.on("eyes/verify", on_verify)
    return svc


def fake_hands(settings, mode, pill_s):
    svc = MqttService("hands", settings, logger=get_logger("sim-hands"), client_id="drsimi-hands-sim")

    def on_dispense(req, topic):
        if mode == "silent":
            return
        rid, items = req.get("request_id"), req.get("items") or []

        def work():
            done = []
            for it in items:
                for n in range(1, int(it["count"]) + 1):
                    time.sleep(pill_s)
                    svc.log.info(f"gate {it['gate']}: pill {n}/{it['count']}")
                    svc.publish("hands/progress", {"request_id": rid, "gate": it["gate"], "done": n, "total": it["count"]})
                done.append({"gate": it["gate"], "count": it["count"]})
            ok = mode == "ok"
            svc.publish("hands/result", {"request_id": rid, "ok": ok, "dispensed": done, "error": None if ok else "jammed"})
        threading.Thread(target=work, daemon=True).start()

    svc.on("hands/dispense", on_dispense)
    return svc


def _chain(first, then):
    def cb(*args, **kw):
        first(*args, **kw)
        then()
    return cb


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--eyes", default="ok", choices=["ok", "wrong_user", "no_face", "unknown_face", "silent"])
    ap.add_argument("--hands", default="ok", choices=["ok", "fail", "silent"])
    ap.add_argument("--absent", action="store_true", help="eyes says nobody is there (brain waits for a wave / green)")
    ap.add_argument("--verify-s", type=float, default=1.0, help="how long the fake verify takes")
    ap.add_argument("--pill-s", type=float, default=0.5)
    ap.add_argument("--no-eyes", action="store_true")
    ap.add_argument("--no-hands", action="store_true")
    a = ap.parse_args()

    settings = mqtt_settings()
    svcs = []
    if not a.no_eyes:
        svcs.append(fake_eyes(settings, a.eyes, not a.absent, a.verify_s))
    if not a.no_hands:
        svcs.append(fake_hands(settings, a.hands, a.pill_s))
    for s in svcs:
        s.start()
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    stop.wait()
    for s in svcs:
        s.stop()


if __name__ == "__main__":
    main()
