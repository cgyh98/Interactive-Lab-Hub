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
git clone -b Fall2026 https://github.com/cgyh98/Interactive-Lab-Hub.git
cd Interactive-Lab-Hub/dr-simi/eyes
python3 -m venv .venv --system-site-packages && source .venv/bin/activate
pip install -r requirements.txt
python3 -c "import face_engine; face_engine.ensure_models()"   # downloads the models
python3 -m pytest -q -s       # 12 passed; also prints how fast the Pi recognizes a face
```
The last two tests use the real models, two public test photos (downloaded to /tmp, never saved
in the repo) and a local Mosquitto, so install the broker first (below) or they are skipped.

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
Then point the eyes Pi at it: set `DRSIMI_MQTT_HOST` to the brain Pi's IP address, either in
`dr-simi/.env` (copy `dr-simi/.env.example`) or as an environment variable.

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
