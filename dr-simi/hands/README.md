# Dr. Simi — "hands" (pill gates)

Runs on the Pi with the **PCA9685 servo board** (I2C 0x40). Drops pills when the brain asks, over MQTT.
Three swinging-disc gates, one servo each on channels **0, 1, 2** (gate 0 = left tube).

- **Angles:** `config.py` → `SERVOS`, calibrated by Jacey on the real gates (gate 1 is LOAD 1° / DROP 90°; Jacey had DROP 58°).
  Re-calibrate with `code/calibrate.py` (stop the service first).
- **Motion:** Jacey's from `demo_dr_simi.py`: settle wiggle at LOAD, rock before DROP, shake at DROP, back to LOAD,
  release. About **7 s per pill**, one gate at a time.

## Setup (hands Pi)
```bash
git clone https://github.com/cgyh98/Interactive-Lab-Hub.git ~/drsimi && cd ~/drsimi/dr-simi/hands
python3 -m venv .venv --system-site-packages
.venv/bin/pip install -r requirements.txt -r requirements-pi.txt
echo 'DRSIMI_MQTT_HOST=10.56.130.48' > ../.env     # the brain Pi (broker)
```

## Run
```bash
.venv/bin/python hands.py --once 1x2   # hardware check: 2 pills from gate 1, no MQTT
.venv/bin/python hands.py              # the service
.venv/bin/python hands.py --sim        # laptop, no servo board
```
**Start at boot:** `systemd/drsimi-hands.service`. Then on the brain Pi: `sudo systemctl disable --now drsimi-sim-hands`.

Test from anywhere on the broker:
`mosquitto_pub -h 10.56.130.48 -t drsimi/hands/dispense -m '{"request_id":"t1","items":[{"gate":1,"count":2}]}'`

## MQTT
| Topic | Dir | Payload |
|---|---|---|
| `drsimi/hands/dispense` | brain → hands | `{"request_id","items":[{"gate":0,"count":1}]}` |
| `drsimi/hands/progress` | hands → brain | `{"request_id","gate","done","total"}` after each pill |
| `drsimi/hands/result` | hands → brain | `{"request_id","ok","dispensed":[{"gate","count"}],"error"}` |
| `drsimi/hands/status` | hands → brain | `online` / `offline` (retained, last will) |

Bad requests (unknown gate, count outside 1–10) are refused without moving anything. If a servo fails mid-way,
the result says what made it out.

## Tests
`python3 -m pytest -q` (no hardware, no broker)
