"""A busy controller must not be mistaken for a disconnected one."""

from __future__ import annotations

from wbbot.driver.transport import SerialTransport


def test_the_write_timeout_outlasts_a_long_move():
    """Writes block while the controller's buffers are full, and they stay
    full for as long as it is busy. A metre-long recovery move on this machine
    takes about twenty seconds at the travel feed; at a two-second timeout that
    congestion was reported as a lost link and the connection was dropped
    mid-job."""
    assert SerialTransport.WRITE_TIMEOUT_S >= 20.0


def test_writes_are_serialised():
    """pyserial's Windows backend reuses one OVERLAPPED structure per port, so
    concurrent writes corrupt each other and come back short -- reported as a
    "Write timeout" that never timed out (DECISIONS D-037)."""
    transport = SerialTransport("COM_TEST")
    assert transport._write_lock is not None
