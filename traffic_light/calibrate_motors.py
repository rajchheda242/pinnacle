#!/usr/bin/env python3
"""Balance the two wheels so the car drives straight.

Cheap gear motors don't turn at the same speed for the same power, so this
finds a boost for the slower wheel and saves it to motor_trim.json, which
car_drive.py loads on start.

  sudo systemctl stop pinnacle-car        # frees the motors
  ./venv/bin/python calibrate_motors.py   # put the car on the floor, ~2 m clear ahead
  sudo systemctl start pinnacle-car

Each run drives the car forward for a couple of seconds at the cruise speed.
Tell it which way the car curved and it adjusts. Ctrl+C stops the motors.
"""
import argparse
import json
import time

from driver import DriveConfig
from motors import TRIM_FILE, Motors, load_trim


def to_balance(trim):
    """One number: >0 means the right wheel is boosted, <0 the left."""
    left, right = trim
    return (right - 1) if right >= left else -(left - 1)


def to_trim(b):
    """Boost the slower wheel (never slow the faster one, so top speed stays)."""
    return (1.0, round(1 + b, 3)) if b >= 0 else (round(1 - b, 3), 1.0)


def run(trim, speed, seconds):
    m = Motors(trim=trim)
    try:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            m.set_target(speed, speed / 0.5)
            time.sleep(0.1)
        m.set_target(0, 100)
        time.sleep(0.2)
    finally:
        m.emergency_stop()
        m.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--speed", type=float, default=DriveConfig.cruise, help="test speed (use your cruise speed)")
    ap.add_argument("--seconds", type=float, default=2.5)
    a = ap.parse_args()

    b = to_balance(load_trim())
    step, last_dir = 0.08, 0
    print(f"Current trim: left {to_trim(b)[0]:.3f}, right {to_trim(b)[1]:.3f}  (speed {a.speed:.2f})")
    print("Put the car on the floor pointing straight, with about 2 m clear ahead.")
    try:
        while True:
            input("\nEnter = drive forward (Ctrl+C quits without saving) ")
            try:
                run(to_trim(b), a.speed, a.seconds)
            except Exception as e:
                if "busy" in str(e).lower():
                    raise SystemExit("Motors are in use. Run: sudo systemctl stop pinnacle-car")
                raise
            ans = ""
            while ans not in ("l", "r", "s", "a"):
                ans = input("Which way did it curve? l = left, r = right, s = straight (save), a = again: ").strip().lower()
            if ans == "a":
                continue
            if ans == "s":
                left, right = to_trim(b)
                TRIM_FILE.write_text(json.dumps({"left": left, "right": right}, indent=2) + "\n")
                print(f"Saved {TRIM_FILE.name}: left {left:.3f}, right {right:.3f}")
                print("Restart the car service to use it: sudo systemctl restart pinnacle-car")
                return
            # Curving left = right wheel is faster: less right boost (b down), and vice versa.
            d = -1 if ans == "l" else 1
            if last_dir and d != last_dir:
                step = max(0.01, step / 2)   # overshot: smaller steps
            last_dir = d
            b = max(-0.8, min(0.8, b + d * step))
            left, right = to_trim(b)
            print(f"   new trim: left {left:.3f}, right {right:.3f}")
    except KeyboardInterrupt:
        print("\nStopped, nothing saved.")


if __name__ == "__main__":
    main()
