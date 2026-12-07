"""
The pill gates: one servo each on the PCA9685, plus a sim version for laptops (--sim).
The motion is Jacey's from code/demo_dr_simi.py, unchanged.
"""
import time

import config


class ServoGate:
    """One swinging-disc gate. dispense_one() = LOAD -> settle -> approach -> DROP -> shake -> LOAD, then release."""

    def __init__(self, servo, channel: int, load: float, drop: float, sleep=time.sleep):
        self.servo, self.channel, self.load, self.drop = servo, channel, load, drop
        self._sleep = sleep
        servo.set_pulse_width_range(config.PULSE_MIN_US, config.PULSE_MAX_US)
        servo.actuation_range = config.ACTUATION_RANGE

    def move(self, angle, wait=config.MOVE_WAIT):
        self.servo.angle = angle
        self._sleep(wait)

    def release(self):
        self.servo.angle = None          # stop holding, no buzzing

    def wiggle(self, center, offsets, times):
        for _ in range(times):
            for off in offsets:
                self.move(center + off, config.SHAKE_WAIT)
            self.move(center, config.SHAKE_WAIT)

    def dispense_one(self):
        load, drop = self.load, self.drop
        toward = 1 if drop > load else -1          # direction from LOAD to DROP
        self.move(load, 0.5)
        # settle: wiggle only toward DROP, so the servo never pushes past its LOAD end stop
        self.wiggle(load, [toward * config.SHAKE_DEG], config.LOAD_SHAKES)
        self.move(load, config.LOAD_HOLD)
        # approach: stop just before DROP and rock back and forth to free a pill that is catching
        if config.APPROACH_SHAKES:
            pre = drop - toward * config.APPROACH_OFFSET
            self.move(pre, config.MOVE_WAIT)
            for _ in range(config.APPROACH_SHAKES):
                self.move(pre - toward * config.APPROACH_DEG, config.SHAKE_WAIT)
                self.move(pre, config.SHAKE_WAIT)
        self.move(drop, config.MOVE_WAIT)
        # release: shake both ways around DROP
        self.wiggle(drop, [-config.SHAKE_DEG, config.SHAKE_DEG], config.DROP_SHAKES)
        self.move(drop, config.DROP_HOLD)
        self.move(load, config.MOVE_WAIT)
        self.release()

    def to_load(self):
        self.move(self.load, 0.6)
        self.release()


class SimGate:
    def __init__(self, channel: int, log, seconds: float = config.SIM_SECONDS_PER_PILL):
        self.channel, self.log, self.seconds = channel, log, seconds

    def dispense_one(self):
        time.sleep(self.seconds)

    def to_load(self):
        pass

    def release(self):
        pass


def seconds_per_pill() -> float:
    """How long one ServoGate.dispense_one() takes (for the brain's timeout)."""
    c = config
    t = 0.5 + c.LOAD_SHAKES * 2 * c.SHAKE_WAIT + c.LOAD_HOLD
    if c.APPROACH_SHAKES:
        t += c.MOVE_WAIT + c.APPROACH_SHAKES * 2 * c.SHAKE_WAIT
    return t + c.MOVE_WAIT + c.DROP_SHAKES * 3 * c.SHAKE_WAIT + c.DROP_HOLD + c.MOVE_WAIT


def make_gates(sim: bool, log) -> dict:
    if sim:
        return {ch: SimGate(ch, log) for ch in config.SERVOS}
    from adafruit_servokit import ServoKit          # only on the Pi
    kit = ServoKit(channels=config.PCA9685_CHANNELS)
    return {ch: ServoGate(kit.servo[ch], ch, load, drop) for ch, (load, drop) in config.SERVOS.items()}
