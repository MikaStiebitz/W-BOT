"""Every MCP tool must be callable, and none may take the server down.

A tool that raises kills the session for the model driving it, so bad
arguments, refusals and hardware faults all have to come back as data.
"""

from __future__ import annotations

import json

import pytest

from wbbot.driver.machine import Machine
from wbbot.driver.transport import SimulatorTransport
from wbbot.mcp.server import TOOL_SPECS, dispatch
from wbbot.mcp.service import PlotterService


@pytest.fixture
async def service(cfg, simulator):
    machine = Machine(cfg, transport=SimulatorTransport(simulator),
                      simulator=simulator)
    await machine.connect()
    yield PlotterService(machine, default_wait=False)
    await machine.disconnect()


def test_every_spec_has_an_implementation():
    names = [spec[0] for spec in TOOL_SPECS]
    assert len(names) == len(set(names)), "duplicate tool names"
    missing = [n for n in names if not hasattr(PlotterService, n)]
    assert missing == [], f"tools with no implementation: {missing}"


def test_every_spec_declares_its_required_arguments():
    for name, description, properties, required in TOOL_SPECS:
        assert description.strip(), f"{name} has no description"
        unknown = [r for r in required if r not in properties]
        assert unknown == [], f"{name} requires undeclared {unknown}"


@pytest.mark.parametrize("name", sorted({spec[0] for spec in TOOL_SPECS}))
async def test_a_tool_never_raises_and_always_returns_json(service, name):
    """Called with no arguments at all -- the worst case a model can produce."""
    result = await dispatch(service, name, {})
    assert isinstance(result, dict)
    json.dumps(result, default=str)
    if not result.get("ok", True):
        assert str(result.get("error") or "").strip(), (
            f"{name} refused without saying why")


async def test_an_unknown_tool_is_an_answer_not_an_exception(service):
    result = await dispatch(service, "no_such_tool", {})
    assert result["ok"] is False and "unknown tool" in result["error"]
