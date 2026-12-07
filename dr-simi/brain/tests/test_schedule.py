import json
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

BRAIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BRAIN))
from schedule import DoseClock, Schedule  # noqa: E402

DATA = {
    "users": {"gabi": {"name": "Gabi"}, "jacey": {}},
    "meds": [
        {"name": "Vitamin D", "user": "gabi", "gate": 0, "pills": 1, "times": ["08:00", "20:00"]},
        {"name": "Iron", "user": "gabi", "gate": 1, "pills": 2, "times": ["08:00"]},
        {"name": "Omega-3", "user": "jacey", "gate": 2, "pills": 1, "times": ["08:00"]},
    ],
    "demo": [{"after_s": 5, "user": "gabi", "meds": ["Vitamin D", "Iron"]}, {"after_s": 0, "user": "jacey", "meds": ["Omega-3"]}],
}


def ts(day, hhmm):
    return datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time()).timestamp()


def test_shipped_schedule_loads():
    s = Schedule.load(BRAIN / "schedule.json")
    assert s.meds and s.demo


def test_grouping_and_items():
    s = Schedule.from_dict(DATA)
    doses = s.doses_on(date(2026, 12, 7))
    assert [d.dose_id for d in doses] == ["2026-12-07-0800-gabi", "2026-12-07-0800-jacey", "2026-12-07-2000-gabi"]
    gabi8 = doses[0]
    assert [m.name for m in gabi8.meds] == ["Vitamin D", "Iron"]
    assert gabi8.items() == [{"gate": 0, "count": 1}, {"gate": 1, "count": 2}] and gabi8.pills() == 3
    assert s.display_name("gabi") == "Gabi" and s.display_name("jacey") == "Jacey"


@pytest.mark.parametrize("patch,msg", [
    ({"users": {}}, "no users"),
    ({"meds": [{"name": "X", "user": "edmond", "gate": 0, "times": []}]}, "unknown user"),
    ({"meds": [{"name": "X", "user": "gabi", "gate": 3, "times": []}]}, "gate must be"),
    ({"meds": [{"name": "X", "user": "gabi", "gate": 0, "pills": 0, "times": []}]}, "pills must be"),
    ({"meds": [{"name": "X", "user": "gabi", "gate": 0, "times": ["8:00"]}]}, "HH:MM"),
    ({"demo": [{"after_s": 1, "user": "gabi", "meds": ["Omega-3"]}]}, "demo"),
])
def test_validation(patch, msg):
    with pytest.raises(ValueError, match=msg):
        Schedule.from_dict({**json.loads(json.dumps(DATA)), **patch})


def test_clock_gives_each_dose_once_and_catches_up():
    s = Schedule.from_dict(DATA)
    day = date(2026, 12, 7)
    clock = DoseClock(s, start=ts(day, "08:10"), catch_up_s=30 * 60)     # brain (re)started at 08:10
    first = clock.due(ts(day, "08:10"))
    assert [d.dose_id for d in first] == ["2026-12-07-0800-gabi", "2026-12-07-0800-jacey"]
    assert clock.due(ts(day, "12:00")) == []
    assert [d.dose_id for d in clock.due(ts(day, "20:00"))] == ["2026-12-07-2000-gabi"]
    assert clock.upcoming(ts(day, "20:30"))[0].dose_id == "2026-12-08-0800-gabi"     # tomorrow


def test_clock_ignores_old_doses():
    s = Schedule.from_dict(DATA)
    day = date(2026, 12, 7)
    clock = DoseClock(s, start=ts(day, "09:00"), catch_up_s=30 * 60)
    assert clock.due(ts(day, "09:00")) == []


def test_demo_clock():
    s = Schedule.from_dict(DATA)
    clock = DoseClock(s, start=1000.0, demo=True)
    assert [d.dose_id for d in clock.due(1000.0)] == ["demo1-jacey"]       # after_s = 0
    assert clock.upcoming(1000.0)[0].dose_id == "demo2-gabi"
    assert [d.dose_id for d in clock.due(1005.0)] == ["demo2-gabi"]
    assert clock.due(2000.0) == []
