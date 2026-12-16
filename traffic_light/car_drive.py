#!/usr/bin/env python3
"""Drive the car from the traffic light (and, later, the stop line).

  ./venv/bin/python car_drive.py                # real motors, USB webcam / Pi camera
  ./venv/bin/python car_drive.py --stream       # also live view at http://<pi-ip>:8080
  ./venv/bin/python car_drive.py --dry-run      # no motors: print what it would do
  ./venv/bin/python car_drive.py --dry-run --source clip.mp4

On boot it runs as the systemd service `pinnacle-car` (install_service.sh).
The car waits, stopped, until it sees a confirmed green. See driver.py for the
rules. Ctrl+C or `sudo systemctl stop pinnacle-car` stops the motors.
"""
import argparse
import os
import signal
import sys
import time

import cv2

from driver import DriveConfig, Driver
from stop_line import StopLineDetector, StopLineTracker
from tl_camera import LatestFrame, Viewer, open_source
from tl_detector import draw

MODE_COLOURS = {"DRIVE": (0, 200, 0), "PROCEED": (0, 200, 0), "APPROACH": (0, 200, 255),
                "STOPPING": (0, 0, 255), "WAIT": (0, 0, 255), "FAULT": (255, 0, 255)}


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def open_camera(buf, source, width, height, ev):
    """At boot the webcam can take a few seconds to appear: keep trying."""
    for attempt in range(30):
        try:
            return open_source(buf, source, width, height, ev, realtime=True)
        except (SystemExit, Exception) as e:
            log(f"camera not ready ({e}); retrying")
            time.sleep(2)
    raise SystemExit("camera never came up")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0", help="USB index (default 0), picam, auto, or a video file")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--ev", type=float, default=-0.5)
    ap.add_argument("--stream", nargs="?", const=8080, type=int, metavar="PORT")
    ap.add_argument("--dry-run", action="store_true", help="don't touch the motors")
    ap.add_argument("--cruise", type=float, default=DriveConfig.cruise, help="driving speed 0..1")
    ap.add_argument("--go-conf", type=float, default=DriveConfig.go_conf,
                    help="green confidence needed to start")
    ap.add_argument("--stop-line-model", help="stop line model (once StopLineDetector is filled in)")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()

    # systemd stops services with SIGTERM: turn it into the same clean exit as Ctrl+C.
    def on_sigterm(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, on_sigterm)

    if a.dry_run:
        from motors import FakeMotors
        motors = FakeMotors()
    else:
        from motors import Motors
        motors = Motors()

    from custom_signal import CustomSignalPipeline
    pipe = CustomSignalPipeline()
    line_det = StopLineDetector(a.stop_line_model)
    tracker = StopLineTracker(line_det.available)
    driver = Driver(DriveConfig(cruise=a.cruise, go_conf=a.go_conf))
    viewer = Viewer(a.stream) if a.stream else None

    buf = LatestFrame()
    exit_code = 0
    try:
        cam = open_camera(buf, a.source, a.width, a.height, a.ev)
        log(f"camera {cam}, motors {'FAKE (dry run)' if a.dry_run else 'GPIO'}, "
            f"stop line {'model' if line_det.available else 'not available yet'}"
            + (f", view http://<this-pi>:{a.stream}" if viewer else ""))
        log("WAIT: waiting for green")

        last_id, last_frame_t = 0, time.monotonic()
        light, conf, line = "none", None, tracker.status
        last_mode, last_light, last_line = "WAIT", None, None
        while True:
            frame, fid = buf.get(last_id, timeout=0.1)
            now = time.monotonic()
            if buf.stopped:
                log("camera stream ended")
                is_file = not str(a.source).isdigit() and a.source not in ("auto", "picam")
                exit_code = 0 if is_file else 1   # live camera lost: let systemd restart us
                break
            new = frame is not None and fid != last_id
            if new:
                last_id, last_frame_t = fid, now
                light, chosen, results = pipe.process(frame)
                conf = chosen.confidence if chosen and chosen.state == light else None
                line = tracker.update(line_det.detect(frame) if line_det.available else None,
                                      moving=motors.duty > 0, now=now)

            # Before the first frame the car is stopped anyway; give the webcam
            # 10 s to warm up before calling it a fault.
            age = now - last_frame_t
            if last_id == 0:
                if age > 10:
                    log("no frames from the camera")
                    exit_code = 1
                    break
                age = 0.0
            cmd = driver.step(light, conf, line, now, frame_age=age,
                              moving=motors.duty > 0)
            motors.set_target(cmd.speed, cmd.rate)

            if light != last_light:
                log(f"light {light.upper()}" + (f" (conf {conf:.2f})" if conf is not None else ""))
                last_light = light
            if line != last_line and line != "unknown":
                log(f"stop line: {line}")
                last_line = line
            if cmd.mode != last_mode:
                log(f"{cmd.mode}: {cmd.reason}  -> speed {cmd.speed:.2f}")
                last_mode = cmd.mode

            if viewer and new:
                vis = draw(frame, results, light, chosen, pipe.timing)
                col = MODE_COLOURS.get(cmd.mode, (255, 255, 255))
                cv2.putText(vis, f"{cmd.mode}  duty {motors.duty:.2f}", (10, vis.shape[0] - 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, col, 2)
                cv2.putText(vis, f"{cmd.reason}  | line: {line}", (10, vis.shape[0] - 14),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                viewer.update(vis)
            if a.verbose and new and fid % 30 == 0:
                log(f"  {cmd.mode} duty {motors.duty:.2f} light {light} line {line}")
    except KeyboardInterrupt:
        log("stopping")
    except Exception as e:
        log(f"error: {e!r}")
        exit_code = 1
        raise
    finally:
        motors.emergency_stop()
        buf.stopped = True
        motors.close()
        log("motors off")
    # Motors are off and pins are low. Exit without waiting on the OpenCV
    # capture thread, which otherwise aborts with "exception not rethrown".
    sys.stdout.flush()
    time.sleep(0.2)
    os._exit(exit_code)


if __name__ == "__main__":
    main()
