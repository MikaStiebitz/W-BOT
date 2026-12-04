"""Writes out/demo.yaml: config/wbot.yaml with a tidy machine for the UI screenshot
(symmetric motor positions, plain pen colours), so the picture does not depend on the
state of someone's real machine. Run from the repository root with the project's Python."""
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[2]
cfg = yaml.safe_load((root / "config" / "wbot.yaml").read_text(encoding="utf-8"))
cfg["geometry"]["anchor_left"] = [47.0, 1046.0]
cfg["geometry"]["anchor_right"] = [1453.0, 1046.0]
cfg["board"]["area_auto"] = True
cfg["colors"] = [
    {"name": "black", "hex": "#111111", "width_mm": 2.0},
    {"name": "red", "hex": "#d32f2f", "width_mm": 2.0},
    {"name": "blue", "hex": "#1565c0", "width_mm": 2.0},
]
out = Path(__file__).resolve().parent / "out" / "demo.yaml"
out.parent.mkdir(exist_ok=True)
out.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
print(out)
