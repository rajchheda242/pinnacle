#!/usr/bin/env python3
"""Make an INT8 copy of an ONNX YOLO model (run on a laptop, not the Pi).

  python3 tools/quantize_int8.py models/yolo26n_416.onnx models/yolo26n_416_int8.onnx photos/

photos/ should hold 20-200 frames that look like what the car will see
(ideally real frames from the car's camera, with traffic lights in them).
The detection head stays in float, which protects small-object accuracy.
Needs: pip install onnx onnxruntime opencv-python-headless numpy
"""
import glob
import sys

import cv2
import numpy as np
import onnx
from onnxruntime.quantization import (CalibrationDataReader, QuantFormat, QuantType,
                                      quantize_static)
from onnxruntime.quantization.shape_inference import quant_pre_process


def letterbox_blob(im, size):
    h, w = im.shape[:2]
    r = size / max(h, w)
    im = cv2.resize(im, (round(w * r), round(h * r)))
    c = np.full((size, size, 3), 114, np.uint8)
    t, l = (size - im.shape[0]) // 2, (size - im.shape[1]) // 2
    c[t:t + im.shape[0], l:l + im.shape[1]] = im
    return cv2.dnn.blobFromImage(c, 1 / 255.0, swapRB=True)


class Reader(CalibrationDataReader):
    def __init__(self, imgdir, size, input_name):
        rng = np.random.default_rng(0)
        blobs = []
        for f in sorted(glob.glob(f"{imgdir}/*.jp*g") + glob.glob(f"{imgdir}/*.png")):
            im = cv2.imread(f)
            if im is None:
                continue
            blobs.append(letterbox_blob(im, size))
            h, w = im.shape[:2]
            for _ in range(3):  # zoomed-in crops: lights at closer range
                x, y = rng.integers(0, w // 2), rng.integers(0, h // 3)
                blobs.append(letterbox_blob(im[y:y + h // 2, x:x + w // 2], size))
        if not blobs:
            raise SystemExit(f"no images in {imgdir}")
        self.it = iter({input_name: b} for b in blobs)

    def get_next(self):
        return next(self.it, None)


def main():
    src, dst, imgdir = sys.argv[1:4]
    pre = dst + ".pre.onnx"
    quant_pre_process(src, pre)
    m = onnx.load(pre)
    inp = m.graph.input[0]
    size = inp.type.tensor_type.shape.dim[2].dim_value
    last = max(int(n.name.split("/model.")[1].split("/")[0]) for n in m.graph.node
               if n.name.startswith("/model."))
    head = [n.name for n in m.graph.node if f"/model.{last}/" in n.name]
    quantize_static(pre, dst, Reader(imgdir, size, inp.name), quant_format=QuantFormat.QDQ,
                    activation_type=QuantType.QUInt8, weight_type=QuantType.QInt8,
                    per_channel=True, nodes_to_exclude=head)
    print(f"wrote {dst} (kept {len(head)} head nodes in float)")


if __name__ == "__main__":
    main()
