"""Cong cu thu phan cung tu dong lenh.

  python tools/hwtest.py scan            # do cong COM
  python tools/hwtest.py moc             # ket noi MOC, doc vi tri, trang thai ve goc
  python tools/hwtest.py home            # ve goc X roi Y
  python tools/hwtest.py jog X 1.0 0.5   # dich X +1.0 mm o 0.5 mm/s
  python tools/hwtest.py laser           # bat laser 0.5 s (co hoi xac nhan)
  python tools/hwtest.py rtt             # do tre khu hoi PC <-> Arduino
  python tools/hwtest.py speedcal X      # hieu chuan toc do truc X, ghi vao config.json
  python tools/hwtest.py both            # thu gui lenh Y khi X dang chay (chan doan)
  them --sim de chay mo phong khong can phan cung.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from laserscan.config import AppConfig                       # noqa: E402
from laserscan.ports import autodetect                       # noqa: E402
from laserscan.moc import MocController, SimMocSerial         # noqa: E402
from laserscan.laser import LaserGate, SimLaserSerial        # noqa: E402
from laserscan import timing, calib, paths                    # noqa: E402

CFG_PATH = paths.config_path()


def get_moc(cfg, sim):
    if sim:
        m = MocController(cfg, "SIM", ser=SimMocSerial(cfg))
    else:
        port = cfg.moc.port or autodetect(want_arduino=False)["moc"]
        if not port:
            sys.exit("Khong tim thay MOC-01")
        m = MocController(cfg, port)
    m.open()
    return m


def get_laser(cfg, sim):
    if sim:
        g = LaserGate(cfg, "SIM", ser=SimLaserSerial())
    else:
        port = cfg.laser.port or autodetect(want_moc=False)["arduino"]
        if not port:
            sys.exit("Khong tim thay Arduino LASERGATE")
        g = LaserGate(cfg, port)
    g.open()
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("args", nargs="*")
    ap.add_argument("--sim", action="store_true")
    a = ap.parse_args()
    cfg = AppConfig.load(CFG_PATH)
    timing.enable_high_res_timer()

    if a.cmd == "scan":
        r = autodetect()
        if r["moc"]:
            cfg.moc.port = r["moc"]
        if r["arduino"]:
            cfg.laser.port = r["arduino"]
        cfg.save(CFG_PATH)
        print(f"Da luu vao {CFG_PATH}")
    elif a.cmd == "moc":
        m = get_moc(cfg, a.sim)
        print("Ve goc:", m.homed())
        for ax in "XY":
            print(f"{ax} = {m.position_steps(ax)} buoc = {m.position_mm(ax):.4f} mm")
    elif a.cmd == "home":
        m = get_moc(cfg, a.sim)
        for ax in "XY":
            print(f"Ve goc {ax}..."); m.home(ax, 0)
        print("Xong:", m.homed())
    elif a.cmd == "jog":
        ax, d, v = a.args[0].upper(), float(a.args[1]), float(a.args[2])
        m = get_moc(cfg, a.sim)
        h = m.move_rel_mm(ax, d, v)
        print(f"S={h.code}, du kien {h.expected_s:.3f} s, thuc te {h.t_done - h.t_sent:.3f} s; "
              f"vi tri {m.position_mm(ax):.4f} mm")
    elif a.cmd == "laser":
        if not a.sim and input("Laser se BAT 0.5 s. Da deo kinh bao ho, chan chum? (yes/no) ") != "yes":
            return
        g = get_laser(cfg, a.sim)
        print("Firmware:", g.fw_id)
        g.on(); time.sleep(0.5); g.off()
        print(g.state())
        g.close()
    elif a.cmd == "rtt":
        g = get_laser(cfg, a.sim)
        r = g.measure_rtt(300)
        print({k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()})
        cfg.timing.laser_cmd_latency_s = r["median_ms"] / 2e3
        cfg.save(CFG_PATH)
        g.close()
    elif a.cmd == "speedcal":
        ax = a.args[0].upper()
        m = get_moc(cfg, a.sim)
        print("Ban se dich di-ve quanh vi tri hien tai (toi da +6 mm). Dam bao du hanh trinh.")
        res = calib.speed_calibration(cfg, m, ax)
        calib.apply_speed_calibration(cfg, res)
        cfg.save(CFG_PATH)
        print(f"Da luu vao {CFG_PATH}")
    elif a.cmd == "both":
        m = get_moc(cfg, a.sim)
        print(calib.dual_axis_test(cfg, m))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
