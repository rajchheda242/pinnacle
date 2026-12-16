#!/usr/bin/env python3
"""Rebuild the ONNX models in ../models (run on a laptop, not the Pi).

  pip install ultralytics onnx onnxslim onnxruntime
  python3 tools/export_models.py

Downloads the COCO-pretrained YOLO26n weights and exports them at 320 and
416 px. To use a model fine-tuned on traffic lights instead, pass its .pt:
  python3 tools/export_models.py runs/detect/train/weights/best.pt
(a fine-tuned model needs its class ids set in tl_detector.py).
"""
import shutil
import sys
from pathlib import Path

from ultralytics import YOLO

out = Path(__file__).resolve().parent.parent / "models"
weights = sys.argv[1] if len(sys.argv) > 1 else "yolo26n.pt"
name = Path(weights).stem
model = YOLO(weights)
for size in (320, 416):
    p = model.export(format="onnx", imgsz=size, simplify=True, opset=17)
    dst = out / f"{name}_{size}.onnx"
    shutil.move(p, dst)
    print("wrote", dst)
