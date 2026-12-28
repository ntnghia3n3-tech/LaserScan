"""Cau hinh he thong: luu/nap toan bo tham so quan trong ra file JSON.

Cac nhom tham so:
  - AxisConfig    : co khi cua tung truc + hieu chuan toc do
  - MocConfig     : cong COM bo dieu khien MOC-01
  - LaserConfig   : cong COM Arduino, watchdog, bang dong nuoi -> cong suat
  - TimingConfig  : do tre va cac thong so dong bo thoi gian
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict, fields
from datetime import datetime
from pathlib import Path
from typing import Optional

# He so trong cong thuc cua hang:  f_xung = (S+1) * 22000/720  [Hz]
NOMINAL_HZ_PER_CODE = 22000.0 / 720.0


@dataclass
class AxisConfig:
    name: str = "X"                 # 'X' hoac 'Y' (ten truc trong lenh MOC)
    lead_mm: float = 1.0            # buoc vit me
    step_angle_deg: float = 1.8     # goc buoc dong co
    microstep: int = 2              # phai trung voi DIP o mat sau controller
    travel_mm: float = 50.0
    soft_min_mm: float = 0.0        # gioi han mem (theo toa do may, tu goc co khi)
    soft_max_mm: float = 50.0
    # Hieu chuan toc do: f_xung = hz_per_code * (S + 1)
    hz_per_code: float = NOMINAL_HZ_PER_CODE
    hz_per_code_calibrated: bool = False
    max_speed_code: int = 150       # hang khuyen S <= 150
    backlash_mm: float = 0.0        # khe ho tong, do bang mau di-ve; planner bu bang tre (b/2)/v

    # ---- dai luong suy ra ----
    @property
    def steps_per_rev(self) -> float:
        return 360.0 / self.step_angle_deg

    @property
    def mm_per_step(self) -> float:
        """Pulse equivalent (do phan giai)."""
        return self.lead_mm / (self.steps_per_rev * self.microstep)

    def mm_to_steps(self, mm: float) -> int:
        return int(round(mm / self.mm_per_step))

    def steps_to_mm(self, steps: int) -> float:
        return steps * self.mm_per_step

    def speed_of_code(self, code: int) -> float:
        """Toc do thuc [mm/s] ung voi ma toc do S."""
        return self.hz_per_code * (code + 1) * self.mm_per_step

    def code_for_speed(self, v_mm_s: float) -> int:
        """Ma toc do S gan nhat voi v yeu cau (gioi han 0..max_speed_code)."""
        s = round(v_mm_s / (self.hz_per_code * self.mm_per_step)) - 1
        return int(min(max(s, 0), self.max_speed_code))

    def speed_step(self) -> float:
        """Buoc nhay toc do giua hai ma lien tiep [mm/s]."""
        return self.hz_per_code * self.mm_per_step


@dataclass
class MocConfig:
    port: str = ""                  # rong = tu do
    baud: int = 9600
    reply_timeout_s: float = 1.0    # cho phan hoi lenh khong chuyen dong
    move_timeout_margin_s: float = 3.0   # cong them vao thoi gian chuyen dong du kien
    home_timeout_s: float = 120.0


@dataclass
class LaserConfig:
    port: str = ""                  # rong = tu do
    baud: int = 115200
    watchdog_ms: int = 2000
    ping_interval_s: float = 0.3
    # Bang chuyen doi dong nuoi [A] -> cong suat [W], do bang may do cong suat
    current_power_table: list = field(default_factory=lambda: [[0.0, 0.0]])
    table_date: str = ""
    table_note: str = ""

    def power_of_current(self, i_a: float) -> Optional[float]:
        """Noi suy tuyen tinh. Tra None neu ngoai bang hoac bang chua co du lieu."""
        t = sorted((float(a), float(b)) for a, b in self.current_power_table)
        if len(t) < 2 or i_a < t[0][0] or i_a > t[-1][0]:
            return None
        for (i0, p0), (i1, p1) in zip(t, t[1:]):
            if i0 <= i_a <= i1:
                return p0 if i1 == i0 else p0 + (p1 - p0) * (i_a - i0) / (i1 - i0)
        return None


@dataclass
class TimingConfig:
    # Thoi gian tu luc PC gui xong CR lenh di chuyen den luc ban bat dau chay [s]
    start_latency_s: float = 0.010
    start_latency_calibrated: bool = False
    # Do tre bat/tat laser tu PC (USB + Arduino), do bang cong cu chan doan [s]
    laser_cmd_latency_s: float = 0.002
    # Overscan mac dinh moi dau duong [mm]
    overscan_mm: float = 0.5
    # Hieu chinh bu tre (do tu mau ban di-ve) [s], cong vao thoi diem bat laser
    laser_on_correction_s: float = 0.0
    # Chi phi moi lenh di chuyen (lenh V + lenh dich + phan hoi o 9600 baud) [s], de uoc tinh thoi gian
    cmd_overhead_s: float = 0.05
    # Toc do di chuyen khong ban [mm/s]
    travel_speed_mm_s: float = 5.0
    # Khu khe ho: truoc moi duong ban/diem, tiep can tu cung mot huong mot doan [mm] (0 = tat)
    takeup_mm: float = 0.05
    # Tre tong CR -> OK do khi hieu chuan toc do [s] (chi de tham khao)
    total_latency_s: float = 0.0


@dataclass
class AppConfig:
    x: AxisConfig = field(default_factory=lambda: AxisConfig(name="X"))
    y: AxisConfig = field(default_factory=lambda: AxisConfig(name="Y"))
    moc: MocConfig = field(default_factory=MocConfig)
    laser: LaserConfig = field(default_factory=LaserConfig)
    timing: TimingConfig = field(default_factory=TimingConfig)
    ui_language: str = "vi"         # "vi" | "en"
    saved_at: str = ""
    version: int = 1

    def axis(self, name: str) -> AxisConfig:
        return {"X": self.x, "Y": self.y}[name.upper()]

    # ---------- luu / nap ----------
    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: str | Path) -> None:
        self.saved_at = datetime.now().isoformat(timespec="seconds")
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)          # ghi nguyen tu: khong hong file neu mat dien giua chung

    @classmethod
    def load(cls, path: str | Path) -> "AppConfig":
        p = Path(path)
        if not p.exists():
            return cls()
        d = json.loads(p.read_text(encoding="utf-8"))
        return cls.from_dict(d)

    @classmethod
    def from_dict(cls, d: dict) -> "AppConfig":
        def build(dc, data):
            if not isinstance(data, dict):
                return dc()
            names = {f.name for f in fields(dc)}
            return dc(**{k: v for k, v in data.items() if k in names})  # bo qua khoa la
        cfg = cls(
            x=build(AxisConfig, d.get("x")),
            y=build(AxisConfig, d.get("y")),
            moc=build(MocConfig, d.get("moc")),
            laser=build(LaserConfig, d.get("laser")),
            timing=build(TimingConfig, d.get("timing")),
        )
        cfg.ui_language = d.get("ui_language", "vi")
        cfg.saved_at = d.get("saved_at", "")
        cfg.version = d.get("version", 1)
        return cfg


if __name__ == "__main__":
    c = AppConfig()
    ax = c.x
    print(f"mm/step = {ax.mm_per_step*1000:.3f} um, buoc toc do = {ax.speed_step():.4f} mm/s")
    for v in (0.5, 1, 2, 5):
        s = ax.code_for_speed(v)
        print(f"v yeu cau {v} mm/s -> S={s}, v thuc {ax.speed_of_code(s):.4f} mm/s")
