import time

import pytest
from fastapi.testclient import TestClient

from wbot.api.app import create_app
from wbot.config import load_config
from wbot.machine import Machine


@pytest.fixture()
def client():
    m = Machine(load_config())
    with TestClient(create_app(m, serve_ui=False)) as c:
        yield c
        m.shutdown()


def _wait_state(c, want, timeout=15):
    t = time.time()
    while time.time() - t < timeout:
        s = c.get("/api/state").json()
        if s["machine"]["state"] in want:
            return s
        time.sleep(0.1)
    raise AssertionError(f"machine never reached {want}: {c.get('/api/state').json()['machine']}")


def _wait_job(c, timeout=60):
    t = time.time()
    while time.time() - t < timeout:
        j = c.get("/api/job").json()
        if j and j["state"] not in ("running", "paused", "planning"):
            return j
        time.sleep(0.1)
    raise AssertionError("job timeout")


def test_emergency_stop_can_be_cleared_without_restarting_the_server(client):
    c = client
    c.post("/api/connect", json={"transport": "sim", "sim": {"speed": 20}})
    c.post("/api/reference", json={"x": 0, "y": 0})
    c.post("/api/jobs", json={"pattern": {"id": "square-frame", "params": {}}})
    time.sleep(0.5)

    s = c.post("/api/estop").json()
    assert s["estopped"] is True
    assert any("EMERGENCY STOP" in w for w in s["warnings"])
    assert _wait_job(c)["state"] == "cancelled"

    s = c.post("/api/estop/clear").json()                      # the missing way out
    assert s["estopped"] is False
    assert not any("EMERGENCY STOP" in w for w in s["warnings"])
    s = _wait_state(c, {"idle"})
    assert s["estopped"] is False

    # the machine works again: a new job runs to the end
    r = c.post("/api/jobs", json={"pattern": {"id": "square-frame", "params": {}}})
    assert r.status_code == 200, r.json()
    assert _wait_job(c)["state"] == "done"


def test_a_second_emergency_stop_after_clearing_triggers_again(client):
    c = client
    c.post("/api/connect", json={"transport": "sim", "sim": {"speed": 20}})
    c.post("/api/reference", json={"x": 0, "y": 0})
    assert c.post("/api/estop").json()["estopped"] is True
    assert c.post("/api/estop/clear").json()["estopped"] is False
    assert c.post("/api/estop").json()["estopped"] is True      # re-triggering works
    assert c.post("/api/estop/clear").json()["estopped"] is False


def test_clearing_without_a_connection_just_forgets_the_stop(client):
    c = client
    assert c.post("/api/estop").json()["estopped"] is True
    s = c.post("/api/estop/clear").json()
    assert s["estopped"] is False and not s["warnings"]
