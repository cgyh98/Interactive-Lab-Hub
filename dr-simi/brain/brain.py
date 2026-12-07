#!/usr/bin/env python3
"""
Dr. Simi "brain" service: schedule + dose state machine + MQTT (eyes, hands) + buttons, gesture, speaker, screen.

  python3 brain.py                     # real hardware, real schedule
  python3 brain.py --sim --demo        # laptop: simulated hardware, doses at +5 s, +45 s (schedule.json "demo")
  python3 brain.py --sim buttons,gesture   # real speaker/screen, simulated buttons + gesture sensor

With --sim, type g (green), r (red) or w (wave) + Enter, or publish to drsimi/brain/sim/button {"button":"green"}
and drsimi/brain/sim/wave {}.

MQTT (prefix from DRSIMI_TOPIC_PREFIX, default drsimi)
  brain -> eyes    eyes/verify      {"request_id","user","timeout_s"}  /  {"request_id","cancel":true}
  brain -> hands   hands/dispense   {"request_id","items":[{"gate","count"}]}
  brain -> all     brain/state      snapshot for the screen (retained)
  brain -> all     brain/log        {"event": dose_taken | dose_missed | dose_snoozed | verify_failed | dispense_failed, ...}
  brain -> all     brain/today      today's doses with status (retained)
  brain -> all     brain/settings   {"demo": bool, "snooze_min": int} (retained)
  screen -> brain  brain/command    {"cmd": "snooze" | "retry" | "wake"}  /  {"cmd": "settings", "demo"?, "snooze_min"?}
                                    /  {"cmd": "demo_dose", "user": "gabi"}   (a dose for that person, right now)
  in:  eyes/result, presence, eyes/status, hands/progress, hands/result, hands/status
"""
import argparse
import json
import queue
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))      # dr-simi/, for `shared`

import config  # noqa: E402
import state_machine as sm  # noqa: E402
from schedule import DoseClock, Schedule  # noqa: E402
from shared.log import get_logger  # noqa: E402
from shared.mqtt import MqttService  # noqa: E402
from shared.settings import mqtt_settings  # noqa: E402

DEVICES = ("buttons", "gesture", "speaker", "backlight")


def make_devices(sim: set, log):
    from devices.backlight import SimBacklight, SysfsBacklight
    from devices.buttons import QwiicButtons, SimButtons
    from devices.gesture import Apds9960, SimGesture
    from devices.speaker import SimSpeaker, Speaker
    d = {}
    d["buttons"] = SimButtons(log) if "buttons" in sim else \
        QwiicButtons(log, config.GREEN_BUTTON_ADDR, config.RED_BUTTON_ADDR, config.BUTTON_BRIGHTNESS)
    d["gesture"] = SimGesture(log) if "gesture" in sim else \
        Apds9960(log, config.WAVE_PROXIMITY, config.WAVE_COOLDOWN_S)
    d["speaker"] = SimSpeaker(log) if "speaker" in sim else \
        Speaker(log, config.TTS_ENGINE, config.PIPER_VOICE, config.AUDIO_DEVICE,
                config.SPEECH_SPEED)
    d["backlight"] = SimBacklight(log) if "backlight" in sim else SysfsBacklight(log)
    return d


class Brain:
    def __init__(self, schedule: Schedule, devices: dict, svc, demo=False, now=None, sim=frozenset(),
                 settings_path=None):
        now = time.time() if now is None else now
        self.log = svc.log
        self.svc, self.dev, self.schedule = svc, devices, schedule
        self.machine = sm.DoseMachine(sm.Timing.from_config(config), schedule.display_name)
        self.settings_path = Path(settings_path) if settings_path else None
        self.settings = {"demo": False, "snooze_min": round(config.SNOOZE_S / 60), **self._load_settings()}
        if demo:
            self.settings["demo"] = True
        self.machine.t.snooze_s = self.settings["snooze_min"] * 60
        self.clock = DoseClock(schedule, now, demo=self.settings["demo"], catch_up_s=config.MISSED_AFTER_S)
        self.history = {}                      # dose_id -> taken | missed | snoozed | failed
        self._tries = 0                        # doses started from the screen's "Start demo"
        self._last_today_key, self._settings_pub = None, False
        self.events = queue.Queue()            # filled by MQTT callbacks, drained by the main loop
        self.services = {"eyes": "unknown", "hands": "unknown"}
        self.running = True
        self._last_state_key, self._last_state_pub = None, 0.0
        self._last_activity, self._last_ambient = now, 0.0

        svc.on("eyes/result", lambda p, t: self.events.put(sm.VerifyResult(p)))
        svc.on("presence", lambda p, t: self.events.put(sm.Presence(bool(p.get("present")))))
        svc.on("hands/progress", lambda p, t: self.events.put(sm.DispenseProgress(p)))
        svc.on("hands/result", lambda p, t: self.events.put(sm.DispenseResult(p)))
        for name in self.services:
            svc.on(f"{name}/status", lambda p, t, name=name: self._service_status(name, p), raw=True)
        svc.on("brain/command", lambda p, t: self.events.put(("command", p)))
        if "buttons" in sim:
            svc.on("brain/sim/button", lambda p, t: self.dev["buttons"].press(str(p.get("button"))))
        if "gesture" in sim:
            svc.on("brain/sim/wave", lambda p, t: self.dev["gesture"].wave())

    # ---------- settings (changed from the touchscreen) ----------
    def _load_settings(self) -> dict:
        if self.settings_path and self.settings_path.exists():
            try:
                s = json.loads(self.settings_path.read_text())
                return {k: s[k] for k in ("demo", "snooze_min") if k in s}
            except (ValueError, OSError) as e:
                self.log.warning(f"ignoring {self.settings_path.name}: {e}")
        return {}

    def _change_settings(self, p, now):
        changed = False
        if "snooze_min" in p:
            try:
                mins = max(1, min(30, int(p["snooze_min"])))
            except (TypeError, ValueError):
                mins = self.settings["snooze_min"]
            if mins != self.settings["snooze_min"]:
                self.settings["snooze_min"], changed = mins, True
                self.machine.t.snooze_s = mins * 60
        if "demo" in p and bool(p["demo"]) != self.settings["demo"]:
            self.settings["demo"], changed = bool(p["demo"]), True
            self.clock = DoseClock(self.schedule, now, demo=self.settings["demo"], catch_up_s=config.MISSED_AFTER_S)
            self.history = {k: v for k, v in self.history.items() if not k.startswith("demo")}
        if changed:
            self.log.info(f"settings: {self.settings}")
            self._settings_pub = False
            if self.settings_path:
                self.settings_path.write_text(json.dumps(self.settings, indent=2) + "\n")

    def _command(self, p, now) -> list:
        cmd = p.get("cmd")
        self._last_activity = now
        if cmd == "snooze":
            return [sm.Button("red")]                   # exactly what the red button does
        if cmd == "retry":
            return [sm.Retry()]
        if cmd == "wake":
            self.dev["backlight"].on()
        elif cmd == "settings":
            self._change_settings(p, now)
        elif cmd == "demo_dose":
            self._tries += 1
            dose = self.schedule.dose_now(p.get("user"), now, f"try{self._tries}-{p.get('user')}")
            if dose is None:
                self.log.warning(f"demo_dose: no meds for user {p.get('user')!r}")
                return []
            self.log.info(f"screen started a demo dose for {dose.user}")
            return [sm.DoseDue(dose)]           # waits its turn if another dose is in progress
        else:
            self.log.warning(f"unknown command {p}")
        return []

    def _service_status(self, name, status):
        if self.services.get(name) != status:
            self.log.info(f"{name} is {status}")
        self.services[name] = status

    # ---------- one loop iteration ----------
    def step(self, now=None):
        now = time.time() if now is None else now
        events = []
        while not self.events.empty():
            e = self.events.get_nowait()
            events += self._command(e[1], now) if isinstance(e, tuple) else [e]
        events += [sm.Button(b) for b in self.dev["buttons"].poll()]
        events += [sm.Wave() for _ in self.dev["gesture"].poll()]
        events += [sm.DoseDue(d) for d in self.clock.due(now)]
        events.append(sm.Tick())
        for e in events:
            if isinstance(e, sm.DoseDue):
                self.log.info(f"dose due: {e.dose.dose_id} ({', '.join(m.name for m in e.dose.meds)})")
            if isinstance(e, (sm.Button, sm.Wave)) or (isinstance(e, sm.Presence) and e.present):
                self._last_activity = now
            before = self.machine.state
            actions = self.machine.handle(e, now)
            if self.machine.state != before:
                self.log.info(f"{before} -> {self.machine.state}")
                if before in (sm.IDLE, sm.SNOOZED) and self.machine.dose is not None:
                    self.dev["speaker"].chime()                # a new dose starts: chime, then the reminder
            for a in actions:
                self._do(a, now)
        self._screen(now)
        self._publish_state(now)
        self._publish_today(now)
        if not self._settings_pub:
            self._settings_pub = True
            self.svc.publish("brain/settings", self.settings, retain=True)

    def _do(self, a, now):
        if isinstance(a, sm.Say):
            self.dev["speaker"].say(a.text)
        elif isinstance(a, sm.Leds):
            self.dev["buttons"].set_leds(a.green, a.red)
        elif isinstance(a, sm.Verify):
            self.log.info(f"asking eyes to verify {a.user} ({a.request_id})")
            self.svc.publish("eyes/verify", {"request_id": a.request_id, "user": a.user, "timeout_s": a.timeout_s})
        elif isinstance(a, sm.CancelVerify):
            self.svc.publish("eyes/verify", {"request_id": a.request_id, "cancel": True})
        elif isinstance(a, sm.Dispense):
            self.log.info(f"asking hands to dispense {a.items} ({a.request_id})")
            self.svc.publish("hands/dispense", {"request_id": a.request_id, "items": a.items})
        elif isinstance(a, sm.Log):
            self.log.info(f"log: {a.event} {a.data}")
            status = {"dose_taken": "taken", "dose_missed": "missed", "dose_snoozed": "snoozed",
                      "dispense_failed": "failed"}.get(a.event)
            if status:
                self.history[a.data["dose_id"]] = status
            self.svc.publish("brain/log", {"event": a.event, "time": datetime.fromtimestamp(now).isoformat(timespec="seconds"),
                                           **a.data})
        elif isinstance(a, sm.Wake):
            self._last_activity = now
            self.dev["backlight"].on()

    def _screen(self, now):
        bl = self.dev["backlight"]
        idle = self.machine.state in (sm.IDLE, sm.SNOOZED)
        if idle and not self.machine.present and now - self._last_activity > config.SCREEN_SLEEP_S:
            bl.off()
        elif not idle or self.machine.present:
            bl.on()
        if now - self._last_ambient >= 5:
            self._last_ambient = now
            amb = self.dev["gesture"].ambient()
            if amb is not None:
                f = (min(max(amb, config.AMBIENT_DARK), config.AMBIENT_BRIGHT) - config.AMBIENT_DARK) / \
                    (config.AMBIENT_BRIGHT - config.AMBIENT_DARK)
                bl.level(round(config.BACKLIGHT_MIN + f * (config.BACKLIGHT_MAX - config.BACKLIGHT_MIN)))

    def _publish_state(self, now):
        snap = self.machine.snapshot(now)
        nxt = self.clock.upcoming(now)
        snap.update({"next_dose": {**nxt[0].to_dict(), "name": self.schedule.display_name(nxt[0].user)} if nxt else None, "present": self.machine.present,
                     "services": dict(self.services), "screen_on": self.dev["backlight"].is_on})
        key = json.dumps({k: v for k, v in snap.items() if k != "seconds_left"}, sort_keys=True)
        if key != self._last_state_key or (snap["seconds_left"] is not None and now - self._last_state_pub >= 1):
            self._last_state_key, self._last_state_pub = key, now
            self.svc.publish("brain/state", snap, retain=True)

    def _publish_today(self, now):
        m = self.machine
        current = m.dose.dose_id if m.dose else None
        snoozed = {d.dose_id for d, _ in m.snoozed}
        queued = {d.dose_id for d in m.queue}
        doses = []
        for d in self.clock.today(now):
            if d.dose_id == current:
                status = "now"
            elif d.dose_id in snoozed:
                status = "snoozed"
            elif d.dose_id in self.history:
                status = self.history[d.dose_id]
            elif d.dose_id in queued:
                status = "waiting"
            else:
                status = "upcoming" if d.due > now else "not_recorded"
            doses.append({**d.to_dict(), "time": datetime.fromtimestamp(d.due).strftime("%H:%M"),
                          "name": self.schedule.display_name(d.user), "status": status})
        key = json.dumps(doses, sort_keys=True)
        if key != self._last_today_key:
            self._last_today_key = key
            people = []                                # who the screen's "Start demo" can pick
            for u in self.schedule.users:
                if (dose := self.schedule.dose_now(u, now, "-")):
                    people.append({"user": u, "name": self.schedule.display_name(u),
                                   "meds": [{"name": med.name, "pills": med.pills, "color": med.color}
                                            for med in dose.meds]})
            self.svc.publish("brain/today", {"demo": self.settings["demo"], "doses": doses, "people": people},
                             retain=True)

    # ---------- run ----------
    def run(self, period=0.1):
        self.svc.start()
        try:
            while self.running:
                t0 = time.monotonic()
                self.step()
                time.sleep(max(0.0, period - (time.monotonic() - t0)))
        finally:
            for d in self.dev.values():
                if hasattr(d, "close"):
                    d.close()
            self.svc.stop()


def keyboard(brain: Brain):
    """--sim: g / r / w + Enter"""
    b, g = brain.dev["buttons"], brain.dev["gesture"]
    keys = {}
    if hasattr(b, "press"):
        keys.update(g=lambda: b.press("green"), r=lambda: b.press("red"))
    if hasattr(g, "wave"):
        keys["w"] = g.wave
    for line in sys.stdin:
        k = line.strip().lower()[:1]
        if k in keys:
            keys[k]()
        elif k:
            print("keys: g = green button, r = red button, w = wave")


def main():
    ap = argparse.ArgumentParser(description="Dr. Simi brain service")
    ap.add_argument("--sim", nargs="?", const="all", default="",
                    help="simulate hardware: 'all' (default) or a list like buttons,gesture,speaker,backlight")
    ap.add_argument("--demo", action="store_true", help="fast clock: use the schedule's demo doses (+5 s, +45 s, ...)")
    ap.add_argument("--schedule", default=str(config.SCHEDULE_PATH))
    a = ap.parse_args()

    sim = set(DEVICES) if a.sim == "all" else {s.strip() for s in a.sim.split(",") if s.strip()}
    unknown = sim - set(DEVICES)
    if unknown:
        ap.error(f"unknown device(s) for --sim: {', '.join(unknown)} (choose from {', '.join(DEVICES)})")
    log = get_logger("brain")
    schedule = Schedule.load(a.schedule)
    devices = make_devices(sim, lambda m: log.info(m))
    brain = Brain(schedule, devices, MqttService("brain", mqtt_settings(), logger=log), demo=a.demo,
                  sim=sim, settings_path=config.SETTINGS_PATH)
    log.info(f"schedule: {len(schedule.meds)} meds for {', '.join(schedule.users)}"
             f"{' (DEMO clock)' if brain.settings['demo'] else ''}; simulated: {', '.join(sorted(sim)) or 'nothing'}")
    if sim & {"buttons", "gesture"} and sys.stdin.isatty():
        threading.Thread(target=keyboard, args=(brain,), daemon=True).start()
        log.info("keys: g = green button, r = red button, w = wave (+ Enter)")

    def stop(*_):
        brain.running = False
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    brain.run()


if __name__ == "__main__":
    main()
