"""Live correction: the camera re-checks the pen between parts of a job and fixes a wrong reference."""
import math
import time

import numpy as np
from fastapi.testclient import TestClient

from wbot.api.app import create_app
from wbot.camera.tracking import marker_pose, pen_from_marker
from wbot.config import Config
from wbot.drawing import Drawing, Stroke
from wbot.jobs import split_strokes
from wbot.machine import Machine


def test_pen_from_marker_turns_the_offset_with_the_tilt():
    pen = (500.0, 300.0)
    th = math.radians(3.0)
    marker = (pen[0] - math.sin(th) * 90.0, pen[1] + math.cos(th) * 90.0)
    assert math.dist(pen_from_marker(marker, th, (0.0, 90.0)), pen) < 1e-9
    assert math.dist(pen_from_marker(marker, 0.0, (0.0, 90.0)), pen) > 4.0       # ignoring the tilt: ~5 mm off


def test_marker_pose_reads_centre_and_angle():
    a = math.radians(-4.0)
    c, s = math.cos(a), math.sin(a)
    corners = [(100 + c * u - s * v, 200 + s * u + c * v) for u, v in [(-25, 25), (25, 25), (25, -25), (-25, -25)]]
    centre, ang = marker_pose(np.array(corners))
    assert np.allclose(centre, (100, 200)) and abs(ang - a) < 1e-9


def test_split_strokes_keeps_order_and_length():
    d = Drawing([Stroke(np.array([[0, i], [100, i]], float), 0) for i in range(12)], "x")
    parts = split_strokes(d, 250.0)
    assert [len(p.strokes) for p in parts] == [3, 3, 3, 3]
    assert [s.pts[0][1] for p in parts for s in p.strokes] == list(range(12))


def _wait_job(c, timeout=240):
    t_end = time.time() + timeout
    while time.time() < t_end:
        j = c.get("/api/job").json()
        if j and j["state"] in ("done", "error", "cancelled"):
            return j
        time.sleep(0.2)
    raise AssertionError("job did not finish")


def test_live_correction_fixes_a_wrong_reference():
    m = Machine(Config())
    with TestClient(create_app(m, serve_ui=False)) as c:
        try:
            assert c.post("/api/connect", json={"transport": "sim", "sim": {"speed": 200}}).status_code == 200
            assert c.post("/api/reference", json={"x": 0, "y": 0}).status_code == 200
            assert c.post("/api/goto", json={"x": 750, "y": 450}).status_code == 200
            assert c.put("/api/camera", json={"source": {"kind": "sim"}}).status_code == 200
            for _ in range(50):
                if c.get("/api/camera").json()["source"]["size"]:
                    break
                time.sleep(0.1)
            assert c.post("/api/camera/calibrate/markers").status_code == 200
            # Pretend the gondola hangs 9 mm left of and 6 mm below where it really is (a skipped belt).
            x, y = c.get("/api/simulator").json()["physical"]
            assert c.post("/api/reference", json={"x": x - 9.0, "y": y - 6.0}).status_code == 200
            time.sleep(1.0)
            body = {"pattern": {"id": "diagonals", "params": {}}, "correct": True}
            r = c.post("/api/jobs", json=body)
            assert r.status_code == 200, r.text
            job = _wait_job(c)
            assert job["state"] == "done", job
            corr = job["correction"]
            assert corr and corr["applied"] >= 1, corr
            assert corr["last_mm"] > 8.0, corr                 # the camera saw the wrong reference ...
            sim = c.get("/api/simulator").json()
            assert sim["error_mm"] < 2.5, sim["error_mm"]      # ... after the fix: within the camera accuracy, not ~11 mm
        finally:
            m.shutdown()
