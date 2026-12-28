"""Lap ke hoach chuyen dong: bien danh sach BurnLine/Dot (toa do mau) thanh
chuoi buoc chay duoc tren MOC-01 (moi buoc mot truc), kem thoi diem bat/tat laser.

Quy uoc vat ly:
  - Overscan: duong ban duoc keo dai them `os` o moi dau. Laser chi bat trong doan
    giua, noi ban (gan nhu) da chay deu. Thoi diem bat laser tinh tu luc gui xong CR:
        t_on  = t_start_latency + os / v_thuc + t_correction
        t_off = t_on + L / v_thuc
  - v_thuc la toc do sau luong tu hoa: v = hz_per_code * (S+1) * mm_per_step.
  - Khu khe ho: buoc cuoi tiep can moi vi tri luon di cung chieu voi chuyen dong ke tiep
    (truc ban) hoac luon theo chieu duong (truc con lai), them doan `takeup_mm`.
  - Bu khe ho tong b: t_on (va t_off) cong them (b/2)/v cho ca hai chieu.
  - Lieu:
        E_lin  = P / v              [J/mm]   nang luong tren mot don vi chieu dai duong
        D_area = P / (v * p)        [J/cm^2] nang luong trung binh tren dien tich raster
                                             (dung, khong phu thuoc phan bo cuong do chum)
        tau    = w_eff / v          [s]      thoi gian mot diem nam trong vet
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Union

from .config import AppConfig
from .patterns import BurnLine, Dot, Element
from .i18n import tr


@dataclass
class MoveStep:
    axis: str
    target_mm: float          # toa do may
    steps: int                # so buoc tuong doi (co dau)
    code: int                 # ma toc do S
    purpose: str = "travel"   # travel | takeup


@dataclass
class BurnStep:
    axis: str
    start_mm: float           # toa do may, da gom overscan
    end_mm: float
    steps: int
    code: int
    v_actual: float
    v_request: float
    laser_delay_s: float      # tu luc gui xong CR den luc bat laser
    laser_dur_s: float
    other_axis_mm: float      # toa do may cua truc con lai
    laser_from_mm: float      # cua so laser (toa do may) - de ve va ghi log
    laser_to_mm: float
    index: int = 0
    tag: str = ""
    pitch: float = 0.0


@dataclass
class DwellStep:
    x_mm: float
    y_mm: float
    t_s: float
    index: int = 0
    tag: str = ""


Step = Union[MoveStep, BurnStep, DwellStep]


@dataclass
class Plan:
    steps: list = field(default_factory=list)
    est_time_s: float = 0.0
    burn_time_s: float = 0.0
    n_burn: int = 0
    n_dots: int = 0
    machine_bounds: Optional[tuple] = None    # (xmin, ymin, xmax, ymax) gom ca overscan
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    speed_table: dict = field(default_factory=dict)   # v_yeu_cau -> (S, v_thuc)

    @property
    def ok(self) -> bool:
        return not self.errors


class Planner:
    def __init__(self, cfg: AppConfig):
        self.cfg = cfg

    def plan(self, elements: list[Element], origin_x: float, origin_y: float,
             overscan_mm: Optional[float] = None,
             start_pos: Optional[tuple] = None) -> Plan:
        cfg, tm = self.cfg, self.cfg.timing
        os_ = tm.overscan_mm if overscan_mm is None else overscan_mm
        plan = Plan()
        # vi tri hien tai (toa do may) va chieu chuyen dong cuoi cung cua moi truc
        sp = start_pos or (0.0, 0.0)            # vi tri may hien tai (executor doc tu MOC)
        pos = {"X": float(sp[0]), "Y": float(sp[1])}
        last_dir = {"X": 0, "Y": 0}
        xs, ys = [], []

        def add_move(axis: str, target: float, v: float, purpose="travel"):
            ax = cfg.axis(axis)
            steps = ax.mm_to_steps(target) - ax.mm_to_steps(pos[axis])
            if steps == 0:
                return
            code = ax.code_for_speed(v)
            plan.steps.append(MoveStep(axis, target, steps, code, purpose))
            plan.est_time_s += tm.cmd_overhead_s + abs(steps) / (ax.hz_per_code * (code + 1))
            last_dir[axis] = 1 if steps > 0 else -1
            pos[axis] = target
            (xs if axis == "X" else ys).append(target)

        def approach(axis: str, target: float, final_dir: int):
            """Den target sao cho chuyen dong cuoi cung co chieu final_dir (khu khe ho)."""
            vt = tm.travel_speed_mm_s
            delta = target - pos[axis]
            if abs(delta) < 1e-9 and (last_dir[axis] == final_dir or tm.takeup_mm <= 0):
                return
            if tm.takeup_mm > 0 and delta * final_dir <= 0:
                add_move(axis, target - final_dir * tm.takeup_mm, vt, "takeup")
            add_move(axis, target, vt)

        idx = 0
        for e in elements:
            idx += 1
            if isinstance(e, BurnLine):
                sa = e.axis
                oa = "Y" if sa == "X" else "X"
                o_sa = origin_x if sa == "X" else origin_y
                o_oa = origin_y if sa == "X" else origin_x
                ax = cfg.axis(sa)
                d = e.direction
                lf, lt = o_sa + e.a0, o_sa + e.a1           # cua so laser (may)
                start, end = lf - d * os_, lt + d * os_
                other = o_oa + e.other

                approach(oa, other, +1)                     # truc kia: luon tiep can chieu duong
                approach(sa, start, d)                      # truc ban: tiep can cung chieu ban

                code = ax.code_for_speed(e.v)
                v_act = ax.speed_of_code(code)
                first = e.v not in plan.speed_table      # chi bao loi/canh bao mot lan cho moi toc do
                if first and abs(v_act - e.v) / e.v > 0.05:
                    plan.warnings.append(tr("pl_speed_dev_fmt", i=idx, tag=e.tag, v=e.v, va=v_act,
                                            dev=100 * (v_act - e.v) / e.v))
                plan.speed_table[e.v] = (code, v_act)
                if first and code == 0 and e.v < ax.speed_of_code(0):
                    plan.errors.append(tr("pl_too_slow_fmt", i=idx, v=e.v, vmin=ax.speed_of_code(0)))
                if first and code == ax.max_speed_code and e.v > ax.speed_of_code(code) * 1.001:
                    plan.errors.append(tr("pl_too_fast_fmt", i=idx, v=e.v, vmax=ax.speed_of_code(code),
                                          smax=ax.max_speed_code))
                steps = ax.mm_to_steps(end) - ax.mm_to_steps(start)
                # bu khe ho: ban tre (b/2) sau vi tri lenh theo chieu chuyen dong, ca hai chieu
                # deu tuong duong bat laser muon them (b/2)/v
                delay = tm.start_latency_s + os_ / v_act + tm.laser_on_correction_s \
                    + 0.5 * ax.backlash_mm / v_act
                dur = e.length / v_act
                plan.steps.append(BurnStep(sa, start, end, steps, code, v_act, e.v, delay, dur,
                                           other, lf, lt, idx, e.tag, e.pitch))
                plan.est_time_s += tm.cmd_overhead_s + abs(steps) / (ax.hz_per_code * (code + 1)) \
                    + tm.start_latency_s
                plan.burn_time_s += dur
                plan.n_burn += 1
                last_dir[sa] = d
                pos[sa] = end
                (xs if sa == "X" else ys).extend([start, end])
                (ys if sa == "X" else xs).append(other)
            elif isinstance(e, Dot):
                x, y = origin_x + e.x, origin_y + e.y
                approach("Y", y, +1)
                approach("X", x, +1)
                plan.steps.append(DwellStep(x, y, e.t, idx, e.tag))
                plan.est_time_s += e.t + 2 * tm.laser_cmd_latency_s
                plan.burn_time_s += e.t
                plan.n_dots += 1
                xs.append(x); ys.append(y)

        # kiem tra gioi han mem
        if xs and ys:
            plan.machine_bounds = (min(xs), min(ys), max(xs), max(ys))
            for name, vals in (("X", xs), ("Y", ys)):
                a = cfg.axis(name)
                lo, hi = min(vals), max(vals)
                if lo < a.soft_min_mm - 1e-9 or hi > a.soft_max_mm + 1e-9:
                    plan.errors.append(tr("pl_soft_fmt", ax=name, lo=lo, hi=hi, a=a.soft_min_mm,
                                          b=a.soft_max_mm, os=os_))
        if os_ > 0:
            for ax_name in ("X", "Y"):
                a = cfg.axis(ax_name)
                if os_ < a.backlash_mm:
                    plan.warnings.append(tr("pl_os_bl_fmt", os=os_, ax=ax_name, bl=a.backlash_mm))
        return plan


def dose_summary(plan: Plan, power_W: Optional[float], w_eff_mm: float) -> list[dict]:
    """Bang lieu cho tung nhom (v_thuc, pitch) khac nhau."""
    groups = {}
    for s in plan.steps:
        if isinstance(s, BurnStep):
            key = (round(s.v_actual, 6), round(s.pitch, 6))
            g = groups.setdefault(key, {"v_mm_s": s.v_actual, "pitch_mm": s.pitch, "n_lines": 0,
                                        "S": s.code, "v_request": s.v_request})
            g["n_lines"] += 1
    out = []
    for g in groups.values():
        v, p = g["v_mm_s"], g["pitch_mm"]
        g["tau_s"] = w_eff_mm / v if w_eff_mm > 0 else None
        g["overlap"] = (1 - p / w_eff_mm) if (p > 0 and w_eff_mm > 0) else None
        if power_W is not None:
            g["E_lin_J_per_mm"] = power_W / v
            g["D_area_J_per_cm2"] = power_W / (v * p) * 100.0 if p > 0 else None
        out.append(g)
    return sorted(out, key=lambda g: (g["pitch_mm"], g["v_mm_s"]))
