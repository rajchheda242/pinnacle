# Traffic light detection for the Pi car

> **Track signal (default):** `tl_camera.py` uses `custom_signal.py` by default. It's
> built for our own signal design: a dark rounded box with red/amber/green lamps on a
> white background. It finds the housing by shape (any size, tilt up to ±40°), checks
> for the white border, and picks the lamp that's clearly brighter than the other two.
> On the Pi 4 with the USB webcam it runs at ~16 fps (about 30 ms per frame).
> Use `--signal street` for real street traffic lights (the YOLO pipeline below).

Finds traffic lights in the camera image and reports **RED / YELLOW / GREEN / NONE**.
Runs on the Pi 4 (4 GB) CPU with no accelerator.

## How it works

1. **Detector: YOLO26n** (Ultralytics, COCO-pretrained, ONNX, run with onnxruntime).
   COCO has a "traffic light" class, so no training is needed to start. It also
   finds cars, buses and trucks, which lets us ignore their tail lights.
2. **State check (colour analysis)** on each detected box. A box counts as a
   traffic light only if:
   - it has the right shape (tall or wide, not square);
   - it has a dark housing;
   - one lamp slot (top/middle/bottom) holds a bright, saturated, round lit area;
   - the lamp colour matches its slot (red on top, green at the bottom; horizontal
     lights may be mirrored).

   If red and amber are lit together, the result is red.
3. **Smoothing over frames.** Red or yellow is reported after 2 of the last 5
   frames. Green needs 3. When both are seen, red wins. If the light disappears,
   the last state is held for 1 s.

**How the filtering works.** Traffic cameras, signs, street lamps and tail lights
can all be mistaken for traffic lights. None of them has a coloured lamp lit in
the right slot of a dark housing, so step 2 rejects them, and tail lights inside
a vehicle box are dropped. Unlit or side-on lights are rejected too, so they
don't count as a state. `test_state.py` checks all of these cases.

## Files

| File | What it is |
|---|---|
| `tl_detector.py` | The pipeline (detector, state check, smoothing, drawing) |
| `tl_camera.py` | Live loop: Pi Camera or USB webcam, prints state changes, optional browser view |
| `test_images.py` | Run on photos and save annotated copies (purple = rejected, with reason) |
| `test_state.py` | Self-test with synthetic lights, cameras, tail lights, signs |
| `bench_models.py` | Times each model on this machine |
| `setup_pi.sh` | Installs everything on the Pi, **offline** (uses `wheels/`) |
| `models/` | `yolo26n_416.onnx` (default), `yolo26n_416_int8.onnx`, `yolo26n_320.onnx` (fastest) |
| `tools/` | Rebuild or quantize models (run on the laptop, not the Pi) |
| `samples/` | 6 street photos for testing |

## Put it on the Pi

Needs **64-bit Raspberry Pi OS** (Bookworm or Trixie). From the laptop:

```bash
scp -r ~/coding/pinnacle/traffic_light pi@192.168.1.19:~/
```

```bash
ssh -t pi@192.168.1.19 "cd ~/traffic_light && bash setup_pi.sh"
```

The setup script runs the self-tests and the sample photos at the end. Expected
results: `15/15 passed`, red on 0020/0079/0085, green on 0028/0032, none on
Hannover_10.

Then:

```bash
ssh -t pi@192.168.1.19 "cd ~/traffic_light && ./venv/bin/python bench_models.py"
```

```bash
ssh -t pi@192.168.1.19 "cd ~/traffic_light && ./venv/bin/python tl_camera.py --stream -v"
```

With `--stream`, open `http://192.168.1.19:8080` in a browser to watch the
annotated view.

## Speed

On the laptop (M4 Pro) the detector takes 9 ms per frame at 416 px. **On the Pi 4
this is an estimate, not measured yet:** about 70–110 ms per frame at 416 px
(roughly 8–12 fps) and about 12–18 fps at 320 px. The estimate comes from
published Pi 5 and Pi 4 nano-model benchmarks. Run `bench_models.py` to get the
real numbers.

- 416 px is the default. On the test photos, 320 px missed the lights in 3 of 8
  photos (the small, distant ones). 416 px found every light that 640 px found, at half
  the cost.
- `yolo26n_416_int8.onnx` gave identical results on the test photos and is a
  third of the size. On the laptop it was slower, though, and the Pi 4's
  Cortex-A72 lacks fast int8 instructions, so it may not help. Use whichever
  `bench_models.py` says is faster:
  `tl_camera.py --model models/yolo26n_416_int8.onnx`.
- Camera frames are 640×480. Only the newest frame is processed, so the state
  never lags behind a queue.

## Use it to drive the car

```python
from tl_camera import run

def on_state(state):          # "red", "yellow", "green" or "none"
    if state in ("red", "yellow"):
        stop_motors()
    elif state == "green":
        go()

run(on_state=on_state)
```

## Tuning (in `StateConfig` in `tl_detector.py`)

- **Missing dim lights:** lower `min_val` (lamp brightness floor) or `min_sat`.
  Also try `--ev 0` or `--ev -1` on the camera; less exposure keeps lamps from
  washing out to white.
- **False lights from the background:** raise `min_det_score` (default 0.25) or
  `min_confidence` (default 0.35).
- **Toy or LED-module traffic lights:** they may not look like real ones to a
  COCO model. Run `tl_camera.py --save frames/` and check whether boxes appear.
  If they don't, fine-tune (see below).
- **Single-lamp or arrow lights:** set `check_position = False`.

## If it isn't good enough: fine-tune

Collect 200–500 frames from the car's own camera, label them, and train YOLO26n
on the laptop (`yolo train model=yolo26n.pt data=... imgsz=416`). Labels can be
traffic_light, or red/yellow/green as separate classes. Public red/yellow/green
datasets (LISA, Bosch Small Traffic Lights, S2TLD, Roboflow Universe) can be
mixed in. Export with `tools/export_models.py best.pt` and update the class ids
in `tl_detector.py`.

## Licence note

YOLO26 weights and Ultralytics are **AGPL-3.0**. That's fine for a personal or
school project, or one you publish openly. For a closed-source product, buy an
Ultralytics licence or swap in an Apache-2.0 detector (NanoDet-Plus, YOLOX-nano,
PicoDet). Only `tl_detector.py`'s `YoloDetector` would change. The runtime code
here doesn't import Ultralytics; it's only used in `tools/` to export.
