"""After a drawing the gondola parks beside it, never on top of it."""
from wbot.config import Config
from wbot.parking import _footprint, _overlap, park_rect, park_spot
import numpy as np


def _cfg(**motion):
    c = Config()
    return c.model_copy(update={"motion": c.motion.model_copy(update=motion)})


def _hides(cfg, spot, bounds):
    return _overlap(np.array([spot[0]]), np.array([spot[1]]), _footprint(cfg), bounds)[0] > 0


def test_park_position_kept_when_the_drawing_is_elsewhere():
    cfg = _cfg(park_position=(750.0, 450.0))
    assert park_spot(cfg, (100, 50, 300, 150), (300, 150)) == (750.0, 450.0)


def test_parks_beside_a_drawing_that_covers_the_park_position():
    cfg = _cfg(park_position=(750.0, 450.0), park_max_y_mm=630.0)
    b = (500, 300, 1000, 600)
    spot = park_spot(cfg, b, (1000, 400))
    assert not _hides(cfg, spot, b)
    r = park_rect(cfg)
    assert r[0] <= spot[0] <= r[2] and r[1] <= spot[1] <= 630.0
    assert spot[0] > 1000                                  # closest free side to where the pen stopped


def test_switch_off_uses_the_fixed_position():
    cfg = _cfg(park_position=(750.0, 450.0), park_beside_drawing=False)
    assert park_spot(cfg, (500, 300, 1000, 600), (1000, 400)) == (750.0, 450.0)
