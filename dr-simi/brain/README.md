# Dr. Simi — "brain" Pi (schedule, dose flow, buttons, voice, screen)

The brain is the only part that decides anything. It knows the schedule, reminds the user, asks the
**eyes** Pi to check their face, waits for the **green** button, then asks the **hands** Pi to drop the pills.

```
schedule.json ─► DoseClock ─► DoseMachine (state_machine.py) ─► actions: say, LEDs, verify, dispense, log
                                   ▲                                      │
     eyes/result, presence, hands/progress, hands/result, buttons, wave ──┘ (MQTT + devices/)
```

## Try it on a laptop (no Pis needed)

```bash
cd dr-simi/brain
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
mosquitto -d                                  # a local broker (brew install mosquitto / apt install mosquitto)

python3 tools/sim_devices.py &                # fake eyes + fake hands
python3 brain.py --sim --demo                 # first demo dose 5 s after start
```
Type **g** + Enter for the green button, **r** for red, **w** to wave.
Try `tools/sim_devices.py --eyes wrong_user`, `--eyes silent`, `--hands fail` or `--absent` to see the other paths.
Watch everything: `mosquitto_sub -t 'drsimi/#' -v`

## The dose flow

| State | What the user sees / hears | Next |
|---|---|---|
| `IDLE` | clock + next dose (screen sleeps after 2 min alone) | dose comes due |
| `DOSE_DUE` | chime + "Hi Gabi, time for your Vitamin D…" (repeated every minute) | someone in view, wave, or green → verify |
| `VERIFYING` | "look at the camera" | eyes says ok → `AWAIT_CONFIRM`, else `VERIFY_FAILED` |
| `AWAIT_CONFIRM` | **green** lit, "Press the green button" | green → dispense · 60 s → verify again |
| `VERIFY_FAILED` | **red** lit, "Sorry, this dose is for Gabi" / "I couldn't see Gabi" | green or walking back into view → verify again |
| `DISPENSING` | progress per gate | hands result → `DONE` |
| `DONE` | "All done" (or "something went wrong") for 8 s | → `IDLE` |
| `SNOOZED` | red pressed while waiting: "I'll remind you in 5 minutes" | → `DOSE_DUE` again |
| `MISSED` | not taken 30 min after it was due | → `IDLE` |

All timings are in `config.py`. Doses that come due during another dose wait in a queue; a snoozed dose
doesn't block other users' doses. Every step is logged on `drsimi/brain/log`
(`dose_taken`, `dose_snoozed`, `verify_failed`, `dose_missed`, `dispense_failed`).

## Schedule

`schedule.json`: users, meds (`name`, `user`, `gate` 0–2, `pills`, `times` HH:MM, `color` for the screen)
and `demo` doses for `--demo` (seconds after start). Meds of one user at the same time = one dose.
It's checked on start; mistakes give a clear error (unknown user, gate out of range, bad time…).
Users: `gabi` (Gabriela), `jacey`, `edmond`. Gate 0 = left tube.

## On the brain Pi (from a fresh Raspberry Pi OS Bookworm)

The brain Pi runs the broker, the brain, face recognition (eyes), the screen and the kiosk.
Everything lives in `~/drsimi`; the systemd units in `../scripts/systemd/` expect that path.

```bash
# 1. Code and interfaces
git clone -b Fall2026 https://github.com/cgyh98/Interactive-Lab-Hub.git ~/drsimi
sudo raspi-config                 # Interface Options > I2C > Enable, then reboot
sudo apt install -y mosquitto mosquitto-clients i2c-tools

# 2. Broker: let the hands Pi connect (Mosquitto 2 only listens locally by default)
echo -e "listener 1883\nallow_anonymous true" | sudo tee /etc/mosquitto/conf.d/drsimi.conf
sudo systemctl enable --now mosquitto
sudo systemctl restart mosquitto

# 3. One venv per service
cd ~/drsimi/dr-simi/brain
python3 -m venv .venv --system-site-packages
.venv/bin/pip install -r requirements.txt -r requirements-pi.txt
.venv/bin/python speaker_setup.py       # downloads the piper voice (~60 MB) and says a test sentence
cd ../ui && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd ../eyes && python3 -m venv .venv --system-site-packages && .venv/bin/pip install -r requirements.txt
.venv/bin/python -c "import face_engine; face_engine.ensure_models()"

# 4. Settings for this Pi (one key per line, comments on their own line)
cp ~/drsimi/dr-simi/.env.example ~/drsimi/dr-simi/.env
#    DRSIMI_MQTT_HOST=localhost
#    DRSIMI_EYES_ROTATE=270           (our webcam is mounted sideways)
#    DRSIMI_BRAIN_ARGS="--sim gesture"  (we dropped the APDS-9960 sensor)

# 5. Faces: one person at a time in front of the camera (only embeddings are saved)
cd ~/drsimi/dr-simi/eyes
.venv/bin/python enroll.py --name gabi    # also jacey, edmond (ids from schedule.json)

# 6. Start everything now and at every boot (brain, ui, eyes, kiosk)
bash ~/drsimi/dr-simi/scripts/brain_boot.sh install
bash ~/drsimi/dr-simi/scripts/brain_boot.sh status
sudo systemctl disable --now drsimi-sim-hands    # only when the real hands Pi is connected
```

- **Buttons:** both Qwiic buttons ship as `0x6F`. Plug in **only the red one** and change it once:
  `.venv/bin/python -c "import qwiic_button as q; b=q.QwiicButton(0x6F); b.begin(); b.set_I2C_address(0x6E)"`.
  Then chain both; `i2cdetect -y 1` should show `6e` and `6f`.
- **Power:** use the official 27 W USB-C supply plugged straight into the Pi (see the main README, §3.10).
  `vcgencmd get_throttled` should print `throttled=0x0`.
- **Bring-up without hardware:** `brain.py --sim buttons` (keyboard instead of buttons),
  `--sim` alone (nothing real), and `drsimi-sim-hands` stands in for the dispenser.
- **Logs:** `journalctl -u drsimi-brain -f` (also `drsimi-eyes`, `drsimi-ui`);
  `mosquitto_sub -t 'drsimi/#' -v` shows every message.
- **After a `git pull`:** `sudo systemctl restart drsimi-brain drsimi-eyes drsimi-ui`
  (and `drsimi-hands` on the hands Pi).

## Tests

```bash
python3 -m pytest -q        # 30 tests; the last one runs brain.py + fake eyes/hands over a real Mosquitto
```

## Files

| File | What it is |
|---|---|
| `brain.py` | The service: wires everything together (run this) |
| `state_machine.py` | The dose flow: events in, actions out, no hardware (fully tested) |
| `schedule.py` | Loads `schedule.json`, groups meds into doses, hands out due doses (`DoseClock`) |
| `config.py` | Timings, button addresses, voice, screen settings |
| `devices/` | Buttons, gesture sensor, speaker, backlight, each with a `Sim` version |
| `speaker_setup.py` | Downloads the piper voice and tests the speaker |
| `tools/sim_devices.py` | Fake eyes + hands for laptop testing |
| `tools/apds_check.py` | Guided wave / light test of the APDS-9960 on the Pi (spoken steps) |
