# Project 17 — Traffic Light Detection Vehicle
## Complete Build Roadmap (Hardware + Software + Schedule)

**Guide:** Prof. Dr. Rabinder Henry
**Team:** _(fill in — 4 members assumed below as M1–M4)_
**Duration:** 16 weeks
**Budget:** ₹15,080 (indicative, per spec §6)

---

## 0. How to read this document

This is the engineering plan for the whole project. It is deliberately more
detailed than the spec because the spec tells you *what* to deliver and this
tells you *how* to get there. Section 12 is the part to act on this week.

Anything marked **[DECISION]** is a design choice we are making that the spec
left open — each one has a reason attached, and each one is worth a sentence in
the viva.

---

## 1. Project snapshot

A differential-drive vehicle approaches a model junction, reads the state of a
programmable traffic light using a two-stage vision pipeline (candidate
detection → CNN classification), and executes the correct junction behaviour:

| Light | Required behaviour |
|---|---|
| RED | Stop at the line, within ±5 cm |
| YELLOW | Stop if before committal distance `Dc`, proceed if past it |
| GREEN | Depart within 1 s of debounced detection |
| UNKNOWN | Treat as RED (fail-safe) |

**Acceptance criteria we are building against (spec §11):**

- CNN ≥ 97% accuracy on held-out set, ≥ baseline SVM
- Detection pipeline ≥ 10 FPS
- 100% correct red stops within ±5 cm, over 20 randomised approaches
- Correct yellow decision in every yellow event
- Green departure < 1 s
- UNKNOWN always produces stop behaviour

---

## 2. System architecture

Five subsystems. Building them in this order matters, because each one is the
test rig for the next.

| # | Subsystem | Owner | Why it comes when it does |
|---|---|---|---|
| A | Model traffic light (mast + 3-aperture head + ESP32) | M1 | Nothing can be tested or labelled until this exists |
| B | Vehicle platform (chassis, drive, power) | M2 | Physical carrier for everything else |
| C | Perception (Pi 4 + camera + detector + CNN) | M3 | Needs A for data, B for mounting |
| D | Decision & control (ESP32 FSM + PID) | M4 | Needs B for dynamics, C for input |
| E | Test track (stop line, junction, protocol) | All | Needed before validation, not before |

### 2.1 Division of responsibility between the two processors

**[DECISION] The Raspberry Pi never drives the motors. The ESP32 never does vision.**

The Pi does perception and publishes a *belief* over UART. The ESP32 owns every
safety-critical decision and every motor command. Reason: the Pi runs Linux, so
its timing is non-deterministic and it can stall for tens of milliseconds under
load or during an SD-card write. Braking to a line within ±5 cm cannot tolerate
that. The ESP32 loop is deterministic at 100 Hz.

Consequence: if the Pi crashes, hangs, or is unplugged, the ESP32's UART
watchdog fires after 300 ms and the vehicle stops. The fail-safe requirement in
§11 is satisfied structurally, not by a special case in the code.

---

## 3. Hardware plan

### 3.1 Bill of materials

Per spec §6, with additions flagged:

| Item | Qty | Unit (₹) | Cost (₹) | Note |
|---|---|---|---|---|
| Raspberry Pi 4 Model B (4 GB) | 1 | 5,500 | 5,500 | |
| ESP32 DevKit V1 (vehicle) | 1 | 450 | 450 | |
| MicroSD 32 GB Class 10 | 1 | 400 | 400 | A2 rating preferred |
| Li-ion 3S 11.1 V 2200 mAh + charger | 1 | 1,800 | 1,800 | |
| LM2596 buck (5 V) | 2 | 90 | 180 | See risk R1 |
| Chassis + wheels + fasteners | 1 | 1,200 | 1,200 | |
| Wires, connectors, switch, fuse, perfboard | 1 | 500 | 500 | |
| Pi Camera v2 | 1 | 2,200 | 2,200 | |
| Spare ESP32 + LEDs + mast material | 1 | 700 | 700 | |
| DC gear motor with encoder | 2 | 650 | 1,300 | 12 V, ~200 RPM |
| TB6612FNG driver | 1 | 350 | 350 | |
| SSD1306 OLED 128×64 | 1 | 300 | 300 | I²C |
| Junction tape + props | 1 | 200 | 200 | |
| **Spec total** | | | **15,080** | |
| _Add:_ 5 V 5 A buck (XL4015 / D24V50F5) | 1 | ~250 | 250 | Replaces buck #1 — see R1 |
| _Add:_ heat-set M3 inserts, 3 mm frosted acrylic | 1 | ~200 | 200 | Signal-head build |
| **Working total** | | | **~15,530** | |

### 3.2 Model traffic light — **[DECISION] three discrete LEDs, not one RGB LED**

The spec says "RGB LED head". We are building a **three-aperture head with one
LED per aperture** (red, yellow, green, vertically stacked) instead. Three
reasons, all of which we should be ready to defend:

1. **Position becomes a second cue.** A real signal head is readable by *which
   aperture is lit*, independent of colour. A single RGB LED throws that
   information away. With three apertures the classifier can learn colour AND
   vertical position, which is what rescues us when colour saturates.
2. **Saturation is the main failure mode at close range.** A bright LED at
   0.5 m white-clips all three camera channels and every state looks the same
   pale blob. Position survives clipping; hue does not.
3. **Geometry matches the detection assumption.** Spec §9.3 asks for "bright
   blob inside dark rectangle housing". A three-aperture matte-black housing
   *is* that dark rectangle. A bare RGB LED has no housing to find.

Current-limit each LED to ~5 mA (not the usual 20 mA) and put a frosted
diffuser over each aperture — a dimmer, diffused source is far easier to
classify than a point source.

### 3.3 Signal-head CAD — dimensions to model

This is the module being drawn for the presentation, so model it properly.

| Part | Spec |
|---|---|
| Head housing | 40 W × 100 H × 30 D mm, matte black PLA, 2.5 mm walls |
| Apertures | 3 × Ø12 mm, 30 mm vertical pitch, centred |
| Visors/hoods | 12 mm projection, 15° downward rake, over each aperture |
| Diffusers | Ø14 × 3 mm frosted acrylic discs, press-fit from behind |
| LED seats | Ø5.2 mm blind bores, 8 mm deep, behind each diffuser |
| Mast | Ø8 mm aluminium tube (or printed), 350 mm to head centre |
| Mast collar | Printed clamp, M3 pinch bolt |
| Cable route | Ø6 mm channel through mast, exits at base |
| Base plate | 120 × 120 × 8 mm, 4 × M3 counterbored, 200 g ballast pocket |
| ESP32 enclosure | 70 × 45 × 25 mm at base, USB slot, snap lid |
| Fasteners | M3 × 10 socket head + M3 heat-set inserts |

**Head height check (do this in the report, it looks good):** Pi Camera v2 has
a ~48.8° vertical FOV. With the camera at 120 mm and tilted up 15°, the visible
band at 0.5 m runs from ~37 mm to ~530 mm above the floor. Head centre at
350 mm sits inside that, so the light stays framed across the whole 0.5–2.5 m
working range. This is why the mast is 350 mm and not an arbitrary number.

### 3.4 Power architecture

```
3S Li-ion (9.0–12.6 V)
   └─ XT60 ─ 5 A blade fuse ─ SPST rocker
        ├─ TB6612FNG VM  ................ motors, direct at pack voltage
        ├─ Buck #1 (5 V 5 A) ............ Raspberry Pi 4
        └─ Buck #2 (LM2596, 5 V 1 A) .... ESP32 VIN + SSD1306 OLED
TB6612 VCC (logic) ← ESP32 3V3
All grounds → single star point at pack negative
100 µF electrolytic + 0.1 µF ceramic across VM, at the driver
```

Two separate bucks, not one. Motor current spikes on the shared 5 V rail are
the classic cause of "the Pi randomly reboots during testing", and that failure
costs days to diagnose.

### 3.5 Pin assignment — vehicle ESP32

Chosen to avoid strapping pins (0, 2, 12, 15), flash pins (6–11), and UART0
(1, 3).

| Function | GPIO | Note |
|---|---|---|
| PWMA (left) | 25 | LEDC, 20 kHz — above audible |
| AIN1 / AIN2 | 26 / 27 | |
| PWMB (right) | 33 | LEDC, 20 kHz |
| BIN1 / BIN2 | 32 / 4 | |
| STBY | 23 | Drive LOW to coast on fault |
| Encoder L A/B | 34 / 35 | Input-only pins — fine, encoders are push-pull |
| Encoder R A/B | 36 / 39 | Input-only |
| OLED SDA / SCL | 21 / 22 | I²C @ 400 kHz |
| UART2 TX / RX | 17 / 16 | To Pi |

### 3.6 Pi ↔ ESP32 link

Pi GPIO14 (TXD) → ESP32 GPIO16 (RX2); Pi GPIO15 (RXD) ← ESP32 GPIO17 (TX2);
common ground. Both are 3.3 V logic, so no level shifter.

On the Pi, this needs the serial console off and the UART on:

```bash
# /boot/firmware/config.txt
enable_uart=1
dtoverlay=disable-bt          # frees the good PL011 UART for GPIO14/15

# remove "console=serial0,115200" from /boot/firmware/cmdline.txt
sudo systemctl disable --now serial-getty@ttyS0.service
# then use /dev/serial0
```

### 3.7 Signal-light ESP32 pins

RED → GPIO25, YELLOW → GPIO26, GREEN → GPIO27, each through 220 Ω (raise to
~600 Ω to hit the ~5 mA target). Ground-truth is logged over its own USB serial.

### 3.8 Assembly order

1. Bench-test each module on the desk before anything is mounted.
2. Signal light first — mast, head, firmware, verify sequencing.
3. Chassis + motors + encoders; verify encoder counts per revolution.
4. Power tree on perfboard; verify rails under motor load *before* connecting the Pi.
5. Pi + camera on the mast; verify framing at 0.5 m and 2.5 m.
6. UART link; verify framing both directions with a dummy message.
7. OLED last — it is a diagnostic, not a dependency.

---

## 4. Software architecture

### 4.1 Repository layout

```
traffic-light-vehicle/
├── README.md
├── docs/
│   ├── block_diagram.drawio
│   ├── flowchart.drawio
│   ├── wiring.kicad_sch
│   └── cad/                    # STEP + PDF drawings
├── firmware/
│   ├── vehicle/                # PlatformIO project
│   │   └── src/
│   │       ├── main.cpp
│   │       ├── fsm.cpp/.h      # junction state machine
│   │       ├── drive.cpp/.h    # TB6612 + LEDC
│   │       ├── odometry.cpp/.h # encoder ISRs, distance
│   │       ├── pid.cpp/.h
│   │       ├── link.cpp/.h     # UART framing + watchdog
│   │       └── display.cpp/.h
│   └── traffic_light/
│       └── src/main.cpp        # sequencer + random test mode + GT log
├── perception/
│   ├── capture.py              # picamera2, fixed exposure
│   ├── detector.py             # stage 1: candidate proposal
│   ├── classifier.py           # stage 2: TFLite CNN
│   ├── debounce.py
│   ├── link.py                 # serial protocol, Pi side
│   ├── stopline.py             # bird's-eye line distance
│   └── run.py                  # main loop
├── ml/
│   ├── collect_dataset.py      # auto-labelled from GT broadcast
│   ├── train_cnn.py
│   ├── train_svm_baseline.py
│   ├── evaluate.py             # confusion matrices, accuracy vs distance
│   └── export_tflite.py
├── analysis/
│   ├── trial_matrix.py         # decision table from logs
│   └── stop_accuracy.py        # histogram
├── models/
├── data/
└── logs/
```

### 4.2 Perception main loop (Pi)

```python
# perception/run.py
import time
from picamera2 import Picamera2
from detector import SignalHeadDetector
from classifier import StateClassifier
from debounce import Debouncer
from stopline import StopLineTracker
from link import VehicleLink

CRUISE_FPS_TARGET = 15

def main():
    cam = Picamera2()
    cfg = cam.create_video_configuration(main={"size": (640, 480), "format": "RGB888"})
    cam.configure(cfg)
    cam.start()

    # CRITICAL: lock exposure. The whole stage-1 detector assumes that a
    # bright pixel means an LED, not a bright wall. Auto-exposure breaks that
    # the moment the camera points somewhere dark.
    time.sleep(1.0)
    cam.set_controls({
        "AeEnable": False,
        "ExposureTime": 4000,      # µs — tune once, then freeze
        "AnalogueGain": 1.0,
        "AwbEnable": False,
        "ColourGains": (1.6, 1.6), # tune once, then freeze
    })

    det   = SignalHeadDetector()
    clf   = StateClassifier("models/state_cnn.tflite")
    deb   = Debouncer(n=3, conf=0.85)
    line  = StopLineTracker()
    link  = VehicleLink("/dev/serial0", 115200)

    seq = 0
    while True:
        t0 = time.perf_counter()
        frame = cam.capture_array()

        best_label, best_conf = "NONE", 0.0
        for cand in det.detect(frame):
            label, conf = clf.predict(cand.crop)
            if conf > best_conf:
                best_label, best_conf = label, conf

        state = deb.update(best_label, best_conf)
        dist  = line.update(frame)          # cm to stop line, or None

        link.send_state(state, best_conf, dist, seq)
        seq += 1

        dt = time.perf_counter() - t0
        time.sleep(max(0.0, 1.0 / CRUISE_FPS_TARGET - dt))
```

### 4.3 Stage 1 — candidate detection

```python
# perception/detector.py
from dataclasses import dataclass
import cv2
import numpy as np

@dataclass
class Candidate:
    x: int; y: int; w: int; h: int
    crop: np.ndarray

class SignalHeadDetector:
    """Propose signal-head candidates: a bright, roughly-round blob sitting
    inside a dark housing. Runs on a fixed-exposure frame."""

    def __init__(self, v_thresh=200, min_area=25, max_area=4000,
                 ar_tol=0.45, dark_max=70):
        self.v_thresh = v_thresh
        self.min_area = min_area
        self.max_area = max_area
        self.ar_tol   = ar_tol
        self.dark_max = dark_max
        self.kernel   = np.ones((3, 3), np.uint8)

    def detect(self, bgr):
        v = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)[:, :, 2]
        _, bright = cv2.threshold(v, self.v_thresh, 255, cv2.THRESH_BINARY)
        bright = cv2.morphologyEx(bright, cv2.MORPH_OPEN, self.kernel)

        contours, _ = cv2.findContours(
            bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        out = []
        for c in contours:
            area = cv2.contourArea(c)
            if not (self.min_area <= area <= self.max_area):
                continue
            x, y, w, h = cv2.boundingRect(c)
            if abs(w / float(h) - 1.0) > self.ar_tol:   # LED apertures are round
                continue
            if not self._has_dark_surround(v, x, y, w, h):
                continue

            pad = int(0.9 * max(w, h))                  # include housing context
            x0, y0 = max(0, x - pad), max(0, y - pad)
            x1, y1 = min(bgr.shape[1], x + w + pad), min(bgr.shape[0], y + h + pad)
            crop = cv2.resize(bgr[y0:y1, x0:x1], (32, 32), interpolation=cv2.INTER_AREA)
            out.append(Candidate(x, y, w, h, crop))

        out.sort(key=lambda c: c.w * c.h, reverse=True)
        return out[:3]        # cap the classifier budget

    def _has_dark_surround(self, v, x, y, w, h):
        """Ring of pixels around the blob should be housing-dark."""
        pad = max(4, int(0.8 * max(w, h)))
        y0, y1 = max(0, y - pad), min(v.shape[0], y + h + pad)
        x0, x1 = max(0, x - pad), min(v.shape[1], x + w + pad)
        ring = v[y0:y1, x0:x1].copy()
        ring[y - y0:y - y0 + h, x - x0:x - x0 + w] = 0     # blank the blob
        vals = ring[ring > 0]
        return vals.size > 0 and np.median(vals) < self.dark_max
```

### 4.4 Stage 2 — CNN classifier

**[DECISION] Four classes, not three: RED, YELLOW, GREEN, NONE.**

Stage 1 will hand up false positives — a ceiling light, a reflection off tape,
a laptop LED. With only three classes the network is forced to call every one
of them a traffic light. The NONE class gives it somewhere to put them, and
NONE maps to UNKNOWN, which maps to stop. Train it on ~400 negative crops
harvested from frames where the light was off.

```python
# ml/train_cnn.py
import tensorflow as tf
from tensorflow import keras
from keras import layers

CLASSES = ["RED", "YELLOW", "GREEN", "NONE"]

def build_model():
    return keras.Sequential([
        layers.Input((32, 32, 3)),
        layers.Rescaling(1.0 / 255),
        layers.Conv2D(16, 3, padding="same", activation="relu"),
        layers.BatchNormalization(), layers.MaxPool2D(),
        layers.Conv2D(32, 3, padding="same", activation="relu"),
        layers.BatchNormalization(), layers.MaxPool2D(),
        layers.Conv2D(64, 3, padding="same", activation="relu"),
        layers.GlobalAveragePooling2D(),
        layers.Dropout(0.3),
        layers.Dense(len(CLASSES), activation="softmax"),
    ])

augment = keras.Sequential([
    layers.RandomTranslation(0.12, 0.12),
    layers.RandomZoom(0.15),
    layers.RandomRotation(0.04),
    layers.RandomBrightness(0.25),
    layers.RandomContrast(0.25),
])

# ~30k parameters. Small on purpose: the task is easy, the dataset is small,
# and a big model here would memorise the lab rather than learn the signal.
```

Train/val/test split **by capture session, not randomly**. A random split leaks
near-identical consecutive frames into the test set and inflates accuracy to
99.9% — which will not survive the live demo. Hold out one entire session
(different day, different light level) as the test set.

Export with `export_tflite.py`; inference on a 32×32 crop is ~1 ms on a Pi 4,
so the detector, not the CNN, sets the frame rate.

### 4.5 Temporal debouncing

```python
# perception/debounce.py
from collections import deque

class Debouncer:
    """Accept a state only after n consecutive agreeing, confident frames.
    Anything else holds the previous state; startup is UNKNOWN."""

    def __init__(self, n=3, conf=0.85):
        self.n = n
        self.conf = conf
        self.buf = deque(maxlen=n)
        self.state = "UNKNOWN"

    def update(self, label, p):
        self.buf.append(label if (p >= self.conf and label != "NONE") else "UNKNOWN")
        if len(self.buf) == self.n:
            first = self.buf[0]
            if first != "UNKNOWN" and all(b == first for b in self.buf):
                self.state = first
        return self.state
```

At 15 FPS, three frames costs 200 ms of latency. That number feeds directly
into the committal-distance calculation in §6 — this is the single place where
the perception design and the control design touch, and it is a good thing to
be able to explain in the viva.

### 4.6 UART protocol

ASCII, newline-framed, XOR checksum. Human-readable so it can be debugged with
a serial monitor at 3 a.m.

```
Pi  → ESP32, 15–20 Hz:   $ST,<STATE>,<CONF>,<DIST_CM>,<SEQ>*<CS>\n
    STATE ∈ RED|YELLOW|GREEN|UNKNOWN ; CONF 0.00–1.00 ; DIST_CM -1 if no line
    e.g.  $ST,RED,0.97,86.4,1421*3E

ESP32 → Pi, 5 Hz:        $TL,<FSM>,<V_MPS>,<ODO_CM>,<DC_CM>*<CS>\n
    e.g.  $TL,CREEP_STOP,0.08,412.7,19.2*6B
```

**Watchdog:** if the ESP32 sees no valid `$ST` frame for 300 ms, it substitutes
`UNKNOWN`, which the FSM treats as RED. Link loss therefore stops the vehicle.

### 4.7 Vehicle firmware — junction FSM

```cpp
// firmware/vehicle/src/fsm.cpp
enum State { CRUISE, APPROACH, CREEP_STOP, HOLD, DEPART };

static const float V_CRUISE   = 0.35f;   // m/s
static const float V_APPROACH = 0.18f;
static const float T_REACT    = 0.25f;   // s  (3-frame debounce + link + actuation)
static const float A_BRAKE    = 0.60f;   // m/s^2, measured — see §6
static const float D_SENSE    = 1.50f;   // m, start slowing here

float committalDistance(float v) {
    return v * T_REACT + (v * v) / (2.0f * A_BRAKE);
}

void fsmStep(Light light, float distToLine_m, float v) {
    const float Dc = committalDistance(v);

    switch (g_state) {

    case CRUISE:
        drive(V_CRUISE);
        if (distToLine_m > 0 && distToLine_m < D_SENSE) g_state = APPROACH;
        break;

    case APPROACH:
        drive(V_APPROACH);
        if (light == RED)                       g_state = CREEP_STOP;
        else if (light == YELLOW)
            g_state = (distToLine_m > Dc) ? CREEP_STOP : DEPART;  // committal rule
        else if (light == UNKNOWN)              g_state = CREEP_STOP;  // fail-safe
        else if (light == GREEN && distToLine_m < 0.05f) g_state = DEPART;
        break;

    case CREEP_STOP:
        drive(pidCreep(distToLine_m));          // §4.8
        if (fabs(distToLine_m) < 0.02f && v < 0.01f) { brake(); g_state = HOLD; }
        break;

    case HOLD:
        brake();
        if (light == GREEN) { g_state = DEPART; g_departT = millis(); }
        break;

    case DEPART:
        drive(V_CRUISE);
        if (distToLine_m < -0.30f) g_state = CRUISE;   // cleared the junction
        break;
    }
}
```

Note the yellow branch: `distToLine > Dc` means *there is still room to stop*,
so it stops. Past `Dc` it is committed and proceeds. Getting this comparison
the wrong way round is the most common bug in this project — write a unit test
for it.

### 4.8 Creep-stop PID and distance blending

```cpp
// firmware/vehicle/src/pid.cpp
float pidCreep(float d) {                 // d = metres to line, target 0
    static float integ = 0, prev = 0;
    const float dt = 0.01f;               // 100 Hz loop
    float err = d;

    integ = constrain(integ + err * dt, -0.5f, 0.5f);   // anti-windup
    float deriv = (err - prev) / dt;
    prev = err;

    float u = KP * err + KI * integ + KD * deriv;
    return constrain(u, 0.0f, V_APPROACH);              // never reverse
}
```

**Distance blending.** The stop line leaves the camera's view roughly 15 cm
before the wheels reach it, hidden by the chassis. That is exactly when
precision matters most, so vision alone cannot deliver ±5 cm. Complementary
filter:

```
line visible   :  d = 0.3 * d_vision + 0.7 * (d_prev - Δodometry)
line occluded  :  d = d_prev - Δodometry          (pure encoder dead-reckoning)
```

Dead-reckoning over the final 15 cm accumulates well under 1 cm of error, so
the ±5 cm requirement is comfortably met. This is the reason the spec asks for
"bird's-eye line distance + encoder blending" rather than either alone.

### 4.9 Traffic-light firmware

```cpp
// firmware/traffic_light/src/main.cpp — sequencer + randomised test mode
enum Light { RED, YELLOW, GREEN };
uint32_t DWELL_MS[3] = { 6000, 2000, 6000 };   // configurable

void setLight(Light L) {
    digitalWrite(PIN_R, L == RED);
    digitalWrite(PIN_Y, L == YELLOW);
    digitalWrite(PIN_G, L == GREEN);
    // Ground truth, timestamped — this is what auto-labels the dataset
    // and what the trial matrix is scored against.
    Serial.printf("$GT,%d,%lu\n", (int)L, millis());
}

void loop() {
    if (g_randomMode) {                        // for the 20 randomised approaches
        Light L = (Light)random(0, 3);
        setLight(L);
        delay(random(3000, 8000));
    } else {
        setLight(RED);    delay(DWELL_MS[RED]);
        setLight(GREEN);  delay(DWELL_MS[GREEN]);
        setLight(YELLOW); delay(DWELL_MS[YELLOW]);
    }
}
```

**[DECISION] The light broadcasts its own ground truth.** This turns dataset
labelling from ~1,600 manual clicks into a timestamp join, and it turns the
validation protocol from "watch and write on paper" into a scored log. Roughly
two days of work saved, and the results are defensible.

---

## 5. ML pipeline

### 5.1 Dataset capture protocol

Target ~400 images per state plus ~400 negatives (≈1,600 crops).

Sweep the full working envelope, and record which cell each image came from:

- **Distance:** 0.5, 1.0, 1.5, 2.0, 2.5 m
- **Angle:** −20°, −10°, 0°, +10°, +20°
- **Light level:** lab lights on, lab lights off (two sessions minimum)
- **Sessions:** at least three, on different days — one is held out as test

`collect_dataset.py` reads the `$GT` stream from the light, runs the stage-1
detector, and writes each crop to `data/<session>/<STATE>/<timestamp>.png`.
Negatives come from frames captured with all LEDs off.

### 5.2 SVM baseline (required for comparison)

Colour histogram (HSV, 16 bins/channel) + linear SVM via scikit-learn, trained
on the identical split. The report needs both numbers side by side. Expect the
SVM to do well at mid range and fall apart at 0.5 m where saturation kills hue
— that contrast is the interesting finding, not a failure.

### 5.3 Evaluation outputs

- Confusion matrix, CNN and SVM
- Accuracy vs distance, and accuracy vs angle (line plots)
- Precision/recall for the NONE class specifically
- Latency: ms per frame for detector, classifier, total; achieved FPS

---

## 6. Committal distance — derive it, don't assume it

```
Dc = v · t_react + v² / (2a)
```

Worked example with our numbers:

| Term | Value | Where it comes from |
|---|---|---|
| `v` | 0.18 m/s | approach speed |
| `t_react` | 0.25 s | 3-frame debounce (0.20 s) + UART + actuation |
| `a` | 0.60 m/s² | **measured**, see below |

`Dc = 0.18 × 0.25 + 0.18² / (2 × 0.60) = 0.045 + 0.027 = 0.072 m ≈ 7 cm`

At cruise (0.35 m/s) the same formula gives ≈ 19 cm. The FSM recomputes `Dc`
from the live speed every step, so it stays correct at any speed.

**Measuring `a`:** run the vehicle at a known speed, command a full brake, log
encoder distance to standstill, repeat 10 times, take the mean. `a = v²/(2d)`.
Do this on the actual test surface with the actual battery charge — braking
distance on a charged pack differs from a flat one.

---

## 7. Test and validation protocol

### 7.1 The 20 randomised approaches

Light in random mode; vehicle starts 3 m out; one run per approach. Log to CSV:

```csv
run,gt_state_at_Dc,detected_state,conf,dist_at_decision_cm,action,stop_error_cm,depart_latency_s,result
1,RED,RED,0.98,74.2,STOP,1.8,,PASS
2,YELLOW,YELLOW,0.94,5.9,PROCEED,,,PASS
```

### 7.2 Outputs for the report

- **Decision table:** ground truth × action taken, 3×3 with counts
- **Stop-accuracy histogram:** stop error in cm, with the ±5 cm band drawn
- **Green departure latency:** distribution, with the 1 s limit marked
- **Failure log:** every failed run, with the cause and the fix

### 7.3 Bench tests to write before integration

- FSM unit test: yellow decision either side of `Dc` (catches the inverted comparison)
- Link test: corrupt checksum → frame rejected; silence 300 ms → UNKNOWN
- Debounce test: alternating labels never latch a state

---

## 8. 16-week schedule

Mapped to spec §10, with the parallel tracks made explicit.

| Week | Milestone | Lead |
|---|---|---|
| 1–2 | Literature review (25–30 papers), requirements, dataset survey | All |
| 3–4 | **Signal-head CAD + chassis CAD, drawings, BOM freeze** | M1, M2 |
| 5–6 | Signal light built and sequencing; chassis fabrication, drive mounted | M1, M2 |
| 7–8 | Wiring (KiCad), power distribution, motor bring-up, encoder calibration | M2, M4 |
| 9–10 | Camera mount + exposure lock; UART link Pi↔ESP32; **dataset capture** | M3, M4 |
| 11–12 | CNN training + SVM baseline; TFLite export; on-Pi FPS profiling | M3 |
| 13 | Measure `a`, derive `Dc`; PID tuning; FSM with live AI in the loop | M4 |
| 14 | Integrated track testing; 20 approaches; failure analysis and fixes | All |
| 15 | Final validation against §11; A1 poster; demo video | All |
| 16 | Report, repo cleanup, demonstration and viva | All |

**Front-loading note:** weeks 5–6 build the signal light *before* the vehicle is
finished. That is deliberate — dataset capture in weeks 9–10 is on the critical
path, and it cannot start until the light exists. A team that builds the
vehicle first ends up capturing data in week 12 and training in week 14.

---

## 9. Risk register

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | LM2596 (3 A) marginal for Pi 4 under load — brownouts, SD corruption | High | Use a 5 V 5 A buck for the Pi rail; separate buck for ESP32; test under motor load before trusting it |
| R2 | LED saturation at 0.5 m — all states look white | High | Fixed low exposure, ~5 mA LEDs, frosted diffusers, 3-aperture design so position is a fallback cue |
| R3 | Ambient light / sunlight false positives | Medium | Fixed low exposure + dark-surround check; capture a session with blinds open |
| R4 | Overfitting to one lab session (99% val, fails live) | High | Split by session, not randomly; hold out a different-day session |
| R5 | Motor noise resetting the Pi or corrupting UART | Medium | Separate rails, star ground, decoupling at the driver, twisted UART pair |
| R6 | Encoder counts missed at speed | Medium | Interrupt on both edges of both channels; verify counts/rev against a measured 2 m run |
| R7 | Stop line invisible in final 15 cm | Medium | Encoder dead-reckoning takeover (§4.8) — designed in, not patched later |
| R8 | Vision FPS below 10 | Low | Cap candidates at 3/frame; 640×480; detector is already the only expensive stage |

---

## 10. Deliverables checklist (spec §12)

- [ ] Engineering design report — lit review, requirements, CAD drawings, wiring, results
- [ ] Git repository — firmware, vision/ML code, trained model, README
- [ ] CAD assembly + BOM export
- [ ] Test logs, plots, trial matrices per §11
- [ ] 3–5 min demonstration video
- [ ] A1 poster
- [ ] Live demonstration + viva

---

## 11. What "done" looks like per subsystem

| Subsystem | Done when |
|---|---|
| Signal light | Cycles R/Y/G on a schedule, random mode works, `$GT` logged |
| Vehicle | Drives straight 2 m within 5 cm lateral, encoders calibrated |
| Perception | ≥ 10 FPS on Pi, ≥ 97% held-out accuracy, NONE class working |
| Control | 10/10 red stops within ±5 cm from 1.5 m, yellow rule verified both sides of `Dc` |
| Integration | 20 randomised approaches logged, decision table clean |

---

## 12. Next two weeks — act on this now

1. **Finish the literature review** — 25–30 papers, grouped into the four
   themes in the presentation breakdown, entered in a synthesis table
   (Author/Year | Method | Key finding | Relevance to us).
2. **Model the signal head in CAD** to the dimensions in §3.3. Produce:
   isometric assembly, exploded view with balloons + parts table, orthographic
   3-view with dimensions, and a section view through one aperture.
3. **Freeze the BOM** and place the order — the Pi and camera have the longest
   lead time and everything downstream waits on them.
4. **Create the Git repo** with the structure in §4.1, even if most folders are
   empty. Committing structure early prevents a week-16 scramble.
5. **Collect certificate PDFs** from all members and note which project module
   each one maps to (see presentation breakdown, Slide 11).
