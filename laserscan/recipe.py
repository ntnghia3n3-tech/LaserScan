"""Cong thuc (recipe): mau quet + tham so laser + thong tin mau. Luu/nap JSON."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict, fields
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import patterns as P

# Tham so mac dinh cho tung loai mau (toa do mau, mm, mm/s, s)
PATTERN_DEFAULTS = {
    "raster": dict(x0=0.0, y0=0.0, w=5.0, h=5.0, pitch=0.1, v=1.0, scan_axis="X", bidirectional=True),
    "line":   dict(axis="X", other=0.0, a0=0.0, a1=10.0, v=1.0),
    "matrix": dict(x0=0.0, y0=0.0, cell_w=3.0, cell_h=3.0, gap=1.0,
                   speeds=[0.5, 1.0, 2.0, 4.0], pitches=[0.05, 0.1, 0.2],
                   scan_axis="X", bidirectional=True),
    "dots":   dict(x0=0.0, y0=0.0, nx=5, ny=5, dx=1.0, dy=1.0, t=0.5),
    "bidi_test": dict(x0=0.0, y0=0.0, length=3.0, pitch=0.3, n_lines=6, speeds=[1.0, 4.0],
                      gap=1.0, scan_axis="X"),
    "file":   dict(path="", default_feed_mm_min=60.0),
}


@dataclass
class Recipe:
    name: str = "recipe"
    pattern_type: str = "raster"
    pattern: dict = field(default_factory=lambda: dict(PATTERN_DEFAULTS["raster"]))
    # Vi tri goc mau tren may [mm, toa do tu goc co khi]
    origin_x_mm: float = 10.0
    origin_y_mm: float = 10.0
    overscan_mm: Optional[float] = None       # None = lay tu config
    # Laser
    laser_current_A: float = 0.0              # dong nuoi doc tren bo nguon
    power_override_W: Optional[float] = None  # neu da do truc tiep cong suat tren mau
    w_eff_mm: float = 0.2                     # be rong hieu dung vung ket tinh (do tu duong thu)
    # Mau
    sample_id: str = ""
    notes: str = ""
    saved_at: str = ""

    def build_elements(self) -> list:
        t, p = self.pattern_type, self.pattern
        if t == "raster":
            return P.raster(p["x0"], p["y0"], p["w"], p["h"], p["pitch"], p["v"],
                            p.get("scan_axis", "X"), p.get("bidirectional", True))
        if t == "line":
            return P.single_line(p["axis"], p["other"], p["a0"], p["a1"], p["v"])
        if t == "matrix":
            return P.test_matrix(p["x0"], p["y0"], p["cell_w"], p["cell_h"], p["gap"],
                                 list(p["speeds"]), list(p["pitches"]),
                                 p.get("scan_axis", "X"), p.get("bidirectional", True))
        if t == "dots":
            return P.dot_array(p["x0"], p["y0"], int(p["nx"]), int(p["ny"]), p["dx"], p["dy"], p["t"])
        if t == "bidi_test":
            return P.bidi_test(p["x0"], p["y0"], p["length"], p["pitch"], int(p["n_lines"]),
                               list(p["speeds"]), p.get("gap", 1.0), p.get("scan_axis", "X"))
        if t == "file":
            path = Path(p["path"])
            if path.suffix.lower() == ".csv":
                return P.read_csv(path)
            return P.read_gcode(path, p.get("default_feed_mm_min", 60.0))
        raise P.PatternError(f"loai mau '{t}' khong biet")

    def save(self, path: str | Path) -> None:
        self.saved_at = datetime.now().isoformat(timespec="seconds")
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Recipe":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})
