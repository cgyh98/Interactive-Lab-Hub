"""
MQTT helper shared by the Dr. Simi services (paho-mqtt >= 2.0).

    from shared.mqtt import MqttService
    from shared.settings import mqtt_settings

    svc = MqttService("hands", mqtt_settings())
    svc.on("hands/dispense", handle_dispense)        # handle_dispense(payload_dict, topic)
    svc.start()
    svc.publish("hands/result", {"request_id": "t1", "ok": True})
    ...
    svc.stop()

Topics are written without the prefix ("hands/dispense"); the prefix from the
settings is added for you ("drsimi/hands/dispense").

Every service gets a retained <prefix>/<name>/status topic: "online" when it connects,
"offline" when it stops, and the broker sends "offline" itself (last will) if the
service drops off without saying goodbye. Subscriptions come back after a reconnect.

Handlers run on paho's network thread: keep them short. Put slow work (moving
servos, waiting for a face) on a queue and do it in the service's main loop.
"""
import json
import uuid
from typing import Callable, Optional

import paho.mqtt.client as mqtt

from .log import get_logger
from .settings import MqttSettings

Handler = Callable[[dict, str], None]


def new_request_id() -> str:
    return uuid.uuid4().hex[:8]


def decode(raw: bytes) -> Optional[dict]:
    """JSON object from a message payload, or None if it isn't one."""
    try:
        data = json.loads(raw.decode() or "{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


class MqttService:
    def __init__(self, name: str, settings: MqttSettings, client=None, logger=None, client_id: str = None):
        self.name, self.settings = name, settings
        self.log = logger or get_logger(name)
        self.status_topic = settings.topic(name, "status")
        self.client_id = client_id or f"drsimi-{name}"      # must be unique on the broker
        self.handlers: dict = {}          # full topic -> handler
        self.connected = False
        self._stopping = False
        self.client = client or self._make_client()

    def _make_client(self):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.client_id)
        if self.settings.username:
            c.username_pw_set(self.settings.username, self.settings.password)
        c.will_set(self.status_topic, "offline", qos=1, retain=True)
        c.on_connect = self._on_connect
        c.on_disconnect = self._on_disconnect
        c.on_message = self._on_message
        c.reconnect_delay_set(1, 10)
        return c

    # ---------- subscribe / publish ----------
    def topic(self, sub: str) -> str:
        return self.settings.topic(sub)

    def on(self, sub: str, handler: Handler, raw: bool = False) -> None:
        """Call handler(payload_dict, full_topic) for each JSON message on <prefix>/<sub>.
        MQTT wildcards (+, #) work. Messages that aren't a JSON object are logged and skipped.
        raw=True: handler gets the payload as text instead (for "online" / "offline" status topics)."""
        full = self.topic(sub)
        self.handlers[full] = (handler, raw)
        if self.connected:
            self.client.subscribe(full, qos=1)

    def publish(self, sub: str, payload, retain: bool = False):
        """Publish a dict/list as JSON (a plain string is sent as-is)."""
        data = payload if isinstance(payload, str) else json.dumps(payload)
        return self.client.publish(self.topic(sub), data, qos=1, retain=retain)

    # ---------- paho callbacks ----------
    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if getattr(reason_code, "is_failure", False):
            self.log.warning(f"broker refused the connection ({reason_code}). Check DRSIMI_MQTT_USERNAME / PASSWORD")
            return
        self.connected = True
        self.log.info(f"connected to {self.settings.host}:{self.settings.port} (topics under {self.settings.prefix}/)")
        for full in self.handlers:
            client.subscribe(full, qos=1)
        client.publish(self.status_topic, "online", qos=1, retain=True)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        self.connected = False
        if not self._stopping:
            self.log.warning(f"lost the broker ({reason_code}), reconnecting...")

    def _on_message(self, client, userdata, msg):
        match = next((h for sub, h in self.handlers.items() if mqtt.topic_matches_sub(sub, msg.topic)), None)
        if match is None:
            return
        handler, raw = match
        payload = msg.payload.decode(errors="replace") if raw else decode(msg.payload)
        if payload is None:
            self.log.warning(f"ignoring a message on {msg.topic} that isn't a JSON object: {msg.payload[:80]!r}")
            return
        try:
            handler(payload, msg.topic)
        except Exception:
            self.log.exception(f"handler for {msg.topic} crashed (the service keeps running)")

    # ---------- start / stop ----------
    def start(self) -> None:
        """Connect in the background (keeps retrying if the broker isn't up yet)."""
        self.log.info(f"connecting to {self.settings.host}:{self.settings.port} ...")
        self.client.connect_async(self.settings.host, self.settings.port, keepalive=30)
        self.client.loop_start()

    def stop(self) -> None:
        self._stopping = True
        if self.connected:
            info = self.client.publish(self.status_topic, "offline", qos=1, retain=True)
            info.wait_for_publish(timeout=2)
        self.client.disconnect()
        self.client.loop_stop()
