# Pinnacle — Traffic Light Detection Vehicle

> **Note:** This is a **college project** (Project 17), built for learning and coursework. It is a student prototype, not production software, so please read it in that spirit.

A small differential-drive vehicle that approaches a model junction, reads the state of a traffic light using a two-stage vision pipeline (candidate detection, then CNN classification), and responds with the correct junction behaviour.

## Contents

- `traffic_light/` — vehicle code: detector, motor control, driver logic, tests (see its own README)
- `ROADMAP.md` — build roadmap (hardware, software, schedule)
- `PRESENTATION_BREAKDOWN.md` — presentation notes
- `Project17_Traffic_Light_Detection_Vehicle.pdf` / `.pptx` — project presentation
- `motor_test.py`, `webcam_view.sh` — hardware test helpers

Prebuilt Raspberry Pi wheels are not included; install dependencies with `traffic_light/setup_pi.sh`.
