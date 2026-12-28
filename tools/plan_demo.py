"""Lap ke hoach cho mot recipe, in tom tat va ve hinh xem truoc (khong can phan cung).

  python tools/plan_demo.py                       # chay vi du raster + ma tran + diem
  python tools/plan_demo.py my_recipe.json        # recipe cua anh
  python tools/plan_demo.py pattern.gcode         # file G-code / CSV (goc mau dat tai 10,10)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                     # noqa: E402

from laserscan.config import AppConfig                              # noqa: E402
from laserscan.recipe import Recipe, PATTERN_DEFAULTS               # noqa: E402
from laserscan.planner import Planner, MoveStep, BurnStep, DwellStep, dose_summary   # noqa: E402


def draw(plan, title, out_png, start=(0.0, 0.0)):
    fig, ax = plt.subplots(figsize=(7, 7))
    cx, cy = start
    for s in plan.steps:
        if isinstance(s, MoveStep):
            nx, ny = (s.target_mm, cy) if s.axis == "X" else (cx, s.target_mm)
            ax.plot([cx, nx], [cy, ny], color="0.75", lw=0.6, ls="--" if s.purpose == "takeup" else "-")
            cx, cy = nx, ny
        elif isinstance(s, BurnStep):
            if s.axis == "X":
                ax.plot([s.start_mm, s.end_mm], [s.other_axis_mm] * 2, color="0.6", lw=0.8)
                ax.plot([s.laser_from_mm, s.laser_to_mm], [s.other_axis_mm] * 2, color="tab:green", lw=1.6)
                cx, cy = s.end_mm, s.other_axis_mm
            else:
                ax.plot([s.other_axis_mm] * 2, [s.start_mm, s.end_mm], color="0.6", lw=0.8)
                ax.plot([s.other_axis_mm] * 2, [s.laser_from_mm, s.laser_to_mm], color="tab:green", lw=1.6)
                cx, cy = s.other_axis_mm, s.end_mm
        elif isinstance(s, DwellStep):
            ax.plot(s.x_mm, s.y_mm, "o", color="tab:green", ms=4)
            cx, cy = s.x_mm, s.y_mm
    ax.set_aspect("equal")
    ax.set_xlabel("X may (mm)")
    ax.set_ylabel("Y may (mm)")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_png, dpi=130)
    plt.close(fig)


def report(cfg, r: Recipe, out_png):
    els = r.build_elements()
    plan = Planner(cfg).plan(els, r.origin_x_mm, r.origin_y_mm, r.overscan_mm, start_pos=(0.0, 0.0))
    P = r.power_override_W if r.power_override_W is not None else cfg.laser.power_of_current(r.laser_current_A)
    print(f"\n=== {r.name}  ({r.pattern_type}) ===")
    print(f"  {len(els)} phan tu, {plan.n_burn} duong ban, {plan.n_dots} diem, {len(plan.steps)} buoc lenh")
    print(f"  thoi gian uoc tinh {plan.est_time_s/60:.1f} phut, laser bat {plan.burn_time_s/60:.1f} phut")
    print(f"  vung may (gom overscan): {tuple(round(v, 3) for v in plan.machine_bounds)}")
    for w in plan.warnings[:5]:
        print("  CANH BAO:", w)
    for e in plan.errors:
        print("  LOI:", e)
    print(f"  cong suat: {P if P is not None else 'chua co (nhap dong nuoi + bang chuyen doi)'} W, w_eff = {r.w_eff_mm} mm")
    for g in dose_summary(plan, P, r.w_eff_mm):
        line = (f"   v={g['v_mm_s']:.4f} mm/s (S={g['S']})  p={g['pitch_mm']:g} mm  "
                f"n={g['n_lines']:3d}  tau={g['tau_s']:.3f} s")
        if g.get("overlap") is not None:
            line += f"  overlap={100*g['overlap']:.0f}%"
        if g.get("D_area_J_per_cm2"):
            line += f"  D={g['D_area_J_per_cm2']:.1f} J/cm2"
        print(line)
    draw(plan, f"{r.name}: {plan.est_time_s/60:.1f} min", out_png)
    print(f"  hinh: {out_png}")
    return plan


def main():
    cfg = AppConfig.load("config.json")
    cfg.laser.current_power_table = [[0.0, 0.0], [5.0, 1.0], [10.0, 5.0]]   # VI DU, thay bang so do that
    if len(sys.argv) > 1:
        src = Path(sys.argv[1])
        if src.suffix.lower() == ".json":
            r = Recipe.load(src)
        else:
            r = Recipe(name=src.stem, pattern_type="file", pattern={"path": str(src)})
        report(cfg, r, src.with_suffix(".png").name)
        return
    demos = [
        Recipe(name="raster_2chieu", pattern_type="raster",
               pattern=dict(PATTERN_DEFAULTS["raster"], w=4.0, h=2.0, pitch=0.25, v=2.0),
               laser_current_A=8.0, w_eff_mm=0.3),
        Recipe(name="raster_1chieu", pattern_type="raster",
               pattern=dict(PATTERN_DEFAULTS["raster"], w=4.0, h=2.0, pitch=0.25, v=2.0, bidirectional=False),
               laser_current_A=8.0, w_eff_mm=0.3),
        Recipe(name="ma_tran", pattern_type="matrix",
               pattern=dict(PATTERN_DEFAULTS["matrix"], cell_w=2.0, cell_h=2.0, gap=1.0,
                            speeds=[0.5, 1.0, 2.0, 4.0], pitches=[0.1, 0.2, 0.3]),
               laser_current_A=8.0, w_eff_mm=0.3),
        Recipe(name="mang_diem", pattern_type="dots",
               pattern=dict(PATTERN_DEFAULTS["dots"], nx=4, ny=3, t=[0.2, 0.5, 1.0, 2.0]),
               laser_current_A=8.0),
    ]
    for r in demos:
        report(cfg, r, f"{r.name}.png")


if __name__ == "__main__":
    main()
