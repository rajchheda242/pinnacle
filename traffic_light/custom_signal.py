"""Detector for the custom traffic signal used on the track.

The signal is a dark rounded rectangle, taller than wide, with three round
lamps (top red, middle amber, bottom green), always on a white background.
Off lamps are dim versions of their colour; the lit one is much brighter.

Instead of a neural network this uses the design directly, at any distance:
  1. Find dark regions shaped like the housing (tall, rectangular, solid).
  2. Keep only those with a white border all around: this throws away
     everything in the background (people, furniture, windows, posters).
  3. Measure the brightness and colour of each lamp slot; the lamp that is
     clearly brighter than the other two gives the state.

Runs in a few milliseconds per frame on a Pi 4.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from tl_detector import Box, LightResult, StateFilter, TRAFFIC_LIGHT

SLOT_STATES = ("red", "yellow", "green")  # top to bottom


@dataclass
class CustomConfig:
    dark_val: int = 80            # housing pixels are darker than this (0-255)
    min_height_px: int = 24       # smallest housing to consider
    aspect_range: tuple = (1.6, 4.0)   # height / width
    min_solidity: float = 0.80    # housing area / its bounding box (rounded corners ok)
    ring_frac: float = 0.25       # border width checked around the box, x box width
    min_white: float = 0.55       # share of that border that must be white-ish
    white_val: int = 130
    white_max_sat: int = 70
    lamp_min_sat: int = 70
    lamp_body_sat: int = 150      # lit-lamp pixels joined to the housing shape (skin is below this)
    max_tilt: float = 40.0        # degrees from upright
    open_kernels: tuple = (0, 5, 9)   # bridge-cutting passes, px at 640x480
    lamp_min_val: int = 140       # lit lamp must be at least this bright (0-255)
    lit_ratio: float = 1.5        # lit lamp brightness / next brightest lamp
    red_hue: tuple = ((0, 12), (160, 179))
    yellow_hue: tuple = ((8, 40),)
    green_hue: tuple = ((40, 100),)


def _in_hue(h, ranges):
    return any(lo <= h <= hi for lo, hi in ranges)


def _upright_patch(bgr, rect, pad):
    """Rotate the region around a min-area rect so its long side is vertical.

    Returns the straightened patch (housing plus `pad` px of border on every
    side) and the housing size (w, h) inside it.
    """
    (cx, cy), (rw, rh), ang = rect
    if rw > rh:  # make height the long side, using the smaller rotation
        rw, rh = rh, rw
        ang += 90
    if ang > 45:
        ang -= 180 if ang > 135 else 90
        rw, rh = (rw, rh) if abs(ang) <= 45 else (rh, rw)
    w, h = int(round(rw)), int(round(rh))
    W, H = w + 2 * pad, h + 2 * pad
    M = cv2.getRotationMatrix2D((cx, cy), ang, 1.0)
    M[0, 2] += W / 2 - cx
    M[1, 2] += H / 2 - cy
    patch = cv2.warpAffine(bgr, M, (W, H), flags=cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    return patch, w, h


def find_housings(bgr, cfg: CustomConfig):
    """Candidate signals: tall dark shapes (any tilt) with a white border.

    Returns (Box, straightened housing crop, debug dict) per candidate.
    """
    H, W = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    V, S = hsv[..., 2], hsv[..., 1]
    # Housing is dark; a lit lamp is bright and saturated. Together they are
    # the whole signal, so the lit lamp doesn't bite a notch out of the shape.
    body = ((V < cfg.dark_val) | ((S >= cfg.lamp_body_sat) & (V >= 110))).astype(np.uint8)
    k = max(3, (min(H, W) // 160) | 1)
    body = cv2.morphologyEx(body, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    # The housing often touches something dark (phone bezel, fingers, shadow)
    # through a thin bridge. Opening with growing kernels cuts those bridges;
    # candidates from every pass are pooled and de-duplicated below.
    contours = []
    for ko in cfg.open_kernels:
        m = body if ko == 0 else cv2.morphologyEx(
            body, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ko, ko)))
        cs, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        contours += cs
    out = []
    for c in contours:
        rect = cv2.minAreaRect(c)
        rw, rh = rect[1]
        short, long_ = sorted((rw, rh))
        if long_ < cfg.min_height_px or short < 6:
            continue
        aspect = long_ / short
        if not (cfg.aspect_range[0] <= aspect <= cfg.aspect_range[1]):
            continue
        solidity = cv2.contourArea(cv2.convexHull(c)) / float(rw * rh)
        if solidity < cfg.min_solidity:
            continue
        # Tilt from vertical; the signal stands roughly upright.
        tilt = rect[2] if rw < rh else rect[2] - 90
        tilt = (tilt + 90) % 180 - 90
        if abs(tilt) > cfg.max_tilt:
            continue
        pad = max(3, int(short * cfg.ring_frac))
        patch, w, h = _upright_patch(bgr, rect, pad)
        ph = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
        white = (ph[..., 2] >= cfg.white_val) & (ph[..., 1] <= cfg.white_max_sat)
        ring = np.ones(white.shape, bool)
        ring[pad:pad + h, pad:pad + w] = False
        ring_white = float(white[ring].mean())
        if ring_white < cfg.min_white:
            continue
        x, y, bw, bh = cv2.boundingRect(c)
        box = Box(x, y, x + bw, y + bh, float(ring_white * min(1.0, solidity)), TRAFFIC_LIGHT)
        dbg = {"white": round(ring_white, 2), "solidity": round(float(solidity), 2),
               "tilt": round(float(tilt), 1)}
        out.append((box, patch[pad:pad + h, pad:pad + w], dbg))
    # De-duplicate: the same housing found in several passes, or a lamp disc
    # nested inside a housing. Keep the best-scoring (whitest border) one.
    out.sort(key=lambda t: -t[0].score)
    kept = []
    for b, crop, d in out:
        if any(_overlap(b, k) > 0.5 for k, _, _ in kept):
            continue
        kept.append((b, crop, d))
    return kept


def _overlap(a: Box, b: Box):
    """Intersection over the smaller box's area."""
    ix = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
    iy = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    return ix * iy / max(1e-6, min(a.w * a.h, b.w * b.h))


def classify_custom(crop, box: Box, cfg: CustomConfig) -> LightResult:
    """Which of the three lamps is lit, from a straightened housing crop."""
    res = LightResult(box=box, state="unknown", confidence=0.0)
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, w = crop.shape[:2]
    if h < 9 or w < 3:
        res.reason = "too small"
        return res
    slot_h = h / 3
    yy, xx = np.ogrid[:h, :w]
    stats = []
    for i in range(3):
        cy, cx = slot_h * (i + 0.5), (w - 1) / 2
        rad = max(2.0, min(w, slot_h) * 0.38)
        disc = (yy - cy) ** 2 + (xx - cx) ** 2 <= rad ** 2
        px = hsv[disc]
        sat = px[px[:, 1] >= cfg.lamp_min_sat]
        if len(sat) < 3:
            stats.append((0.0, -1))
            continue
        bright = float(np.percentile(sat[:, 2], 80))
        top = sat[sat[:, 2] >= bright * 0.85]
        ang = top[:, 0].astype(float) * (2 * np.pi / 180)  # hue is circular
        hue = int(round((np.degrees(np.arctan2(np.sin(ang).mean(), np.cos(ang).mean())) / 2) % 180)) % 180
        stats.append((bright, hue))
    res.debug = {"slots": [(round(b), hu) for b, hu in stats]}
    order = sorted(range(3), key=lambda i: -stats[i][0])
    lit, second = order[0], order[1]
    b_lit, hue = stats[lit]
    ratio = b_lit / max(stats[second][0], 1.0)
    res.debug["ratio"] = round(ratio, 2)
    if b_lit < cfg.lamp_min_val:
        res.reason = "no lamp lit"
        return res
    if ratio < cfg.lit_ratio:
        res.reason = f"no single lamp brighter ({ratio:.2f})"
        return res
    ranges = {"red": cfg.red_hue, "yellow": cfg.yellow_hue, "green": cfg.green_hue}
    # The lamp's colour must match its slot. Because the crop's up/down can be
    # flipped (a tilted or upside-down signal), also accept the mirrored slot.
    for slot, flipped in ((lit, False), (2 - lit, True)):
        state = SLOT_STATES[slot]
        if _in_hue(hue, ranges[state]):
            res.state = state
            res.confidence = float(min(1.0, (ratio - 1.0) / 0.8))
            res.accepted = True
            res.debug["flipped"] = flipped
            return res
    res.reason = f"lamp colour (hue {hue}) doesn't match its position"
    return res


class CustomSignalPipeline:
    """Same interface as TrafficLightPipeline: process(bgr) -> (state, chosen, results)."""

    def __init__(self, cfg: CustomConfig | None = None):
        self.cfg = cfg or CustomConfig()
        self.filter = StateFilter()
        self.timing = {}

        class _Det:  # for the status line printed by tl_camera.py
            backend, size = "shape+colour", 0
        self.det = _Det()

    def process(self, bgr):
        import time
        t0 = time.perf_counter()
        cands = find_housings(bgr, self.cfg)
        t1 = time.perf_counter()
        results = []
        for box, crop, dbg in cands:
            r = classify_custom(crop, box, self.cfg)
            r.debug.update(dbg)
            results.append(r)
        acc = [r for r in results if r.accepted]
        # Biggest (closest) accepted signal; any red among them wins.
        acc.sort(key=lambda r: -r.box.h)
        chosen = next((r for r in acc if r.state == "red"), acc[0] if acc else None)
        state = self.filter.update(chosen.state if chosen else None)
        t2 = time.perf_counter()
        self.timing = {"detect_ms": (t1 - t0) * 1e3, "classify_ms": (t2 - t1) * 1e3}
        return state, chosen, results
