"""Thuc thi ke hoach tren MOC-01 + Arduino (hoac mo phong) va ghi log mot lan chay.

Nguyen tac an toan:
  - Laser chi bat trong BurnStep/DwellStep, tat trong khoi finally o moi truong hop.
  - Trong luc laser bat, neu controller tra loi som (chuyen dong da ket thuc truoc du kien,
    tuc hieu chuan sai) -> tat laser ngay, ghi loi, dung chay.
  - Dung khan: tat laser TRUOC, roi gui "S" cho controller.
  - Tam dung chi xay ra giua cac buoc (laser dang tat).

Log moi lan chay (thu muc runs/<thoi gian>_<ma mau>/):
  recipe.json, config.json, plan.json, events.csv, comm.log, result.json
"""
from __future__ import annotations

import csv
import json
import threading
import traceback
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from .config import AppConfig
from .laser import LaserGate
from .moc import MocController, MocStopped
from .planner import Planner, Plan, MoveStep, BurnStep, DwellStep, dose_summary
from .recipe import Recipe
from .timing import now, sleep_until, enable_high_res_timer
from . import patterns
from .i18n import tr


class RunAborted(Exception):
    pass


class Executor:
    def __init__(self, cfg: AppConfig, moc: MocController, laser: LaserGate,
                 runs_dir: str | Path | None = None):
        self.cfg = cfg
        self.moc = moc
        self.laser = laser
        if runs_dir is None:
            from .paths import runs_dir as _rd
            runs_dir = _rd()
        self.runs_dir = Path(runs_dir)
        self._abort = threading.Event()
        self._pause = threading.Event()
        self.running = False
        # callback (co the goi tu luong thuc thi)
        self.on_progress: Optional[Callable[[int, int, str], None]] = None   # (buoc, tong, mo ta)
        self.on_position: Optional[Callable[[float, float], None]] = None
        self.on_message: Optional[Callable[[str], None]] = None

    # ---------------- dieu khien tu GUI ----------------
    def abort(self) -> None:
        self._abort.set()
        try:
            self.laser.off()
        except Exception as e:                      # noqa: BLE001
            self._msg(tr("laser_off_err_fmt", e=e))
        try:
            self.moc.stop()
        except Exception:
            pass

    def pause(self, on: bool) -> None:
        (self._pause.set if on else self._pause.clear)()

    def _msg(self, s: str) -> None:
        if self.on_message:
            self.on_message(s)

    # ---------------- chay ----------------
    def run(self, recipe: Recipe, require_homed: bool = True) -> dict:
        """Chay dong bo (goi trong luong rieng). Tra ve dict ket qua."""
        enable_high_res_timer()
        self._abort.clear()
        self._pause.clear()
        self.running = True
        t_run0 = now()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_id = "".join(c for c in (recipe.sample_id or "nosample") if c.isalnum() or c in "-_")
        run_dir = self.runs_dir / f"{stamp}_{safe_id}"
        run_dir.mkdir(parents=True, exist_ok=True)
        comm = open(run_dir / "comm.log", "w", encoding="utf-8")
        old_cb = (self.moc.log_cb, self.laser.log_cb)

        def comm_log(s):
            comm.write(f"{float(s.split()[0]) - t_run0:10.4f} {s.split(' ', 1)[1]}\n")
        self.moc.log_cb = comm_log
        self.laser.log_cb = comm_log

        result = {"status": "error", "started": datetime.now().isoformat(timespec="seconds"),
                  "run_dir": str(run_dir), "errors": []}
        events = []
        plan: Optional[Plan] = None
        power = recipe.power_override_W if recipe.power_override_W is not None \
            else self.cfg.laser.power_of_current(recipe.laser_current_A)
        try:
            self.laser.off()
            if require_homed:
                h = self.moc.homed()
                if not (h["X"] and h["Y"]):
                    raise RuntimeError(tr("ex_not_homed"))
            pos = (self.moc.position_mm("X"), self.moc.position_mm("Y"))
            elements = recipe.build_elements()
            plan = Planner(self.cfg).plan(elements, recipe.origin_x_mm, recipe.origin_y_mm,
                                          recipe.overscan_mm, start_pos=pos)
            # luu dau vao truoc khi chay
            recipe.save(run_dir / "recipe.json")
            self.cfg.save(run_dir / "config.json")
            (run_dir / "plan.json").write_text(json.dumps({
                "start_pos_mm": pos, "power_W": power, "est_time_s": plan.est_time_s,
                "burn_time_s": plan.burn_time_s, "warnings": plan.warnings, "errors": plan.errors,
                "dose": dose_summary(plan, power, recipe.w_eff_mm),
                "elements": patterns.to_dicts(elements),
                "steps": [{"type": type(s).__name__, **asdict(s)} for s in plan.steps],
            }, indent=1, ensure_ascii=False), encoding="utf-8")
            if not plan.ok:
                raise RuntimeError(tr("ex_plan_err") + "; ".join(plan.errors))

            n = len(plan.steps)
            cur = {"X": pos[0], "Y": pos[1]}
            for i, s in enumerate(plan.steps, 1):
                while self._pause.is_set() and not self._abort.is_set():
                    sleep_until(now() + 0.05)
                if self._abort.is_set():
                    raise RunAborted()
                ev = {"i": i, "type": type(s).__name__, "tag": getattr(s, "tag", ""),
                      "axis": getattr(s, "axis", ""), "steps": getattr(s, "steps", ""),
                      "code": getattr(s, "code", ""), "t_sent": "", "t_on": "", "t_off": "",
                      "t_done": "", "status": "ok"}
                if isinstance(s, MoveStep):
                    self._progress(i, n, tr("pg_move_fmt", ax=s.axis, t=s.target_mm))
                    h = self.moc.move_steps(s.axis, s.steps, s.code)
                    ev.update(t_sent=h.t_sent - t_run0, t_done=h.t_done - t_run0)
                    cur[s.axis] = s.target_mm
                elif isinstance(s, BurnStep):
                    self._progress(i, n, tr("pg_burn_fmt", i=s.index, tag=s.tag))
                    self._do_burn(s, ev, t_run0)
                    cur[s.axis] = s.end_mm
                elif isinstance(s, DwellStep):
                    self._progress(i, n, tr("pg_dot_fmt", i=s.index, t=s.t_s))
                    t_on = self.laser.on()
                    ok = sleep_until(t_on + s.t_s, abort=self._abort.is_set)
                    t_off = self.laser.off()
                    ev.update(t_on=t_on - t_run0, t_off=t_off - t_run0)
                    if not ok:
                        raise RunAborted()
                events.append(ev)
                if self.on_position:
                    self.on_position(cur["X"], cur["Y"])
            result["status"] = "done"
        except (RunAborted, MocStopped):
            result["status"] = "aborted"
            self._msg(tr("ex_aborted"))
        except Exception as e:                      # noqa: BLE001
            result["errors"].append(f"{type(e).__name__}: {e}")
            result["traceback"] = traceback.format_exc()
            self._msg(tr("ex_err_fmt", e=e))
        finally:
            try:
                self.laser.off()
            except Exception as e:                  # noqa: BLE001
                result["errors"].append(f"KHONG TAT DUOC LASER: {e}")
                self._msg(tr("ex_laser_fail"))
            self.running = False
            self.moc.log_cb, self.laser.log_cb = old_cb
            comm.close()
            result["finished"] = datetime.now().isoformat(timespec="seconds")
            result["elapsed_s"] = now() - t_run0
            result["laser_current_A"] = recipe.laser_current_A
            result["power_W"] = power
            result["sample_id"] = recipe.sample_id
            if plan:
                result["est_time_s"] = plan.est_time_s
            with open(run_dir / "events.csv", "w", newline="", encoding="utf-8") as f:
                if events:
                    w = csv.DictWriter(f, fieldnames=list(events[0].keys()))
                    w.writeheader()
                    w.writerows(events)
            (run_dir / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False),
                                                 encoding="utf-8")
        return result

    def _progress(self, i, n, text):
        if self.on_progress:
            self.on_progress(i, n, text)

    def _do_burn(self, s: BurnStep, ev: dict, t0: float) -> None:
        h = self.moc.start_move(s.axis, s.steps, s.code)
        t_on_target = h.t_sent + s.laser_delay_s
        t_off_target = t_on_target + s.laser_dur_s
        ev["t_sent"] = h.t_sent - t0
        self.moc.consume_echo(deadline=min(t_on_target, h.t_sent + 0.3))

        early = {"flag": False}

        def stop_cond():
            if self._abort.is_set():
                return True
            if self.moc.reply_pending():          # controller da tra loi -> ban da dung
                early["flag"] = True
                return True
            return False

        if not sleep_until(t_on_target, abort=stop_cond):
            self._finish_after_problem(h, early, ev, tr("ex_before_on"))
            return
        ev["t_on"] = self.laser.on() - t0
        ok = sleep_until(t_off_target, abort=stop_cond)
        ev["t_off"] = self.laser.off() - t0
        if not ok:
            self._finish_after_problem(h, early, ev, tr("ex_during_on"))
            return
        self.moc.wait_move(h)
        ev["t_done"] = h.t_done - t0

    def _finish_after_problem(self, h, early, ev, when):
        self.laser.off()
        if self._abort.is_set():
            raise RunAborted()
        if early["flag"]:
            self.moc.wait_move(h)
            ev["status"] = "early_stop"
            raise RuntimeError(tr("ex_early_fmt", when=when))
