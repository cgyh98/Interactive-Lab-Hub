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
