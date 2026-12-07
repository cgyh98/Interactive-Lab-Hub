"""
The dose flow as a pure state machine: events in, actions out. No MQTT, no hardware, no clock
(every call gets `now`), so every path is unit-tested.

  IDLE ─dose due─► DOSE_DUE ─someone there─► VERIFYING ─ok─► AWAIT_CONFIRM ─green─► DISPENSING ─► DONE ─► IDLE
                      ▲                          │ fail                 │ timeout
                      │                          ▼                      │
                      │                    VERIFY_FAILED ─green/face─► VERIFYING
                      └──────────────────────────────────────────────────┘
  red button in DOSE_DUE / VERIFYING / VERIFY_FAILED / AWAIT_CONFIRM -> snooze (SNOOZED while waiting)
  nothing taken MISSED_AFTER_S after the dose was due -> MISSED

SNOOZED behaves like IDLE (new doses can still come in); it just shows that a dose is waiting.
Doses that come due while another dose is in progress wait in a queue.
"""
from dataclasses import dataclass, field
from typing import Optional

from schedule import Dose

IDLE, DOSE_DUE, VERIFYING, VERIFY_FAILED, AWAIT_CONFIRM, DISPENSING, DONE, SNOOZED, MISSED = (
    "IDLE", "DOSE_DUE", "VERIFYING", "VERIFY_FAILED", "AWAIT_CONFIRM", "DISPENSING", "DONE", "SNOOZED", "MISSED")


# ---------------- events ----------------
@dataclass(frozen=True)
class DoseDue:
    dose: Dose


@dataclass(frozen=True)
class Presence:
    present: bool


@dataclass(frozen=True)
class Wave:
    pass


@dataclass(frozen=True)
class Button:
    name: str                  # "green" | "red"


@dataclass(frozen=True)
class VerifyResult:
    result: dict               # eyes/result payload


@dataclass(frozen=True)
class DispenseProgress:
    progress: dict             # hands/progress payload


@dataclass(frozen=True)
class DispenseResult:
    result: dict               # hands/result payload


@dataclass(frozen=True)
class Retry:
    """touchscreen "try again": check the face again (never dispenses, only the green button does)"""


@dataclass(frozen=True)
class Tick:
    pass


# ---------------- actions ----------------
@dataclass(frozen=True)
class Say:
    text: str


@dataclass(frozen=True)
class Leds:
    green: str                 # "off" | "on" | "pulse"
    red: str


@dataclass(frozen=True)
class Verify:
    request_id: str
    user: str
    timeout_s: float


@dataclass(frozen=True)
class CancelVerify:
    request_id: str


@dataclass(frozen=True)
class Dispense:
    request_id: str
    items: list


@dataclass(frozen=True)
class Log:
    event: str                 # dose_taken | dose_missed | dose_snoozed | verify_failed | dispense_failed
    data: dict


@dataclass(frozen=True)
class Wake:
    pass


@dataclass
class Timing:
    verify_timeout_s: float = 10
    confirm_timeout_s: float = 60
    remind_every_s: float = 60
    snooze_s: float = 300
    missed_after_s: float = 1800
    done_show_s: float = 8
    seconds_per_pill: float = 2.5
    hands_margin_s: float = 5

    @classmethod
    def from_config(cls, c) -> "Timing":
        return cls(c.VERIFY_TIMEOUT_S, c.CONFIRM_TIMEOUT_S, c.REMIND_EVERY_S, c.SNOOZE_S, c.MISSED_AFTER_S,
                   c.DONE_SHOW_S, c.SECONDS_PER_PILL, c.HANDS_MARGIN_S)


def _list(names: list) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class DoseMachine:
    def __init__(self, timing: Timing = None, name_of=lambda user: user.capitalize()):
        self.t = timing or Timing()
        self.name_of = name_of
        self.state = IDLE
        self.dose: Optional[Dose] = None
        self.queue: list = []              # doses waiting for the device
        self.snoozed: list = []            # (dose, until)
        self.present = False
        self.request_id: Optional[str] = None
        self.deadline: Optional[float] = None
        self.next_remind: Optional[float] = None
        self.reason: Optional[str] = None  # why verify / dispense failed (for the screen)
        self.seen_user: Optional[str] = None
        self.progress: dict = {}           # gate -> {"done", "total"}
        self.snoozes: dict = {}            # dose_id -> count
        self._n = 0

    # ---------- public ----------
    def handle(self, event, now: float) -> list:
        out: list = []
        if isinstance(event, DoseDue):
            self.queue.append(event.dose)
        elif isinstance(event, Presence):
            was, self.present = self.present, event.present
            if event.present and not was:
                self._someone_there(out, now, came_back=True)
        elif isinstance(event, Wave):
            self._someone_there(out, now, came_back=True)
        elif isinstance(event, Button):
            self._button(event.name, out, now)
        elif isinstance(event, Retry):
            if self.state in (DOSE_DUE, VERIFY_FAILED):
                self._verify(out, now)
            elif self.state in (IDLE, SNOOZED):
                out.append(Wake())
        elif isinstance(event, VerifyResult):
            self._verify_result(event.result, out, now)
        elif isinstance(event, DispenseProgress):
            p = event.progress
            if self.state == DISPENSING and p.get("request_id") == self.request_id:
                self.progress[p.get("gate")] = {"done": p.get("done"), "total": p.get("total")}
        elif isinstance(event, DispenseResult):
            r = event.result
            if self.state == DISPENSING and r.get("request_id") == self.request_id:
                self._dispensed(r, out, now)
        self._tick(out, now)
        return out

    def snapshot(self, now: float) -> dict:
        """everything the screen needs (published retained on brain/state)"""
        d = self.dose
        return {
            "state": self.state,
            "user": d.user if d else None,
            "name": self.name_of(d.user) if d else None,
            "dose_id": d.dose_id if d else None,
            "dose": d.to_dict() if d else None,
            "reason": self.reason,
            "seen_user": self.seen_user,
            "seen_name": self.name_of(self.seen_user) if self.seen_user else None,
            "progress": {str(k): v for k, v in self.progress.items()},
            "seconds_left": round(self.deadline - now, 1) if self.deadline and self.state in (AWAIT_CONFIRM,) else None,
            "snoozed": [{"dose_id": s.dose_id, "user": s.user, "name": self.name_of(s.user), "until": u} for s, u in self.snoozed],
            "queued": [q.dose_id for q in self.queue],
        }

    # ---------- helpers ----------
    def _rid(self, kind: str) -> str:
        self._n += 1
        return f"{self.dose.dose_id}/{kind}{self._n}"

    def _go(self, state, deadline=None):
        self.state, self.deadline = state, deadline

    def _idle(self, out):
        self.dose, self.request_id, self.reason, self.seen_user, self.progress = None, None, None, None, {}
        self.next_remind = None
        out.append(Leds("off", "off"))
        self._go(SNOOZED if self.snoozed else IDLE)

    def _alarm(self, dose, out, now):
        """start (or restart) a dose: remind, and verify right away if someone is there"""
        self.dose, self.reason, self.seen_user, self.progress = dose, None, None, {}
        self._go(DOSE_DUE)
        out += [Wake(), Leds("off", "off"), Say(self._reminder())]
        self.next_remind = now + self.t.remind_every_s
        if self.present:
            self._verify(out, now)

    def _reminder(self) -> str:
        d = self.dose
        return f"Hi {self.name_of(d.user)}, time for your {_list([m.name for m in d.meds])}. Please look at the camera."

    def _verify(self, out, now):
        self.request_id = self._rid("v")
        self.reason = None
        self._go(VERIFYING, now + self.t.verify_timeout_s + 5)
        out.append(Verify(self.request_id, self.dose.user, self.t.verify_timeout_s))

    def _someone_there(self, out, now, came_back):
        if self.state in (IDLE, SNOOZED, DONE, MISSED):
            out.append(Wake())
        elif self.state == DOSE_DUE or (self.state == VERIFY_FAILED and came_back):
            self._verify(out, now)

    def _snooze(self, out, now):
        d = self.dose
        if self.state == VERIFYING:
            out.append(CancelVerify(self.request_id))
        until = now + self.t.snooze_s
        self.snoozed.append((d, until))
        self.snoozes[d.dose_id] = self.snoozes.get(d.dose_id, 0) + 1
        mins = max(1, round(self.t.snooze_s / 60))
        out += [Say(f"Okay {self.name_of(d.user)}, I'll remind you in {mins} minute{'s' if mins != 1 else ''}."),
                Log("dose_snoozed", {"dose_id": d.dose_id, "user": d.user, "until": until,
                                     "times": self.snoozes[d.dose_id]})]
        self._idle(out)

    def _missed(self, dose, out):
        out.append(Log("dose_missed", {"dose_id": dose.dose_id, "user": dose.user,
                                       "meds": [m.name for m in dose.meds]}))

    # ---------- events ----------
    def _button(self, name, out, now):
        if name == "red" and self.state in (DOSE_DUE, VERIFYING, VERIFY_FAILED, AWAIT_CONFIRM):
            self._snooze(out, now)
        elif name == "green":
            if self.state == AWAIT_CONFIRM:
                d = self.dose
                self.request_id = self._rid("d")
                self.progress = {i["gate"]: {"done": 0, "total": i["count"]} for i in d.items()}
                self._go(DISPENSING, now + d.pills() * self.t.seconds_per_pill + self.t.hands_margin_s)
                out += [Leds("pulse", "off"), Say("Here come your pills."), Dispense(self.request_id, d.items())]
            elif self.state in (DOSE_DUE, VERIFY_FAILED):
                self._verify(out, now)                       # green = "it's me, check again"
            elif self.state in (IDLE, SNOOZED):
                out.append(Wake())

    def _verify_result(self, r, out, now):
        if self.state != VERIFYING or r.get("request_id") != self.request_id:
            return                                           # late answer to an old request
        d = self.dose
        if r.get("verified"):
            self.seen_user = r.get("user")
            self._go(AWAIT_CONFIRM, now + self.t.confirm_timeout_s)
            out += [Leds("on", "off"), Say(f"Thanks {self.name_of(d.user)}. Press the green button for your pills.")]
        else:
            self._verify_failed(r.get("reason") or "unknown", r.get("user"), out)

    def _verify_failed(self, reason, seen, out):
        d = self.dose
        self.reason, self.seen_user = reason, seen
        self._go(VERIFY_FAILED)
        name = self.name_of(d.user)
        if reason == "wrong_user":
            text = f"Sorry, this dose is for {name}."
        elif reason in ("no_users", "not_enrolled"):
            text = f"I don't know {name}'s face yet. Please ask for help to add it."
        elif reason in ("eyes_not_responding", "busy"):
            text = "The camera isn't ready. Press the green button to try again."
        else:                                                # no_face, unknown_face
            text = f"I couldn't see {name}. Look at the camera and press the green button to try again."
        # red = "not verified"; green pulses because pressing it tries again
        out += [Leds("pulse", "on"), Say(text),
                Log("verify_failed", {"dose_id": d.dose_id, "user": d.user, "reason": reason, "seen": seen})]

    def _dispensed(self, r, out, now):
        d = self.dose
        if r.get("ok"):
            out += [Leds("off", "off"), Say("All done. Your pills are in the tray."),
                    Log("dose_taken", {"dose_id": d.dose_id, "user": d.user, "meds": [m.name for m in d.meds],
                                       "dispensed": r.get("dispensed")})]
            self.reason = None
        else:
            self.reason = r.get("error") or "dispense_failed"
            out += [Leds("off", "on"), Say("Something went wrong with the dispenser. Please ask for help."),
                    Log("dispense_failed", {"dose_id": d.dose_id, "user": d.user, "error": self.reason,
                                            "dispensed": r.get("dispensed")})]
        self.request_id = None
        self._go(DONE, now + self.t.done_show_s)

    def _tick(self, out, now):
        s = self.state
        # timeouts of the current step
        if s == VERIFYING and now >= self.deadline:
            out.append(CancelVerify(self.request_id))
            self._verify_failed("eyes_not_responding", None, out)
        elif s == AWAIT_CONFIRM and now >= self.deadline:
            self._alarm(self.dose, out, now)                 # took too long: verify again
        elif s == DISPENSING and now >= self.deadline:
            self._dispensed({"ok": False, "error": "hands_not_responding"}, out, now)
        elif s in (DONE, MISSED) and now >= self.deadline:
            self._idle(out)

        # a waiting dose that was never taken
        if self.state in (DOSE_DUE, VERIFY_FAILED, AWAIT_CONFIRM) and now >= self.dose.due + self.t.missed_after_s:
            self._missed(self.dose, out)
            out += [Leds("off", "off"), Say(f"{self.name_of(self.dose.user)}, I marked this dose as missed.")]
            self._go(MISSED, now + self.t.done_show_s)
        for d, until in list(self.snoozed):
            if now >= d.due + self.t.missed_after_s:
                self.snoozed.remove((d, until))
                self._missed(d, out)
        if self.state == SNOOZED and not self.snoozed:
            self._go(IDLE)

        # repeat the reminder while waiting
        if self.state == DOSE_DUE and self.next_remind and now >= self.next_remind:
            out.append(Say(self._reminder()))
            self.next_remind = now + self.t.remind_every_s

        # start the next dose when the device is free
        if self.state in (IDLE, SNOOZED):
            ready = [x for x in self.snoozed if now >= x[1]]
            if ready:
                self.snoozed.remove(ready[0])
                self._alarm(ready[0][0], out, now)
            elif self.queue:
                d = self.queue.pop(0)
                if now >= d.due + self.t.missed_after_s:
                    self._missed(d, out)
                else:
                    self._alarm(d, out, now)
