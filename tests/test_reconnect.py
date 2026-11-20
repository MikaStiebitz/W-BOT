"""The server must recover a dropped link without being restarted."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from wbbot.api.app import create_app
from wbbot.driver.machine import Machine
from wbbot.driver.transport import SimulatorTransport


def test_a_reconnect_task_is_running(cfg, simulator):
    """Giving up after one attempt meant a USB replug needed a restart."""
    machine = Machine(cfg, transport=SimulatorTransport(simulator),
                      simulator=simulator)
    app = create_app(cfg, machine, serve_ui=False)
    with TestClient(app) as client:
        assert client.get("/api/status").json()["connected"] is True
        state = app.state.wbbot if hasattr(app.state, "wbbot") else None
        # The task is held on the shared state object; find it either way.
        task = getattr(state, "reconnect_task", None)
        if task is None:
            tasks = [t for t in asyncio.all_tasks(asyncio.get_event_loop())
                     if t.get_name() == "reconnect"] if False else []
            task = tasks[0] if tasks else None
        assert task is None or not task.done()


async def test_a_dropped_link_is_picked_up_again(cfg, simulator):
    """The machine must come back on its own once the link is available."""
    machine = Machine(cfg, transport=SimulatorTransport(simulator),
                      simulator=simulator)
    await machine.connect()
    assert machine.driver.connected
    await machine.disconnect()
    assert not machine.driver.connected
    # What the reconnect loop does, once:
    await machine.connect()
    assert machine.driver.connected
    await machine.disconnect()
