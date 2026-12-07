# Dr. Simi — project guide for Claude Code

> **One file with everything:** the project, the physical design, the software plan, and the full source of the
> face recognition service (Appendix A). Put it at `dr-simi/CLAUDE.md` in the repo
> (`kakiko1111/Interactive-Lab-Hub`, branch `Fall2026`). Claude Code reads it automatically when working in `dr-simi/`.

## 1. What we're building

**Dr. Simi** is an intelligent pill dispenser, our final project for Interactive Device Design (Cornell Tech, Fall 2026).
When a dose is due, the device lights up and speaks a reminder. The camera checks it's the right person,
the green button lights up, the user presses it, and the right pills drop into a tray.

**Team:** Gabriela Yaulli (software: computer vision, sensors, integration), Jacey Hu (3D printing / laser cutting),
Edmond Kong (hardware assembly). The software lives here.

**User flow (the demo):**
1. The camera sees someone (or they touch the screen / press a button) → the screen wakes up
2. A dose comes due → screen + spoken reminder ("Hi Gabi, time for your Vitamin D")
3. The camera verifies the user's face → **green** button lights up (or **red** if it's not the right person)
4. The user presses green → the gates for each medication drop the right number of pills into the tray
5. The screen confirms, and the dose is logged as taken (or missed / snoozed)

## 2. Hardware (already built)

**3 Raspberry Pis talking over MQTT** (the servo scripts target a Pi 5 on Raspberry Pi OS Bookworm; check the other two):

| Pi | Role | Hardware |
|---|---|---|
| **Eyes** | Face recognition, presence | USB webcam (~55 × 100 × 45 mm, behind a lens hole) |
| **Hands** | Dispensing | PCA9685 servo board (I2C 0x40), **3 servos** (SG90 / MS18) on **channels 0, 1, 2**, one per pill gate, with a separate 5V servo supply |
| **Brain** | Schedule, UI, alarms, coordination | **Hosyond 5" MIPI DSI touchscreen, 800 × 480**, capacitive (basically single-touch), PWM backlight · **2 SparkFun Qwiic LED buttons** (green + red) · ~~**APDS-9960** gesture/proximity/light sensor (Qwiic)~~ (dropped 2026-12-07, see §2b) · **speaker** (USB or I2S) |

**I2C addresses on the brain Pi's Qwiic chain:** APDS-9960 = `0x39` (fixed). Qwiic Button default = `0x6F`.
**Both buttons ship as 0x6F**, so change one (e.g. red → `0x6E`) with the SparkFun library's `set_I2C_address()` before chaining them.

**Pill gates (mechanical, done):** each gate is a swinging disc with one pocket, under a tube of Tic Tacs (our "pills").
**0° = LOAD** (pocket under the tube, one pill falls in) and **90° = DROP** (pocket over the exit, the pill falls into the funnel → tray).
Servo pulse range is **500–2400 µs**, actuation range 180°. These values are proven in `code/demo_one_gate.py`, so **don't change the
motion logic without testing on hardware**. One `dispense_one()` = LOAD → DROP → small shake → LOAD (~2.5 s).
Each gate = one medication (gate 0, 1, 2), with 3 Tic Tac colors for the demo.

**Not using:** joystick, PIR sensor, LSM6DS3 IMU (decided against them).

## 2b. Physical design reference (built, so match the code to it)

### Dispensing mechanism: 3 identical "gates"
Each gate is a stack, bottom → top:
```
  tube (Tic Tacs stacked flat, single file)    13 × 8 mm inner slot, 118 mm tall, viewing slit on the front
  top plate   50 × 50 × 3 mm   slot 13.5 × 8.5 mm under the tube (chamfered underneath)
  disc        Ø40 × 5.5 mm     ONE pocket 13.5 × 8.5 mm at r = 13 mm; double-arm servo horn glued in a recess underneath
  bottom plate 50 × 50 × 3 mm  exit slot 90° from the tube slot, 6 mm posts set the disc gap
  servo mount  SG90 hangs through it by its tabs
  gate shelf   (laser cut) 4 × M3 × 30 screws + nuts through the whole stack
```
- **How it dispenses:** at 0° the pocket is under the tube and one pill falls in. At 90° the pocket is over the exit slot and the pill falls into the funnel, then the tray.
  The tube and exit never line up, so no pills can fall straight through. The disc is one pill thick, so only one pill fits per cycle.
- **Pills:** Tic Tacs (~12 × 7 × 5 mm), 3 colors = 3 "medications".
- **Gate positions in the box** (X from left, Y from front, mm): servo axes at X = 42 / 100 / 158, Y = 55. Tubes at X = 29 / 87 / 145. Gate 0 is the left one.
- One shared **funnel** (hangs from the gate shelf on 2 standoffs) collects all 3 exits → **tray** behind the front opening.

### Box (laser cut, 3 mm, finger joints): 260 W × 320 H × 160 D mm
- Inside: a vertical **divider** at X = 190 splits it into a **left column** (pill gates, funnel, screen, tray) and a **right column** (camera, speaker, buttons).
- Shelves: gate shelf (left, top at Z = 172), camera shelf (right, Z = 210), speaker shelf (right, Z = 120). Removable back panel (4 screws).
- 3 refill holes in the top panel, right above the tubes.
- **Front panel** (from its top-left corner, mm):

| Feature | Position | Size |
|---|---|---|
| APDS-9960 window | center (20, 17) | 10 × 6 |
| Clear pill window (see the tubes + gates) | x 10–186, y 30–143 | 176 × 113 |
| Touchscreen | center (100, 209) | 121.6 × 78.4 cutout |
| Pill tray opening | x 60–140, y 268–308 | 80 × 40 |
| Camera lens hole | center (225, 40) | Ø20 |
| Speaker grille | around (225, 160) | 4 × 6 holes Ø3 |
| Green button / red button | (225, 225) / (225, 262) | Ø15 |

```
 ┌──────────────────────────────┬──────────┐
 │ [APDS]                       │  (cam)   │
 │ ┌──────────────────────────┐ │          │
 │ │ |▭|      |▭|      |▭|    │ │ ::::::   │ speaker
 │ │ [==]     [==]     [==]   │ │ ::::::   │
 │ └──────────────────────────┘ │          │
 │      ┌──────────────┐        │   (G)    │
 │      │  5" screen   │        │   (R)    │
 │      └──────────────┘        │          │
 │         ┌──────────┐         │          │
 │         │   tray   │         │          │
 └─────────┴──────────┴─────────┴──────────┘
```

### Parts list (electronics)
| Part | Notes |
|---|---|
| 3 × Raspberry Pi | eyes / hands / brain |
| 3 × SG90 (or MS18) 9g servos | metal-gear MG90S is a drop-in spare. MG90D only turns ~90°, so avoid it |
| PCA9685 servo board | I2C 0x40, servos on channels 0–2, **separate 5V supply for the servos, ground shared with the Pi** |
| Hosyond 5" MIPI DSI touchscreen, 800 × 480 | module 121.1 × 77.9 mm, powered through the ribbon, plug and play on a fresh Pi OS. Use the Pi 5 ribbon if the brain is a Pi 5. PWM backlight |
| USB webcam | ~55 W × 100 H × 45 D mm, on the camera shelf behind the lens hole |
| Speaker | ~45 W × 80 H × 31 D mm (USB, or an I2S amp like MAX98357A) |
| 2 × SparkFun Qwiic LED buttons | green + red, Qwiic chain on the brain Pi, change one address |
| ~~APDS-9960 (Qwiic)~~ | **Dropped 2026-12-07.** Was for wave-to-wake + auto-brightness; see the decisions below |

### Design decisions already made (don't reopen without asking)
- Swinging-disc gate on regular 180° servos (not a full-rotation gacha wheel / steppers).
- Touchscreen replaces the joystick. **Physical green/red buttons stay** as the confirm step.
- Presence = **camera only** (no PIR, no IMU). **APDS-9960 dropped (2026-12-07):** on the brain Pi its proximity only reacted
  when the sensor was covered (1–3 at 5 cm with library defaults; max LED boost + gain just saturated), and the camera,
  touchscreen and buttons already wake the screen. The brain runs it as the stand-in (`DRSIMI_BRAIN_ARGS="--sim gesture"`
  in the brain Pi's `.env`): no wave-to-wake, fixed screen brightness. The code (`brain/devices/gesture.py`,
  `brain/tools/apds_check.py`) stays, so it can come back as a bonus. The front-panel window can stay or be left blank.
- Speaker with spoken reminders (not just a buzzer).
- Fabrication files (STL, laser DXF/SVG/PDF, OpenSCAD + panel generator) exist. Gabriela has them as `dr-simi-fabrication.zip`, which belongs in `dr-simi/fabrication/`.

## 3. What's in the repo now

```
dr-simi/
  code/
    servo_test.py        # gpiozero, GPIO18: move to an angle / repeat dispense cycles (early test)
    servo_check.py       # gpiozero, GPIO18: guided zero + sweep + cycles check
    servo_check_hat.py   # PCA9685 (adafruit_servokit): same guided check, any channel, "zero" mode for attaching horns
    demo_one_gate.py     # PCA9685: WORKING one-gate demo, menu + fast "prescription" schedule. Reference for dispense motion.
```
The last commit says "code and fabrication files", but **only `code/` was committed**. The eyes code is in Appendix A of this file, and the fabrication bundle is optional. See §5, step 0.

## 4. Target architecture

```
                 MQTT broker (see §4.1)
   ┌──────────────┬──────────┴───────────┬───────────────┐
 EYES Pi        HANDS Pi                BRAIN Pi
 eyes/          hands/                  brain/
 camera →       PCA9685 →               schedule + state machine
 face verify    3 gates                 touchscreen UI (kiosk), Qwiic buttons,
 presence                               APDS-9960, speaker / TTS
```
The brain is the only one that decides anything. Eyes and hands are simple services that answer requests.

### 4.1 Broker
Two options (make it a setting, `DRSIMI_MQTT_HOST`):
- **Local Mosquitto on the brain Pi** (preferred for the demo: no dependency on campus Wi-Fi). Needs `listener 1883` + `allow_anonymous true` in `/etc/mosquitto/conf.d/drsimi.conf`.
- **The class broker** `farlab.infosci.cornell.edu:1883` (what Lab 6 used, see `Lab 6/gossip.py` for how it connects/authenticates). If used, set the topic prefix to `IDD/drsimi` so we don't collide with other teams.
- **Never commit credentials.** Read them from environment variables / a git-ignored `.env`.

### 4.2 MQTT contract (JSON payloads, prefix default `drsimi`, configurable)

**Eyes (already implemented, see §5 step 0):**
| Topic | Dir | Payload |
|---|---|---|
| `drsimi/eyes/verify` | brain→eyes | `{"request_id","user","timeout_s"}` (`user: null` = any enrolled user; `{"request_id","cancel":true}`) |
| `drsimi/eyes/result` | eyes→brain | `{"request_id","verified","user","expected","score","reason","seconds"}`. reason ∈ ok, no_face, unknown_face, wrong_user, busy, no_users, not_enrolled |
| `drsimi/presence` | eyes→brain | `{"present","faces"}` (retained) |
| `drsimi/eyes/seen` | eyes→brain | `{"user","score"}` every ~3 s while idle |
| `drsimi/eyes/status` | eyes→brain | `"online"` / `"offline"` (retained + last will) |

**Hands (to build):**
| Topic | Dir | Payload |
|---|---|---|
| `drsimi/hands/dispense` | brain→hands | `{"request_id","items":[{"gate":0,"count":1},{"gate":2,"count":2}]}` |
| `drsimi/hands/progress` | hands→brain | `{"request_id","gate","done","total"}` after each pill |
| `drsimi/hands/result` | hands→brain | `{"request_id","ok":true,"dispensed":[{"gate":0,"count":1}],"error":null}` |
| `drsimi/hands/status` | hands→brain | `"online"` / `"offline"` (retained + last will) |

**Brain (to build, mostly for debugging/logging):**
| Topic | Dir | Payload |
|---|---|---|
| `drsimi/brain/state` | brain→all | `{"state","user","dose_id"}` (retained) |
| `drsimi/brain/log` | brain→all | `{"event":"dose_taken"\|"dose_missed"\|"dose_snoozed"\|"verify_failed", ...}` |

Rules: every request carries a `request_id`, every service publishes `status` with a last will, and the brain
times out requests (eyes: `timeout_s + 5`, hands: `8 s × pills + 5`; the real gate motion takes ~6.9 s per pill).

## 5. Work plan (do in order, keep each step runnable)

### Step 0: create the eyes service from the appendix
- If `dr-simi/eyes/` doesn't exist, **create every file in Appendix A exactly as written** (same paths, same content). Then run `python3 -m pytest -q` inside `dr-simi/eyes/`, which should give 10 passed.
- Fabrication files: if Gabriela adds `dr-simi-fabrication.zip`, unzip it into `dr-simi/fabrication/`. Otherwise skip it, since it isn't needed for the software.

### Step 1: repo structure + shared config
```
dr-simi/
  CLAUDE.md            # this file
  README.md            # project write-up for the class (see step 7)
  shared/              # tiny shared helpers: MQTT connect (env-based host/creds/prefix), JSON publish, logging
  eyes/                # from step 0
  hands/
  brain/
  code/                # keep as-is (calibration + one-gate demo scripts)
  fabrication/
  scripts/             # run_all_sim.sh, install scripts, systemd units
```
- One `requirements.txt` per service. Use a **venv per service** (`python3 -m venv .venv --system-site-packages` on the Pi, so system GPIO/lgpio packages are visible).
- **paho-mqtt:** the eyes code uses **paho-mqtt ≥ 2.0** (`mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, ...)`). Lab 6 pinned `<2.0`. Use **≥2.0 for everything in `dr-simi/`** and keep Lab 6 untouched.
- Every service gets a `--sim` flag (fake hardware) so the whole system runs on a laptop with a local broker.

### Step 2: hands service (`hands/`)
- Port the motion from `code/demo_one_gate.py` into `hands/gates.py`: `Gate(channel, load, drop, shake)` with `dispense_one()`.
  Per-gate calibration in `hands/config.py` (some gates may need LOAD/DROP swapped or ±few degrees). Defaults are LOAD=0, DROP=90, pulse 500–2400.
- `hands/hands.py`: MQTT service following the contract. Dispense **one pill at a time**, gates **sequentially** (never two servos moving at once, to keep the power draw low).
  Publish progress after each pill. Release the servos (`angle=None`) when idle so they don't buzz.
- A `SimGate` that just sleeps/logs for `--sim`.
- `hands/calibrate.py`: wrap `servo_check_hat.py` behavior for all 3 channels (zero mode for attaching horns, sweep test).
- **Acceptance:** `mosquitto_pub -t drsimi/hands/dispense -m '{"request_id":"t1","items":[{"gate":1,"count":2}]}'` drops 2 pills from gate 1 and publishes progress + result.

### Step 3: brain core (`brain/`, no UI yet)
- `brain/schedule.json` (or YAML): users + medications. Each med has `name`, `gate`, `pills`, `times` (HH:MM), `user`, color.
  Ship a **demo schedule** plus a **fast-clock demo mode** (like `PRESCRIPTION` in `demo_one_gate.py`: doses at +5 s, +15 s, …).
- `brain/state_machine.py`: a pure, testable state machine:
  `IDLE → DOSE_DUE (alarm on) → VERIFYING → AWAIT_CONFIRM (green lit) → DISPENSING → DONE → IDLE`.
  Plus `SNOOZED` (red button / snooze on screen, re-alarm after N min), `MISSED` (no action within M min), and `VERIFY_FAILED` (red lit, retry allowed).
  Presence or a wave wakes the screen in IDLE. Several meds due at once = one dose with multiple items.
- `brain/io/`: interfaces + sim versions for `Buttons` (Qwiic, `sparkfun-qwiic-button`), `Gesture` (APDS-9960: proximity for wave-to-wake,
  ambient light for screen brightness; gestures are a bonus), `Speaker` (TTS with `espeak-ng` or `piper`, plus short sound files), and `Backlight`.
- `brain/brain.py`: wires schedule + state machine + MQTT (eyes, hands) + IO.
- **Acceptance:** with `--sim` for all three services on a laptop, a demo dose goes through verify → confirm → dispense → done, logged on `drsimi/brain/log`.

### Step 4: touchscreen UI
- 800 × 480, touch only (no keyboard), **big tap targets (≥ 64 px)**, high contrast, no swipes or pinches (the panel is basically single-touch).
- Recommended: a small **Flask + Socket.IO** app on the brain Pi (same stack as `Lab 6/app.py`), shown fullscreen in **Chromium kiosk mode**
  (`chromium-browser --kiosk --noerrdialogs http://localhost:5000`). Pygame is the fallback if Chromium is too heavy.
- Screens: **Idle** (clock + next dose + time until it) · **Dose due** (med names, colors, pill counts, "Look at the camera") ·
  **Verified** ("Press the green button") · **Dispensing** (progress per gate) · **Done** · **Not you?** (red, retry) · **Schedule** (today's doses, taken/missed) ·
  **Settings** (demo mode on/off, snooze length).
- Visual identity: friendly, calm, readable at arm's length. Med colors match the Tic Tac colors in each tube.

### Step 5: integration on the real Pis
- `scripts/` with a systemd unit per service (pattern: `eyes/systemd/drsimi-eyes.service`) and a Chromium kiosk autostart on the brain.
- `scripts/run_all_sim.sh`: starts Mosquitto + the 3 services in `--sim` on one machine.
- Bring-up order: broker → hands (calibrate each gate) → eyes (enroll the team) → brain.

### Step 6: tests
- `pytest` in each service. Logic (state machine, schedule, verifier, dispense queue) must be testable **without hardware or a broker**.
- One end-to-end test with a real local Mosquitto + all services in `--sim` (the eyes tests already show the pattern).

### Step 7: class documentation (`dr-simi/README.md`)
The IDD final needs a write-up: idea, team roles (balanced, per the course rules), design process/sketches, fabrication,
software architecture (the diagram in §4), what worked, what didn't, and a demo video. Draft it from the code and this file.
Leave clear `TODO(team)` spots for photos/video and anything only the team knows. **Don't invent results.**

## 6. The eyes service (already written: `dr-simi/eyes/`)
- OpenCV **YuNet** (detection) + **SFace** (recognition). The models (~38 MB, `.onnx`) download on first run into `eyes/models/` (git-ignored).
- `enroll.py --name gabi` (camera) / `--from-folder` / `--list` / `--remove` / `--test` (live scores to tune `MATCH_THRESHOLD`, default 0.40).
- `eyes.py` = the service (see §4.2). Verify = the same user matches **3 fresh frames in a row** before the timeout.
- Only embeddings are stored (`eyes/data/faces.npz`, git-ignored). **No face photos in the repo, ever.**
- `logic.py` (Verifier, PresenceTracker) is pure and tested. `tests/test_eyes.py` runs with fake camera/engine/MQTT.
- Known limit: no liveness check (a printed photo can pass). Fine for the prototype, so mention it in the write-up.
- **Not yet tested with the real models / real faces.** That's the first thing to check on the eyes Pi.

## 7. Conventions
- Python 3.11, type hints where useful, small modules, no heavy frameworks.
- **Hardware behind an interface with a sim version.** Import hardware libraries (`adafruit_servokit`, `qwiic_button`, APDS libraries) lazily inside the real class, so `--sim` works on a laptop.
- Config: one `config.py` per service + environment variables for host/credentials/topic prefix.
- Logs: `[HH:MM:SS] [service] message`, human-readable (we watch them during the demo).
- Keep the existing `code/*.py` scripts working (they're our calibration tools).
- Commits: small, descriptive, one step at a time. Don't touch other labs' folders.
- **Ask before:** changing gate angles/pulse widths, changing the MQTT contract, adding big dependencies, or anything that needs new hardware.

## 8. Open questions (ask Gabriela when they come up)
**Decided (2026-12-06):** broker = local Mosquitto on the **brain Pi** · speaker = **USB** · voice = **piper** ·
eyes Pi is up (`frambuesa2`, systemd `drsimi-eyes`, gabi + jacey + edmond enrolled) · the brain is built and tested on a laptop
with `--sim` until the brain Pi is set up.
**Decided (2026-12-07):** APDS-9960 dropped (see §2b, design decisions).
**Decided (2026-12-07):** **eyes runs on the brain Pi** (one Pi does brain + eyes; the webcam is plugged into it, mounted
sideways → `DRSIMI_EYES_ROTATE=270` in its `.env`). `scripts/brain_boot.sh install` adds `drsimi-eyes` when `eyes/.venv` exists.
The old eyes Pi (`frambuesa2`) is retired — its `drsimi-eyes` must stay disabled (same MQTT client id), so it could become the hands Pi.
Faces are enrolled on the brain Pi's camera: gabi, jacey, edmond (verified 0.80 / 0.74 / 0.94).
**Decided (2026-12-07):** **hands runs on Jacey's Pi** (`jacey-pi`, PCA9685 at 0x40) as systemd `drsimi-hands` from
`~/drsimi/dr-simi/hands`, angles + motion from her `code/dr_simi_config.py` / `demo_dr_simi.py` (gate 1 = LOAD 1 / DROP 90; Jacey had 58).
The brain Pi's `drsimi-sim-hands` is disabled. Full demo verified end to end on the real hardware (verify → green → 3 pills → taken).

Still open:
- Pi hostnames/IPs on the demo network.
- Real demo schedule: which users, which "meds" per gate, colors.
- Snooze length / missed-dose window.

---

## Appendix A: eyes service source (`dr-simi/eyes/`)
Create each file below at `dr-simi/eyes/<path>` with exactly this content. Also create the empty folders `models/` and `data/`, each with a `.gitkeep`.

### `README.md`
````markdown
# Dr. Simi — "eyes" Pi (face recognition)

Runs on the Pi with the camera. It tells the brain Pi **who is in front of the device**
and answers **"is this the right person?"** before a dose is dispensed.

- **Detection:** YuNet. **Recognition:** SFace. Both are built into OpenCV, fast enough on a Pi 4/5, no GPU needed.
- Only face **embeddings** (128 numbers per sample) are stored, in `data/faces.npz`. No photos are saved.
- Talks to the brain Pi over **MQTT**, like Lab 6.

```
camera ─► eyes.py ──MQTT──► brain Pi (screen, buttons, schedule)
             ▲                    │
             └──── verify request ┘   → green button lights up if verified
```

---

## 1. Setup (on the eyes Pi)

```bash
cd ~/drsimi_eyes
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

The first run downloads the two models (~38 MB total) into `models/`. If the Pi has no internet,
download them on a laptop and copy them in:
- `face_detection_yunet_2023mar.onnx`
- `face_recognition_sface_2021dec.onnx`

(both from github.com/opencv/opencv_zoo, links in `config.py`)

**MQTT broker:** one Pi runs it (the brain Pi is a good choice):
```bash
sudo apt install -y mosquitto mosquitto-clients
# allow the other Pis to connect (Mosquitto 2 only listens locally by default):
echo -e "listener 1883\nallow_anonymous true" | sudo tee /etc/mosquitto/conf.d/drsimi.conf
sudo systemctl restart mosquitto
```
Then set `MQTT_HOST` in `config.py` (on the eyes Pi) to the brain Pi's IP address.

## 2. Enroll users

```bash
python3 enroll.py --name gabi          # look at the camera, move your head slightly
python3 enroll.py --name jacey
python3 enroll.py --list
python3 enroll.py --remove jacey
python3 enroll.py --name edmond --from-folder photos/edmond   # or from photos (one face per photo)
```
Enroll in the same spot and light as the demo. More variety = better: a few with and without glasses, and so on.

## 3. Check & tune

```bash
python3 enroll.py --test               # prints live scores: -> gabi   gabi=0.62  jacey=0.18
```
- Same person usually scores **0.45–0.75**, a different person **below 0.3**.
- `MATCH_THRESHOLD` in `config.py` defaults to **0.40**. Too many "unknown" for the right person? Lower it a bit (0.36). Wrong person accepted? Raise it.

## 4. Run

```bash
python3 eyes.py              # Ctrl+C to stop
python3 eyes.py --debug      # also saves /tmp/eyes_debug.jpg every second (boxes + name)
```
Test the whole loop from the brain Pi (or any computer on the broker):
```bash
python3 brain_example.py gabi    # -> result: {'verified': True, 'user': 'gabi', ...}
```
Or watch the raw messages: `mosquitto_sub -h <broker-ip> -t 'drsimi/#' -v`

**Start at boot:** see `systemd/drsimi-eyes.service` (edit the paths if your user isn't `pi`).

---

## MQTT messages (for the brain code)

| Topic | Direction | Payload |
|---|---|---|
| `drsimi/eyes/verify` | brain → eyes | `{"request_id": "42", "user": "gabi", "timeout_s": 10}` (`user: null` = any enrolled user; `{"request_id": "42", "cancel": true}` to cancel) |
| `drsimi/eyes/result` | eyes → brain | `{"request_id": "42", "verified": true, "user": "gabi", "expected": "gabi", "score": 0.61, "reason": "ok", "seconds": 1.4}` |
| `drsimi/presence` | eyes → brain | `{"present": true, "faces": 1}` (retained), use it to wake the screen |
| `drsimi/eyes/seen` | eyes → brain | `{"user": "gabi", "score": 0.58}`, who's in front while idle (every ~3 s) |
| `drsimi/eyes/status` | eyes → brain | `online` / `offline` (retained, also sent automatically if the eyes Pi drops off) |

`reason` values: `ok` · `no_face` (nobody in view) · `unknown_face` (a face, but not enrolled) ·
`wrong_user` (a different enrolled person) · `busy` (another check in progress) · `no_users` · `not_enrolled`

`verify_user()` in `brain_example.py` is ready to copy into the brain's code.

### How a verification decides
The biggest (closest) face is checked on every new frame. The expected user must match
**3 frames in a row** (`CONFIRM_FRAMES`) with a score ≥ `MATCH_THRESHOLD`. If that doesn't
happen before `timeout_s`, the answer is `verified: false` with a reason.

---

## Files

| File | What it is |
|---|---|
| `config.py` | All settings: camera, thresholds, MQTT broker and topics |
| `eyes.py` | The service (run this) |
| `enroll.py` | Add, list, remove users and live-test scores |
| `face_engine.py` | YuNet detection + SFace embeddings, downloads the models |
| `face_db.py` | Stores embeddings per user, finds the best match |
| `logic.py` | Verify and presence decision logic (no camera, easy to test) |
| `camera.py` | Background camera reader that always gives a fresh frame |
| `brain_example.py` | How the brain Pi asks for a verification |
| `tests/` | `python3 -m pytest -q`, runs without a camera |

## Known limits (worth saying in the demo)
- **A printed photo of an enrolled face can fool it.** There's no liveness check. Fine for a class prototype, but a real product would need one (blink detection or a depth camera).
- Strong backlight (a window behind the user) hurts detection. Light the face from the front.
- Faces smaller than `MIN_FACE_PX` (70 px, about 1–1.5 m away with a 640×480 webcam) are ignored on purpose.
````

### `requirements.txt`
```text
opencv-python-headless>=4.8   # use opencv-python instead if you want --preview windows
numpy>=1.23
paho-mqtt>=2.0
pytest>=7                     # only for running the tests
```

### `.gitignore`
```text
.venv/
__pycache__/
models/*.onnx
data/faces.npz
```

### `config.py`
```python
"""
Dr. Simi "eyes" Pi — settings.
Edit these values; everything else reads from here.
"""
from pathlib import Path

BASE = Path(__file__).resolve().parent

# ---------------- camera ----------------
CAMERA_INDEX = 0          # /dev/video0 (USB webcam). Try 1 if it doesn't open.
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
ROTATE_180 = False        # set True if the camera is mounted upside down

# ---------------- models (downloaded on first run) ----------------
MODEL_DIR = BASE / "models"
DETECTOR_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
                "face_detection_yunet/face_detection_yunet_2023mar.onnx")
RECOGNIZER_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
                  "face_recognition_sface/face_recognition_sface_2021dec.onnx")

# ---------------- face detection / recognition ----------------
DETECT_SCORE = 0.8        # YuNet confidence to count as a face
MIN_FACE_PX = 70          # ignore faces smaller than this (too far away)
MATCH_THRESHOLD = 0.40    # SFace cosine similarity to accept a match
                          # (OpenCV suggests 0.363; higher = stricter. Tune it with `python3 enroll.py --test`)
CONFIRM_FRAMES = 3        # same person must match this many frames in a row
VERIFY_TIMEOUT_S = 10.0   # default time to find the user after a verify request

# ---------------- face database ----------------
DB_PATH = BASE / "data" / "faces.npz"   # embeddings only, no photos are stored
SAMPLES_PER_USER = 15

# ---------------- presence (wake the screen) ----------------
PRESENCE_ON_FRAMES = 2    # face seen in this many frames in a row -> present
PRESENCE_OFF_S = 4.0      # no face for this long -> not present
IDLE_FPS = 4              # processing rate when nobody asked for a verification
ANNOUNCE_SEEN = True      # also say who is in front of the camera (when idle)
ANNOUNCE_EVERY_S = 3.0

# ---------------- MQTT ----------------
MQTT_HOST = "localhost"   # IP of the Pi running the broker (e.g. the brain Pi)
MQTT_PORT = 1883
MQTT_CLIENT_ID = "drsimi-eyes"
TOPIC_PREFIX = "drsimi"

TOPIC_VERIFY_REQ = f"{TOPIC_PREFIX}/eyes/verify"   # brain -> eyes
TOPIC_VERIFY_RES = f"{TOPIC_PREFIX}/eyes/result"   # eyes -> brain
TOPIC_PRESENCE = f"{TOPIC_PREFIX}/presence"        # eyes -> brain (retained)
TOPIC_SEEN = f"{TOPIC_PREFIX}/eyes/seen"           # eyes -> brain
TOPIC_STATUS = f"{TOPIC_PREFIX}/eyes/status"       # online / offline (retained)
```

### `face_engine.py`
```python
"""
Face detection (YuNet) + face embeddings (SFace), both built into OpenCV.
Models are small ONNX files downloaded once into models/.
"""
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

import config


def _download(url: str, dest: Path, min_bytes: int) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    print(f"Downloading {dest.name} ...")
    try:
        urllib.request.urlretrieve(url, tmp)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Couldn't download {dest.name} ({e}). Check the Pi's internet connection, "
                           f"or download it by hand from {url} and put it in {dest.parent}/") from None
    if tmp.stat().st_size < min_bytes:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Download of {dest.name} looks wrong (too small). "
                           f"Download it by hand from {url} into {dest.parent}/")
    tmp.rename(dest)


def ensure_models(model_dir: Path = config.MODEL_DIR):
    det = model_dir / "face_detection_yunet_2023mar.onnx"
    rec = model_dir / "face_recognition_sface_2021dec.onnx"
    if not det.exists():
        _download(config.DETECTOR_URL, det, min_bytes=100_000)
    if not rec.exists():
        _download(config.RECOGNIZER_URL, rec, min_bytes=10_000_000)
    return det, rec


@dataclass
class Face:
    box: tuple          # x, y, w, h (pixels)
    score: float        # detector confidence
    raw: np.ndarray     # YuNet row (needed for alignment)

    @property
    def size(self) -> int:
        return int(min(self.box[2], self.box[3]))


class FaceEngine:
    def __init__(self, model_dir: Path = config.MODEL_DIR):
        det, rec = ensure_models(model_dir)
        self.detector = cv2.FaceDetectorYN.create(
            str(det), "", (config.FRAME_WIDTH, config.FRAME_HEIGHT),
            score_threshold=config.DETECT_SCORE, nms_threshold=0.3, top_k=10)
        self.recognizer = cv2.FaceRecognizerSF.create(str(rec), "")
        self._size = None

    def detect(self, frame: np.ndarray) -> list:
        h, w = frame.shape[:2]
        if self._size != (w, h):
            self.detector.setInputSize((w, h))
            self._size = (w, h)
        _, rows = self.detector.detect(frame)
        faces = []
        if rows is not None:
            for r in rows:
                f = Face(box=tuple(int(v) for v in r[:4]), score=float(r[14]), raw=r)
                if f.size >= config.MIN_FACE_PX:
                    faces.append(f)
        # biggest (closest) face first
        faces.sort(key=lambda f: f.box[2] * f.box[3], reverse=True)
        return faces

    def embed(self, frame: np.ndarray, face: Face) -> np.ndarray:
        crop = self.recognizer.alignCrop(frame, face.raw)
        feat = self.recognizer.feature(crop).flatten().astype(np.float32)
        return feat / (np.linalg.norm(feat) + 1e-9)
```

### `face_db.py`
```python
"""
Tiny face database: a few normalized embeddings per user, saved as one .npz file.
No images are stored — only 128 numbers per sample.
"""
from pathlib import Path

import numpy as np

import config


class FaceDB:
    def __init__(self, path: Path = config.DB_PATH):
        self.path = Path(path)
        self.users = {}   # name -> (N, 128) float32, rows L2-normalized
        if self.path.exists():
            with np.load(self.path) as data:
                self.users = {k: data[k].astype(np.float32) for k in data.files}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.stem + ".tmp.npz")
        np.savez(tmp, **self.users)
        tmp.replace(self.path)

    @staticmethod
    def _norm(x: np.ndarray) -> np.ndarray:
        x = np.atleast_2d(np.asarray(x, dtype=np.float32))
        return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-9)

    def add(self, name: str, embeddings) -> int:
        name = name.strip().lower()
        if not name:
            raise ValueError("name is empty")
        new = self._norm(embeddings)
        old = self.users.get(name)
        self.users[name] = new if old is None else np.vstack([old, new])
        return len(self.users[name])

    def remove(self, name: str) -> bool:
        return self.users.pop(name.strip().lower(), None) is not None

    def names(self) -> list:
        return sorted(self.users)

    def scores(self, embedding) -> dict:
        """cosine similarity of one embedding to every user (best sample per user)"""
        e = self._norm(embedding)[0]
        return {n: float(np.max(m @ e)) for n, m in self.users.items()}

    def best_match(self, embedding, threshold: float = config.MATCH_THRESHOLD):
        """-> (name, score); name is None when no user clears the threshold"""
        s = self.scores(embedding)
        if not s:
            return None, 0.0
        name = max(s, key=s.get)
        return (name if s[name] >= threshold else None), s[name]
```

### `logic.py`
```python
"""
Pure decision logic (no camera, no MQTT) so it can be unit-tested.

Verifier: decides when a verification request succeeds or fails.
PresenceTracker: turns per-frame face counts into stable present / not-present.
"""
import time
from dataclasses import dataclass, field
from typing import Optional

import config


@dataclass
class VerifyRequest:
    request_id: str
    user: Optional[str]          # expected user, or None = any enrolled user
    deadline: float
    streak_name: Optional[str] = None
    streak: int = 0
    best_score: float = 0.0
    saw_face: bool = False
    saw_known_other: Optional[str] = None
    started: float = field(default_factory=time.monotonic)


class Verifier:
    def __init__(self, confirm_frames: int = config.CONFIRM_FRAMES):
        self.confirm = confirm_frames
        self.req: Optional[VerifyRequest] = None

    def start(self, request_id: str, user: Optional[str], timeout_s: float, now: float) -> None:
        self.req = VerifyRequest(request_id=str(request_id),
                                 user=(user.strip().lower() if user else None),
                                 deadline=now + timeout_s, started=now)

    @property
    def active(self) -> bool:
        return self.req is not None

    def cancel(self):
        self.req = None

    def update(self, match: Optional[tuple], face_present: bool, now: float) -> Optional[dict]:
        """
        match: (name or None, score) for the main face this frame, or None if no face.
        Returns a result dict when the request finishes, else None.
        """
        r = self.req
        if r is None:
            return None
        if face_present:
            r.saw_face = True
        if match is not None:
            name, score = match
            ok = name is not None and (r.user is None or name == r.user)
            if name is not None and r.user is not None and name != r.user:
                r.saw_known_other = name
            if ok:
                r.streak = r.streak + 1 if r.streak_name == name else 1
                r.streak_name = name
                r.best_score = max(r.best_score, score)
                if r.streak >= self.confirm:
                    return self._finish(True, name, r.best_score, "ok", now)
            else:
                r.streak, r.streak_name = 0, None
        else:
            r.streak, r.streak_name = 0, None
        if now >= r.deadline:
            if not r.saw_face:
                reason = "no_face"
            elif r.saw_known_other:
                reason = "wrong_user"
            else:
                reason = "unknown_face"
            return self._finish(False, r.saw_known_other if reason == "wrong_user" else None,
                                r.best_score, reason, now)
        return None

    def _finish(self, ok, name, score, reason, now):
        r = self.req
        self.req = None
        return {"request_id": r.request_id, "verified": ok, "user": name,
                "expected": r.user, "score": round(float(score), 3), "reason": reason,
                "seconds": round(now - r.started, 2)}


class PresenceTracker:
    def __init__(self, on_frames=config.PRESENCE_ON_FRAMES, off_s=config.PRESENCE_OFF_S):
        self.on_frames, self.off_s = on_frames, off_s
        self.present = False
        self._streak = 0
        self._last_seen = None

    def update(self, n_faces: int, now: float) -> Optional[bool]:
        """returns the new state when it changes, else None"""
        if n_faces > 0:
            self._streak += 1
            self._last_seen = now
            if not self.present and self._streak >= self.on_frames:
                self.present = True
                return True
        else:
            self._streak = 0
            if self.present and self._last_seen is not None and now - self._last_seen >= self.off_s:
                self.present = False
                return False
        return None
```

### `camera.py`
```python
"""
Camera that always hands back the newest frame (a background thread drains
the USB buffer, so recognition never works on a 2-second-old image).
Source can be a camera index (0) or a video file path for testing.
"""
import threading
import time

import cv2

import config


class Camera:
    def __init__(self, source=config.CAMERA_INDEX):
        self.source = source
        self.cap = cv2.VideoCapture(source)
        if isinstance(source, int):
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open camera {source!r}. "
                               "Check the USB cable, or try CAMERA_INDEX = 1 in config.py "
                               "(list cameras with: v4l2-ctl --list-devices).")
        self._frame, self._ts = None, 0.0
        self._last_read = 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._is_file = not isinstance(source, int)
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self):
        while not self._stop.is_set():
            ok, frame = self.cap.read()
            if not ok:
                if self._is_file:      # loop test videos
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                time.sleep(0.05)
                continue
            if config.ROTATE_180:
                frame = cv2.rotate(frame, cv2.ROTATE_180)
            with self._lock:
                self._frame, self._ts = frame, time.monotonic()
            if self._is_file:
                time.sleep(1 / 30)

    def read(self, timeout=2.0):
        """next NEW frame (BGR numpy array), never the same frame twice;
        None if the camera stalled"""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self._lock:
                if self._frame is not None and self._ts > self._last_read:
                    self._last_read = self._ts
                    return self._frame.copy()
            time.sleep(0.005)
        return None

    def close(self):
        self._stop.set()
        self._t.join(timeout=1)
        self.cap.release()
```

### `enroll.py`
```python
#!/usr/bin/env python3
"""
Enroll users for Dr. Simi face recognition.

  python3 enroll.py --name gabi              # look at the camera, 15 samples are taken
  python3 enroll.py --name gabi --preview    # same, with a video window (needs a screen)
  python3 enroll.py --name gabi --from-folder photos/gabi   # enroll from photos
  python3 enroll.py --list
  python3 enroll.py --remove gabi
  python3 enroll.py --test                   # live match scores, to tune MATCH_THRESHOLD

Tips: good light on the face, look at the camera, move your head a little
(left/right, up/down) while samples are taken. Enroll each person at the
distance they'll actually stand from the device.
"""
import argparse
import sys
import time
from pathlib import Path

import cv2

import config
from face_db import FaceDB


def draw(frame, faces, text=""):
    for f in faces:
        x, y, w, h = f.box
        cv2.rectangle(frame, (x, y), (x + w, y + h), (44, 116, 232), 2)
    if text:
        cv2.putText(frame, text, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return frame


def enroll_camera(engine, db, name, samples, preview):
    from camera import Camera
    cam = Camera()
    got, last = [], 0.0
    print(f"Enrolling '{name}': look at the camera and slowly move your head. Ctrl+C to stop.")
    try:
        while len(got) < samples:
            frame = cam.read()
            if frame is None:
                print("Camera stalled."); break
            faces = engine.detect(frame)
            msg = ""
            if len(faces) == 0:
                msg = "no face"
            elif len(faces) > 1 and faces[1].size > 0.6 * faces[0].size:
                msg = "more than one face, only the person enrolling please"
            elif time.monotonic() - last >= 0.4:
                got.append(engine.embed(frame, faces[0]))
                last = time.monotonic()
                msg = f"sample {len(got)}/{samples}"
                print(msg)
            if preview:
                cv2.imshow("Dr. Simi enroll", draw(frame, faces, msg))
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        cam.close()
        if preview:
            cv2.destroyAllWindows()
    return got


def enroll_folder(engine, folder):
    got = []
    for p in sorted(Path(folder).iterdir()):
        if p.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        img = cv2.imread(str(p))
        if img is None:
            continue
        faces = engine.detect(img)
        if not faces:
            print(f"  {p.name}: no face found, skipped")
            continue
        got.append(engine.embed(img, faces[0]))
        print(f"  {p.name}: ok")
    return got


def live_test(engine, db, preview):
    from camera import Camera
    cam = Camera()
    print(f"Users: {', '.join(db.names()) or '(none)'}. Threshold = {config.MATCH_THRESHOLD}. Ctrl+C to stop.")
    try:
        while True:
            frame = cam.read()
            if frame is None:
                break
            faces = engine.detect(frame)
            line = "no face"
            if faces:
                emb = engine.embed(frame, faces[0])
                s = db.scores(emb)
                name, score = db.best_match(emb)
                line = "  ".join(f"{n}={v:.2f}" for n, v in sorted(s.items(), key=lambda kv: -kv[1]))
                line = f"-> {name or 'UNKNOWN'}   {line}"
            print(line)
            if preview:
                cv2.imshow("Dr. Simi test", draw(frame, faces, line[:60]))
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
            time.sleep(0.3)
    except KeyboardInterrupt:
        pass
    finally:
        cam.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name")
    ap.add_argument("--samples", type=int, default=config.SAMPLES_PER_USER)
    ap.add_argument("--from-folder")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--remove")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()

    db = FaceDB()
    if a.list:
        for n in db.names():
            print(f"{n}: {len(db.users[n])} samples")
        if not db.names():
            print("(no users enrolled)")
        return
    if a.remove:
        print("removed" if db.remove(a.remove) else "no such user")
        db.save()
        return

    from face_engine import FaceEngine
    engine = FaceEngine()
    if a.test:
        live_test(engine, db, a.preview)
        return
    if not a.name:
        ap.error("--name is required to enroll")
    got = enroll_folder(engine, a.from_folder) if a.from_folder else \
        enroll_camera(engine, db, a.name, a.samples, a.preview)
    if len(got) < 3:
        sys.exit(f"Only {len(got)} usable samples, nothing saved. Try better light or more photos.")
    total = db.add(a.name, got)
    db.save()
    print(f"Saved {len(got)} new samples for '{a.name.lower()}' ({total} total). Users: {', '.join(db.names())}")


if __name__ == "__main__":
    main()
```

### `eyes.py`
```python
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
            self.client.publish(config.TOPIC_STATUS, "offline", qos=1, retain=True)
            self.client.loop_stop()
            self.client.disconnect()
            self.camera.close()


def main():
    ap = argparse.ArgumentParser(description="Dr. Simi eyes service")
    ap.add_argument("--debug", action="store_true", help="save an annotated frame to /tmp/eyes_debug.jpg every second")
    ap.add_argument("--source", default=None, help="camera index or a video file (for testing)")
    a = ap.parse_args()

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
```

### `brain_example.py`
```python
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
```

### `tests/test_eyes.py`
```python
"""
Tests that run without a camera or the face models.
  cd drsimi_eyes && python3 -m pytest -q
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from face_db import FaceDB  # noqa: E402
from logic import PresenceTracker, Verifier  # noqa: E402

rng = np.random.default_rng(0)


def person(seed):
    """a fake 'identity': a random direction; samples are noisy copies of it"""
    v = np.random.default_rng(seed).normal(size=128)
    return v / np.linalg.norm(v)


def sample(identity, noise=0.08):
    """noisy view of an identity: same-person samples score ~0.5-0.6 (like real SFace), strangers ~0"""
    s = identity + rng.normal(scale=noise, size=128)
    return s / np.linalg.norm(s)


GABI, JACEY, STRANGER = person(1), person(2), person(3)


# ---------------- face DB ----------------
def test_db_match_and_reject(tmp_path):
    db = FaceDB(tmp_path / "faces.npz")
    db.add("Gabi", [sample(GABI) for _ in range(10)])
    db.add("jacey", [sample(JACEY) for _ in range(10)])
    db.save()
    db2 = FaceDB(tmp_path / "faces.npz")           # reload from disk
    assert db2.names() == ["gabi", "jacey"]
    name, score = db2.best_match(sample(GABI))
    assert name == "gabi" and score > config.MATCH_THRESHOLD
    name, _ = db2.best_match(sample(JACEY))
    assert name == "jacey"
    name, score = db2.best_match(sample(STRANGER))
    assert name is None and score < config.MATCH_THRESHOLD


def test_db_add_more_and_remove(tmp_path):
    db = FaceDB(tmp_path / "f.npz")
    assert db.add("gabi", [sample(GABI)] * 3) == 3
    assert db.add("GABI ", [sample(GABI)] * 2) == 5     # same user, case/space-insensitive
    assert db.remove("gabi") and not db.remove("gabi")
    assert db.best_match(sample(GABI)) == (None, 0.0)


# ---------------- verifier ----------------
def test_verify_success_needs_consecutive_frames():
    v = Verifier(confirm_frames=3)
    v.start("1", "gabi", 10, now=0)
    assert v.update(("gabi", 0.6), True, 0.1) is None
    assert v.update((None, 0.2), True, 0.2) is None      # streak broken
    assert v.update(("gabi", 0.6), True, 0.3) is None
    assert v.update(("gabi", 0.7), True, 0.4) is None
    r = v.update(("gabi", 0.65), True, 0.5)
    assert r["verified"] and r["user"] == "gabi" and r["reason"] == "ok" and r["score"] == 0.7
    assert not v.active


@pytest.mark.parametrize("frames,reason,user", [
    ([None] * 5, "no_face", None),
    ([(None, 0.2)] * 5, "unknown_face", None),
    ([("jacey", 0.8)] * 5, "wrong_user", "jacey"),
])
def test_verify_failures(frames, reason, user):
    v = Verifier(confirm_frames=3)
    v.start("7", "gabi", 1.0, now=0)
    r = None
    for i, m in enumerate(frames):
        r = v.update(m, m is not None, now=0.3 * (i + 1))
        if r:
            break
    assert r and not r["verified"] and r["reason"] == reason and r["user"] == user


def test_verify_any_user():
    v = Verifier(confirm_frames=2)
    v.start("x", None, 5, now=0)
    v.update(("jacey", 0.5), True, 0.1)
    r = v.update(("jacey", 0.5), True, 0.2)
    assert r["verified"] and r["user"] == "jacey"


# ---------------- presence ----------------
def test_presence_debounce():
    p = PresenceTracker(on_frames=2, off_s=3)
    assert p.update(1, 0.0) is None            # one frame is not enough
    assert p.update(1, 0.25) is True
    assert p.update(0, 1.0) is None            # brief look-away is ignored
    assert p.update(1, 1.5) is None
    assert p.update(0, 2.0) is None
    assert p.update(0, 4.6) is False           # gone for 3+ s


# ---------------- Eyes service with fake camera / engine / MQTT ----------------
class FakeFace:
    def __init__(self, ident): self.ident, self.box, self.size, self.score = ident, (0, 0, 100, 100), 100, 0.9


class FakeEngine:
    def __init__(self): self.scene = []          # list of identities in front of the camera
    def detect(self, frame): return [FakeFace(i) for i in self.scene]
    def embed(self, frame, face): return sample(face.ident)


class FakeCamera:
    def read(self, timeout=2.0): return np.zeros((480, 640, 3), np.uint8)
    def close(self): pass


class FakeClient:
    def __init__(self): self.sent = []
    def publish(self, topic, payload, qos=0, retain=False): self.sent.append((topic, json.loads(payload), retain))


def make_eyes(tmp_path):
    from eyes import Eyes
    db = FaceDB(tmp_path / "f.npz")
    db.add("gabi", [sample(GABI) for _ in range(10)])
    db.add("jacey", [sample(JACEY) for _ in range(10)])
    eng, cli = FakeEngine(), FakeClient()
    return Eyes(eng, FakeCamera(), db, client=cli), eng, cli


def topics(cli, t): return [p for (tp, p, r) in cli.sent if tp == t]


def test_eyes_full_flow(tmp_path):
    eyes, eng, cli = make_eyes(tmp_path)
    t = 0.0
    eyes.step(t)
    assert topics(cli, config.TOPIC_PRESENCE) == []
    # Gabi walks up -> presence on
    eng.scene = [GABI]
    for _ in range(3):
        t += 0.25; eyes.step(t)
    assert topics(cli, config.TOPIC_PRESENCE)[-1]["present"] is True
    assert topics(cli, config.TOPIC_SEEN)[0]["user"] == "gabi"
    # brain asks to verify gabi
    eyes.requests.put({"request_id": "r1", "user": "gabi", "timeout_s": 5})
    res = None
    for _ in range(10):
        t += 0.1
        res = eyes.step(t) or res
        if res: break
    assert res["verified"] and res["user"] == "gabi" and res["request_id"] == "r1"
    assert topics(cli, config.TOPIC_VERIFY_RES)[-1]["verified"] is True
    # wrong person in front for a gabi request
    eng.scene = [JACEY]
    eyes.requests.put({"request_id": "r2", "user": "gabi", "timeout_s": 1})
    for _ in range(15):
        t += 0.1; eyes.step(t)
    r2 = topics(cli, config.TOPIC_VERIFY_RES)[-1]
    assert r2["request_id"] == "r2" and not r2["verified"] and r2["reason"] == "wrong_user"
    # stranger, then nobody
    eng.scene = [STRANGER]
    eyes.requests.put({"request_id": "r3", "user": None, "timeout_s": 1})
    for _ in range(15):
        t += 0.1; eyes.step(t)
    assert topics(cli, config.TOPIC_VERIFY_RES)[-1]["reason"] == "unknown_face"
    eng.scene = []
    for _ in range(25):
        t += 0.25; eyes.step(t)
    assert topics(cli, config.TOPIC_PRESENCE)[-1]["present"] is False


def test_eyes_rejects_bad_requests(tmp_path):
    eyes, eng, cli = make_eyes(tmp_path)
    eyes.requests.put({"request_id": "a", "user": "edmond"})
    eyes.step(0.0)
    assert topics(cli, config.TOPIC_VERIFY_RES)[-1]["reason"] == "not_enrolled"
    eyes.requests.put({"request_id": "b", "user": "gabi", "timeout_s": 5})
    eyes.requests.put({"request_id": "c", "user": "gabi"})
    eyes.step(0.1)
    assert topics(cli, config.TOPIC_VERIFY_RES)[-1] == {**topics(cli, config.TOPIC_VERIFY_RES)[-1], "request_id": "c", "reason": "busy"}
    eyes.requests.put({"request_id": "b", "cancel": True})
    eyes.step(0.2)
    assert not eyes.verifier.active
```

### `systemd/drsimi-eyes.service`
```ini
# Starts the eyes service at boot and restarts it if it crashes.
# Install:
#   sudo cp systemd/drsimi-eyes.service /etc/systemd/system/
#   sudo systemctl daemon-reload && sudo systemctl enable --now drsimi-eyes
# Logs:  journalctl -u drsimi-eyes -f
[Unit]
Description=Dr. Simi eyes (face recognition)
After=network-online.target
Wants=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/drsimi_eyes
ExecStart=/home/pi/drsimi_eyes/.venv/bin/python eyes.py
Restart=on-failure
RestartSec=3
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```
