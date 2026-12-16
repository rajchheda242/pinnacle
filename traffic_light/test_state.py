#!/usr/bin/env python3
"""Self-test for the colour/state stage and the smoothing filter.

Draws synthetic traffic lights and look-alikes (traffic cameras, a tail
light, a street lamp, a red sign) and checks each is classified or rejected
correctly. No camera or model needed:  python3 test_state.py
"""
import cv2
import numpy as np

from tl_detector import Box, StateFilter, classify_state

LAMP = {"red": (40, 40, 255), "yellow": (0, 190, 255), "green": (170, 230, 0)}
SLOT = {"red": 0, "yellow": 1, "green": 2}


def scene(bg=(200, 170, 120)):
    img = np.full((240, 320, 3), bg, np.uint8)
    noise = np.random.default_rng(0).integers(-12, 12, img.shape)
    return np.clip(img.astype(int) + noise, 0, 255).astype(np.uint8)


def traffic_light(state, w=30, h=80, horizontal=False, overexpose=False, unlit_glow=False):
    img = scene()
    x, y = 140, 60
    if horizontal:
        w, h = h, w
    cv2.rectangle(img, (x, y), (x + w, y + h), (25, 25, 25), -1)
    r = int(min(w, h) * 0.33)
    for s, i in SLOT.items():
        c = (x + w // 2, y + int(h * (i * 2 + 1) / 6)) if not horizontal else \
            (x + int(w * (i * 2 + 1) / 6), y + h // 2)
        colour = LAMP[s] if s == state else (45, 45, 45)
        if unlit_glow:
            colour = tuple(int(v * 0.3) for v in LAMP[s])
        cv2.circle(img, c, r, colour, -1)
        if s == state and overexpose:
            cv2.circle(img, c, r // 2, (255, 255, 255), -1)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    return img, Box(x, y, x + w, y + h, 0.6, 9)


def traffic_camera(ir_led=False):
    """White/grey camera housing with a dark lens, optionally a dim red IR ring."""
    img = scene()
    x, y, w, h = 120, 90, 80, 34
    cv2.rectangle(img, (x, y), (x + w, y + h), (215, 215, 215), -1)
    cv2.circle(img, (x + w - 14, y + h // 2), 11, (20, 20, 20), -1)
    if ir_led:
        for a in range(0, 360, 45):
            px = int(x + w - 14 + 14 * np.cos(np.radians(a)))
            py = int(y + h // 2 + 14 * np.sin(np.radians(a)))
            cv2.circle(img, (px, py), 2, (30, 30, 160), -1)
    return img, Box(x, y, x + w, y + h, 0.4, 9)


def pole_camera():
    """Dark box camera on a pole, roughly traffic-light shaped (no lit lamp)."""
    img = scene()
    x, y, w, h = 150, 50, 28, 70
    cv2.rectangle(img, (x, y), (x + w, y + h), (60, 60, 60), -1)
    cv2.circle(img, (x + w // 2, y + h - 14), 9, (10, 10, 10), -1)
    cv2.circle(img, (x + w // 2, y + h - 14), 4, (90, 70, 60), -1)
    return img, Box(x, y, x + w, y + h, 0.4, 9)


def tail_light():
    """Red car tail light: bright red patch on a light car body, no dark housing."""
    img = scene()
    cv2.rectangle(img, (100, 100), (220, 170), (190, 190, 200), -1)
    cv2.rectangle(img, (110, 110), (130, 150), (30, 30, 230), -1)
    return img, Box(106, 106, 134, 154, 0.3, 9)


def street_lamp():
    img = scene()
    cv2.rectangle(img, (150, 60), (170, 110), (40, 40, 40), -1)
    cv2.ellipse(img, (160, 100), (9, 9), 0, 0, 360, (250, 250, 250), -1)
    return img, Box(148, 58, 172, 112, 0.3, 9)


def red_sign():
    img = scene()
    cv2.rectangle(img, (140, 60), (175, 140), (200, 200, 200), -1)
    cv2.rectangle(img, (144, 64), (171, 136), (30, 30, 220), -1)
    return img, Box(140, 60, 175, 140, 0.3, 9)


CASES = [
    ("red light", lambda: traffic_light("red"), "red"),
    ("yellow light", lambda: traffic_light("yellow"), "yellow"),
    ("green light", lambda: traffic_light("green"), "green"),
    ("green, overexposed core", lambda: traffic_light("green", overexpose=True), "green"),
    ("red, small (12x32)", lambda: traffic_light("red", w=12, h=32), "red"),
    ("horizontal red", lambda: traffic_light("red", horizontal=True), "red"),
    ("all lamps off", lambda: traffic_light(None), None),
    ("all lamps dim (sun glare)", lambda: traffic_light("red", unlit_glow=True), None),
    ("traffic camera", traffic_camera, None),
    ("traffic camera, IR ring", lambda: traffic_camera(ir_led=True), None),
    ("pole box camera", pole_camera, None),
    ("car tail light", tail_light, None),
    ("street lamp", street_lamp, None),
    ("red sign", red_sign, None),
]


def test_filter():
    f = StateFilter(window=5, need_green=3, need_stop=2, hold_s=1.0)
    t = 0.0
    seq = [("green", "none"), ("green", "none"), ("green", "green"), ("red", "green"),
           ("red", "red"), (None, "red"), (None, "red")]
    ok = True
    for i, (inp, want) in enumerate(seq):
        t += 0.1
        got = f.update(inp, now=t)
        if got != want:
            print(f"  filter step {i}: in={inp} want={want} got={got}")
            ok = False
    t += 2.0
    for _ in range(5):
        got = f.update(None, now=t)
    if got != "none":
        print(f"  filter after hold: want none got {got}")
        ok = False
    return ok


def main():
    fails = 0
    for name, make, want in CASES:
        img, box = make()
        r = classify_state(img, box)
        got = r.state if r.accepted else None
        ok = got == want
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:28} want={str(want):7} got={str(got):7} "
              f"{r.reason or ''} {r.debug}")
    fok = test_filter()
    print(f"{'PASS' if fok else 'FAIL'}  state filter (stop bias, hold time)")
    fails += not fok
    print(f"\n{len(CASES) + 1 - fails}/{len(CASES) + 1} passed")
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
