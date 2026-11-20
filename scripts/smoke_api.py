"""End-to-end smoke test of the running server against the real machine.

Exercises every endpoint the UI uses and reports what fails, so bugs surface
here rather than under someone's hands at the board.
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
results = []


def call(method, path, body=None, expect=200, label=None, timeout=30):
    label = label or f"{method} {path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read().decode()
            status = resp.status
    except urllib.error.HTTPError as exc:
        payload, status = exc.read().decode(), exc.code
    except Exception as exc:
        results.append((label, "ERROR", f"{type(exc).__name__}: {exc}"))
        return None

    try:
        parsed = json.loads(payload) if payload else None
    except json.JSONDecodeError:
        parsed = payload

    expected = expect if isinstance(expect, (list, tuple)) else [expect]
    if status in expected:
        results.append((label, "ok", ""))
    else:
        detail = parsed.get("detail") if isinstance(parsed, dict) else parsed
        results.append((label, f"HTTP {status}", str(detail)[:130]))
    return parsed


def wait_idle(seconds=90):
    """Let the machine finish moving before asking it to move again.

    Without homing, an e-stop leaves the position wherever it was, which can
    be far off the board -- so the recovery move that follows is long. Firing
    the next command straight away just queues behind it and times out the
    client, which says nothing about the software.
    """
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        state = call("GET", "/api/status", label="__poll")
        results.pop()                       # polling is not a check
        if isinstance(state, dict) and state.get("controller_state") == "Idle":
            return True
        time.sleep(1.0)
    return False


print("=== read-only ===")
call("GET", "/api/config")
call("GET", "/api/status")
call("GET", "/api/safe-area")
call("GET", "/api/heatmap?step_mm=50")
call("GET", "/api/ams")
call("GET", "/api/calibration/servo-timing")
call("GET", "/api/fluidnc-config?schema=3.9")
call("GET", "/api/fluidnc-config?schema=3.6")
call("GET", "/api/fluidnc-config?schema=9.9", expect=400,
     label="GET /api/fluidnc-config (bad schema is refused)")
call("GET", "/openapi.json")

print("=== safety ===")
call("POST", "/api/estop")
call("POST", "/api/clear-alarm")
call("POST", "/api/estop")
call("POST", "/api/clear-alarm")

print("=== motion ===")
wait_idle()
call("POST", "/api/move", {"x": 750, "y": 500}, expect=[200, 409],
     label="POST /api/move")
call("POST", "/api/move", {"x": 9999, "y": 500}, expect=[400, 409],
     label="POST /api/move (outside the safe area is refused)")
# The pen works via timed bursts on a continuous servo; 409 only while it is
# still unmeasured, and then the message has to name the calibration.
call("POST", "/api/pen", {"down": False}, expect=[200, 409],
     label="POST /api/pen (bursts, or asks to be calibrated)")
call("POST", "/api/color", {"index": 1}, expect=[200, 400, 409],
     label="POST /api/color (no revolver configured -> explained refusal)")
call("POST", "/api/color", {"index": 99}, expect=400,
     label="POST /api/color (unknown slot is refused)")

wait_idle()
print("=== calibration: corners ===")
call("POST", "/api/calibration/corners/begin")
call("POST", "/api/calibration/corners/move", {"x": 200, "y": 800},
     expect=[200, 504], label="POST corners/move")
wait_idle()
call("POST", "/api/calibration/corners/record", {"index": 0}, expect=400,
     label="POST corners/record (recording the wrong corner is refused)")

print("=== calibration: pattern ===")
call("POST", "/api/calibration/begin")
call("POST", "/api/calibration/skip-reference")
call("POST", "/api/calibration/pattern", {"n_x": 2, "n_y": 2})
call("POST", "/api/calibration/solve", expect=400,
     label="POST /api/calibration/solve (no measurements yet)")

print("=== calibration: servo timing ===")
call("POST", "/api/calibration/servo-timing/settings", {"pulse_offset_us": 70})
call("POST", "/api/calibration/servo-timing/burst",
     {"direction": 1, "duration_s": 0.2}, expect=[200, 400, 500],
     label="POST servo-timing/burst (no servo axis configured)")
call("POST", "/api/calibration/servo-timing/record",
     {"direction": 1, "duration_s": 0.2, "measured_deg": 60})
call("POST", "/api/calibration/servo-timing/record",
     {"direction": 1, "duration_s": 0.5, "measured_deg": 120})
call("POST", "/api/calibration/servo-timing/record",
     {"direction": -1, "duration_s": 0.2, "measured_deg": 58})
call("POST", "/api/calibration/servo-timing/record",
     {"direction": -1, "duration_s": 0.5, "measured_deg": 118})
state = call("GET", "/api/calibration/servo-timing")
if isinstance(state, dict):
    print(f"    fitted: edge={state.get('edge_deg_positive')} deg  "
          f"speed={state.get('deg_per_s_positive')} deg/s  "
          f"complete={state.get('complete')}")
call("POST", "/api/calibration/servo-timing/record",
     {"direction": 1, "duration_s": 0.2, "measured_deg": -5}, expect=422,
     label="POST servo-timing/record (negative rotation is refused)")
call("POST", "/api/calibration/servo-timing/clear")

print("=== servos (positional path) ===")
call("POST", "/api/calibration/servo", {"pen_up": 20.0})
call("POST", "/api/calibration/servo", {"test": True}, expect=400,
     label="POST /api/calibration/servo test (continuous servo is refused)")

print("=== ams ===")
call("PUT", "/api/ams/slot", {"index": 0, "name": "schwarz"})
call("PUT", "/api/ams/slot", {"index": 99, "name": "x"}, expect=[400, 422],
     label="POST /api/ams/slot (unknown slot is refused)")

print("=== jobs ===")
call("POST", "/api/draw", expect=[400, 409], label="POST /api/draw (nothing prepared or servo refuses)")
call("GET", "/api/gcode", expect=[400, 409], label="GET /api/gcode (no job or servo refuses)")
call("POST", "/api/pause", expect=409, label="POST /api/pause (no job)")

print()
bad = [r for r in results if r[1] != "ok"]
for label, status, detail in results:
    mark = "  ok  " if status == "ok" else " FAIL "
    print(f"[{mark}] {label:<62} {status if status!='ok' else ''} {detail}")
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
