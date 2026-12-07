"""
Camera that always hands back the newest frame (a background thread drains
the USB buffer, so recognition never works on a 2-second-old image).
Source can be a camera index (0) or a video file path for testing.

To keep the CPU (and the Pi's temperature) down, the background thread only
grab()s frames; decoding, color conversion and rotation happen in read(), for
the frames that are actually used (a few per second when idle).
"""
import threading
import time

import cv2

import config


_ROTATIONS = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


class Camera:
    def __init__(self, source=config.CAMERA_INDEX):
        self.source = source
        self.cap = cv2.VideoCapture(source)
        if isinstance(source, int):
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
            self.cap.set(cv2.CAP_PROP_FPS, config.CAMERA_FPS)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open camera {source!r}. "
                               "Check the USB cable, or try CAMERA_INDEX = 1 in config.py "
                               "(list cameras with: v4l2-ctl --list-devices).")
        self._ts = 0.0                 # when the newest grabbed frame arrived
        self._last_read = 0.0
        self._lock = threading.Lock()  # VideoCapture isn't thread-safe: grab / retrieve take turns
        self._stop = threading.Event()
        self._is_file = not isinstance(source, int)
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self):
        while not self._stop.is_set():
            with self._lock:
                ok = self.cap.grab()
                if ok:
                    self._ts = time.monotonic()
                elif self._is_file:    # loop test videos
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            if not ok and not self._is_file:
                time.sleep(0.05)
            elif self._is_file:
                time.sleep(1 / 30)
            else:
                time.sleep(0.001)      # let read() get the lock between grabs

    def read(self, timeout=2.0):
        """next NEW frame (BGR numpy array), never the same frame twice;
        None if the camera stalled"""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self._lock:
                if self._ts > self._last_read:
                    ok, frame = self.cap.retrieve()
                    if ok and frame is not None:
                        self._last_read = self._ts
                        if config.ROTATE:
                            frame = cv2.rotate(frame, _ROTATIONS[config.ROTATE])
                        return frame
            time.sleep(0.005)
        return None

    def close(self):
        self._stop.set()
        self._t.join(timeout=1)
        self.cap.release()
