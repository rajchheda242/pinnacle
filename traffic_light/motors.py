"""Motor control for the 2WD car, with smooth speed ramps and a dead-man watchdog.

Wiring is the same as ~/motor_test.py (BCM numbering, L293D, EN jumpered):
  Left motor : GPIO 24 forward, GPIO 23 backward
  Right motor: GPIO 27 forward, GPIO 17 backward

A background thread moves the actual PWM duty toward the requested target at a
limited rate (accel / decel), so the car starts and stops smoothly. If nobody
calls set_target() for `watchdog_s` seconds (the vision loop hung or crashed),
the motors are cut.

FakeMotors has the same interface and just records the speed, for testing on a
laptop (`--dry-run`).
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

LEFT_PINS = (24, 23)    # (forward, backward), same as motor_test.py
RIGHT_PINS = (27, 17)


class _Ramp:
    """Shared ramp + watchdog logic. Subclasses implement _apply(duty)."""

    def __init__(self, min_duty=0.40, kick_duty=0.80, kick_s=0.12, watchdog_s=0.6, tick_hz=50):
        self.min_duty = min_duty      # below this the wheels only hum, so treat as stopped
        self.kick_duty = kick_duty    # short burst to get moving from standstill
        self.kick_s = kick_s
        self.watchdog_s = watchdog_s
        self.tick = 1.0 / tick_hz
        self.target = 0.0
        self.rate = 1.0               # duty change per second
        self.duty = 0.0
        self._fed = time.monotonic()
        self._kick_until = 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def set_target(self, speed: float, rate: float):
        """speed 0..1, rate = how fast to get there (duty per second; large = instant)."""
        with self._lock:
            self.target = max(0.0, min(1.0, speed))
            self.rate = max(0.01, rate)
            self._fed = time.monotonic()

    def emergency_stop(self):
        with self._lock:
            self.target = self.duty = 0.0
            self._apply(0.0)

    def _loop(self):
        last = time.monotonic()
        while not self._stop.is_set():
            time.sleep(self.tick)
            now = time.monotonic()
            dt, last = now - last, now
            with self._lock:
                if now - self._fed > self.watchdog_s:
                    self.target, self.rate = 0.0, 100.0   # nobody is driving: cut power
                was_stopped = self.duty == 0.0
                step = self.rate * dt
                d = self.duty
                d = min(self.target, d + step) if self.target > d else max(self.target, d - step)
                # Skip the "hum" band: jump straight to min_duty going up, to 0 going down.
                if 0 < d < self.min_duty:
                    d = self.min_duty if self.target >= self.min_duty and self.target > self.duty else 0.0
                self.duty = d
                if was_stopped and d > 0:
                    self._kick_until = now + self.kick_s
                out = max(d, self.kick_duty) if (d > 0 and now < self._kick_until) else d
                self._apply(out)

    def close(self):
        self._stop.set()
        self._thread.join(timeout=1)
        self._apply(0.0)
        self._release()

    def _apply(self, duty):
        raise NotImplementedError

    def _release(self):
        pass


TRIM_FILE = Path(__file__).resolve().parent / "motor_trim.json"


# The right wheel runs about 25-30% slower than the left at the same power, so
# it gets a boost. Measured by eye on 2026-11-22; calibrate_motors.py saves a
# fine-tuned value to motor_trim.json, which overrides this.
DEFAULT_TRIM = (1.0, 1.38)   # (left, right); 1.38 ~= 1 / 0.725


def load_trim():
    """Per-wheel boost from motor_trim.json, else DEFAULT_TRIM (1.0 = unchanged)."""
    try:
        t = json.loads(TRIM_FILE.read_text())
        return float(t.get("left", 1.0)), float(t.get("right", 1.0))
    except (OSError, ValueError):
        return DEFAULT_TRIM


def trimmed(duty, trim, min_duty):
    """Boost one wheel. Below min_duty the motor doesn't turn at all, so the
    wheel's speed follows the power *above* that point; scaling only that part
    keeps the wheels matched at cruise, approach and crawl speeds alike
    (scaling the whole duty would over-correct at low speed)."""
    if duty <= 0:
        return 0.0
    return min(1.0, min_duty + max(0.0, duty - min_duty) * trim)


class Motors(_Ramp):
    def __init__(self, trim=None, **kw):
        from gpiozero import Motor
        self.left = Motor(forward=LEFT_PINS[0], backward=LEFT_PINS[1], pwm=True)
        self.right = Motor(forward=RIGHT_PINS[0], backward=RIGHT_PINS[1], pwm=True)
        self.trim = trim or load_trim()
        super().__init__(**kw)

    def _apply(self, duty):
        if duty > 0:
            self.left.forward(trimmed(duty, self.trim[0], self.min_duty))
            self.right.forward(trimmed(duty, self.trim[1], self.min_duty))
        else:
            self.left.stop()
            self.right.stop()

    def _release(self):
        self.left.close()
        self.right.close()
        hold_pins_low()


class FakeMotors(_Ramp):
    def __init__(self, **kw):
        self.applied = 0.0
        super().__init__(**kw)

    def _apply(self, duty):
        self.applied = duty


def hold_pins_low():
    """gpiozero leaves pins as inputs on close and the driver's pull-ups would
    switch the motors on. Drive every motor pin low instead."""
    pins = ",".join(map(str, LEFT_PINS + RIGHT_PINS))
    subprocess.run(["pinctrl", "set", pins, "op", "dl"], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    hold_pins_low()
