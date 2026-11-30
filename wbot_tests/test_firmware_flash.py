"""WiFi upload of config.yaml (HTTP, like the FluidNC WebUI) against a tiny fake web server."""
from __future__ import annotations

import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from wbot.config import deep_update, load_config
from wbot.fluidnc.link import LinkError
from wbot.firmware_flash import flash_config_http
from wbot.kinematics import Mapping


class _Board(BaseHTTPRequestHandler):
    files: dict[str, bytes] = {"/config.yaml": b"old: 1\n"}
    commands: list[str] = []
    corrupt = False

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/command"):
            self.commands.append(self.path)
            return self._ok(b"ok")
        data = self.files.get(self.path)
        self._ok(data) if data is not None else self.send_error(404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        m = re.search(rb'name="myfile\[\]"; filename="([^"]+)"\r\nContent-Type: [^\r\n]+\r\n\r\n(.*)\r\n--', body, re.S)
        assert m and b'name="path"\r\n\r\n/\r\n' in body
        self.files[m.group(1).decode()] = b"broken" if self.corrupt else m.group(2)
        self._ok(b"{}")

    def _ok(self, data: bytes):
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture()
def board():
    _Board.files = {"/config.yaml": b"old: 1\n"}
    _Board.commands, _Board.corrupt = [], False
    srv = HTTPServer(("127.0.0.1", 0), _Board)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_upload_backs_up_checks_and_restarts(board, tmp_path):
    flash_config_http(board, "axes:\n  x: 1\n", backup_to=tmp_path / "old.yaml")
    assert (tmp_path / "old.yaml").read_bytes() == b"old: 1\n"
    assert _Board.files["/config.yaml"] == b"axes:\n  x: 1\n"
    assert any("%24Bye" in c for c in _Board.commands)


def test_upload_that_does_not_read_back_is_not_restarted(board):
    _Board.corrupt = True
    with pytest.raises(LinkError):
        flash_config_http(board, "axes:\n  x: 1\n")
    assert not _Board.commands


def test_rebasing_the_boot_position_makes_all_points_reachable():
    cfg = load_config()
    here = deep_update(cfg, {"geometry": {"anchor_left": [157.2, 1067.0], "anchor_right": [1370.0, 1063.2]},
                             "firmware": {"anchor_left": [47.0, 1046.0], "anchor_right": [1453.0, 1046.0],
                                          "boot_physical": [0.0, 0.0]}})
    assert Mapping.from_config(here, (889, 578), (0.0, 0.0)).unreachable_points(here.safe_rect())
    new = deep_update(here, {"firmware": {"boot_physical": [889.0, 578.0], "anchor_left": None, "anchor_right": None}})
    assert not Mapping.from_config(new, (889, 578), (0.0, 0.0)).unreachable_points(new.safe_rect())


def test_curve_feeds_slow_down_only_in_tight_curves():
    import numpy as np
    from wbot.planner import curve_feeds
    t = np.linspace(0, 2 * np.pi, 73)
    small = np.column_stack([5 * np.cos(t), 5 * np.sin(t)])          # r = 5 mm (an eye)
    big = np.column_stack([200 * np.cos(t), 200 * np.sin(t)])        # r = 200 mm
    line = np.column_stack([np.linspace(0, 100, 20), np.zeros(20)])
    fs, fb, fl = (curve_feeds(p, 1500, 40.0, 300) for p in (small, big, line))
    assert 600 <= fs.max() <= 800 and fs.min() >= 300                # sqrt(40*5) mm/s = 849 mm/min, rounded down
    assert fb.min() == 1500 and fl.min() == 1500
    assert curve_feeds(small, 1500, 0.0, 300).min() == 1500           # 0 switches the easing off
