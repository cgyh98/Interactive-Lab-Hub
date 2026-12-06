#!/usr/bin/env python3
"""
Example for the BRAIN Pi: ask the eyes Pi to verify a user, then dispense.
Copy verify_user() into the brain's code. Also handy to test the eyes Pi from any computer.

  python3 brain_example.py gabi               # is gabi in front of the camera?
  python3 brain_example.py                    # anyone enrolled?
  python3 brain_example.py gabi --timeout 5

The broker comes from the same settings as eyes.py (DRSIMI_MQTT_HOST etc., see config.py).
"""
import argparse
import json
import threading
import time
import uuid

import paho.mqtt.client as mqtt

import config

PREFIX = config.TOPIC_PREFIX


def verify_user(client, user, timeout_s=10.0):
    """Blocks until the eyes Pi answers. Returns the result dict (or a timeout result)."""
    rid = uuid.uuid4().hex[:8]
    done, box = threading.Event(), {}

    def on_result(c, userdata, msg):
        res = json.loads(msg.payload)
        if res.get("request_id") == rid:
            box["res"] = res
            done.set()

    client.message_callback_add(f"{PREFIX}/eyes/result", on_result)
    client.subscribe(f"{PREFIX}/eyes/result", qos=1)
    client.publish(f"{PREFIX}/eyes/verify",
                   json.dumps({"request_id": rid, "user": user, "timeout_s": timeout_s}), qos=1)
    done.wait(timeout_s + 5)           # small margin for the network
    client.message_callback_remove(f"{PREFIX}/eyes/result")
    return box.get("res", {"request_id": rid, "verified": False, "reason": "eyes_not_responding"})


def main():
    ap = argparse.ArgumentParser(description="Ask the eyes Pi to verify a user")
    ap.add_argument("user", nargs="?", default=None, help="expected user (leave out = any enrolled user)")
    ap.add_argument("--timeout", type=float, default=config.VERIFY_TIMEOUT_S)
    a = ap.parse_args()

    connected = threading.Event()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"drsimi-brain-test-{uuid.uuid4().hex[:4]}")
    if config.MQTT_USERNAME:
        c.username_pw_set(config.MQTT_USERNAME, config.MQTT_PASSWORD)
    c.on_connect = lambda *args: connected.set()
    c.on_message = lambda *args: None
    c.message_callback_add(f"{PREFIX}/presence", lambda cl, u, m: print("presence:", m.payload.decode()))
    c.message_callback_add(f"{PREFIX}/eyes/status", lambda cl, u, m: print("eyes status:", m.payload.decode()))
    c.connect(config.MQTT_HOST, config.MQTT_PORT, 30)
    c.loop_start()
    if not connected.wait(5):
        raise SystemExit(f"Couldn't reach the broker at {config.MQTT_HOST}:{config.MQTT_PORT}")
    c.subscribe([(f"{PREFIX}/presence", 1), (f"{PREFIX}/eyes/status", 1)])
    time.sleep(0.3)                    # let the retained status / presence print first
    print(f"Asking the eyes Pi to verify {a.user or 'any enrolled user'} ... look at the camera")
    res = verify_user(c, a.user, a.timeout)
    print("result:", res)
    if res.get("verified"):
        print("-> green light, dispense!")
    else:
        print(f"-> red light ({res.get('reason')})")
    c.loop_stop()
    c.disconnect()


if __name__ == "__main__":
    main()
