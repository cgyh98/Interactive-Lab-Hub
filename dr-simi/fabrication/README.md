# Dr. Simi — fabrication files

Everything you need to **3D print** the mechanism and **laser cut** the box.
Box: **260 W × 320 H × 160 D mm**, 3 mm sheet material.

> ⚠️ **Measure first.** These files assume Tic Tacs ≈ 12 × 7 × 5 mm, an SG90 servo, 3 mm sheet,
> and the screen / camera / speaker sizes we measured. Change the parameters (see "Editing") before printing all sets.

---

## Folder contents

| Folder | What's inside |
|---|---|
| `stl/` | Print-ready parts |
| `laser/` | Laser-cut SVGs: one file per panel, plus 4 ready-made sheet layouts for a 610 × 457 mm (24 × 18") bed |
| `scad/dr_simi_parts.scad` | Editable OpenSCAD model of every printed part (all measurements are parameters at the top) |
| `laser_src/make_panels.py` | Script that regenerates the laser SVGs if box sizes or cutouts change |
| `preview/` | Images of the parts, sheets and a cutaway of the assembled box |

---

## 3D printing (PLA)

| File | Qty | Notes |
|---|---|---|
| `top_plate.stl` | 3 | Tube socket facing up. Print flat. |
| `disc.stl` | 3 | **Print 1 first** and test with real Tic Tacs. Horn recess faces down on the bed. |
| `bottom_plate.stl` | 3 | Posts up |
| `servo_mount.stl` | 3 | Already oriented legs-up, no supports |
| `tube.stl` | 3 | Print standing up. 118 mm tall. |
| `funnel.stl` | 1 | Already oriented rim-on-bed. 178 × 50 × 91 mm. Walls are ~40°, so no supports needed on most printers. |
| `tray.stl` | 1 | Low front lip |
| `chute.stl` | 1 | **Optional.** The funnel spout already drops into the back of the tray. Use the chute if you want pills to roll to the front. |
| `corner_block.stl` | 4 | Glue into the 4 back corners. The back panel screws into them. |
| `screen_clip.stl` | 4 | Glue to the back of the front panel to hold the screen in its cutout |

Suggested settings: 0.2 mm layers, 3 walls, 20% infill. Smooth surfaces on the disc and plates matter, so lightly sand the faces that touch.

**Test order:** print 1 × top plate, disc, bottom plate and servo mount. Assemble, then try 20 Tic Tacs. If pills jam or two come out, adjust the parameters and reprint before printing the other two sets.

### How a gate stacks (bottom → top)
```
  tube (slides into the socket on the top plate)
  top plate      ← slot under the tube, chamfered underneath
  disc           ← on the servo horn, one pill pocket
  bottom plate   ← exit slot 90° from the tube, posts set the gap
  servo mount    ← SG90 hangs through it by its tabs
  gate shelf     ← laser cut
```
**One M3 × 30 mm screw + nut per corner** goes through the top plate, posts, bottom plate, mount legs, mount plate and shelf, holding the whole gate together.

**Servo setup:** before attaching the disc, power the servo to **0°**. Press the double-arm horn into the disc's recess (arms pointing front/back) so the pocket sits under the tube. Then screw the horn onto the shaft through the center hole. 0° = load, 90° = drop.
Seen from above, the disc must turn **counter-clockwise** (pocket swings from the left toward the front). If your servo turns the other way, use **90° = load and 0° = drop** in code, and seat the horn at 90°.

---

## Laser cutting (3 mm)

| File | Material |
|---|---|
| `sheet_A_front_back.svg` | Opaque (plywood or colored acrylic) |
| `sheet_B_sides_top.svg` | Opaque |
| `sheet_C_bottom_inner.svg` | Opaque (bottom, divider, 3 shelves) |
| `sheet_D_clear_acrylic.svg` | **Clear acrylic:** window insert, glued behind the pill window |

- **Red = cut, blue = label** (engrave lightly or turn off)
- SVG units are mm. Check the scale when importing (the front panel should measure 260 × 320).
- **Material thickness matters:** fingers are drawn for exactly 3.0 mm. If your sheet measures differently, change `T` in `make_panels.py` and rerun it.
- No kerf compensation, so joints come out slightly loose. Use wood glue or acrylic cement. (Add kerf in the laser software if you want a press fit.)

### Front panel cutouts (from the top-left corner, mm)
| Cutout | Where | Size |
|---|---|---|
| APDS-9960 window | center (20, 17) | 10 × 6, leave it open (no acrylic) |
| Pill window | x 10–186, y 30–143 | 176 × 113 |
| Screen | center (100, 209.2) | 121.6 × 78.4 flush cut |
| Tray opening | x 60–140, y 268–308 | 80 × 40 |
| Camera lens | center (225, 40) | Ø 20 |
| Speaker grille | around (225, 160) | 4 × 6 holes, Ø 3 |
| Green / red buttons | (225, 225) / (225, 262) | Ø 15 |

**Re-measure before cutting the front panel:** the lens position on your camera, the APDS chip position, the button cap diameter and the screen's real size (it arrives Saturday).

---

## Where everything goes (box coordinates)
X = from the left, Y = from the front, Z = from the bottom (mm)

| Item | Position |
|---|---|
| Gate modules (servo axes) | X 42 / 100 / 158, Y 55, on the gate shelf (top at Z 172) |
| Tubes | X 29 / 87 / 145, Y 55, under the 3 refill holes in the top panel |
| Funnel | Centered X 100, Y 61. Hangs from the gate shelf on 2 M3 screws + ~20 mm standoffs. Rim at Z 150. |
| Tray | Centered X 100, against the front panel, on the bottom |
| Screen + UI Pi | Behind the screen cutout, Pi screwed to the back of the screen |
| Camera | Right column, on the camera shelf (Z 210) |
| Speaker | Right column, on the speaker shelf (Z 120) |
| Eyes Pi + hands Pi | On the bottom panel at the back (M2.5 holes provided) |
| Divider | X 190, with 2 cable holes (buttons → UI Pi, camera USB) |

Assembly order: bottom → divider → shelves (slot into the left side, right side and divider) → sides → front → top. Mount the gates on the shelf **before** closing the top. The back panel goes on last with 4 screws.

---

## Editing
- **Printed parts:** open `scad/dr_simi_parts.scad` in OpenSCAD (free). Change the parameters at the top (`pill_L/W/T`, `shaft_above_tab`, `exit_angle`…), pick `part = "..."`, press F6, then File → Export → STL.
  - Using **MG90D** servos (they only turn ~90°)? Set `exit_angle = 78`.
  - **`shaft_above_tab`** = distance from the top of the servo's mounting tabs to the tip of its shaft. Measure it. It sets the mount's leg height.
- **Laser panels:** edit the parameters in `laser_src/make_panels.py`, then run `python3 make_panels.py`.

## Checked
- The disc clears both plates and posts through its full 0–90° swing, and there's never a straight path from the tube to the exit
- The pocket lines up exactly with the tube slot at 0° and the exit slot at 90°
- All panels interlock with no overlaps, and the shelves/divider tabs match their slots
- The gates, funnel, tray, screen + Pi, camera, speaker and bottom Pis all fit inside the box without colliding

---

## Printing at the makerlab (Bambu printers)

`bambu/` has the parts already arranged on 256 × 256 mm plates (X1C / P1S / A1 bed size):

| File | Contents |
|---|---|
| `plate1_test_gate.3mf` | **Print this first:** 1 top plate, disc, bottom plate, servo mount |
| `plate2_gates_x2.3mf` | The other 2 gate sets (after the test gate works) |
| `plate3_tubes_tray_small.3mf` | 3 tubes, tray, chute, 4 corner blocks, 4 screen clips |
| `plate4_funnel.3mf` | Funnel (178 mm wide, **too big for an A1 mini**, so use a full-size printer) |

**In Bambu Studio:**
1. File → Open → pick the plate `.3mf`. If it asks, load it as geometry/objects.
2. Choose the lab's **printer**, **PLA filament** and **0.20 mm Standard** profile. Set walls = 3, infill = 20%.
3. Click **Slice plate**.
4. File → **Export → Export plate sliced file** → this gives the `.gcode.3mf` the lab prints from.

You can also drag the individual STLs from `stl/` onto a plate and use **Arrange (A)**.
