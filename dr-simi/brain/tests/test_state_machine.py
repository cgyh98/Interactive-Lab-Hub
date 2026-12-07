import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import state_machine as sm  # noqa: E402
from schedule import Dose, Med  # noqa: E402

VIT = Med("Vitamin D", "gabi", 0, 1, ("08:00",))
IRON = Med("Iron", "gabi", 1, 2, ("08:00",))
OMEGA = Med("Omega-3", "jacey", 2, 1, ("08:00",))
T = sm.Timing(verify_timeout_s=10, confirm_timeout_s=60, remind_every_s=60, snooze_s=300,
              missed_after_s=1800, done_show_s=8, seconds_per_pill=2.5, hands_margin_s=5)


def dose(meds=(VIT, IRON), user="gabi", due=0.0, did="d1"):
    return Dose(did, user, due, tuple(meds))


class Run:
    """drives the machine and remembers the actions"""
    def __init__(self, present=True):
        self.m = sm.DoseMachine(T)
        self.now = 0.0
        self.actions = []
        if present:
            self.send(sm.Presence(True))

    def send(self, event, at=None):
        if at is not None:
            self.now = at
        out = self.m.handle(event, self.now)
        self.actions += out
        return out

    def tick(self, at):
        return self.send(sm.Tick(), at)

    def last(self, kind):
        return [a for a in self.actions if isinstance(a, kind)][-1]

    def all(self, kind):
        return [a for a in self.actions if isinstance(a, kind)]

    @property
    def state(self):
        return self.m.state

    def verified(self, ok=True, reason="ok", user="gabi"):
        rid = self.last(sm.Verify).request_id
        return self.send(sm.VerifyResult({"request_id": rid, "verified": ok, "user": user, "reason": reason}))

    def dispensed(self, ok=True):
        rid = self.last(sm.Dispense).request_id
        return self.send(sm.DispenseResult({"request_id": rid, "ok": ok, "dispensed": [], "error": None if ok else "jammed"}))


def test_happy_path():
    r = Run()
    r.send(sm.DoseDue(dose()))
    assert r.state == sm.VERIFYING                         # someone was already there: verify right away
    assert "Hi Gabi, time for your Vitamin D and Iron" in r.all(sm.Say)[0].text
    v = r.last(sm.Verify)
    assert (v.user, v.timeout_s) == ("gabi", 10)
    r.verified()
    assert r.state == sm.AWAIT_CONFIRM and r.last(sm.Leds) == sm.Leds("on", "off")
    r.send(sm.Button("green"))
    assert r.state == sm.DISPENSING
    assert r.last(sm.Dispense).items == [{"gate": 0, "count": 1}, {"gate": 1, "count": 2}]
    rid = r.last(sm.Dispense).request_id
    r.send(sm.DispenseProgress({"request_id": rid, "gate": 1, "done": 1, "total": 2}))
    assert r.m.snapshot(r.now)["progress"]["1"] == {"done": 1, "total": 2}
    r.dispensed()
    assert r.state == sm.DONE and r.last(sm.Log).event == "dose_taken"
    r.tick(r.now + 8)
    assert r.state == sm.IDLE and r.m.snapshot(r.now)["dose"] is None


def test_waits_for_someone_then_verifies():
    r = Run(present=False)
    r.send(sm.DoseDue(dose()))
    assert r.state == sm.DOSE_DUE and not r.all(sm.Verify)
    r.tick(60)
    assert len(r.all(sm.Say)) == 2                          # reminder repeated
    r.send(sm.Wave())
    assert r.state == sm.VERIFYING


@pytest.mark.parametrize("how", [sm.Presence(True), sm.Button("green")])
def test_other_ways_to_start_verifying(how):
    r = Run(present=False)
    r.send(sm.DoseDue(dose()))
    r.send(how)
    assert r.state == sm.VERIFYING


def test_wrong_user_then_retry_with_green():
    r = Run()
    r.send(sm.DoseDue(dose()))
    r.verified(ok=False, reason="wrong_user", user="jacey")
    assert r.state == sm.VERIFY_FAILED and r.last(sm.Leds) == sm.Leds("pulse", "on")
    assert r.last(sm.Say).text == "Sorry, this dose is for Gabi."
    assert r.last(sm.Log).event == "verify_failed" and r.last(sm.Log).data["seen"] == "jacey"
    assert r.m.snapshot(r.now)["reason"] == "wrong_user"
    first = r.last(sm.Verify).request_id
    r.send(sm.Button("green"))
    assert r.state == sm.VERIFYING and r.last(sm.Verify).request_id != first
    r.verified()
    assert r.state == sm.AWAIT_CONFIRM


def test_retry_when_someone_comes_back():
    r = Run()
    r.send(sm.DoseDue(dose()))
    r.verified(ok=False, reason="no_face", user=None)
    r.send(sm.Presence(False))
    r.send(sm.Presence(True))
    assert r.state == sm.VERIFYING


def test_late_answer_to_an_old_request_is_ignored():
    r = Run()
    r.send(sm.DoseDue(dose()))
    old = r.last(sm.Verify).request_id
    r.verified(ok=False, reason="no_face")
    r.send(sm.Button("green"))
    r.send(sm.VerifyResult({"request_id": old, "verified": True, "user": "gabi"}))
    assert r.state == sm.VERIFYING


def test_eyes_not_answering():
    r = Run()
    r.send(sm.DoseDue(dose()))
    rid = r.last(sm.Verify).request_id
    r.tick(14.9)
    assert r.state == sm.VERIFYING
    r.tick(15)                                              # timeout_s + 5
    assert r.state == sm.VERIFY_FAILED and r.m.reason == "eyes_not_responding"
    assert r.last(sm.CancelVerify).request_id == rid


def test_confirm_timeout_means_verify_again():
    r = Run()
    r.send(sm.DoseDue(dose()))
    r.verified()
    r.tick(r.now + 60)
    assert r.state == sm.VERIFYING and len(r.all(sm.Verify)) == 2


def test_snooze_then_reminded_again():
    r = Run()
    r.send(sm.DoseDue(dose()))
    r.verified()
    r.send(sm.Button("red"))
    assert r.state == sm.SNOOZED and r.last(sm.Log).event == "dose_snoozed"
    assert r.last(sm.Say).text == "Okay Gabi, I'll remind you in 5 minutes."
    r.tick(299)
    assert r.state == sm.SNOOZED
    r.tick(300)
    assert r.state == sm.VERIFYING and r.m.dose.dose_id == "d1"


def test_snooze_while_verifying_cancels_the_request():
    r = Run()
    r.send(sm.DoseDue(dose()))
    rid = r.last(sm.Verify).request_id
    r.send(sm.Button("red"))
    assert r.last(sm.CancelVerify).request_id == rid and r.state == sm.SNOOZED


def test_missed_while_waiting():
    r = Run(present=False)
    r.send(sm.DoseDue(dose()))
    r.tick(1800)
    assert r.state == sm.MISSED and r.last(sm.Log).event == "dose_missed"
    r.tick(1808)
    assert r.state == sm.IDLE


def test_missed_while_snoozed():
    r = Run()
    r.send(sm.DoseDue(dose()))
    r.send(sm.Button("red"), at=1700)
    r.tick(1800)
    assert r.last(sm.Log).event == "dose_missed" and r.state == sm.IDLE and not r.m.snoozed


def test_dispenser_fails_or_stays_silent():
    r = Run()
    r.send(sm.DoseDue(dose()))
    r.verified()
    r.send(sm.Button("green"))
    r.dispensed(ok=False)
    assert r.state == sm.DONE and r.last(sm.Log).event == "dispense_failed" and r.m.reason == "jammed"

    r = Run()
    r.send(sm.DoseDue(dose()))
    r.verified()
    r.send(sm.Button("green"), at=100)
    r.tick(100 + 3 * 2.5 + 5)                               # 3 pills
    assert r.state == sm.DONE and r.m.reason == "hands_not_responding"


def test_doses_queue_up_and_snoozed_doses_dont_block_new_ones():
    r = Run()
    r.send(sm.DoseDue(dose(did="gabi")))
    r.send(sm.DoseDue(dose((OMEGA,), "jacey", did="jacey")))
    assert r.m.dose.dose_id == "gabi" and r.m.snapshot(r.now)["queued"] == ["jacey"]
    r.send(sm.Button("red"))                                # snooze gabi -> jacey's dose starts
    assert r.m.dose.dose_id == "jacey" and r.state == sm.VERIFYING
    r.verified(user="jacey")
    r.send(sm.Button("green"))
    r.dispensed()
    r.tick(r.now + 8)
    assert r.state == sm.SNOOZED
    r.tick(300)
    assert r.m.dose.dose_id == "gabi"


def test_buttons_do_nothing_harmful_when_idle():
    r = Run()
    assert r.send(sm.Button("red")) == []
    assert r.send(sm.Button("green")) == [sm.Wake()]
    assert r.state == sm.IDLE


def test_touch_retry_checks_again_but_never_dispenses():
    r = Run()
    r.send(sm.DoseDue(dose()))
    r.verified(ok=False, reason="no_face", user=None)
    r.send(sm.Retry())
    assert r.state == sm.VERIFYING
    r.verified()
    r.send(sm.Retry())                                     # touch in AWAIT_CONFIRM: nothing
    assert r.state == sm.AWAIT_CONFIRM and not r.all(sm.Dispense)


def test_snooze_length_can_change_at_runtime():
    r = Run()
    r.m.t.snooze_s = 60
    r.send(sm.DoseDue(dose()))
    r.send(sm.Button("red"))
    assert r.last(sm.Say).text == "Okay Gabi, I'll remind you in 1 minute."
    r.tick(60)
    assert r.state == sm.VERIFYING
