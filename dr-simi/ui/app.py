#!/usr/bin/env python3
"""
Dr. Simi touchscreen app (runs on the brain Pi, shown full screen in Chromium kiosk mode).

  python3 app.py                 # http://localhost:5000
  python3 app.py --port 5001

It only talks MQTT: it shows brain/state, brain/today, brain/settings live, and sends what the user taps
to brain/command ({"cmd": "snooze" | "retry" | "wake"} or {"cmd": "settings", ...}). The brain decides
everything; the green button on the box stays the only way to dispense.
"""
import argparse
import sys
import threading
from pathlib import Path

from flask import Flask, render_template
from flask_socketio import SocketIO, emit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))      # dr-simi/
from shared.log import get_logger  # noqa: E402
from shared.mqtt import MqttService  # noqa: E402
from shared.settings import mqtt_settings  # noqa: E402

COMMANDS = {"snooze", "retry", "wake", "settings", "demo_dose"}


def create_app(svc: MqttService):
    app = Flask(__name__)
    socketio = SocketIO(app, async_mode="threading", cors_allowed_origins=[])
    latest, lock = {"brain_status": "unknown"}, threading.Lock()

    def relay(kind):
        def handler(payload, topic):
            with lock:
                latest[kind] = payload
            socketio.emit(kind, payload)
        return handler

    svc.on("brain/state", relay("state"))
    svc.on("brain/today", relay("today"))
    svc.on("brain/settings", relay("settings"))
    svc.on("brain/status", relay("brain_status"), raw=True)

    @app.route("/")
    def index():
        return render_template("index.html")

    @socketio.on("connect")
    def on_connect():
        with lock:
            snapshot = dict(latest)
        for kind, payload in snapshot.items():
            emit(kind, payload)              # only to the screen that just connected

    @socketio.on("command")
    def on_command(data):
        if not isinstance(data, dict) or data.get("cmd") not in COMMANDS:
            svc.log.warning(f"ignoring command from the screen: {data!r}")
            return
        if data["cmd"] != "wake":
            svc.log.info(f"screen: {data}")
        svc.publish("brain/command", data)

    return app, socketio


def main():
    ap = argparse.ArgumentParser(description="Dr. Simi touchscreen app")
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to open it from another computer")
    ap.add_argument("--port", type=int, default=5000)
    a = ap.parse_args()
    svc = MqttService("ui", mqtt_settings(), logger=get_logger("ui"))
    app, socketio = create_app(svc)
    svc.start()
    try:
        socketio.run(app, host=a.host, port=a.port, allow_unsafe_werkzeug=True)
    finally:
        svc.stop()


if __name__ == "__main__":
    main()
