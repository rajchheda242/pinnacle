#!/usr/bin/env python3
"""Step 1: interactive motor wiring and direction test for the 2WD car.

Every stage waits for you: press Enter to run it, then answer whether the
wheels did what was expected. If a wheel doesn't move, the script runs extra
checks to find out whether the problem is the Pi pin, the wire, the driver
channel or the motor.

Wiring (BCM numbering):
  Left motor : GPIO 23 -> I3, GPIO 24 -> I4  (OUT3/OUT4), direction reversed in software
  Right motor: GPIO 17 -> I1, GPIO 27 -> I2  (OUT1/OUT2), direction reversed in software
  EN1/EN2 jumpered on the L293D board, so speed is set by PWM on the I pins.

Lift the car so the wheels are off the ground. Ctrl+C stops the motors.

Run over SSH with a terminal:  ssh -t pi@192.168.1.19 python3 ~/motor_test.py
"""
import subprocess
from time import sleep
from gpiozero import Motor

# ---- settings you can change ----
LEFT_PINS = (24, 23)    # (forward, backward)  physical left wheel, reversed
RIGHT_PINS = (27, 17)   # (forward, backward)  physical right wheel, reversed
FULL_SPEED = 1.0        # 0.0 to 1.0
SLOW_SPEED = 0.45       # raise if the wheels only hum at slow speed
STEP_TIME = 3.0         # seconds each stage runs
# A wheel turning the wrong way: swap its two numbers above.

left = Motor(forward=LEFT_PINS[0], backward=LEFT_PINS[1], pwm=True)
right = Motor(forward=RIGHT_PINS[0], backward=RIGHT_PINS[1], pwm=True)
results = []


def stop():
    left.stop()
    right.stop()


def pin_levels(pins):
    """Read what the Pi is actually outputting on these pins."""
    try:
        out = subprocess.run(["pinctrl", "get", ",".join(map(str, pins))],
                             capture_output=True, text=True, timeout=5).stdout
        return "\n".join("     " + line.split("//")[0].strip() for line in out.splitlines())
    except Exception as e:
        return f"     (could not read pins: {e})"


def ask(prompt, options):
    while True:
        a = input(prompt).strip().lower()
        if a in options:
            return a
        print(f"   Please type one of: {', '.join(o or 'Enter' for o in options)}")


def stage(name, expect, action, pins):
    """Run one stage. Returns True if you confirmed it worked."""
    while True:
        print(f"\n=== {name} ===")
        print(f"Expected: {expect}")
        a = ask("Enter = run, s = skip, q = quit: ", ["", "s", "q"])
        if a == "q":
            raise KeyboardInterrupt
        if a == "s":
            results.append((name, "skipped"))
            return None
        action()
        sleep(0.3)
        print("   Pi output while running ('hi' = high, 'lo' = low):")
        print(pin_levels(pins))
        sleep(max(0, STEP_TIME - 0.3))
        stop()
        a = ask("Did that happen? y = yes, n = no, r = run again: ", ["y", "n", "r"])
        if a == "r":
            continue
        results.append((name, "OK" if a == "y" else "FAILED"))
        return a == "y"


def diagnose(side, motor, pins):
    """Extra checks when a wheel doesn't move."""
    fwd, back = pins
    print(f"\n--- Checking the {side} motor in detail ---")
    print("Have a multimeter ready if you have one (black probe on driver GND).")

    print(f"While it runs, measure the driver input wired to GPIO {back}: it should read about 3.3V.")
    ok = stage(f"{side}: backward (GPIO {back} high)",
               f"{side} wheel turns backward",
               lambda: motor.backward(FULL_SPEED), pins)
    if ok:
        print(f"\n   Backward works but forward doesn't: check the wire from GPIO {fwd}.")
        return
    if ok is False:
        print(f"""
   Neither direction moves the {side} wheel, but the Pi output above shows the pins
   switching (hi/lo), so the Pi side is working. Check, in this order:
   1. The jumper wires from GPIO {fwd} and GPIO {back} to the driver inputs
      (wiggle or replace them; check you're on the right physical pins).
   2. The {side} motor's two wires in its output terminals (bare metal under the screw).
   3. The EN jumper for this side of the driver is fully seated.
   4. Swap the left and right motor wires at the driver outputs and run this again:
      - if the problem moves to the other side, the motor or its wires are faulty;
      - if it stays on the same side, that driver channel or its inputs are the problem.""")


try:
    print("Interactive motor test. Wheels should be OFF the ground, battery connected.")
    L, R, ALL = LEFT_PINS, RIGHT_PINS, LEFT_PINS + RIGHT_PINS

    left_ok = stage("1. LEFT wheel only, forward",
                    "only the LEFT wheel turns, in the car's forward direction",
                    lambda: left.forward(FULL_SPEED), L)
    if left_ok is False:
        diagnose("LEFT", left, LEFT_PINS)

    right_ok = stage("2. RIGHT wheel only, forward",
                     "only the RIGHT wheel turns, in the car's forward direction",
                     lambda: right.forward(FULL_SPEED), R)
    if right_ok is False:
        diagnose("RIGHT", right, RIGHT_PINS)

    if left_ok and right_ok:
        stage("3. BOTH wheels forward", "both wheels turn so the car would roll forward",
              lambda: (left.forward(FULL_SPEED), right.forward(FULL_SPEED)), ALL)
        stage("4. STOP", "nothing moves", stop, ALL)
        stage("5. BOTH wheels backward", "both wheels turn so the car would roll backward",
              lambda: (left.backward(FULL_SPEED), right.backward(FULL_SPEED)), ALL)
        stage(f"6. BOTH wheels slow forward ({SLOW_SPEED:.0%})",
              "both wheels turn forward, clearly slower (not just humming)",
              lambda: (left.forward(SLOW_SPEED), right.forward(SLOW_SPEED)), ALL)
    else:
        print("\nSkipping the both-wheel stages until each wheel works on its own.")

except KeyboardInterrupt:
    print("\nStopping motors.")
finally:
    stop()
    left.close()
    right.close()
    # gpiozero releases the pins as inputs on close, and the driver board's
    # pull-ups would then turn the inputs on. Hold every motor pin low instead.
    pins = ",".join(map(str, LEFT_PINS + RIGHT_PINS))
    subprocess.run(["pinctrl", "set", pins, "op", "dl"], check=False)
    print("Motor pins held LOW (motors off).")
    print("\n===== Summary =====")
    for name, res in results:
        print(f"  {res:8} {name}")
    if not results:
        print("  (no stages run)")
