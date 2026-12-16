#!/usr/bin/env python3
"""Run the traffic light pipeline on image files and save annotated copies.

  python3 test_images.py photos/*.jpg --out annotated/
  python3 test_images.py photos/ --model models/yolo26n_416.onnx

Purple boxes are detections that were rejected, with the reason.
"""
import argparse
import time
from pathlib import Path

import cv2

from tl_detector import MODELS_DIR, TrafficLightPipeline, draw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--model", default=str(MODELS_DIR / "yolo26n_416_int8.onnx"))
    ap.add_argument("--out", default="annotated")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--backend", default="auto", choices=["auto", "onnxruntime", "opencv-dnn"])
    ap.add_argument("--resize", type=int, default=640,
                    help="resize width first, like the Pi camera stream (0 = keep)")
    args = ap.parse_args()

    files = []
    for p in map(Path, args.inputs):
        files += sorted(f for f in p.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png")) \
            if p.is_dir() else [p]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    pipe = TrafficLightPipeline(args.model, threads=args.threads, backend=args.backend)
    print(f"model {Path(args.model).name}  backend {pipe.det.backend}  input {pipe.det.size}px")
    det_ms = []
    for f in files:
        img = cv2.imread(str(f))
        if img is None:
            print(f"{f.name}: could not read")
            continue
        if args.resize and img.shape[1] != args.resize:
            s = args.resize / img.shape[1]
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        pipe.filter.hist.clear()  # each photo stands alone
        pipe.filter.state = "none"
        _, chosen, results = pipe.process(img)
        det_ms.append(pipe.timing["detect_ms"])
        acc = [r for r in results if r.accepted]
        rej = [r for r in results if not r.accepted]
        verdict = chosen.state if chosen else "none"
        print(f"{f.name:24} -> {verdict:7}  accepted: "
              + (", ".join(f"{r.state}({r.confidence:.2f})" for r in acc) or "-")
              + "  rejected: " + (", ".join(r.reason for r in rej) or "-"))
        cv2.imwrite(str(out / f"{f.stem}_tl.jpg"), draw(img, results, verdict, chosen, pipe.timing))
    if det_ms:
        warm = det_ms[1:] or det_ms
        print(f"\ndetector time: median {sorted(warm)[len(warm) // 2]:.1f} ms on this machine")
    print(f"annotated images in {out}/")


if __name__ == "__main__":
    main()
