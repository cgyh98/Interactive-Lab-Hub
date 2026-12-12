#!/usr/bin/env python3
"""
Screenshots of every touchscreen screen, for the README (no Pi needed).

Starts a private Mosquitto + the real screen app, publishes one brain state at a time (built from
brain/schedule.json), and captures the page at 800 x 480 with headless Chrome.

  python3 tools/screenshots.py                 # -> dr-simi/media/screens/*.png
  python3 tools/screenshots.py --out /tmp/x

Needs: mosquitto, Google Chrome (or Chromium), the ui venv.
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

UI = Path(__file__).resolve().parents[1]
DRSIMI = UI.parent
CHROME = next((p for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                           shutil.which("chromium") or "", shutil.which("google-chrome") or "") if p and Path(p).exists()), None)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def scenes(now):
    sched = json.loads((DRSIMI / "brain" / "schedule.json").read_text())
    names = {u: (v or {}).get("name") or u.capitalize() for u, v in sched["users"].items()}
    meds = {m["name"]: m for m in sched["meds"]}

    def dose(user, due, dose_id="today-gabi"):
        mine = next(d["meds"] for d in sched["demo"] if d["user"] == user)
        return {"dose_id": dose_id, "user": user, "due": due,
                "meds": [{"name": n, "gate": meds[n]["gate"], "pills": meds[n]["pills"], "color": meds[n]["color"]}
                         for n in mine]}

    g = dose("gabi", now)
    base = {"user": "gabi", "name": names["gabi"], "dose_id": g["dose_id"], "dose": g, "reason": None,
            "seen_user": None, "seen_name": None, "progress": {}, "seconds_left": None, "snoozed": [], "queued": [],
            "next_dose": None, "present": True, "services": {"eyes": "online", "hands": "online"}, "screen_on": True}
    idle = {**base, "state": "IDLE", "user": None, "name": None, "dose_id": None, "dose": None,
            "next_dose": {**dose("jacey", now + 2 * 3600 + 15 * 60, "today-jacey"), "name": names["jacey"]}}
    people = [{"user": d["user"], "name": names[d["user"]],
               "meds": [{"name": n, "pills": meds[n]["pills"], "color": meds[n]["color"]} for n in d["meds"]]}
              for d in sched["demo"]]
    # today's real schedule (one row per user + time); earlier than now = taken, later = upcoming
    rows = {}
    for m in sched["meds"]:
        for t in m["times"]:
            rows.setdefault((t, m["user"]), []).append(m)
    clock = time.strftime("%H:%M", time.localtime(now))
    today = {"demo": False, "people": people, "doses": [
        {"dose_id": f"{u}-{t}", "user": u, "due": now, "name": names[u], "time": t,
         "status": "taken" if t < clock else "upcoming",
         "meds": [{"name": m["name"], "gate": m["gate"], "pills": m["pills"], "color": m["color"]} for m in ms]}
        for (t, u), ms in sorted(rows.items())]}
    gates = [m["gate"] for m in g["meds"]]
    return [
        ("1_idle", "", idle),
        ("2_dose_due", "", {**base, "state": "DOSE_DUE"}),
        ("3_verifying", "", {**base, "state": "VERIFYING"}),
        ("4_not_recognized", "", {**base, "state": "VERIFY_FAILED", "reason": "unknown_face"}),
        ("5_press_green", "", {**base, "state": "AWAIT_CONFIRM", "seconds_left": 52}),
        ("6_dispensing", "", {**base, "state": "DISPENSING", "progress": {
            str(gates[0]): {"done": 1, "total": 1}, **{str(x): {"done": 0, "total": 1} for x in gates[1:]}}}),
        ("7_done", "", {**base, "state": "DONE"}),
        ("8_today", "&view=today", idle),
        ("9_start_demo", "&view=demo", idle),
        ("10_settings", "&view=settings", idle),
    ], today


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(DRSIMI / "media" / "screens"))
    a = ap.parse_args()
    mosq = shutil.which("mosquitto") or "/opt/homebrew/sbin/mosquitto"
    if not CHROME or not Path(mosq).exists():
        sys.exit("needs mosquitto and Google Chrome / Chromium")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    mport, wport = free_port(), free_port()
    env = {**os.environ, "DRSIMI_MQTT_HOST": "127.0.0.1", "DRSIMI_MQTT_PORT": str(mport), "DRSIMI_TOPIC_PREFIX": "shots"}
    procs = [subprocess.Popen([mosq, "-p", str(mport)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    time.sleep(0.5)
    procs.append(subprocess.Popen([sys.executable, str(UI / "app.py"), "--port", str(wport)], env=env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    time.sleep(2)

    def pub(topic, payload):
        subprocess.run([shutil.which("mosquitto_pub") or "mosquitto_pub", "-p", str(mport), "-r",
                        "-t", f"shots/{topic}", "-m", payload if isinstance(payload, str) else json.dumps(payload)], check=True)

    try:
        now = time.time()
        shots, today = scenes(now)
        pub("brain/status", "online")
        pub("brain/settings", {"demo": False, "snooze_min": 5})
        pub("brain/today", today)
        for name, view, state in shots:
            pub("brain/state", state)
            time.sleep(0.3)
            png = out / f"{name}.png"
            subprocess.run([CHROME, "--headless=new", "--hide-scrollbars", "--window-size=800,480",
                            "--timeout=4000", f"--screenshot={png}",
                            f"http://127.0.0.1:{wport}/?kiosk{view}"], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(png)
    finally:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
