"""Stop line: detector placeholder + tracker that works out where the car is
relative to the line.

The stop line model isn't here yet. To plug it in, fill in
StopLineDetector.detect() so it returns a StopLineObs for each frame, and set
`available = True`. Nothing else has to change: the driving logic already uses
the tracker's status.

Until then the status is always "unknown", and the car simply stops for
red/yellow wherever it is when it sees them.

Status values (StopLineTracker.update):
  unknown  no stop line detector
  none     no line in view, and we didn't just drive over one
  ahead    line visible, still some way off
  near     line close: crawl
  at       line at the car's front (tune AT_Y): stop here for red
  crossed  the line went out of the bottom of the frame while we were moving,
           so the car is past it. Held for `crossed_hold_s`.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class StopLineObs:
    y: float            # bottom edge of the line in the frame: 0 = top, 1 = bottom
    confidence: float   # 0..1


class StopLineDetector:
    """Replace detect() with the real model. Return None when no line is seen."""

    available = False

    def __init__(self, model_path=None):
        self.model_path = model_path

    def detect(self, bgr) -> StopLineObs | None:
        return None


@dataclass
class StopLineConfig:
    min_conf: float = 0.5
    near_y: float = 0.60       # line this low in the frame = close, crawl
    at_y: float = 0.85         # line this low = at the car's front. Tune on the track.
    crossed_y: float = 0.75    # line last seen at least this low, then gone = crossed
    lost_s: float = 0.6        # line missing this long counts as gone
    crossed_hold_s: float = 4.0


class StopLineTracker:
    def __init__(self, detector_available: bool, cfg: StopLineConfig | None = None):
        self.available = detector_available
        self.cfg = cfg or StopLineConfig()
        self.last_y = None
        self.last_seen = -1e9
        self.moved_since_seen = False
        self.crossed_at = -1e9
        self.status = "unknown" if not detector_available else "none"

    def update(self, obs: StopLineObs | None, moving: bool, now: float) -> str:
        if not self.available:
            return "unknown"
        c = self.cfg
        if obs is not None and obs.confidence >= c.min_conf:
            # A fresh line far up the frame means a new intersection: drop the old "crossed".
            if obs.y < c.near_y and now - self.crossed_at > 1.0:
                self.crossed_at = -1e9
            self.last_y, self.last_seen, self.moved_since_seen = obs.y, now, False
            if now - self.crossed_at < c.crossed_hold_s:
                self.status = "crossed"
            elif obs.y >= c.at_y:
                self.status = "at"
            elif obs.y >= c.near_y:
                self.status = "near"
            else:
                self.status = "ahead"
            return self.status

        if moving:
            self.moved_since_seen = True
        gone = now - self.last_seen > c.lost_s
        if (gone and self.last_y is not None and self.last_y >= c.crossed_y
                and self.moved_since_seen):
            # Was close to the bottom, we kept moving, now it's gone: it went under the car.
            self.crossed_at = now
            self.last_y = None
        if now - self.crossed_at < c.crossed_hold_s:
            self.status = "crossed"
        elif not gone and self.status in ("ahead", "near", "at"):
            pass  # brief dropout: keep the last status
        else:
            self.status = "none"
        return self.status
