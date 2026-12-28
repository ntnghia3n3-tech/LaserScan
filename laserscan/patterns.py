"""Mau quet: cac phan tu co ban + bo sinh mau + doc file ngoai.

Toa do o day la TOA DO MAU [mm] (goc dat tai mot diem tren mau, vd. goc mau).
Bo lap ke hoach (planner) se cong them vi tri goc mau tren may.

Chi co hai phan tu ban:
  BurnLine : doan thang SONG SONG voi mot truc, laser bat trong doan [a0, a1],
             di tu a0 den a1 (huong theo dau a1 - a0), toc do v.
  Dot      : diem (x, y), laser bat dung yen trong t giay.
Overscan, di chuyen khong ban, chong khe ho... do planner them vao.
"""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Union

EPS = 1e-6


@dataclass
class BurnLine:
    axis: str          # 'X' hoac 'Y': truc chuyen dong khi ban
    other: float       # toa do truc con lai (giu co dinh)
    a0: float          # diem bat dau ban (toa do tren truc chuyen dong)
    a1: float          # diem ket thuc ban
    v: float           # toc do yeu cau [mm/s]
    tag: str = ""      # nhan (vd. "o(2,3) v=1.0 p=0.1") de ghi log
    pitch: float = 0.0 # buoc duong neu thuoc raster (de tinh lieu dien tich), 0 = khong ro

    @property
    def length(self) -> float:
        return abs(self.a1 - self.a0)

    @property
    def direction(self) -> int:
        return 1 if self.a1 >= self.a0 else -1

    def xy0(self):
        return (self.a0, self.other) if self.axis == "X" else (self.other, self.a0)

    def xy1(self):
        return (self.a1, self.other) if self.axis == "X" else (self.other, self.a1)


@dataclass
class Dot:
    x: float
    y: float
    t: float           # thoi gian chieu [s]
    tag: str = ""


Element = Union[BurnLine, Dot]


class PatternError(Exception):
    pass


# ======================================================================
#  Bo sinh mau
# ======================================================================
def raster(x0: float, y0: float, w: float, h: float, pitch: float, v: float,
           scan_axis: str = "X", bidirectional: bool = True, tag: str = "") -> list[BurnLine]:
    """Cac duong song song phu vung tam duong [x0, x0+w] x [y0, y0+h].

    scan_axis: truc ban (duong ban song song truc nay). Buoc duong theo truc kia,
    luon tang dan (mot chieu) de khe ho co khi khong anh huong buoc duong.
    Duong dau tai y0 (hoac x0), duong cuoi tai vi tri lon nhat <= y0+h.
    """
    if pitch <= 0 or v <= 0:
        raise PatternError("pitch va v phai > 0")
    scan_axis = scan_axis.upper()
    if scan_axis == "X":
        s0, s1, c0, span = x0, x0 + w, y0, h
    else:
        s0, s1, c0, span = y0, y0 + h, x0, w
    if s1 - s0 <= EPS:
        raise PatternError("chieu dai duong ban phai > 0")
    n = int(math.floor(span / pitch + 1e-9)) + 1
    lines = []
    for k in range(n):
        c = c0 + k * pitch
        fwd = (k % 2 == 0) or not bidirectional
        a0, a1 = (s0, s1) if fwd else (s1, s0)
        lines.append(BurnLine(scan_axis, c, a0, a1, v, tag or f"raster k={k}", pitch))
    return lines


def single_line(axis: str, other: float, a0: float, a1: float, v: float) -> list[BurnLine]:
    return [BurnLine(axis.upper(), other, a0, a1, v, "line")]


def test_matrix(x0: float, y0: float, cell_w: float, cell_h: float, gap: float,
                speeds: list[float], pitches: list[float], scan_axis: str = "X",
                bidirectional: bool = True) -> list[BurnLine]:
    """Ma tran thu nghiem: cot = toc do, hang = buoc duong.
    O (i, j): toc do speeds[i], buoc pitches[j]. Moi o la mot raster."""
    out = []
    for j, p in enumerate(pitches):
        for i, v in enumerate(speeds):
            cx = x0 + i * (cell_w + gap)
            cy = y0 + j * (cell_h + gap)
            out += raster(cx, cy, cell_w, cell_h, p, v, scan_axis, bidirectional,
                          tag=f"o({i},{j}) v={v:g} p={p:g}")
    return out


def bidi_test(x0: float, y0: float, length: float, pitch: float, n_lines: int,
              speeds: list[float], gap: float = 1.0, scan_axis: str = "X") -> list[BurnLine]:
    """Mau hieu chuan di-ve: moi toc do mot nhom n_lines duong ban hai chieu xen ke.
    Do do dich d cua duong VE so voi duong DI (theo chieu duong truc ban) cho tung nhom."""
    n = max(2, int(n_lines) // 2 * 2)
    out = []
    for g, v in enumerate(speeds):
        c0 = (y0 if scan_axis.upper() == "X" else x0) + g * ((n - 1) * pitch + gap)
        if scan_axis.upper() == "X":
            out += raster(x0, c0, length, (n - 1) * pitch, pitch, v, "X", True, tag=f"bidi v={v:g}")
        else:
            out += raster(c0, y0, (n - 1) * pitch, length, pitch, v, "Y", True, tag=f"bidi v={v:g}")
    return out


def dot_array(x0: float, y0: float, nx: int, ny: int, dx: float, dy: float,
              t: float | list[float]) -> list[Dot]:
    """Mang diem nx x ny. t la so (moi diem nhu nhau) hoac danh sach theo cot."""
    out = []
    for j in range(ny):
        cols = range(nx) if j % 2 == 0 else range(nx - 1, -1, -1)   # zigzag cho nhanh
        for i in cols:
            ti = t[i] if isinstance(t, (list, tuple)) else t
            out.append(Dot(x0 + i * dx, y0 + j * dy, ti, f"dot({i},{j}) t={ti:g}"))
    return out


# ======================================================================
#  Doc file ngoai
# ======================================================================
def read_csv(path: str | Path) -> list[Element]:
    """Dinh dang CSV (dong bat dau bang # la ghi chu, co the co dong tieu de):
         L, x1, y1, x2, y2, v      -> duong ban (phai song song truc X hoac Y)
         D, x,  y,  t              -> diem chieu t giay
    """
    out: list[Element] = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for ln, row in enumerate(csv.reader(f), 1):
            row = [c.strip() for c in row]
            if not row or not row[0] or row[0].startswith("#"):
                continue
            kind = row[0].upper()
            try:
                if kind == "L":
                    x1, y1, x2, y2, v = map(float, row[1:6])
                    out.append(_line_from_points(x1, y1, x2, y2, v, f"csv:{ln}"))
                elif kind == "D":
                    x, y, t = map(float, row[1:4])
                    out.append(Dot(x, y, t, f"csv:{ln}"))
                elif kind in ("TYPE", "KIND"):
                    continue                      # dong tieu de
                else:
                    raise PatternError(f"loai '{row[0]}' khong biet")
            except (ValueError, IndexError) as e:
                raise PatternError(f"{path}: dong {ln}: {e}") from None
            except PatternError as e:
                raise PatternError(f"{path}: dong {ln}: {e}") from None
    return out


def _line_from_points(x1, y1, x2, y2, v, tag) -> BurnLine:
    dx, dy = x2 - x1, y2 - y1
    if abs(dy) < EPS and abs(dx) > EPS:
        return BurnLine("X", y1, x1, x2, v, tag)
    if abs(dx) < EPS and abs(dy) > EPS:
        return BurnLine("Y", x1, y1, y2, v, tag)
    if abs(dx) < EPS and abs(dy) < EPS:
        raise PatternError("doan thang dai bang 0")
    raise PatternError("doan cheo: hien chi ho tro doan song song truc X hoac Y")


_GWORD = re.compile(r"([A-Z])\s*([-+]?\d*\.?\d+)")


def read_gcode(path: str | Path, default_feed_mm_min: float = 60.0) -> list[Element]:
    """Doc tap con G-code:
       G0  X Y        di chuyen khong ban (bo qua trong mau; planner tu sinh duong di)
       G1  X Y F      neu laser dang bat (M3/M4): duong ban; neu tat: di chuyen khong ban
       G4  P(ms)|S(s) dung; neu laser bat -> diem chieu
       M3/M4 [S]      bat laser (S bi bo qua: cong suat dat bang num)
       M5             tat laser
       G90/G91        toa do tuyet doi/tuong doi;  G21 mm (G20 inch -> bao loi)
       F tinh bang mm/phut nhu G-code chuan.
    """
    out: list[Element] = []
    x = y = 0.0
    feed = default_feed_mm_min
    laser = False
    absolute = True
    motion_mode = 0                       # G0/G1 la lenh modal
    for ln, raw in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = re.sub(r"\(.*?\)", "", raw.split(";")[0]).strip().upper()
        if not line:
            continue
        words = _GWORD.findall(line)
        if not words:
            continue
        codes = [(w, float(n)) for w, n in words]
        g = [n for w, n in codes if w == "G"]
        m = [n for w, n in codes if w == "M"]
        val = {w: n for w, n in codes if w not in "GM"}
        if "F" in val:
            feed = val["F"]
        for mm in m:
            if mm in (3, 4):
                laser = True
            elif mm == 5:
                laser = False
            elif mm in (2, 30):
                laser = False
        if 20 in g:
            raise PatternError(f"dong {ln}: G20 (inch) khong ho tro")
        if 90 in g:
            absolute = True
        if 91 in g:
            absolute = False
        if 4 in g:
            t = val.get("P", 0.0) / 1000.0 if "P" in val else val.get("S", 0.0)
            if laser and t > 0:
                out.append(Dot(x, y, t, f"gcode:{ln}"))
            continue
        motion = [n for n in g if n in (0, 1)]
        if motion:
            motion_mode = int(motion[-1])
        if "X" in val or "Y" in val:
            nx = val.get("X", 0.0 if not absolute else x)
            ny = val.get("Y", 0.0 if not absolute else y)
            if not absolute:
                nx, ny = x + val.get("X", 0.0), y + val.get("Y", 0.0)
            is_g1 = motion_mode == 1
            if is_g1 and laser:
                try:
                    out.append(_line_from_points(x, y, nx, ny, feed / 60.0, f"gcode:{ln}"))
                except PatternError as e:
                    raise PatternError(f"dong {ln}: {e}") from None
            x, y = nx, ny
    return out


def bounds(elements: list[Element]):
    xs, ys = [], []
    for e in elements:
        if isinstance(e, BurnLine):
            for p in (e.xy0(), e.xy1()):
                xs.append(p[0]); ys.append(p[1])
        else:
            xs.append(e.x); ys.append(e.y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def to_dicts(elements: list[Element]) -> list[dict]:
    return [{"type": type(e).__name__, **asdict(e)} for e in elements]
