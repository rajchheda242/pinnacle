"""Traffic light detection and state (red / yellow / green) for the Pi car.

Two stages:
  1. A COCO-pretrained YOLO nano model (ONNX) finds "traffic light" boxes.
     It also finds cars, buses and trucks so their tail lights can be ignored.
  2. Each box is checked with colour analysis: is there a bright, saturated,
     compact lamp of the right colour in the right position (red on top,
     green at the bottom), inside a dark housing?

A box that fails stage 2 is dropped. That is what filters out traffic
cameras, signs, street lamps and other things the detector mistakes for a
traffic light: they have no lit coloured lamp in a dark housing.

A StateFilter then smooths the result over several frames so one bad frame
doesn't make the car start or stop.

Needs only numpy, OpenCV and (preferably) onnxruntime.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

# COCO class ids used here
TRAFFIC_LIGHT = 9
VEHICLES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

STATES = ("red", "yellow", "green")
DRAW_COLOURS = {"red": (0, 0, 255), "yellow": (0, 200, 255), "green": (0, 200, 0),
                "unknown": (160, 160, 160), "rejected": (255, 0, 255)}

MODELS_DIR = Path(__file__).resolve().parent / "models"


# --------------------------------------------------------------------------
# Stage 1: YOLO detector
# --------------------------------------------------------------------------
@dataclass
class Box:
    x1: float
    y1: float
    x2: float
    y2: float
    score: float
    cls: int

    @property
    def w(self):
        return self.x2 - self.x1

    @property
    def h(self):
        return self.y2 - self.y1


class YoloDetector:
    """Runs a YOLOv8/11/26 ONNX export (output shape 1 x 84 x N)."""

    def __init__(self, model_path=MODELS_DIR / "yolo26n_416_int8.onnx", threads=4,
                 backend="auto"):
        self.model_path = str(model_path)
        self.backend = None
        if backend in ("auto", "onnxruntime"):
            try:
                import onnxruntime as ort
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = threads
                opts.inter_op_num_threads = 1
                opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                self.sess = ort.InferenceSession(self.model_path, opts,
                                                 providers=["CPUExecutionProvider"])
                inp = self.sess.get_inputs()[0]
                self.input_name = inp.name
                self.size = int(inp.shape[2])
                self.backend = "onnxruntime"
            except ImportError:
                if backend == "onnxruntime":
                    raise
        if self.backend is None:  # OpenCV DNN fallback, no extra install
            cv2.setNumThreads(threads)
            self.net = cv2.dnn.readNetFromONNX(self.model_path)
            self.size = int(Path(self.model_path).stem.split("_")[1].split("-")[0]) \
                if "_" in Path(self.model_path).stem else 320
            self.backend = "opencv-dnn"

    def _letterbox(self, img):
        h, w = img.shape[:2]
        r = self.size / max(h, w)
        nw, nh = round(w * r), round(h * r)
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((self.size, self.size, 3), 114, np.uint8)
        top, left = (self.size - nh) // 2, (self.size - nw) // 2
        canvas[top:top + nh, left:left + nw] = resized
        return canvas, r, left, top

    def detect(self, bgr, conf=0.25, classes=(TRAFFIC_LIGHT, *VEHICLES), iou=0.5):
        canvas, r, padx, pady = self._letterbox(bgr)
        blob = cv2.dnn.blobFromImage(canvas, 1 / 255.0, swapRB=True)
        if self.backend == "onnxruntime":
            out = self.sess.run(None, {self.input_name: blob})[0]
        else:
            self.net.setInput(blob)
            out = self.net.forward()
        pred = out[0]  # 84 x N
        boxes = []
        h, w = bgr.shape[:2]
        for c in classes:
            scores = pred[4 + c]
            keep = np.where(scores >= conf)[0]
            if keep.size == 0:
                continue
            cx, cy, bw, bh = pred[0, keep], pred[1, keep], pred[2, keep], pred[3, keep]
            x1 = (cx - bw / 2 - padx) / r
            y1 = (cy - bh / 2 - pady) / r
            rects = np.stack([x1, y1, bw / r, bh / r], 1)
            idx = cv2.dnn.NMSBoxes(rects.tolist(), scores[keep].tolist(), conf, iou)
            for i in np.array(idx).reshape(-1):
                bx, by, bw_, bh_ = rects[i]
                boxes.append(Box(max(0, bx), max(0, by), min(w, bx + bw_), min(h, by + bh_),
                                 float(scores[keep][i]), c))
        return boxes


# --------------------------------------------------------------------------
# Stage 2: colour / state check
# --------------------------------------------------------------------------
@dataclass
class LightResult:
    box: Box
    state: str            # red / yellow / green / unknown
    confidence: float     # 0..1 from the colour check
    reason: str = ""      # why it was rejected, if it was
    accepted: bool = False
    debug: dict = field(default_factory=dict)


@dataclass
class StateConfig:
    # Hue ranges on OpenCV's 0-179 scale
    red_hue: tuple = ((0, 10), (165, 179))
    yellow_hue: tuple = ((11, 34),)
    green_hue: tuple = ((35, 100),)      # LED greens are often cyan-ish
    min_sat: int = 70
    min_val: int = 100                   # lamp brightness floor (0-255)
    min_slot_lit: float = 0.06           # lit pixels in a lamp slot to count it
    min_lit_fraction: float = 0.015      # lit lamp pixels / box pixels
    max_lit_fraction: float = 0.60       # whole box glowing = not a lamp
    min_dark_fraction: float = 0.15      # dark housing around the lamp
    dark_val: int = 100
    min_confidence: float = 0.35
    check_position: bool = True          # red on top, green at bottom
    min_box_px: int = 6                  # shorter side, in pixels
    aspect_range: tuple = (1.25, 5.0)    # long side / short side
    min_det_score: float = 0.25
    vehicle_overlap: float = 0.5         # drop lights mostly inside a vehicle box


def _hue_mask(h, ranges):
    m = np.zeros(h.shape, bool)
    for lo, hi in ranges:
        m |= (h >= lo) & (h <= hi)
    return m


def classify_state(bgr, box: Box, cfg: StateConfig = StateConfig()) -> LightResult:
    """Work out which lamp is lit, or reject the box."""
    res = LightResult(box=box, state="unknown", confidence=0.0)
    short, long_ = sorted((box.w, box.h))
    if short < cfg.min_box_px:
        res.reason = "too small"
        return res
    aspect = long_ / max(short, 1)
    if not (cfg.aspect_range[0] <= aspect <= cfg.aspect_range[1]):
        res.reason = f"aspect {aspect:.1f}"
        return res

    # Trim 8% off each side so background around the housing counts less
    mx, my = box.w * 0.08, box.h * 0.08
    x1, y1 = int(box.x1 + mx), int(box.y1 + my)
    x2, y2 = int(np.ceil(box.x2 - mx)), int(np.ceil(box.y2 - my))
    crop = bgr[y1:y2, x1:x2]
    if crop.size == 0:
        res.reason = "empty crop"
        return res
    if max(crop.shape[:2]) < 48:  # upscale tiny crops so morphology works
        s = 48 / max(crop.shape[:2])
        crop = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    H, Sat, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    total = H.size

    # A lamp is saturated and clearly brighter than the housing around it.
    # The threshold adapts to exposure (sunny vs dull) but has a floor.
    housing = int(np.percentile(V, 40))
    vthr = max(cfg.min_val, min(int(np.percentile(V, 95)) - 50, housing + 60))
    lit = (Sat >= cfg.min_sat) & (V >= vthr)
    # Overexposed lamp centres go white; include them if a coloured ring is near.
    white_core = (V >= 245) & (Sat < cfg.min_sat)
    if white_core.any():
        ring = cv2.dilate(lit.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        lit |= white_core & ring
    lit_u8 = cv2.morphologyEx(lit.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    lit = lit_u8 > 0
    lit_frac = lit.sum() / total
    dark_frac = (V < cfg.dark_val).sum() / total
    res.debug = {"lit": round(float(lit_frac), 3), "dark": round(float(dark_frac), 3),
                 "aspect": round(float(aspect), 2), "vthr": vthr}

    if lit_frac < cfg.min_lit_fraction:
        res.reason = "no lit lamp"
        return res
    if lit_frac > cfg.max_lit_fraction:
        res.reason = "whole box bright"
        return res
    if dark_frac < cfg.min_dark_fraction:
        res.reason = "no dark housing"
        return res

    # The biggest lit blob must look like a lamp (or two adjacent lamps),
    # not a stripe of sky or a sign's border.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(lit_u8, 8)
    if n <= 1:
        res.reason = "no lit lamp"
        return res
    biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    bw, bh = stats[biggest, cv2.CC_STAT_WIDTH], stats[biggest, cv2.CC_STAT_HEIGHT]
    fill = stats[biggest, cv2.CC_STAT_AREA] / max(bw * bh, 1)
    blob_aspect = max(bw, bh) / max(min(bw, bh), 1)
    res.debug.update(fill=round(float(fill), 2), blob_aspect=round(float(blob_aspect), 2))
    if blob_aspect > 3.0 or fill < 0.3:
        res.reason = "lit area not lamp-shaped"
        return res

    # Look at the three lamp slots separately (top/middle/bottom, or
    # left/middle/right). Each lit slot votes with its own hue.
    vertical = crop.shape[0] >= crop.shape[1]
    L = crop.shape[0] if vertical else crop.shape[1]
    coloured = lit & (Sat >= cfg.min_sat)
    slot_names = ("red", "yellow", "green")   # expected colour, top to bottom
    hue_sets = {"red": cfg.red_hue, "yellow": cfg.yellow_hue, "green": cfg.green_hue}
    votes = {s: 0.0 for s in STATES}
    lit_slots = []
    for i in range(3):
        a, b = int(L * i / 3), int(L * (i + 1) / 3)
        sl = (slice(a, b), slice(None)) if vertical else (slice(None), slice(a, b))
        slot_lit = lit[sl].sum() / max(lit[sl].size, 1)
        hs = H[sl][coloured[sl]]
        if slot_lit < cfg.min_slot_lit or hs.size == 0:
            continue
        counts = {s: int(_hue_mask(hs, hue_sets[s]).sum()) for s in STATES}
        colour = max(counts, key=counts.get)
        share = counts[colour] / hs.size
        lit_slots.append((i, colour, round(share, 2), round(float(slot_lit), 2)))
        # Right colour in the right slot counts fully; otherwise half.
        # Horizontal lights may be mirrored (red on the right), so allow that.
        ok_pos = (slot_names[i] == colour
                  or (not vertical and slot_names[2 - i] == colour)
                  or not cfg.check_position)
        votes[colour] += hs.size * share * (1.0 if ok_pos else 0.5)
        if colour == "red" and ok_pos:
            votes["red"] += 1e6  # a correctly placed red lamp always wins (red+amber = red)
    res.debug["slots"] = lit_slots
    total_votes = sum(votes.values())
    if total_votes == 0:
        res.reason = "lamp has no colour"
        return res
    state = max(votes, key=votes.get)
    best = next(s for s in lit_slots if s[1] == state)
    # Confidence: how pure the winning lamp's colour is, halved if misplaced.
    placed = any(s[1] == state and (slot_names[s[0]] == state
                                    or (not vertical and slot_names[2 - s[0]] == state)
                                    or not cfg.check_position) for s in lit_slots)
    res.state = state
    res.confidence = float(best[2] * (1.0 if placed else 0.5))
    if res.confidence < cfg.min_confidence:
        res.reason = f"low confidence {res.confidence:.2f}"
        return res
    res.accepted = True
    return res


def _inside_fraction(a: Box, b: Box):
    """Fraction of box a's area that lies inside box b."""
    ix = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
    iy = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    return ix * iy / max(a.w * a.h, 1e-6)


def _is_vehicle_lamp(light: Box, vehicle: Box, overlap):
    """Tail/brake lights sit inside a vehicle box, below its top fifth.

    A real traffic light seen above a truck can also overlap the truck's box,
    but it sits at the very top edge, so it is kept.
    """
    cy = (light.y1 + light.y2) / 2
    return (_inside_fraction(light, vehicle) > overlap
            and cy > vehicle.y1 + 0.2 * vehicle.h)


# --------------------------------------------------------------------------
# Temporal smoothing
# --------------------------------------------------------------------------
class StateFilter:
    """Reports a state only once it has been seen in enough recent frames.

    Biased toward safety: switching to red or yellow needs fewer frames than
    switching to green, and losing the light for a few frames keeps the last
    state for a short hold time.
    """

    def __init__(self, window=5, need_green=3, need_stop=2, hold_s=1.0):
        self.hist = deque(maxlen=window)
        self.need = {"green": need_green, "red": need_stop, "yellow": need_stop}
        self.hold_s = hold_s
        self.state = "none"
        self.last_seen = 0.0

    def update(self, state: str | None, now=None):
        now = time.monotonic() if now is None else now
        self.hist.append(state)
        if state is None:
            # Light not seen this frame: keep the last state for hold_s, then drop it.
            if now - self.last_seen > self.hold_s:
                self.state = "none"
                self.hist.clear()
            return self.state
        self.last_seen = now
        counts = {s: self.hist.count(s) for s in STATES}
        # Red wins whenever it is confirmed; otherwise the most frequent confirmed state.
        confirmed = [s for s in STATES if counts[s] >= self.need[s]]
        if "red" in confirmed:
            self.state = "red"
        elif confirmed:
            self.state = max(confirmed, key=counts.get)
        return self.state


# --------------------------------------------------------------------------
# Full pipeline
# --------------------------------------------------------------------------
class TrafficLightPipeline:
    def __init__(self, model_path=MODELS_DIR / "yolo26n_416_int8.onnx", threads=4,
                 cfg: StateConfig | None = None, backend="auto"):
        self.det = YoloDetector(model_path, threads=threads, backend=backend)
        self.cfg = cfg or StateConfig()
        self.filter = StateFilter()
        self.timing = {}

    def process(self, bgr):
        """Returns (smoothed_state, chosen LightResult or None, all LightResults)."""
        t0 = time.perf_counter()
        boxes = self.det.detect(bgr, conf=min(self.cfg.min_det_score, 0.25))
        t1 = time.perf_counter()
        vehicles = [b for b in boxes if b.cls in VEHICLES]
        results = []
        for b in boxes:
            if b.cls != TRAFFIC_LIGHT:
                continue
            if b.score < self.cfg.min_det_score:
                continue
            if any(_is_vehicle_lamp(b, v, self.cfg.vehicle_overlap) for v in vehicles):
                results.append(LightResult(b, "unknown", 0.0, "inside a vehicle"))
                continue
            results.append(classify_state(bgr, b, self.cfg))
        t2 = time.perf_counter()
        chosen = self.pick_relevant(results, bgr.shape[1])
        smoothed = self.filter.update(chosen.state if chosen else None)
        self.timing = {"detect_ms": (t1 - t0) * 1e3, "classify_ms": (t2 - t1) * 1e3}
        return smoothed, chosen, results

    @staticmethod
    def pick_relevant(results, frame_w):
        """The light that matters: big (close) and near the centre of view.

        If several lights agree that's fine; if any relevant light is red it wins.
        """
        acc = [r for r in results if r.accepted]
        if not acc:
            return None

        def score(r):
            cx = (r.box.x1 + r.box.x2) / 2
            centre = 1.0 - abs(cx / frame_w - 0.5)   # 0.5..1
            return r.box.h * centre * (0.5 + r.confidence)

        acc.sort(key=score, reverse=True)
        top = acc[0]
        # Treat lights at least half as relevant as the top one as the same signal head.
        peers = [r for r in acc if score(r) >= 0.5 * score(top)]
        for r in peers:
            if r.state == "red":
                return r
        return top


def draw(bgr, results, smoothed=None, chosen=None, timing=None, show_rejected=True):
    out = bgr.copy()
    for r in results:
        if not r.accepted and not show_rejected:
            continue
        c = DRAW_COLOURS[r.state if r.accepted else "rejected"]
        p1, p2 = (int(r.box.x1), int(r.box.y1)), (int(r.box.x2), int(r.box.y2))
        cv2.rectangle(out, p1, p2, c, 3 if r is chosen else 1)
        label = f"{r.state} {r.confidence:.2f}" if r.accepted else f"x {r.reason}"
        cv2.putText(out, label, (p1[0], max(12, p1[1] - 4)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, c, 1, cv2.LINE_AA)
    if smoothed is not None:
        txt = f"STATE: {smoothed.upper()}"
        if timing:
            txt += f"  det {timing['detect_ms']:.0f}ms"
        cv2.putText(out, txt, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(out, txt, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                    DRAW_COLOURS.get(smoothed, (255, 255, 255)), 2, cv2.LINE_AA)
    return out
