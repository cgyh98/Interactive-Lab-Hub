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
