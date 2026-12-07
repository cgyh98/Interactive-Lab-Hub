#!/usr/bin/env python3
"""
Dr. Simi "hands" service: drops pills when the brain asks. Runs on the Pi with the PCA9685 servo board.

  python3 hands.py              # real servos
  python3 hands.py --sim        # no hardware (laptop): each pill just takes a second
  python3 hands.py --once 1x2   # no MQTT: drop 2 pills from gate 1 and exit (hardware check)

MQTT contract (JSON):
  brain -> hands  drsimi/hands/dispense  {"request_id", "items": [{"gate": 0, "count": 1}, {"gate": 2, "count": 2}]}
  hands -> brain  drsimi/hands/progress  {"request_id", "gate", "done", "total"}            after each pill
  hands -> brain  drsimi/hands/result    {"request_id", "ok", "dispensed": [{"gate", "count"}], "error"}
  hands -> brain  drsimi/hands/status    "online" / "offline"                               (retained, last will)

One pill at a time, one gate at a time (never two servos moving at once: easier on the servo supply).
Requests that arrive while dispensing wait their turn.
"""
import argparse
import queue
import signal
import sys
import threading

import config
from gates import make_gates, seconds_per_pill
from shared.log import get_logger
from shared.mqtt import MqttService


class Hands:
    def __init__(self, gates: dict, svc, log):
        self.gates, self.svc, self.log = gates, svc, log
        self.jobs = queue.Queue()
        svc.on("hands/dispense", lambda req, topic: self.jobs.put(req))
        self._worker = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._worker.start()

    def stop(self):
        self.jobs.put(None)
        self._worker.join(timeout=30)       # let a pill in progress finish

    def _run(self):
        while (req := self.jobs.get()) is not None:
            self.handle(req)

    def check(self, items):
        """-> error text, or None if the request is fine"""
        if not isinstance(items, list) or not items:
            return "no items"
        for it in items:
            if not isinstance(it, dict) or it.get("gate") not in self.gates:
                return f"unknown gate in {it!r} (gates: {sorted(self.gates)})"
            n = it.get("count")
            if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= config.MAX_PILLS_PER_GATE:
                return f"count must be 1-{config.MAX_PILLS_PER_GATE} (got {n!r})"
        return None

    def handle(self, req: dict) -> dict:
        rid, items = req.get("request_id"), req.get("items")
        error = self.check(items)
        dispensed = []
        if error:
            self.log.warning(f"refused {rid}: {error}")
        else:
            self.log.info(f"dispense {rid}: " + ", ".join(f"gate {i['gate']} x{i['count']}" for i in items))
            for it in items:
                gate, total = it["gate"], it["count"]
                done = 0
                try:
                    for done in range(1, total + 1):
                        self.gates[gate].dispense_one()
                        self.log.info(f"  gate {gate}: pill {done}/{total}")
                        self.svc.publish("hands/progress", {"request_id": rid, "gate": gate, "done": done, "total": total})
                except Exception as e:                       # servo / I2C trouble: report what made it out
                    done -= 1
                    error = f"gate {gate}: {e.__class__.__name__}: {e}"
                    self.log.error(f"dispense {rid} failed: {error}")
                if done:
                    dispensed.append({"gate": gate, "count": done})
                if error:
                    break
        result = {"request_id": rid, "ok": error is None, "dispensed": dispensed, "error": error}
        self.svc.publish("hands/result", result)
        if not error:
            self.log.info(f"dispense {rid}: done")
        return result


def parse_once(text: str):
    gate, _, count = text.partition("x")
    return [{"gate": int(gate), "count": int(count or 1)}]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sim", action="store_true", help="no servo board: pretend")
    ap.add_argument("--once", metavar="GATExN", help="drop pills without MQTT, e.g. 1x2, then exit")
    a = ap.parse_args()

    log = get_logger("hands")
    gates = make_gates(a.sim, log.info)
    log.info(f"gates {sorted(gates)}: " + ("simulated" if a.sim else
             ", ".join(f"{ch}=LOAD {l}/DROP {d}" for ch, (l, d) in config.SERVOS.items()))
             + f" (~{seconds_per_pill():.1f} s per pill)")
    for g in gates.values():                 # one at a time, easier on the servo supply
        g.to_load()

    if a.once:
        class NoMqtt:
            def on(self, *a, **k): pass
            def publish(self, *a, **k): pass
        res = Hands(gates, NoMqtt(), log).handle({"request_id": "once", "items": parse_once(a.once)})
        sys.exit(0 if res["ok"] else 1)

    svc = MqttService("hands", config.MQTT, logger=log, client_id=config.CLIENT_ID)
    hands = Hands(gates, svc, log)
    hands.start()
    svc.start()
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    stop.wait()
    log.info("stopping")
    hands.stop()
    for g in gates.values():
        g.release()
    svc.stop()


if __name__ == "__main__":
    main()
