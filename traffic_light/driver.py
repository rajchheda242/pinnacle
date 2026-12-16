"""Driving decisions from the traffic light state and the stop line status.

Pure logic, no hardware: step() takes what the camera saw and returns the
mode, a target speed and how fast to reach it. test_driver.py exercises it.

Modes
  WAIT      stopped, waiting for a confirmed green (also the start-up mode)
  DRIVE     cruising
  APPROACH  red/yellow ahead and the stop line is visible: roll up to it slowly
  STOPPING  braking for red/yellow (no stop line info, or we reached the line)
  PROCEED   red/yellow, but the car is already past the stop line (or too
            close to stop on yellow): carry on through
  FAULT     camera frames stopped arriving: stop until they come back

Rules
  * Start only on green with good confidence, held for go_confirm_s.
  * Green or no light while moving: keep driving.
  * Yellow: slow down and come to a stop. Red: stop, more firmly.
  * If the stop line is visible, creep up to it and stop there instead of
    stopping early.
  * Past the stop line (status "crossed"): keep going on red or yellow.
  * Yellow with the car right at the line: keep going (can't stop in time).
  * Once braking for red/yellow, only a confirmed green restarts the car;
    losing sight of the light doesn't.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DriveConfig:
    cruise: float = 0.70          # PWM duty while driving
    approach: float = 0.50        # rolling up to a visible stop line
    crawl: float = 0.42           # last stretch to the line (just above the hum band)
    accel_s: float = 0.8          # 0 -> cruise takes this long
    yellow_brake_s: float = 1.2   # cruise -> 0 on yellow (gentle)
    red_brake_s: float = 0.35     # cruise -> 0 on red (firm)
    go_conf: float = 0.55         # green confidence needed to start
    go_confirm_s: float = 0.30    # green must hold this long
    fault_s: float = 0.5          # no frame for this long = camera fault
    proceed_clear_s: float = 1.0  # PROCEED ends after the light has been green/none this long


@dataclass
class Command:
    mode: str
    speed: float
    rate: float      # duty per second
    reason: str


class Driver:
    def __init__(self, cfg: DriveConfig | None = None):
        self.cfg = cfg or DriveConfig()
        self.mode = "WAIT"
        self.reason = "starting up: waiting for green"
        self.green_since = None
        self.clear_since = None
        self.stop_for = None          # "red" / "yellow" while braking or waiting
        self.before_fault = None

    # -- helpers ----------------------------------------------------------
    def _rate(self, seconds):
        return self.cfg.cruise / max(0.05, seconds)

    def _set(self, mode, reason):
        self.mode, self.reason = mode, reason

    def _green_confirmed(self, light, conf, now):
        if light == "green" and (conf is None or conf >= self.cfg.go_conf):
            if self.green_since is None:
                self.green_since = now
            return now - self.green_since >= self.cfg.go_confirm_s
        self.green_since = None
        return False

    # -- main -------------------------------------------------------------
    def step(self, light: str, conf: float | None, line: str, now: float,
             frame_age: float = 0.0, moving: bool = True) -> Command:
        """light: red/yellow/green/none (smoothed). conf: confidence of the
        chosen light, None if unknown. line: StopLineTracker status.
        frame_age: seconds since the last camera frame. moving: motors on."""
        c = self.cfg
        green_ok = self._green_confirmed(light, conf, now)
        stop_light = light in ("red", "yellow")

        # Camera fault overrides everything.
        if frame_age > c.fault_s:
            if self.mode != "FAULT":
                self.before_fault = self.mode
                self._set("FAULT", f"no camera frame for {frame_age:.1f}s")
            return Command("FAULT", 0.0, self._rate(c.red_brake_s), self.reason)
        if self.mode == "FAULT":
            # Frames are back. If we were moving, re-evaluate as if driving
            # (a red/yellow in view will stop us again); otherwise keep waiting.
            prev = self.before_fault
            self._set("DRIVE" if prev in ("DRIVE", "PROCEED") else "WAIT",
                      "camera back" + ("" if prev in ("DRIVE", "PROCEED") else ": waiting for green"))

        m = self.mode

        if m == "WAIT":
            if green_ok:
                self._set("DRIVE", "green")
            else:
                return Command("WAIT", 0.0, self._rate(c.red_brake_s), self.reason)

        elif m == "STOPPING":
            if green_ok:
                self._set("DRIVE", "green")
            elif light == "red" and self.stop_for == "yellow":
                self.stop_for = "red"
                self.reason = "red: stopping"
            if self.mode == "STOPPING" and not moving:
                self._set("WAIT", f"stopped for {self.stop_for}: waiting for green")
                return Command("WAIT", 0.0, self._rate(c.red_brake_s), self.reason)

        elif m == "APPROACH":
            if green_ok:
                self._set("DRIVE", "green")
            elif line == "crossed":
                self._set("PROCEED", "passed the stop line while approaching")
            elif line == "at":
                self._set("STOPPING", f"{self.stop_for}: at the stop line")
            elif line in ("none", "unknown"):
                self._set("STOPPING", f"{self.stop_for}: lost the stop line, stopping here")
            elif light == "red":
                self.stop_for = "red"

        elif m == "PROCEED":
            if stop_light:
                self.clear_since = None
            else:
                self.clear_since = self.clear_since or now
                if now - self.clear_since >= c.proceed_clear_s:
                    self._set("DRIVE", "through the intersection")
            if line in ("ahead", "near") and stop_light:
                self._set("DRIVE", "new stop line ahead")  # next intersection: re-decide below

        # DRIVE (also reached from the transitions above): decide on red/yellow.
        if self.mode == "DRIVE" and stop_light:
            self.stop_for = light
            if line == "crossed":
                self._set("PROCEED", f"{light}, but already past the stop line")
            elif light == "yellow" and line == "at" and moving:
                self._set("PROCEED", "yellow at the stop line: too close to stop")
            elif line in ("ahead", "near"):
                self._set("APPROACH", f"{light}: rolling up to the stop line")
            elif line == "at":
                self._set("STOPPING", "red: at the stop line")
            else:
                self._set("STOPPING", f"{light}: stopping"
                          + (" (no stop line detector)" if line == "unknown" else ""))

        # Output for the final mode.
        m = self.mode
        if m in ("DRIVE", "PROCEED"):
            return Command(m, c.cruise, self._rate(c.accel_s), self.reason)
        if m == "APPROACH":
            speed = c.crawl if line == "near" else c.approach
            return Command(m, speed, self._rate(c.yellow_brake_s), self.reason)
        if m == "STOPPING":
            brake = c.red_brake_s if self.stop_for == "red" else c.yellow_brake_s
            return Command(m, 0.0, self._rate(brake), self.reason)
        return Command(m, 0.0, self._rate(c.red_brake_s), self.reason)
