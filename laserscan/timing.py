"""Do va cho thoi gian chinh xac tren PC (Windows/Linux).

time.sleep() tren Windows mac dinh co do phan giai ~15.6 ms. Ta:
  1) goi timeBeginPeriod(1) de ha xuong ~1 ms,
  2) ngu tho den truoc moc ~2 ms, sau do quay vong (busy-wait) voi perf_counter.
Sai so con lai chu yeu do bo lap lich cua he dieu hanh va do tre USB, khong do Python.
"""
from __future__ import annotations

import sys
import time

now = time.perf_counter

_period_set = False


def enable_high_res_timer() -> None:
    global _period_set
    if sys.platform.startswith("win") and not _period_set:
        try:
            import ctypes
            ctypes.windll.winmm.timeBeginPeriod(1)
            _period_set = True
        except Exception:
            pass


def disable_high_res_timer() -> None:
    global _period_set
    if sys.platform.startswith("win") and _period_set:
        try:
            import ctypes
            ctypes.windll.winmm.timeEndPeriod(1)
        except Exception:
            pass
        _period_set = False


def sleep_until(t_target: float, spin_s: float = 0.002, abort=None) -> bool:
    """Cho den thoi diem t_target (thang perf_counter).

    abort: ham khong doi so, tra True de huy cho. Ham tra False neu bi huy.
    """
    while True:
        if abort is not None and abort():
            return False
        dt = t_target - now()
        if dt <= 0:
            return True
        if dt > spin_s:
            time.sleep(min(dt - spin_s, 0.05))   # chia nho de kiem tra abort
        # con lai < spin_s: quay vong


def precise_sleep(dt: float, abort=None) -> bool:
    return sleep_until(now() + dt, abort=abort)
