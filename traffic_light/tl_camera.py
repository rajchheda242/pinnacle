#!/usr/bin/env python3
"""Live traffic light detection from the car's camera.

  python3 tl_camera.py                      # Pi Camera (or USB webcam), print state changes
  python3 tl_camera.py --stream             # also serve a live annotated view at http://<pi-ip>:8080
  python3 tl_camera.py --bench 100          # measure speed over 100 frames, then exit
  python3 tl_camera.py --source video.mp4   # run on a recorded video instead

Prints one line each time the smoothed state changes: RED / YELLOW / GREEN / NONE.
To drive the car from it, import run() and pass on_state, e.g.

  from tl_camera import run
  run(on_state=lambda s: motors_stop() if s in ("red", "yellow") else motors_go())

Ctrl+C to stop.
"""
import argparse
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2

from tl_detector import MODELS_DIR, TrafficLightPipeline, draw


# --------------------------------------------------------------------------
# Camera sources. Each runs in a thread and keeps only the newest frame, so
# detection never works on a stale, queued-up image.
# --------------------------------------------------------------------------
class LatestFrame:
    def __init__(self):
        self._frame, self._id, self._taken = None, 0, 0
        self._cv = threading.Condition()
        self.stopped = False
        self.lossless = False  # video files: hand over every frame, don't skip

    def put(self, frame):
        with self._cv:
            if self.lossless:
                self._cv.wait_for(lambda: self._taken == self._id or self.stopped)
            self._frame, self._id = frame, self._id + 1
            self._cv.notify_all()

    def get(self, last_id, timeout=2.0):
        with self._cv:
            self._cv.wait_for(lambda: self._id != last_id or self.stopped, timeout)
            self._taken = self._id
            self._cv.notify_all()
            return self._frame, self._id


def start_picamera(buf, width, height, ev):
    from picamera2 import Picamera2
    cam = Picamera2()
    # "RGB888" in picamera2 is BGR byte order, which is what OpenCV expects.
    cfg = cam.create_video_configuration(main={"size": (width, height), "format": "RGB888"},
                                         buffer_count=2)
    cam.configure(cfg)
    if ev:
        # Slight under-exposure keeps lamp colours from blowing out to white.
        cam.set_controls({"ExposureValue": ev})
    cam.start()

    def loop():
        while not buf.stopped:
            buf.put(cam.capture_array("main"))
        cam.stop()
    threading.Thread(target=loop, daemon=True).start()
    return "picamera2"


def start_opencv(buf, source, width, height, realtime):
    src = int(source) if str(source).isdigit() else source
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit(f"Could not open camera/video: {source}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    is_file = not str(source).isdigit()
    buf.lossless = is_file and not realtime
    fps = cap.get(cv2.CAP_PROP_FPS) or 30

    def loop():
        while not buf.stopped:
            ok, frame = cap.read()
            if not ok:
                buf.stopped = True
                buf.put(None)
                break
            if frame.shape[1] != width:
                s = width / frame.shape[1]
                frame = cv2.resize(frame, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            buf.put(frame)
            if is_file and realtime:
                time.sleep(1 / fps)
        cap.release()
    threading.Thread(target=loop, daemon=True).start()
    return f"opencv:{source}"


def open_source(buf, source, width, height, ev, realtime=True):
    if source == "auto":
        try:
            return start_picamera(buf, width, height, ev)
        except Exception as e:  # no picamera2, or no Pi camera attached
            print(f"Pi camera not available ({e.__class__.__name__}: {e}); trying USB camera 0")
            return start_opencv(buf, 0, width, height, realtime)
    if source == "picam":
        return start_picamera(buf, width, height, ev)
    return start_opencv(buf, source, width, height, realtime)


# --------------------------------------------------------------------------
# Optional MJPEG viewer: open http://<pi-ip>:8080 in a browser
# --------------------------------------------------------------------------
class Viewer:
    def __init__(self, port):
        self.jpg = None
        self.lock = threading.Lock()
        viewer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path != "/":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while True:
                        with viewer.lock:
                            jpg = viewer.jpg
                        if jpg is not None:
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
                                             + jpg + b"\r\n")
                        time.sleep(0.1)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def update(self, bgr):
        ok, enc = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            with self.lock:
                self.jpg = enc.tobytes()


# --------------------------------------------------------------------------
def run(on_state=None, model=MODELS_DIR / "yolo26n_416_int8.onnx", signal="custom", source="auto", width=640,
        height=480, threads=4, ev=-0.5, stream_port=None, save_dir=None, bench=0,
        verbose=False):
    if signal == "custom":
        from custom_signal import CustomSignalPipeline
        pipe = CustomSignalPipeline()
    else:
        pipe = TrafficLightPipeline(model, threads=threads)
    buf = LatestFrame()
    cam = open_source(buf, source, width, height, ev, realtime=not bench)
    viewer = Viewer(stream_port) if stream_port else None
    if save_dir:
        Path(save_dir).mkdir(parents=True, exist_ok=True)
    what = "custom signal (shape+colour)" if signal == "custom" else \
        f"model {Path(model).name} ({pipe.det.backend}, {pipe.det.size}px)"
    print(f"camera {cam}  {what}"
          + (f"  viewer http://<this-pi>:{stream_port}" if viewer else ""))

    last_id, last_state, n = 0, None, 0
    t_start, fps_t, fps_n, fps = time.monotonic(), time.monotonic(), 0, 0.0
    det_total = 0.0
    try:
        while True:
            frame, last_id = buf.get(last_id)
            if frame is None:
                if buf.stopped:
                    break
                continue
            state, chosen, results = pipe.process(frame)
            n += 1
            fps_n += 1
            det_total += pipe.timing["detect_ms"]
            now = time.monotonic()
            if now - fps_t >= 2.0:
                fps, fps_t, fps_n = fps_n / (now - fps_t), now, 0
                if verbose:
                    print(f"  {fps:.1f} fps, detector {pipe.timing['detect_ms']:.0f} ms, "
                          f"{len(results)} candidate(s)")
            if state != last_state:
                extra = f" (conf {chosen.confidence:.2f})" if chosen and chosen.state == state else ""
                print(f"[{time.strftime('%H:%M:%S')}] {state.upper()}{extra}", flush=True)
                last_state = state
                if on_state:
                    on_state(state)
            if viewer or save_dir:
                vis = draw(frame, results, state, chosen, pipe.timing)
                cv2.putText(vis, f"{fps:.1f} fps", (10, vis.shape[0] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                if viewer:
                    viewer.update(vis)
                if save_dir and results:
                    cv2.imwrite(str(Path(save_dir) / f"{n:06d}_{state}.jpg"), vis)
            if bench and n >= bench:
                break
    except KeyboardInterrupt:
        pass
    finally:
        buf.stopped = True
    if n:
        dt = time.monotonic() - t_start
        print(f"\n{n} frames in {dt:.1f}s = {n / dt:.1f} fps overall, "
              f"detector avg {det_total / n:.0f} ms/frame")
    return last_state


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="auto",
                    help="auto (Pi camera, then USB), picam, a USB index like 0, or a video file")
    ap.add_argument("--signal", default="custom", choices=["custom", "street"],
                    help="custom = the track's own signal design (default); street = real traffic lights (YOLO)")
    ap.add_argument("--model", default=str(MODELS_DIR / "yolo26n_416_int8.onnx"))
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--ev", type=float, default=-0.5,
                    help="Pi camera exposure compensation; negative keeps lamps from washing out")
    ap.add_argument("--stream", nargs="?", const=8080, type=int, metavar="PORT",
                    help="serve an annotated live view over HTTP (default port 8080)")
    ap.add_argument("--save", metavar="DIR", help="save annotated frames that had candidates")
    ap.add_argument("--bench", type=int, default=0, metavar="N", help="run N frames, print speed")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    run(model=a.model, signal=a.signal, source=a.source, width=a.width, height=a.height, threads=a.threads,
        ev=a.ev, stream_port=a.stream, save_dir=a.save, bench=a.bench, verbose=a.verbose)


if __name__ == "__main__":
    main()
