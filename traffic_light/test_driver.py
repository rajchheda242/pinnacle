#!/usr/bin/env python3
"""Scenario tests for the driving rules (driver.py), the stop line tracker and
the motor ramp. No hardware needed:  python3 test_driver.py"""
import time

from driver import Driver
from motors import FakeMotors
from stop_line import StopLineObs, StopLineTracker

FPS = 15
results = []


def sim(steps, line_model=False, start_moving=None):
    """steps: list of (seconds, light, conf, line_y or None, frame_ok).
    Simulates speed as following the command instantly-ish (ramped)."""
    d = Driver()
    tr = StopLineTracker(line_model)
    t, speed, log = 0.0, 0.0, []
    for dur, light, conf, line_y, frame_ok in steps:
        for _ in range(int(dur * FPS)):
            t += 1 / FPS
            obs = StopLineObs(line_y, 0.9) if line_y is not None else None
            line = tr.update(obs, speed > 0, t)
            cmd = d.step(light, conf, line, t, frame_age=0 if frame_ok else 1.0, moving=speed > 0)
            step = cmd.rate / FPS
            speed = min(cmd.speed, speed + step) if cmd.speed > speed else max(cmd.speed, speed - step)
            if speed < 0.4 and cmd.speed < speed:
                speed = 0.0
            if not log or log[-1] != cmd.mode:
                log.append(cmd.mode)
    return log, speed


def check(name, got, want):
    ok = got == want
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got  {got}\n      want {want}"))


G, Y, R, N = "green", "yellow", "red", "none"

# --- without the stop line model --------------------------------------------
log, v = sim([(2, N, None, None, True)])
check("boot with no light: stays stopped", (log, v), (["WAIT"], 0.0))

log, v = sim([(1, R, 1.0, None, True), (1, N, None, None, True)])
check("boot on red: stays stopped", (log, v), (["WAIT"], 0.0))

log, v = sim([(0.1, G, 0.9, None, True), (0.1, N, None, None, True), (1, N, None, None, True)])
check("green flicker shorter than confirm time: no start", log, ["WAIT"])

log, v = sim([(1, G, 0.3, None, True)])
check("low-confidence green: no start", log, ["WAIT"])

log, v = sim([(1, G, 0.9, None, True), (2, N, None, None, True)])
check("green: start, keep driving when the light leaves view", (log, v), (["WAIT", "DRIVE"], 0.7))

log, v = sim([(1, G, 0.9, None, True), (1, Y, 1.0, None, True), (2, Y, 1.0, None, True)])
check("yellow: slow down and stop, then wait", (log, v), (["WAIT", "DRIVE", "STOPPING", "WAIT"], 0.0))

log, v = sim([(1, G, 0.9, None, True), (0.3, R, 1.0, None, True), (2, N, None, None, True)])
check("red then light lost: stay stopped", (log[-1], v), ("WAIT", 0.0))

log, v = sim([(1, G, 0.9, None, True), (1, R, 1.0, None, True), (2, G, 0.9, None, True)])
check("red then green: go again", (log, v), (["WAIT", "DRIVE", "STOPPING", "WAIT", "DRIVE"], 0.7))

log, v = sim([(1, G, 0.9, None, True), (0.5, N, None, None, False), (1, N, None, None, True)])
check("camera stalls while driving: stop, then resume", (log, v), (["WAIT", "DRIVE", "FAULT", "DRIVE"], 0.7))

log, v = sim([(1, N, None, None, False), (1, N, None, None, True)])
check("camera stall at boot: still needs green", log, ["FAULT", "WAIT"])

# --- with a stop line model -------------------------------------------------
def approach(light, ys):
    return [(0.2, light, 1.0, y, True) for y in ys]

go = [(1, G, 0.9, None, True)]
log, v = sim(go + approach(R, [0.3, 0.4, 0.5, 0.65, 0.75, 0.88]) + [(1, R, 1.0, 0.88, True)], line_model=True)
check("red with line ahead: roll up, stop at line", (log, v), (["WAIT", "DRIVE", "APPROACH", "STOPPING", "WAIT"], 0.0))

log, v = sim(go + approach(G, [0.3, 0.6, 0.8]) + [(1, R, 1.0, None, True)], line_model=True)
check("red after crossing the line: keep going", (log[-1], v), ("PROCEED", 0.7))

log, v = sim(go + approach(G, [0.6, 0.87]) + [(0.3, Y, 1.0, 0.9, True)], line_model=True)
check("yellow right at the line: go through", log[-1], "PROCEED")

log, v = sim(go + approach(Y, [0.3, 0.4]) + [(2, Y, 1.0, None, True)], line_model=True)
check("yellow, line lost far away: stop", (log[-1], v), ("WAIT", 0.0))

log, v = sim(go + approach(G, [0.5, 0.8]) + [(1, R, 1.0, None, True), (2, N, None, None, True)],
             line_model=True)
check("through intersection: back to DRIVE", (log[-1], v), ("DRIVE", 0.7))

# --- motor ramp -------------------------------------------------------------
m = FakeMotors(watchdog_s=0.3)
m.set_target(0.7, 0.7 / 0.8)
time.sleep(0.05)
kick = m.applied
time.sleep(0.12)
m.set_target(0.7, 1)
mid = m.duty
time.sleep(0.6)  # not fed: watchdog
cut = m.duty
m.close()
check("motor: kick-start, skips hum band, watchdog cuts", (kick >= 0.8, 0.4 <= mid < 0.7, cut), (True, True, 0.0))

print(f"\n{sum(results)}/{len(results)} passed")
raise SystemExit(0 if all(results) else 1)
