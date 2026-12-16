#!/usr/bin/env python3
"""Time every model in models/ on this machine and say which to use.

  python3 bench_models.py           # 30 runs each, 4 threads
  python3 bench_models.py --runs 50 --threads 3

Run it on the Pi: speed there is what matters. Uses the sample photos so
the timing includes pre/post-processing and the colour check.
"""
import argparse
import time
from pathlib import Path

import cv2

from tl_detector import MODELS_DIR, TrafficLightPipeline

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    imgs = [cv2.imread(str(f)) for f in sorted((HERE / "samples").glob("*.jpg"))]
    imgs = [cv2.resize(i, (640, int(640 * i.shape[0] / i.shape[1]))) for i in imgs if i is not None]
    if not imgs:
        raise SystemExit("no images in samples/")
    rows = []
    for m in sorted(MODELS_DIR.glob("*.onnx")):
        pipe = TrafficLightPipeline(m, threads=a.threads)
        for i in imgs[:2]:
            pipe.process(i)  # warm-up
        det, total = [], []
        found = 0
        for k in range(a.runs):
            img = imgs[k % len(imgs)]
            t = time.perf_counter()
            _, chosen, _ = pipe.process(img)
            total.append((time.perf_counter() - t) * 1e3)
            det.append(pipe.timing["detect_ms"])
            found += chosen is not None
        det.sort()
        total.sort()
        med = total[len(total) // 2]
        rows.append((m.name, det[len(det) // 2], med, 1000 / med, found / a.runs))
        print(f"{m.name:26} detector {det[len(det) // 2]:6.1f} ms   full {med:6.1f} ms "
              f"= {1000 / med:5.1f} fps   lights found in {found}/{a.runs} frames")
    best416 = min((r for r in rows if "416" in r[0]), key=lambda r: r[2], default=None)
    if best416:
        print(f"\nFastest 416 px model: {best416[0]} ({best416[3]:.1f} fps).")
        if best416[3] < 6:
            print("Under 6 fps: try the 320 px model (faster, but misses lights that are far away).")


if __name__ == "__main__":
    main()
