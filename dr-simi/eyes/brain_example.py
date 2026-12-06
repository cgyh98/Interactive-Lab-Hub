#!/usr/bin/env python3
"""
Example for the BRAIN Pi: ask the eyes Pi to verify a user, then dispense.
Copy verify_user() into the brain's code.

  python3 brain_example.py gabi
"""
import json
import sys
import threading
import uuid

import paho.mqtt.client as mqtt

BROKER = "localhost"          # broker address (usually the brain Pi itself)
PREFIX = "drsimi"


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
    ok = done.wait(timeout_s + 5)      # small margin for the network
    client.message_callback_remove(f"{PREFIX}/eyes/result")
    return box.get("res", {"request_id": rid, "verified": False, "reason": "eyes_not_responding"})


if __name__ == "__main__":
    user = sys.argv[1] if len(sys.argv) > 1 else None
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="drsimi-brain-test")
    c.on_message = lambda *a: None
    c.message_callback_add(f"{PREFIX}/presence", lambda cl, u, m: print("presence:", m.payload.decode()))
    c.message_callback_add(f"{PREFIX}/eyes/status", lambda cl, u, m: print("eyes status:", m.payload.decode()))
    c.connect(BROKER, 1883, 30)
    c.subscribe([(f"{PREFIX}/presence", 1), (f"{PREFIX}/eyes/status", 1)])
    c.loop_start()
    print(f"Asking the eyes Pi to verify {user or 'any enrolled user'} ... look at the camera")
    res = verify_user(c, user)
    print("result:", res)
    if res.get("verified"):
        print("-> green light, dispense!")
    else:
        print(f"-> red light ({res.get('reason')})")
    c.loop_stop()
