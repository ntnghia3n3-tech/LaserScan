"""Hiệu chuẩn: tốc độ f(S), trễ bắt đầu và khe hở (từ mẫu đi–về), chẩn đoán hai trục.

1) Tốc độ. Với mỗi mã S, chạy hai quãng N1 < N2 xung, đo thời gian t từ lúc gửi xong CR
   đến lúc nhận 'OK' (trung bình đi và về). Mô hình t = t_c + N/f, nên
       f   = (N2 - N1) / (t2 - t1)        (trễ cố định t_c tự triệt tiêu)
       t_c = t1 - N1/f                    (trễ bắt đầu + trễ báo kết thúc + truyền)
   Kết quả hz_per_code = trung bình f/(S+1).

2) Trễ và khe hở. Laser bật ở thời điểm tính theo trễ giả định L. Nếu trễ thật là L + ε và
   khe hở tổng còn lại là B (bàn trễ B/2 so với vị trí lệnh theo chiều chuyển động), thì
       đường ĐI  dịch  −(v·ε + B/2),   đường VỀ  dịch  +(v·ε + B/2)
   nên độ dịch tương đối  d(v) = 2·v·ε + B.  Đo d ở hai tốc độ:
       ε = (d2 − d1) / (2·(v2 − v1)),    B = d1 − 2·v1·ε
   Bù: laser_on_correction_s += ε ;  backlash_mm += B   (planner cộng (b/2)/v vào thời điểm bật).
"""
from __future__ import annotations

import time

from .config import AppConfig
from .moc import MocController, MocError
from .i18n import tr


def speed_calibration(cfg: AppConfig, moc: MocController, axis: str,
                      codes=(20, 60, 100, 140), dist_mm=(2.0, 6.0), log=print) -> dict:
    ax = cfg.axis(axis)
    d1, d2 = sorted(dist_mm)[:2]
    rows = []
    for s in codes:
        ts = []
        for d in (d1, d2):
            n = ax.mm_to_steps(d)
            h1 = moc.move_steps(axis, n, s)
            h2 = moc.move_steps(axis, -n, s)
            ts.append((n, (h1.t_done - h1.t_sent + h2.t_done - h2.t_sent) / 2))
        (n1, t1), (n2, t2) = ts
        f = (n2 - n1) / (t2 - t1)
        tc = t1 - n1 / f
        rows.append({"S": s, "f_hz": f, "t_c_s": tc, "ratio": f / (s + 1)})
        log(tr("cal_row_fmt", s=s, f=f, fn=ax.hz_per_code * (s + 1), tc=tc * 1e3))
    k = sum(r["ratio"] for r in rows) / len(rows)
    spread = (max(r["ratio"] for r in rows) - min(r["ratio"] for r in rows)) / k * 100
    tc = sum(r["t_c_s"] for r in rows) / len(rows)
    log(tr("cal_speed_res_fmt", ax=axis, k=k, sp=spread, tc=tc * 1e3))
    if spread > 2:
        log(tr("cal_speed_nonlin"))
    return {"axis": axis, "hz_per_code": k, "spread_pct": spread, "t_c_s": tc, "rows": rows}


def apply_speed_calibration(cfg: AppConfig, res: dict) -> None:
    a = cfg.axis(res["axis"])
    a.hz_per_code = res["hz_per_code"]
    a.hz_per_code_calibrated = True
    cfg.timing.total_latency_s = res["t_c_s"]


def solve_bidi(v1: float, d1_mm: float, v2: float, d2_mm: float) -> tuple[float, float]:
    """Trả (ε [s], B [mm]) từ độ dịch d đo ở hai tốc độ."""
    if abs(v2 - v1) < 1e-9:
        raise ValueError(tr("cal_need_diff_v"))
    eps = (d2_mm - d1_mm) / (2.0 * (v2 - v1))
    b = d1_mm - 2.0 * v1 * eps
    return eps, b


def apply_bidi(cfg: AppConfig, axis: str, eps: float, b_mm: float) -> None:
    cfg.timing.laser_on_correction_s += eps
    cfg.timing.start_latency_calibrated = True
    a = cfg.axis(axis)
    a.backlash_mm = max(0.0, a.backlash_mm + b_mm)


def dual_axis_test(cfg: AppConfig, moc: MocController) -> dict:
    """Gửi lệnh Y trong khi X đang chạy, ghi lại phản hồi (chẩn đoán)."""
    x0, y0 = moc.position_steps("X"), moc.position_steps("Y")
    hx = moc.start_move("X", cfg.x.mm_to_steps(2.0), 40)
    time.sleep(0.3)
    moc._write("Y+400")                       # có chủ đích: không chờ OK của X
    replies = []
    t_end = time.perf_counter() + hx.expected_s + 3
    while time.perf_counter() < t_end:
        try:
            replies.append(moc._read_line(0.5))
        except MocError:
            pass
    moc._busy = False
    x1, y1 = moc.position_steps("X"), moc.position_steps("Y")
    return {"replies": replies, "dx_steps": x1 - x0, "dy_steps": y1 - y0}
