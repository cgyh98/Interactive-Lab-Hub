#!/usr/bin/env python3
"""
Dr. Simi "eyes" service — runs on the Pi with the camera.

What it does
  * Watches the camera a few times per second.
  * Publishes presence (someone is in front of the device) so the brain can wake the screen.
  * On a verify request from the brain, checks whether the expected user is in front
    of the camera and answers verified / not verified.

MQTT contract (JSON payloads)
  brain -> eyes   drsimi/eyes/verify   {"request_id": "42", "user": "gabi", "timeout_s": 10}
                                       ("user" can be null to accept any enrolled user)
  eyes -> brain   drsimi/eyes/result   {"request_id": "42", "verified": true, "user": "gabi",
                                        "expected": "gabi", "score": 0.61, "reason": "ok", "seconds": 1.4}
                  reason: ok | no_face | unknown_face | wrong_user | busy | no_users | not_enrolled
  eyes -> brain   drsimi/presence      {"present": true, "faces": 1}            (retained)
  eyes -> brain   drsimi/eyes/seen     {"user": "gabi", "score": 0.58}          (when idle, every few s)
  eyes -> brain   drsimi/eyes/status   "online" / "offline"                      (retained, last will)

Run:  python3 eyes.py            (add --debug to save an annotated frame to /tmp/eyes_debug.jpg)
"""
import argparse
import json
import queue
import signal
import time

import paho.mqtt.client as mqtt

import config
from face_db import FaceDB
from logic import PresenceTracker, Verifier


class Eyes:
    def __init__(self, engine, camera, db, client=None, debug=False):
        self.engine, self.camera, self.db = engine, camera, db
        self.debug = debug
        self.verifier = Verifier()
        self.presence = PresenceTracker()
        self.requests = queue.Queue()
        self.running = True
        self._last_seen_pub = float("-inf")
        self._last_debug = 0.0
        self.client = client or self._make_client()

    # ---------- MQTT ----------
    def _make_client(self):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=config.MQTT_CLIENT_ID)
        if config.MQTT_USERNAME:
            c.username_pw_set(config.MQTT_USERNAME, config.MQTT_PASSWORD)
        c.will_set(config.TOPIC_STATUS, "offline", qos=1, retain=True)
        c.on_connect = self._on_connect
        c.on_message = self._on_message
        c.reconnect_delay_set(1, 10)
        return c

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        print(f"[mqtt] connected ({reason_code})")
        client.subscribe(config.TOPIC_VERIFY_REQ, qos=1)
        client.publish(config.TOPIC_STATUS, "online", qos=1, retain=True)
        client.publish(config.TOPIC_PRESENCE, json.dumps({"present": self.presence.present, "faces": 0}),
                       qos=1, retain=True)

    def _on_message(self, client, userdata, msg):
        try:
            req = json.loads(msg.payload.decode() or "{}")
        except (ValueError, UnicodeDecodeError):
            print(f"[mqtt] ignoring bad payload on {msg.topic}")
            return
        self.requests.put(req)          # handled in the main loop (camera thread-safe)

    def publish(self, topic, payload, retain=False):
        self.client.publish(topic, json.dumps(payload), qos=1, retain=retain)

    # ---------- main loop ----------
    def handle_request(self, req, now):
        rid = str(req.get("request_id", int(now * 1000)))
        user = req.get("user")
        timeout = float(req.get("timeout_s", config.VERIFY_TIMEOUT_S))
        if req.get("cancel"):
            if self.verifier.active and self.verifier.req.request_id == rid:
                self.verifier.cancel()
            return
        if not self.db.names():
            self.publish(config.TOPIC_VERIFY_RES, {"request_id": rid, "verified": False, "user": None,
                                                   "expected": user, "score": 0.0, "reason": "no_users"})
            return
        if user and user.strip().lower() not in self.db.users:
            self.publish(config.TOPIC_VERIFY_RES, {"request_id": rid, "verified": False, "user": None,
                                                   "expected": user, "score": 0.0, "reason": "not_enrolled"})
            return
        if self.verifier.active:
            self.publish(config.TOPIC_VERIFY_RES, {"request_id": rid, "verified": False, "user": None,
                                                   "expected": user, "score": 0.0, "reason": "busy"})
            return
        print(f"[verify] request {rid}: expecting {user or 'any enrolled user'} for {timeout:.0f}s")
        self.verifier.start(rid, user, timeout, now)

    def step(self, now=None):
        """process one frame; returns the result dict if a verification finished"""
        now = time.monotonic() if now is None else now
        while not self.requests.empty():
            self.handle_request(self.requests.get_nowait(), now)

        frame = self.camera.read()
        if frame is None:
            return None
        faces = self.engine.detect(frame)

        changed = self.presence.update(len(faces), now)
        if changed is not None:
            print(f"[presence] {'someone is here' if changed else 'nobody'}")
            self.publish(config.TOPIC_PRESENCE, {"present": changed, "faces": len(faces)}, retain=True)

        need_id = self.verifier.active or (config.ANNOUNCE_SEEN and faces and
                                           now - self._last_seen_pub >= config.ANNOUNCE_EVERY_S)
        match = None
        if faces and need_id and self.db.names():
            match = self.db.best_match(self.engine.embed(frame, faces[0]))

        result = None
        if self.verifier.active:
            result = self.verifier.update(match, bool(faces), now)
            if result:
                print(f"[verify] {result}")
                self.publish(config.TOPIC_VERIFY_RES, result)
        elif match and match[0] and config.ANNOUNCE_SEEN:
            self.publish(config.TOPIC_SEEN, {"user": match[0], "score": round(match[1], 3)})
            self._last_seen_pub = now

        if self.debug and now - self._last_debug > 1.0:
            self._save_debug(frame, faces, match)
            self._last_debug = now
        return result

    def _save_debug(self, frame, faces, match):
        import cv2
        for f in faces:
            x, y, w, h = f.box
            cv2.rectangle(frame, (x, y), (x + w, y + h), (44, 116, 232), 2)
        if match:
            label = f"{match[0] or 'unknown'} {match[1]:.2f}"
            cv2.putText(frame, label, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        cv2.imwrite("/tmp/eyes_debug.jpg", frame)

    def run(self):
        self.client.connect_async(config.MQTT_HOST, config.MQTT_PORT, keepalive=30)
        self.client.loop_start()
        print(f"[eyes] running. Users: {', '.join(self.db.names()) or '(none, run enroll.py first)'}")
        try:
            while self.running:
                t0 = time.monotonic()
                self.step()
                # full speed while verifying, slower when idle (saves CPU / heat)
                if not self.verifier.active:
                    time.sleep(max(0.0, 1.0 / config.IDLE_FPS - (time.monotonic() - t0)))
        finally:
            # don't leave a stale retained "present: true" behind for the brain
            self.client.publish(config.TOPIC_PRESENCE, json.dumps({"present": False, "faces": 0}), qos=1, retain=True)
            self.client.publish(config.TOPIC_STATUS, "offline", qos=1, retain=True)
            self.client.loop_stop()
            self.client.disconnect()
            self.camera.close()


def main():
    ap = argparse.ArgumentParser(description="Dr. Simi eyes service")
    ap.add_argument("--debug", action="store_true", help="save an annotated frame to /tmp/eyes_debug.jpg every second")
    ap.add_argument("--source", default=None, help="camera index or a video file (for testing)")
    a = ap.parse_args()

    import cv2
    cv2.setNumThreads(config.CV_THREADS)
    from camera import Camera
    from face_engine import FaceEngine
    src = config.CAMERA_INDEX if a.source is None else (int(a.source) if a.source.isdigit() else a.source)
    eyes = Eyes(FaceEngine(), Camera(src), FaceDB(), debug=a.debug)

    def stop(*_):
        eyes.running = False
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    eyes.run()


if __name__ == "__main__":
    main()
