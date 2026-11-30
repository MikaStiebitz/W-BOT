"""CLI: wifi-commands only prints, probe needs exactly one target, sim-server arguments."""
from __future__ import annotations

import pytest

from wbot.cli import main
from wbot.wifi_setup import wifi_commands


def test_wifi_commands_prints_placeholder_never_a_password(capsys):
    assert main(["wifi-commands", "--ssid", "Heimnetz", "--hostname", "wbot"]) == 0
    out = capsys.readouterr().out
    assert "$Sta/SSID=Heimnetz" in out and "$Sta/Password=<YOUR-WIFI-PASSWORD>" in out
    assert "wbot.local" in out and "UNVERIFIED" in out and "NO authentication" in out
    assert "$S" in out and "$Telnet/Enable" in out


@pytest.mark.parametrize("ssid,host", [("", "wbot"), ("a\nb", "wbot"), ("x" * 33, "wbot"),
                                       ("ok", "bad host"), ("ok", "a.b"), ("ok", "-x")])
def test_wifi_commands_rejects_bad_input(ssid, host):
    with pytest.raises(ValueError):
        wifi_commands(ssid, host)


def test_probe_needs_exactly_one_target(capsys):
    assert main(["probe"]) == 2
    assert main(["probe", "--port", "COM9", "--board-host", "x.local"]) == 2
    assert "exactly one of" in capsys.readouterr().err


def test_parse_board_wifi_and_save_last_ip(tmp_path):
    from wbot.wifi_setup import parse_board_wifi, save_last_ip
    ap = parse_board_wifi("[MSG:Mode=AP:SSID=FluidNC:IP=192.168.0.1:MAC=F4-2D]")
    assert ap and not ap.on_network
    sta = parse_board_wifi("[MSG:Mode=STA:SSID=Heim:IP=192.168.178.50:MAC=F4]")
    assert sta and sta.on_network and sta.ip == "192.168.178.50"
    cfg = tmp_path / "w.yaml"
    cfg.write_text("connection:\n  wifi:\n    host: fluidnc.local  # keep\n    port: null\n  other: 1\n", encoding="utf-8")
    assert save_last_ip(cfg, "192.168.178.50") and save_last_ip(cfg, "192.168.178.51")
    t = cfg.read_text(encoding="utf-8")
    assert "last_ip: 192.168.178.51" in t and t.count("last_ip") == 1 and "# keep" in t and "other: 1" in t


def test_enc_escapes_realtime_characters():
    from wbot.wifi_setup import _enc
    assert _enc("FRITZ!Box 6660 Cable DU") == "FRITZ%21Box 6660 Cable DU"
    assert _enc("a?b~c%d") == "a%3Fb%7Ec%25d"


def test_parse_board_wifi_with_status_field():
    from wbot.wifi_setup import parse_board_wifi
    i = parse_board_wifi("[MSG:Mode=STA:SSID=FRITZ!Box 6660 Cable DU:Status=Connected:IP=192.168.178.61:MAC=F4]")
    assert i and i.on_network and i.ip == "192.168.178.61" and i.ssid.startswith("FRITZ!Box")
