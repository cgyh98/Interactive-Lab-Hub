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
**TODO(team):** the real demo users, meds and Tic Tac colors.

## On the brain Pi (not set up yet)

```bash
pip install -r requirements.txt -r requirements-pi.txt
python3 speaker_setup.py           # downloads the piper voice (~60 MB) and says a test sentence
python3 brain.py                   # everything real
python3 brain.py --sim buttons     # real speaker/screen/gesture, keyboard instead of buttons (bring-up)
```
- **Buttons:** both Qwiic buttons ship as `0x6F`. Plug in only the red one and change it to `0x6E`
  (see the docstring in `devices/buttons.py`).
- The real button, gesture and backlight classes are **written but not tested on hardware yet**.
  The speaker (piper) is tested on a Mac.
- The broker runs here (`sudo apt install mosquitto`, allow the other Pis to connect, see `eyes/README.md`).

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
