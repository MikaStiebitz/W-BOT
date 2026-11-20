"""Bench test for the X motor: does it turn, and by how much.

The controller reports $100=100 steps/mm, so at 1/16 microstepping one motor
revolution (3200 steps) is exactly 32 mm of commanded X. Jog moves are used
rather than G1 so no modal state is touched and no unlock is needed.

Nothing here depends on the plotter kinematics -- the stock firmware is plain
Cartesian, so X drives the X motor and nothing else.
"""
import sys, time, serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
REVS = int(sys.argv[2]) if len(sys.argv) > 2 else 4
MM_PER_REV = 32.0
FEED = 300.0

ser = serial.Serial(PORT, 115200, timeout=0.2, dsrdtr=False, rtscts=False)
time.sleep(2.5)                       # port open resets the ESP32
ser.reset_input_buffer()


def status(timeout=2.0):
    """One status report, without disturbing the queue."""
    ser.write(b"?")
    end = time.time() + timeout
    while time.time() < end:
        line = ser.readline().decode("utf-8", "replace").strip()
        if line.startswith("<") and line.endswith(">"):
            return line
    return "<no answer>"


def send(cmd, timeout=5.0):
    ser.write((cmd + "\n").encode())
    ser.flush()
    end = time.time() + timeout
    while time.time() < end:
        line = ser.readline().decode("utf-8", "replace").strip()
        if line == "ok":
            return "ok"
        if line.startswith("error") or line.startswith("ALARM"):
            return line
    return "<timeout>"


def wait_idle(timeout=60.0):
    """Poll until the planner has drained. Returns the final report."""
    end = time.time() + timeout
    last = ""
    while time.time() < end:
        last = status()
        if last.startswith("<Idle"):
            return last
        time.sleep(0.25)
    return last + "  (never went Idle)"


print("before      :", status())

print("\n=== nudge: 5 mm forward, slowly =========================")
print("  jog ->", send(f"$J=G91 X5 F{FEED}"))
print("  after:", wait_idle())

print("\n=== nudge: 5 mm back ====================================")
print("  jog ->", send(f"$J=G91 X-5 F{FEED}"))
print("  after:", wait_idle())

print(f"\n=== {REVS} full revolutions, forward then back ============")
print(f"    {MM_PER_REV:.0f} mm per move = 3200 steps = 1 rev at 1/16")
for i in range(1, REVS + 1):
    print(f"  rev {i} forward ->", send(f"$J=G91 X{MM_PER_REV} F{FEED}"))
    print(f"          {wait_idle()}")
    print(f"  rev {i} back    ->", send(f"$J=G91 X-{MM_PER_REV} F{FEED}"))
    print(f"          {wait_idle()}")

print("\nfinal       :", status())
print("(X should be back at its starting position)")
ser.close()
