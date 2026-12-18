# Dr. Simi: A Smart Pill Dispenser

**Interactive Devices, Fall 2026 · Cornell Tech · Final Project**

**Team:** Jacey Hu (fabrication: 3D printing, laser cutting, mechanism) · Gabriela Yaulli (software: face recognition, touchscreen app, voice, integration) · Edmond Kong (hardware assembly, laser cutting)

![Classmates trying Dr. Simi at the final demo session](media/demo_session.jpg)

Dr. Simi is a tabletop pill dispenser. A caregiver loads up to three kinds of pills and sets a schedule. At dose time Dr. Simi reminds the user by name, checks with the camera that the right person is in front of it, and only after the user presses the green button releases the right pills, one at a time, into a tray at the front.

| | |
|---|---|
| **Pills** | 3 compartments, one servo-driven gate each |
| **Dose** | One pill per gate cycle, guaranteed by the mechanism |
| **Interface** | 5" touchscreen, face check, spoken reminders, green + red buttons |
| **Brain** | 2 × Raspberry Pi 5 over MQTT: one runs the schedule, screen, camera and voice; one drives the servos (PCA9685) |
| **Body** | Laser-cut cardboard box, PLA printed gates, funnel and tray |

▶ **Videos:** [screen UI](media/demo_screen_ui.mp4) · [user testing](media/demo_user_testing.mp4) · [taking a pill](media/demo_take_pill.mp4) · [touchscreen](media/demo_touchscreen.mp4) · [first gate test](media/first_gate_test.mp4) (all in [§5](#5-video))

---

## Contents

1. [Project plan](#1-project-plan)
2. [Functioning project](#2-functioning-project)
3. [Design process](#3-design-process)
4. [Archive: how to rebuild Dr. Simi](#4-archive-how-to-rebuild-dr-simi)
5. [Video](#5-video)

---

## 1. Project plan

### Big idea
Missed or doubled doses are common, especially for older adults and people managing several medications. Existing pill organizers rely on the user remembering both the time and the right compartment. Dr. Simi takes both decisions away: the schedule lives in the device, and the mechanism can only release one pill at a time.

### Timeline

| Date | Milestone |
|---|---|
| Nov 9 | Concept submitted (two-person interaction device, later refined into a pill dispenser) |
| Nov 25 | Parametric CAD for all printed parts (`dr_simi_parts.scad`) and first laser-cut box files |
| Nov 27 to 29 | First test gate printed; found the servo-fit problems; reprinted bottom plate v3 and disc v2 |
| Nov 30 | First gate turning under code; funnel, tray and spacers printed |
| Dec 1 | Final gate plates (servo mount v6), funnel reprint, laser box v2 |
| Dec 1 to 6 | Two more gates assembled, cardboard box cut, screen mounted, three-gate demo code |
| Dec 6 | Software: face recognition service, dose state machine and schedule, touchscreen app; buttons, speaker and screen running on the brain Pi |
| Dec 7 | Prototype shown to the professor and tested by classmates at the demo session; block test pills printed |
| Dec 7 | Hands service on the servo Pi; face recognition moved onto the brain Pi; the full flow (face check → green button → pills → logged as taken) working end to end; "Start demo" on the screen |
| Dec 7 to 12 | Jam fixes (looser assembly, shake code), servo calibration, documentation |

Dates come from our photo and video timestamps and file dates.

### Parts

| Part | Qty | Notes |
|---|---|---|
| Raspberry Pi 5 | 2 | **Hands** (`jacey-pi`, servo driver) and **brain** (schedule, screen, camera, voice, buttons, MQTT broker) |
| 27 W USB-C power supply (official) | 1 | The brain Pi needs it: it showed undervoltage before (§3.10) |
| PCA9685 16-channel servo driver (HAT/bonnet) | 1 | I2C address `0x40` |
| Miuzei MS18 micro servo (SG90-type, 9 g) | 3 | One per gate |
| Hosyond 5" IPS MIPI DSI touchscreen, 800×480 | 1 | Pi 5 needs the 22-pin to 15-pin FFC cable |
| USB webcam (1080p) | 1 | Face check, on the brain Pi. Mounted sideways, so the picture is turned 270° in software |
| USB speaker | 1 | Behind the front grille; spoken reminders with piper text-to-speech |
| SparkFun Qwiic LED buttons | 2 | Green (confirm) and red (snooze), front panel right side, I2C `0x6F` / `0x6E` |
| APDS-9960 sensor | 1 | Planned as a pill-drop sensor, then tried as wave-to-wake (§3.10); **not used** in the final build |
| PLA filament | ~400 g | Bambu Lab X1 Carbon / X2D at the MakerLAB |
| 2 to 3 mm cardboard (prototype box) | 3 sheets 24×18 in | Final version planned in 3 mm plywood or acrylic |
| 3 mm clear acrylic | 190×130 mm | Pill viewing window |
| M3×30 screws + nuts | 16 | 4 per gate, 2 for the funnel |
| Test pills | ~30 | Tic Tac mints (block pills tried too, see §3.8) |

### Fall-back plan
- **One gate instead of three.** Every gate is identical, so the demo works with a single gate (`demo_one_gate.py`).
- **Manual loading.** If pills tip over when poured, load the tube by hand, tilted at 45°, so they slide in flat.
- **Glue instead of printed clips.** If printers are booked, the screen is held with tape or hot glue on its black border.
- **Cardboard box.** The box is parametric; cardboard first, then plywood or acrylic once dimensions are confirmed.
- **Software fall-backs.** Every part of the software can run without its hardware, so a broken part doesn't stop the demo:
  - no buttons or sensor: `brain.py --sim buttons` (keyboard), or `--sim` for everything;
  - no dispenser: the `drsimi-sim-hands` service answers like the real one, so the whole flow still runs;
  - face check failing (light, crowd): the person can try again with the green button, and the dose can be snoozed;
  - one Pi down: face recognition, brain and screen all run on one Pi (that is how we ended up, §3.10);
  - no schedule to wait for: **Start demo** on the screen starts a dose for any person right away.

---

## 2. Functioning project

| Front | Gates seen through the window |
|---|---|
| ![Front of Dr. Simi: three gates and tubes at the top, screen in the middle, tray at the bottom](media/front.jpg) | ![The three yellow gates on the gate shelf, funnel and tray below](media/gates_in_box.jpg) |

Front panel, top to bottom: the three gates and pill tubes behind the clear window, the touchscreen, and the blue pill tray. The camera sits in the round hole at the top right, the speaker is behind the dot grille, and the two buttons are on the right.

### How it works

```
   tube (one kind of pill)
        │
   ┌────▼────┐   LOAD: pocket under the tube, one pill falls in
   │  disc   │   servo turns 90°
   └────┬────┘   DROP: pocket over the exit hole, pill falls out
        │
   funnel (shared by all 3 gates)
        │
   tray at the front of the box
```

1. Each of the three **gates** holds one kind of pill in a vertical **tube**.
2. Inside each gate, a servo turns a **disc** that has a single pill-sized pocket.
3. At the **LOAD** angle, the pocket sits under the tube and exactly one pill drops in.
4. At the **DROP** angle, the pocket sits over the exit hole and the pill falls out. The tube and the exit are 90° apart, so there is never a straight path for a second pill.
5. All three gates drop into a shared **funnel** that leads to the **tray** at the front of the box.
6. The **schedule** (who, which gate, how many pills, when) runs on the brain Pi. At dose time it checks the user's face, waits for the green button, then tells the servo Pi which gates to turn (see [Software](#software)).

### Interaction
- **Refill:** pull a tube out through the top panel, fill it, and slide it back in.
- **Dose time:** a chime and a spoken reminder ("Hi Gabriela, time for your Vitamin D and Iron. Please look at the camera."), and the screen shows the pills and their colors.
- **Face check:** the user looks at the camera. If it is the right person, the **green** button lights up. If not, the **red** button lights up and Dr. Simi says who the dose is for; the user can try again.
- **Confirm:** the user presses the green button, the gates drop the pills one at a time, and the dose is logged as taken. The red button (or "Snooze" on the screen) snoozes the dose. A dose nobody takes within 30 minutes is logged as missed.
- **Demo:** "Start demo" on the touchscreen starts a dose for any of us right away. For testing the mechanism alone, `code/demo_dr_simi.py` has a keyboard menu: `0`, `1`, `2` for one pill from a gate, `1x3` for three pills, `s` for a timed schedule.

### Screen
At dose time the screen greets the user by name, shows which pill to take and how many (for example "Omega-3 × 1"), and asks them to look at the camera so Dr. Simi can check that the dose was taken. A "Snooze 5 min" button pushes the reminder back.

![Dose screen: "Hi Jacey", Omega-3 × 1, "Checking... look at the camera", Snooze 5 min](media/demo_screen_ui_thumb.jpg)

The screen is a web page (Flask + Socket.IO) shown full screen in Chromium on the brain Pi. It follows the brain's state, so it always shows the step the user is on. Taps go back to the brain as commands. Every target is at least 64 px, and the physical green button stays the only way to dispense. Screenshots of every screen ([`ui/tools/screenshots.py`](ui/tools/screenshots.py) regenerates them):

| 1. Idle: clock and next dose | 2. Dose due | 3. Checking the face |
|---|---|---|
| ![Idle screen: clock, next dose, Start demo / Today / Settings](media/screens/1_idle.png) | ![Hi Gabriela, time for your Vitamin D and Iron, look at the camera](media/screens/2_dose_due.png) | ![Checking... look at the camera](media/screens/3_verifying.png) |
| **4. Not recognized** (red button lit) | **5. Verified: press green** | **6. Dispensing** |
| ![I don't recognize you. Only Gabriela can take this dose. Try again](media/screens/4_not_recognized.png) | ![Thanks, Gabriela! Press the green button on the right of the screen](media/screens/5_press_green.png) | ![Here come your pills, progress per medication](media/screens/6_dispensing.png) |
| **7. Done** | **8. Today** | **9. Start demo** |
| ![All done, Gabriela! Your pills are in the tray](media/screens/7_done.png) | ![Today's doses with taken / upcoming status](media/screens/8_today.png) | ![Start a demo dose for Gabriela, Jacey or Edmond](media/screens/9_start_demo.png) |
| **10. Settings** | | |
| ![Demo mode on/off, snooze length](media/screens/10_settings.png) | | |

- **Schedule:** there is no setup screen. Users, medications, gates, pill counts, times and colors live in [`brain/schedule.json`](brain/schedule.json). The touchscreen shows today's doses (8) and lets anyone change the snooze length and turn the fast demo clock on or off (10).
- **Who it is for:** the screen, voice and Today list use each person's name; the med colors match the Tic Tacs in each tube.
- **Problems are shown, not hidden:** "Camera offline" or "Dispenser offline" appears in the top bar if a service drops off, and a failed dispense says so on screen and out loud.

### Software
Dr. Simi's software is split into small services that talk over **MQTT** (a Mosquitto broker on the brain Pi). The **brain** is the only part that decides anything; the camera and the servos just answer its requests.

```
 BRAIN Pi (Raspberry Pi 5)                                 HANDS Pi (jacey-pi)
 ┌───────────────────────────────────────────────┐        ┌────────────────────────┐
 │ brain/  schedule + dose state machine          │  MQTT  │ hands/                 │
 │         green/red buttons, speaker (piper)     │◄──────►│ PCA9685 → 3 servo gates│
 │ eyes/   USB webcam → face recognition          │        │ one pill at a time     │
 │ ui/     touchscreen app (Chromium kiosk)       │        └────────────────────────┘
 │ Mosquitto broker                               │
 └───────────────────────────────────────────────┘
```

| Part | What it does |
|---|---|
| `brain/` | Reads the schedule, runs one dose at a time through a state machine (idle → dose due → checking face → press green → dispensing → done, plus snoozed, missed and "not you"), drives the buttons' lights and the voice, and logs each dose as taken, snoozed or missed |
| `eyes/` | Face recognition with OpenCV (YuNet finds faces, SFace compares them). The expected person must match on **3 frames in a row**. Only face *embeddings* (128 numbers per sample) are stored, never photos |
| `hands/` | Turns a request like "gate 0 × 1, gate 1 × 1" into servo moves using Jacey's calibrated angles and shake motion (§3.9), one gate at a time, about 7 s per pill. Reports each pill and the result |
| `ui/` | The touchscreen app above |
| `shared/` | MQTT connection and settings used by every service |

Each service has a `--sim` mode (no hardware), so the whole system can run on a laptop, and tests that run without a Pi. All services start at boot (systemd), and the screen opens full screen on its own.

---

## 3. Design process

### Storyboards
We designed Dr. Simi around two people: Bob, an elderly patient who takes several medications, and Alice, the relative who takes care of him.

**Setting up Dr. Simi.** Alice is Bob's primary caretaker and helps him with his medication, but she can't be around all the time, so she needs a device to help her. She sets up face recognition for Bob, sets a schedule (how many pills, on which days, and at what time), and loads the pills to match.

![Setup storyboard, six panels: Alice takes care of Bob, buys Dr. Simi, sets up his face recognition, sets the medication schedule, and adds the pills; Bob is set to receive his medication at 5 PM](media/storyboard2.jpg)

**A typical day for Bob.** Bob no longer has to remember which pills to take or when. He hears the alarm, verifies his face, and presses a button to receive his medication.

![Daily use storyboard, six panels: Bob is confused about his medication, Dr. Simi rings at 5 PM, he does the face recognition and presses the button, the pills are dispensed, and he receives his medication](media/storyboard1.jpg)

### CAD model

| CAD: printed parts | CAD: box cutaway |
|---|---|
| ![All printed parts from dr_simi_parts.scad](fabrication/preview/printed_parts.png) | ![Cutaway of the box with gates, funnel and tray](fabrication/preview/box_cutaway.png) |

![Three gates assembled in the CAD model](fabrication/preview/gates_assembled.png)

### 3.1 Mechanism concept
We chose a rotary-disc gate over a spring or auger because it guarantees one pill per cycle with a single cheap servo and no sensors. Each gate is a stack of three 50×50 mm plates plus the disc:

| Layer | Part | Role |
|---|---|---|
| Top | **A** top plate | Holds the tube; slot above the pocket at LOAD |
| | **Disc** | One pocket, driven by the servo horn |
| | **B** bottom plate | Posts set the gap for the disc; exit hole at DROP |
| Bottom | **C** servo mount | Holds the servo; legs set the shaft height |

### 3.2 Printing problems and fixes
| Problem | Cause | Fix |
|---|---|---|
| Slicer warning: servo mount "floating cantilever" | A `rotate([180,0,0])` in the source flipped it legs-down | Removed the rotation; mount prints plate-down, legs-up |
| Funnel came loose from the bed mid-print | Thin rim, tall part, small contact area | Inner and outer 8 mm brim plus tree supports |
| Horn would not fit in the disc | Horn recess printed facing down, so its ceiling was a messy bridge and the first layer squeezed the opening | Disc v2: printed recess-up, +0.2 mm clearance per side |

| Disc v1: messy horn recess | Reprinted bottom plate v3 and disc v2 (black) |
|---|---|
| ![First disc with a rough, bridged horn recess](media/disc_horn_recess_v1.jpg) | ![Black bottom plate v3 with the long slot and disc v2, next to the yellow v1 parts](media/bottom_v3_disc_v2.jpg) |

### 3.3 Fitting the real servo
The design assumed SG90 numbers. The MS18 we bought fit the mount but not the stack:
- **The top of the servo is keyhole-shaped**, not round, so it hit the bottom plate's 9 mm hole. We tried 13 mm, then changed it to a 21.5 mm long slot that clears both bumps (bottom plate v3).
- **The servo was taller than assumed**, so the disc sat above plate B's posts and plate A could not be screwed down. We tested with a 1 mm spacer plus an M3 nut, measured the right leg height (11 mm), and reprinted the mount (servo mount v6).

| The servo lifts plate B off the mount legs | Side view |
|---|---|
| ![Servo mount and bottom plate held up: the servo body pushes the plates apart](media/servo_too_tall.jpg) | ![Same stack from the side](media/servo_too_tall_2.jpg) |

### 3.4 Electronics and control
- Our first script drove the servo from GPIO18, but nothing moved: the servo was plugged into a **PCA9685 servo driver**. `i2cdetect -y 1` showed `0x40`, and we switched to Adafruit ServoKit.
- The SSH session dropped twice while servos were moving, likely the Pi browning out. We move one servo at a time and release each one after use.

[![First gate turning under code](media/first_gate_test_thumb.jpg)](media/first_gate_test.mp4)

*First gate test, Nov 30: the disc turning from LOAD to DROP (click to play).*

### 3.5 Per-servo calibration
Three "identical" servos behaved differently:
- One **buzzed at 0°** because it was hitting its end stop. It used 5° as LOAD.
- A replacement servo **rotated the opposite way** and **turned about 1.6× further** per commanded degree (58 commanded ≈ 90 real).

So we moved all angles into one file, `dr_simi_config.py`, and wrote `calibrate.py`: jog a servo with `+`/`-`, press `l` and `d` to record LOAD and DROP, and it prints the config line. The reversed servo uses LOAD 90 and a lower DROP so it can turn the other way.

### 3.6 Laser-cut box
- 260 × 320 × 160 mm finger-jointed box generated by `make_panels.py`, with a divider, a gate shelf, and camera and speaker shelves.
- Cutting was slow until we used **hairline strokes** and removed the text labels, which the laser was raster-engraving.
- The screen window was changed from a flush cut of the whole glass to a window the size of the **active area** (109 × 65.8 mm, offset 2 mm up because the bottom bezel is wider), with the glass behind the panel and held by Z-shaped clips (8 mm step).
- Refill holes became 13.5 × 18.5 mm rectangles and the tube grew to 135 mm, so a tube can be **pulled out through the top** to refill.

| Gluing the cardboard box together | Fitting the gates and tubes into the box |
|---|---|
| ![Hot-gluing the laser-cut cardboard panels, with the divider, shelves, window and screen cutouts visible](media/box_assembly.jpg) | ![Fitting the gates and tubes into the cardboard box](media/assembly.jpg) |

### 3.7 Pills jamming
Tic Tacs sometimes stood upright in the pocket or a second pill got caught, stalling the disc. We found:
- Pills mostly **stood up during loading**, falling 12 cm into an empty tube. Loading the tube tilted fixed most of it.
- The tube (13.5 × 8.5 mm) was too loose for a 12 × 7 mm mint, leaving room to tumble.
- **Two vertical pills** side by side in the pocket also jammed the dispenser.

<img src="media/pill_jam.jpg" alt="Gate with the tube removed: two pink Tic Tacs standing upright side by side in the pocket" width="400">

### 3.8 Trying a pill that cannot flip (did not work)
Our first idea was to change the pill instead of the gate. A 13.0 × 7.8 × 5.2 mm block with 0.4 mm chamfers needs 13.72 mm of room to stand up and 8.96 mm to roll onto its edge. The tube only has 13.5 and 8.5 mm, so in theory a block that goes in flat cannot turn over, like coins in a coin tube. We made 3D-printed (`plate_test_pills_36.3mf`) and laser-cut versions (5 mm acrylic, with a three-size kerf test sheet).

<img src="media/acrylic_pills.jpg" alt="Laser-cut acrylic block pills next to a yellow printed tube" width="400">

**Result:** the block pills did not solve the jam. They still got stuck, so we dropped them and went back to fixing the gate itself.

### 3.9 Final fix: looser gates and a shaking servo
What made the demo work was a mechanical change plus a software one:
- **Looser assembly.** We reassembled the gates so the stack is less tight, giving the disc and the pill more room to move instead of pinching the pill.
- **Shake code.** `demo_dr_simi.py` now wiggles the disc at LOAD so the pill settles into the pocket, rocks back and forth just before DROP, shakes at DROP so the pill falls out, and holds there long enough before returning. All of these are constants at the top of the file:

| Constant | Value | What it does |
|---|---|---|
| `LOAD_SHAKES` | 3 | Wiggles at LOAD |
| `APPROACH_SHAKES` | 3 | Rocks just before DROP |
| `DROP_SHAKES` | 3 | Wiggles at DROP |
| `SHAKE_DEG` | 8° | Size of each wiggle |
| `SHAKE_WAIT` | 0.12 s | Time per half-wiggle |
| `LOAD_HOLD` / `DROP_HOLD` | 0.6 s / 1.2 s | Pause so the pill can fall in / out |

After all the fitting problems and jams, we finally managed to get it to work: the pills drop from the tube, through the gate and the funnel, and land in the tray.

[![Pink Tic Tacs in the blue tray after dropping through the gate and funnel](media/first_success_thumb.jpg)](media/first_success.mp4)

*Our first successful dispense, with one gate in the box (click to play).*

### User testing, Dec 7
- **Face verification was confusing.** Only our team was enrolled in Dr. Simi, so classmates couldn't fully use it unless one of us was present. They were left wondering what the machine was for.
- **Classmates expected to customize it.** They asked many questions about how to change the pill frequency and amount, thinking the machine was fully customizable at the demo.
- **The touchscreen was a good addition.** Many classmates commented that it added a nice UI to the physical device.

Videos: [user testing](media/demo_user_testing.mp4), [touchscreen](media/demo_touchscreen.mp4).

### 3.10 Software and electronics on the brain Pi
- **Face recognition tuned to the demo camera.** Enrolling each person on the camera and angle used at the demo gave verification scores of 0.74–0.94 in about 0.1 s (a match needs 0.40). The same person enrolled on a different camera scored 0.52.
- **Sideways webcam.** The camera only fit sideways, so the picture is turned 270° in software before face detection. We found the angle by trying all four on a live face: at 270° the face was found in 84 of 84 frames, at the other angles in 0 to 3.
- **APDS-9960 dropped.** We tried it for wave-to-wake. With the library defaults its proximity reading stayed at 1–3 with a hand at 5, 10 and 15 cm and only rose when the sensor was covered; with maximum LED boost and gain it read about 216 all the time. The camera, touchscreen and buttons already wake the screen, so we left it out.
- **Two Pis instead of three.** Face recognition first ran on its own Pi. Moving it onto the brain Pi removed one Pi and one Wi-Fi link from the demo.
- **Power.** The brain Pi reported undervoltage (about 4.9 V) under load. The supply was not plugged directly into the Pi; once it was (official 27 W supply), the input stayed at 5.1 V with no undervoltage.
- **Heat without a fan.** With face recognition added, the Pi reached 75 °C and briefly slowed itself down. Decoding only the camera frames we use and checking for faces 2 times per second when idle (full speed during a check) cut face recognition from 44% to 12% of a CPU core, and the Pi settled at 66–69 °C.
- **Dispense timing.** Jacey's shake motion takes about 6.9 s per pill. The brain first allowed 2.5 s per pill, so in the first full test it reported a failure while the pills were still coming out. We raised it to 8 s per pill.
- **Clear feedback.** After a failed face check the red light stays on and the green one pulses, because pressing green tries again. A sentence is not queued twice, so fast button presses don't make the voice repeat itself.

### 3.11 Known limits
- **No liveness check:** a printed photo of an enrolled face could pass. A real product would need blink detection or a depth camera.
- The face check needs light on the face; a bright window behind the user makes it fail.
- The two Pis find each other by IP address on the network. On a new network the hands Pi's broker address has to be updated.

### 3.12 What we would do next
- A guest mode, or a way to enroll a face from the touchscreen, so anyone can try Dr. Simi without our team present.
- A screen for changing the schedule and pill amounts, so a caretaker can set them on the device, as in our storyboard.
- Round tablets with a round tube and pocket, which is the most common real pill shape.
- A pill-drop sensor (break-beam or the APDS-9960) to confirm each dose and retry on a jam.
- A separate 5 V supply for the servos.
- A liveness check for the face recognition, and a fan for the brain Pi.
- Our own network (travel router or a direct Ethernet cable between the Pis) so the demo does not depend on the venue's Wi-Fi.
- Plywood or acrylic box, and tubes as pharmacy-filled cartridges.

---

## 4. Archive: how to rebuild Dr. Simi

### Repository layout
```
dr-simi/
├── README.md
├── code/
│   ├── dr_simi_config.py     # per-servo LOAD/DROP angles, pill names, demo schedule
│   ├── demo_dr_simi.py       # three-gate demo (menu + timed schedule + shake code)
│   ├── demo_one_gate.py      # single-gate fallback demo
│   ├── calibrate.py          # find LOAD/DROP angles for one servo
│   ├── servo_check_hat.py    # zero / step-by-step test for one gate
│   ├── servo_test.py         # early GPIO version (not used with the servo driver)
│   └── servo_check.py        # early GPIO version (not used with the servo driver)
├── brain/                    # schedule.json, dose state machine, buttons / speaker / screen drivers
├── eyes/                     # face recognition service (enroll.py to add a person)
├── hands/                    # servo gate service (Jacey's angles and shake motion)
├── ui/                       # touchscreen app; tools/screenshots.py for the README pictures
├── shared/                   # MQTT + settings used by every service
├── scripts/                  # brain_boot.sh + systemd units (start everything at boot)
├── media/                    # photos and videos used in this README (screens/ = touchscreen screenshots)
└── fabrication/
    ├── dr_simi_parts.scad    # parametric source for all printed parts (first version, see note)
    ├── *.3mf                 # Bambu Studio plates (see table below)
    ├── stl/                  # first-version STLs exported from the SCAD
    ├── preview/              # CAD renders and laser sheet previews
    ├── laser/                # SVGs for every panel and full sheets A to D
    └── laser_src/make_panels.py
```

### Printed parts (PLA, 0.20 mm layers, 3 walls, 20% infill)
| File | Contents | Notes |
|---|---|---|
| `plate_gates_x2_tubes_x2_v6.3mf` | 2 gates (A, B v3, C v6, disc v2) + 2 tubes + 2 funnel standoffs | **Final gate design.** Outer brim, no supports |
| `plate_bottom_v3_disc_v2.3mf` | Bottom plate v3 (21.5 mm slot) + disc v2 | Use to upgrade an older gate |
| `plate1_test_gate_with_tube.3mf` | First test gate | Superseded by v6 parts |
| `plate_funnel_only.3mf` | Funnel | Inner and outer 8 mm brim, tree supports, threshold 60° |
| `plate_funnel_tray_corners_spacers.3mf` | Tray, chute, corner blocks, spacers | |
| `plate_test_pills_36.3mf` | Block pills (§3.8, not used in the end) | 100% infill, no brim |

`dr_simi_parts.scad` and `stl/` are the **first version** of the parts (SG90 numbers, Tic Tac tube). The fixes from §3.2 and §3.3 (servo mount v6 with 11 mm legs, bottom plate v3 with the 21.5 mm slot, disc v2 printed recess-up) are in the `.3mf` plates above, so print gates from `plate_gates_x2_tubes_x2_v6.3mf`. The 135 mm pull-out tube and the 8 mm screen clips can be exported from the SCAD (`part = "tube"` / `part = "screen_clip"`) after setting the tube length and clip step.

### Laser-cut parts
`laser/sheet_A` to `sheet_D` (610 × 457 mm, Trotec Speedy 400). Measure the real sheet thickness first. If it is not 3.0 mm, set `T` in `make_panels.py` and regenerate. Red hairline = cut.

### Wiring
- Servo driver (PCA9685) on the Pi header, I2C address `0x40`.
- Servos on driver channels **0, 1, 2** (gate 1, 2, 3). Brown/black wire to GND.
- Screen: 22-to-15-pin FFC into **CAM/DISP 1**; add `dtoverlay=vc4-kms-dsi-7inch` to `/boot/firmware/config.txt`.
- **Brain Pi:** touchscreen (DSI), USB webcam, USB speaker, and the two Qwiic buttons on I2C (green `0x6F`, red changed to `0x6E` so both fit on one chain).

```mermaid
flowchart LR
  BrainPi["Brain Pi (Raspberry Pi 5, 27 W USB-C)<br/>Mosquitto broker :1883"]
  Screen["7-inch touchscreen"] -- "DSI ribbon" --> BrainPi
  Cam["USB webcam (mounted sideways, rotated 270°)"] -- USB --> BrainPi
  Spk["USB speaker"] -- USB --> BrainPi
  BrainPi -- "Qwiic I2C" --> G["Green button 0x6F"] -- "Qwiic" --> R["Red button 0x6E"]
  HandsPi["Hands Pi (Raspberry Pi 5)"]
  HandsPi -- "I2C header" --> PCA["PCA9685 servo driver 0x40"]
  PCA -- "ch 0" --> S0["Servo gate 0 (left)"]
  PCA -- "ch 1" --> S1["Servo gate 1"]
  PCA -- "ch 2" --> S2["Servo gate 2"]
  HandsPi <-. "Wi-Fi, MQTT drsimi/*" .-> BrainPi
```

### Software setup on the Pi
```bash
sudo raspi-config        # Interface Options > I2C > Enable, then reboot
i2cdetect -y 1           # should show 40
pip3 install adafruit-circuitpython-servokit --break-system-packages
python3 -m pip install --user --break-system-packages 'gpiod>=2.2.2,<3'
```

### Assembly order (one gate)
1. Screw the servo into **C** (legs up, shaft at center, body to the right).
2. Set **B** on C's legs: posts up, exit to the front, long slot to the right.
3. `python3 servo_check_hat.py <ch> zero`, then press the horn onto the shaft (hub down) and the disc onto the horn (recess down, pocket on the left, under the tube). Screw it in with the smallest servo screw.
4. Set **A** on B's posts (socket up, opening on the left), then four M3×30 through all layers. **Do not overtighten:** the disc must turn freely and the pill needs room to move (§3.9).
5. Insert the tube (viewing slit to the front).
6. `python3 calibrate.py <ch>`: record LOAD and DROP and paste the printed line into `dr_simi_config.py`.
7. Hang the funnel under the gate shelf on the two 19 mm standoffs; put the tray under its spout.

### Running the full system
Set up each service as in its README (start with [`brain/`](brain/README.md#on-the-brain-pi-from-a-fresh-raspberry-pi-os-bookworm), the full brain Pi setup; [`eyes/`](eyes/README.md), [`hands/`](hands/README.md)), then:
```bash
# brain Pi: broker, brain, face recognition, screen, all at boot
bash ~/drsimi/dr-simi/scripts/brain_boot.sh install
~/drsimi/dr-simi/eyes/.venv/bin/python ~/drsimi/dr-simi/eyes/enroll.py --name gabi   # once per person
# hands Pi: point it at the brain Pi, then start it at boot
echo 'DRSIMI_MQTT_HOST=<brain Pi IP>' > ~/drsimi/dr-simi/.env
sudo cp ~/drsimi/dr-simi/hands/systemd/drsimi-hands.service /etc/systemd/system/
sudo systemctl enable --now drsimi-hands
```
Then tap **Start demo** on the screen and pick a person.

### Running the mechanism on its own
```bash
cd ~/dr-simi/code
python3 demo_dr_simi.py
```
`0`/`1`/`2` dispense one pill, `1x3` dispenses three from gate 1, `s` runs the schedule, `z` returns all gates to LOAD, `q` quits. Pill names and the schedule live in `dr_simi_config.py`. If pills still stick, raise `DROP_SHAKES` or `SHAKE_DEG` in `demo_dr_simi.py`.

---

## 5. Video

Click a picture to open the video (GitHub plays it in the browser).

### Final demo session, Dec 7

| Screen UI at dose time (51 s) | User testing (42 s) |
|---|---|
| [![Screen UI video](media/demo_screen_ui_thumb.jpg)](media/demo_screen_ui.mp4) | [![User testing video](media/demo_user_testing_thumb.jpg)](media/demo_user_testing.mp4) |
| Dose reminder, camera check and snooze | Classmates walking up and using Dr. Simi |

| Taking the pill from the tray (26 s) | Using the touchscreen (53 s) |
|---|---|
| [![A user picks up the dispensed pill](media/demo_take_pill_thumb.jpg)](media/demo_take_pill.mp4) | [![A user taps the touchscreen](media/demo_touchscreen_thumb.jpg)](media/demo_touchscreen.mp4) |
| A user takes the dispensed pill from the tray | A user follows the on-screen prompt |

### Mechanism testing

| First gate test, Nov 30 (7 s) |
|---|
| [![First gate turning under code](media/first_gate_test_thumb.jpg)](media/first_gate_test.mp4) |
| The first assembled gate turning between LOAD and DROP |
