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
