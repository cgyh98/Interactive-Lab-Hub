"""
Medication schedule: who takes what, from which gate, when.

schedule.json:
  users:  {"gabi": {"name": "Gabi"}}
  meds:   [{"name": "Vitamin D", "user": "gabi", "gate": 0, "pills": 1, "times": ["08:00"], "color": "#f4f1e8"}]
  demo:   [{"after_s": 5, "user": "gabi", "meds": ["Vitamin D"]}]      (fast-clock demo mode)

Meds of the same user due at the same time are one dose (one verify, one dispense).
"""
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from typing import Optional

N_GATES = 3


@dataclass(frozen=True)
class Med:
    name: str
    user: str
    gate: int
    pills: int
    times: tuple
    color: str = "#cccccc"


@dataclass(frozen=True)
class Dose:
    dose_id: str
    user: str
    due: float                 # epoch seconds
    meds: tuple                # Med, ...

    def items(self) -> list:
        """hands request: [{"gate": 0, "count": 1}, ...], one entry per gate"""
        per_gate = {}
        for m in self.meds:
            per_gate[m.gate] = per_gate.get(m.gate, 0) + m.pills
        return [{"gate": g, "count": n} for g, n in sorted(per_gate.items())]

    def pills(self) -> int:
        return sum(m.pills for m in self.meds)

    def to_dict(self) -> dict:
        return {"dose_id": self.dose_id, "user": self.user, "due": self.due,
                "meds": [{"name": m.name, "gate": m.gate, "pills": m.pills, "color": m.color} for m in self.meds]}


class Schedule:
    def __init__(self, users: dict, meds: list, demo: Optional[list] = None):
        self.users, self.meds, self.demo = users, meds, demo or []

    # ---------- loading ----------
    @classmethod
    def load(cls, path) -> "Schedule":
        return cls.from_dict(json.loads(Path(path).read_text()), source=str(path))

    @classmethod
    def from_dict(cls, data: dict, source: str = "schedule") -> "Schedule":
        def bad(msg):
            raise ValueError(f"{source}: {msg}")

        users = {k.strip().lower(): v for k, v in (data.get("users") or {}).items()}
        if not users:
            bad("no users")
        meds, names = [], set()
        for i, m in enumerate(data.get("meds") or []):
            where = f"meds[{i}] ({m.get('name', '?')})"
            name, user = m.get("name"), str(m.get("user", "")).lower()
            if not name:
                bad(f"{where}: missing name")
            if (user, name) in names:
                bad(f"{where}: {user} has two meds called {name!r}")
            names.add((user, name))
            if user not in users:
                bad(f"{where}: unknown user {user!r} (users: {', '.join(users)})")
            gate, pills = m.get("gate"), m.get("pills", 1)
            if not isinstance(gate, int) or not 0 <= gate < N_GATES:
                bad(f"{where}: gate must be 0..{N_GATES - 1}, got {gate!r}")
            if not isinstance(pills, int) or pills < 1:
                bad(f"{where}: pills must be a whole number >= 1, got {pills!r}")
            times = tuple(m.get("times") or [])
            for t in times:
                if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(t)):
                    bad(f"{where}: time {t!r} must be HH:MM (24 h)")
            meds.append(Med(name, user, gate, pills, times, m.get("color", "#cccccc")))
        if not meds:
            bad("no meds")
        demo = []
        for i, d in enumerate(data.get("demo") or []):
            user = str(d.get("user", "")).lower()
            picked = [m for m in meds if m.user == user and m.name in (d.get("meds") or [])]
            if user not in users or len(picked) != len(d.get("meds") or []) or not picked:
                bad(f"demo[{i}]: every med must be one of {user!r}'s meds")
            demo.append((float(d.get("after_s", 0)), user, tuple(picked)))
        return cls(users, meds, sorted(demo, key=lambda x: x[0]))

    def display_name(self, user: str) -> str:
        return (self.users.get(user) or {}).get("name") or user.capitalize()

    # ---------- doses ----------
    def doses_on(self, day: date) -> list:
        """all doses of one day, grouped by (user, time), sorted by due time"""
        groups = {}
        for m in self.meds:
            for t in m.times:
                groups.setdefault((t, m.user), []).append(m)
        out = []
        for (t, user), meds in groups.items():
            hh, mm = map(int, t.split(":"))
            due = datetime.combine(day, dtime(hh, mm)).timestamp()
            out.append(Dose(f"{day.isoformat()}-{t.replace(':', '')}-{user}", user, due, tuple(meds)))
        return sorted(out, key=lambda d: (d.due, d.user))

    def dose_now(self, user: str, now: float, dose_id: str) -> Optional[Dose]:
        """A dose for `user` due right now (the screen's "Start demo"): their meds from the demo list,
        or all their meds if they have no demo entry. None if the user is unknown or has no meds."""
        user = (user or "").strip().lower()
        if user not in self.users:
            return None
        meds = next((m for _, u, m in self.demo if u == user), None) or tuple(m for m in self.meds if m.user == user)
        return Dose(dose_id, user, now, tuple(meds)) if meds else None

    def demo_doses(self, start: float) -> list:
        return [Dose(f"demo{i + 1}-{user}", user, start + after, meds)
                for i, (after, user, meds) in enumerate(self.demo)]


class DoseClock:
    """Hands out each dose once, when it comes due.
    On start it also picks up doses from the last `catch_up_s` seconds (e.g. after a reboot)."""

    def __init__(self, schedule: Schedule, start: float, demo: bool = False, catch_up_s: float = 0):
        self.schedule, self.demo = schedule, demo
        self._demo = schedule.demo_doses(start) if demo else []
        self._since = start - (1.0 if demo else catch_up_s)     # demo: a dose at after_s=0 still counts
        self._given = set()

    def due(self, now: float) -> list:
        if self.demo:
            doses = self._demo
        else:
            first = datetime.fromtimestamp(self._since).date()
            last = datetime.fromtimestamp(now).date()
            doses = [d for n in range((last - first).days + 1) for d in self.schedule.doses_on(first + timedelta(days=n))]
        out = [d for d in doses if self._since < d.due <= now and d.dose_id not in self._given]
        self._given.update(d.dose_id for d in out)
        return out

    def today(self, now: float) -> list:
        """today's doses (or the demo doses in demo mode), for the schedule screen"""
        return list(self._demo) if self.demo else self.schedule.doses_on(datetime.fromtimestamp(now).date())

    def upcoming(self, now: float, n: int = 1) -> list:
        """next doses after now (for the idle screen)"""
        if self.demo:
            return [d for d in self._demo if d.due > now][:n]
        today = datetime.fromtimestamp(now).date()
        doses = self.schedule.doses_on(today) + self.schedule.doses_on(today + timedelta(days=1))
        return [d for d in doses if d.due > now][:n]
