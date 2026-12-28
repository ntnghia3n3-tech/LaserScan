"""Giao tiep bo dieu khien Optics Focus MOC-01 qua RS232 (9600 8N1).

Theo tai lieu "Commands and Protocols" (2024-10-31):
  - Lenh ASCII ket thuc bang CR. Controller lap lai lenh + CR, roi tra loi + LF.
    Vi du: gui "?R\\r"  ->  nhan "?R\\rOK\\n"
  - Moi lan chi chay MOT lenh, phai cho "OK" moi gui lenh tiep.
  - "Vn" dat toc do (0..255), ap dung cho truc duoc ra lenh chuyen dong KE TIEP.
  - "X+N" / "Y-N": dich tuong doi N xung. "OK" tra ve khi chuyen dong XONG.
  - "S": dung. Controller tra "ERR4" cho lenh dang chay, roi "OK".
  - Huong duong: ve phia dau dong co. Goc co khi: cong tac o dau doi dien.

Lop MocController chi xu ly mot truc moi lan (dung voi quyet dinh hien tai).
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Optional

import serial

from .config import AppConfig, AxisConfig
from .timing import now

ERR_TEXT = {
    "ERR1": "loi truyen thong / lenh sai / qua thoi gian",
    "ERR2": "chua thiet lap ket noi",
    "ERR3": "lenh khong hop le",
    "ERR4": "lenh bi dung (stop)",
    "ERR5": "cham cong tac hanh trinh",
}
AXIS_CODE = {"X": "X", "Y": "Y"}          # co the mo rong: Z, r, t, T


class MocError(Exception):
    pass


class MocStopped(MocError):
    pass


class MocLimit(MocError):
    pass


@dataclass
class MoveHandle:
    axis: str
    steps: int
    code: int
    t_sent: float          # perf_counter ngay sau khi CR da roi bo dem gui
    expected_s: float      # thoi gian chuyen dong du kien (khong tinh tre)
    t_done: Optional[float] = None


class MocController:
    def __init__(self, cfg: AppConfig, port: str, ser=None):
        self.cfg = cfg
        self.port = port
        self._ser = ser                     # cho phep truyen SimMocSerial
        self._wlock = threading.Lock()
        self._stop_requested = False
        self.log_cb = None                  # ham(str) ghi lai moi lenh/phan hoi
        self.connected = False
        self._busy = False                  # dang co lenh chuyen dong/ve goc
        self._pending = b""                 # byte da doc truoc (consume_echo)

    # ---------------- ket noi ----------------
    def open(self) -> None:
        if self._ser is None:
            self._ser = serial.Serial(self.port, self.cfg.moc.baud, timeout=0.02,
                                      write_timeout=1.0)
        time.sleep(0.05)
        self._ser.reset_input_buffer()
        r = self._command("?R")
        if "OK" not in r:
            raise MocError(f"Khong ket noi duoc MOC-01, phan hoi: {r!r}")
        self.connected = True

    def close(self) -> None:
        try:
            if self._ser:
                self._ser.close()
        finally:
            self.connected = False

    # ---------------- tang thap ----------------
    def _log(self, s: str) -> None:
        if self.log_cb:
            self.log_cb(s)

    def _write(self, cmd: str) -> float:
        with self._wlock:
            self._ser.write((cmd + "\r").encode("ascii"))
            self._ser.flush()               # cho den khi byte cuoi roi bo dem
            t = now()
        self._log(f"{t:.4f} >> {cmd}")
        return t

    def _read_line(self, timeout_s: float) -> str:
        """Doc den LF. Tra noi dung SAU ky tu CR cuoi cung (bo phan lap lai lenh)."""
        t_end = now() + timeout_s
        buf = bytearray(self._pending)
        self._pending = b""
        if buf.endswith(b"\n"):
            raw = buf[:-1].decode(errors="replace")
            self._log(f"{now():.4f} << {raw!r}")
            return raw.split("\r")[-1].strip()
        while now() < t_end:
            b = self._ser.read(1)
            if not b:
                continue
            if b == b"\n":
                raw = buf.decode(errors="replace")
                self._log(f"{now():.4f} << {raw!r}")
                return raw.split("\r")[-1].strip()
            buf += b
        raise MocError(f"Qua thoi gian cho phan hoi ({timeout_s:.1f} s), da nhan: {bytes(buf)!r}")

    def _check(self, reply: str) -> str:
        if reply.startswith("ERR"):
            code = reply[:4]
            if code == "ERR4":
                # lenh "S" se tra them "OK" -> doc bo
                try:
                    self._read_line(0.5)
                except MocError:
                    pass
                raise MocStopped(ERR_TEXT[code])
            if code == "ERR5":
                raise MocLimit(ERR_TEXT[code])
            raise MocError(f"{code}: {ERR_TEXT.get(code, '?')}")
        return reply

    def _command(self, cmd: str, timeout_s: Optional[float] = None) -> str:
        self._write(cmd)
        return self._check(self._read_line(timeout_s or self.cfg.moc.reply_timeout_s))

    # ---------------- lenh ----------------
    def set_speed_code(self, code: int) -> None:
        if not 0 <= code <= 255:
            raise ValueError("ma toc do phai trong 0..255")
        self._command(f"V{code}")

    def position_steps(self, axis: str) -> int:
        r = self._command(f"?{AXIS_CODE[axis]}")        # vd "X+1234"
        try:
            return int(r[1:])
        except ValueError:
            raise MocError(f"Phan hoi vi tri la: {r!r}")

    def position_mm(self, axis: str) -> float:
        return self.cfg.axis(axis).steps_to_mm(self.position_steps(axis))

    def homed(self) -> dict:
        r = self._command("?H")                          # "H000000"
        bits = r[1:7] if r.startswith("H") else "000000"
        return {"X": bits[0] == "1", "Y": bits[1] == "1"}

    def home(self, axis: str, mode: int = 0) -> None:
        self._busy = True
        try:
            self._command(f"H{AXIS_CODE[axis]}{mode}", timeout_s=self.cfg.moc.home_timeout_s)
        finally:
            self._busy = False

    def stop(self) -> None:
        """Dung khan. Neu co luong dang cho chuyen dong, luong do se nhan MocStopped.
        Neu khong co chuyen dong nao, gui "S" roi doc bo phan hoi de bo dem sach."""
        self._stop_requested = True
        busy = self._busy
        self._write("S")
        if not busy:
            t_end = now() + 0.3
            while now() < t_end:
                self._ser.read(64)

    # ---- chuyen dong mot truc ----
    def start_move(self, axis: str, steps: int, code: int) -> MoveHandle:
        """Dat toc do roi gui lenh dich. Tra ngay sau khi gui, KHONG cho OK."""
        if steps == 0:
            raise ValueError("steps = 0")
        ax: AxisConfig = self.cfg.axis(axis)
        self.set_speed_code(code)
        sign = "+" if steps > 0 else "-"
        self._stop_requested = False
        self._busy = True
        t = self._write(f"{AXIS_CODE[axis]}{sign}{abs(steps)}")
        f_pulse = ax.hz_per_code * (code + 1)
        return MoveHandle(axis, steps, code, t, abs(steps) / f_pulse)

    def consume_echo(self, deadline: float) -> bool:
        """Doc phan controller lap lai lenh (ket thuc bang CR) truoc han deadline.
        Sau do, bat ky byte moi nao den nghia la controller da tra loi (OK/ERR),
        tuc chuyen dong da ket thuc. Tra True neu doc duoc echo."""
        buf = bytearray()
        while now() < deadline:
            b = self._ser.read(1)
            if not b:
                continue
            buf += b
            if b == b"\r":
                self._log(f"{now():.4f} << echo {bytes(buf)!r}")
                return True
            if b == b"\n":                  # khong co echo, da la phan hoi -> tra lai bo dem
                self._pending = bytes(buf)
                return False
        self._pending = bytes(buf)
        return False

    def reply_pending(self) -> bool:
        """Co byte phan hoi dang cho (sau khi da doc echo)?"""
        if self._pending:
            return True
        return getattr(self._ser, "in_waiting", 0) > 0

    def wait_move(self, h: MoveHandle) -> MoveHandle:
        timeout = h.expected_s * 1.2 + self.cfg.moc.move_timeout_margin_s
        remaining = h.t_sent + timeout - now()
        try:
            self._check(self._read_line(max(remaining, 0.1)))
        finally:
            self._busy = False
        h.t_done = now()
        return h

    def move_steps(self, axis: str, steps: int, code: int) -> MoveHandle:
        return self.wait_move(self.start_move(axis, steps, code))

    def move_rel_mm(self, axis: str, d_mm: float, v_mm_s: float) -> MoveHandle:
        ax = self.cfg.axis(axis)
        steps = ax.mm_to_steps(d_mm)
        self._check_soft_limit(axis, steps)
        return self.move_steps(axis, steps, ax.code_for_speed(v_mm_s))

    def move_abs_mm(self, axis: str, x_mm: float, v_mm_s: float) -> Optional[MoveHandle]:
        ax = self.cfg.axis(axis)
        cur = self.position_steps(axis)
        steps = ax.mm_to_steps(x_mm) - cur
        if steps == 0:
            return None
        self._check_soft_limit(axis, steps, cur)
        return self.move_steps(axis, steps, ax.code_for_speed(v_mm_s))

    def _check_soft_limit(self, axis: str, steps: int, cur: Optional[int] = None) -> None:
        ax = self.cfg.axis(axis)
        if cur is None:
            cur = self.position_steps(axis)
        target = ax.steps_to_mm(cur + steps)
        if not (ax.soft_min_mm - 1e-9 <= target <= ax.soft_max_mm + 1e-9):
            raise MocLimit(f"Truc {axis}: dich den {target:.3f} mm, ngoai gioi han mem "
                           f"[{ax.soft_min_mm}, {ax.soft_max_mm}] mm")


# ======================================================================
#  Mo phong: thay the serial.Serial de chay thu khi chua co phan cung
# ======================================================================
class SimMocSerial:
    """Mo phong hanh vi MOC-01 o muc byte (lap lai lenh + CR, tra loi + LF)."""

    def __init__(self, cfg: AppConfig, start_latency_s: float = 0.008):
        self.cfg = cfg
        self.lat = start_latency_s
        self.pos = {"X": 0, "Y": 0}
        self.speed = 100
        self.homed = {"X": False, "Y": False}
        self._out: list[tuple[float, bytes]] = []     # (thoi diem san sang, du lieu)
        self._inbuf = b""
        self._busy_until = 0.0
        self._move = None                               # (axis, start_pos, steps, t0, f)
        self._lock = threading.Lock()
        self.is_open = True

    # -- giao dien kieu pyserial --
    def write(self, data: bytes) -> int:
        with self._lock:
            self._inbuf += data
            while b"\r" in self._inbuf:
                line, self._inbuf = self._inbuf.split(b"\r", 1)
                self._handle(line.decode())
        return len(data)

    def flush(self):
        time.sleep(len(b"X+00000\r") * 10 / self.cfg.moc.baud)   # thoi gian truyen o 9600 baud

    def read(self, n: int = 1) -> bytes:
        t_end = now() + 0.02
        while True:
            with self._lock:
                if self._out and self._out[0][0] <= now():
                    t, d = self._out[0]
                    take, rest = d[:n], d[n:]
                    if rest:
                        self._out[0] = (t, rest)
                    else:
                        self._out.pop(0)
                    return take
            if now() >= t_end:
                return b""
            time.sleep(0.0005)

    @property
    def in_waiting(self) -> int:
        with self._lock:
            return sum(len(d) for t, d in self._out if t <= now())

    def reset_input_buffer(self):
        with self._lock:
            self._out = [o for o in self._out if o[0] > now()]

    def close(self):
        self.is_open = False

    # -- logic --
    def _reply(self, cmd: str, ans: str, at: float):
        self._out.append((now(), (cmd + "\r").encode()))
        self._out.append((at, (ans + "\n").encode()))

    def _update_pos(self):
        if self._move:
            ax, p0, steps, t0, f = self._move
            n = int(max(0.0, now() - t0) * f)
            n = min(n, abs(steps))
            self.pos[ax] = p0 + (n if steps > 0 else -n)
            if n >= abs(steps):
                self._move = None

    def _handle(self, cmd: str):
        t = now()
        self._update_pos()
        if cmd == "S":
            if self._move:
                self._move = None
                self._out = [o for o in self._out if o[0] <= t]  # huy "OK" dang cho
                self._out.append((t, b"ERR4\n"))
            self._out.append((t, b"OK\n"))
            return
        if cmd == "?R":
            return self._reply(cmd, "OK", t + 0.01)
        if cmd == "?V":
            return self._reply(cmd, f"V{self.speed}", t + 0.01)
        if cmd.startswith("?") and cmd[1:] in ("X", "Y"):
            p = self.pos[cmd[1]]
            return self._reply(cmd, f"{cmd[1]}{'+' if p >= 0 else '-'}{abs(p)}", t + 0.01)
        if cmd == "?H":
            return self._reply(cmd, "H" + "".join("1" if self.homed[a] else "0" for a in "XY") + "0000", t + 0.01)
        if cmd.startswith("V"):
            self.speed = int(cmd[1:])
            return self._reply(cmd, "OK", t + 0.01)
        if cmd.startswith("H") and cmd[1] in "XY":
            ax = cmd[1]
            dur = abs(self.pos[ax]) / 2000.0 + 0.2
            self.pos[ax] = 0
            self.homed[ax] = True
            return self._reply(cmd, "OK", t + dur)
        if cmd[:1] in ("X", "Y") and cmd[1:2] in ("+", "-"):
            ax = cmd[0]
            steps = int(cmd[2:]) * (1 if cmd[1] == "+" else -1)
            a = self.cfg.axis(ax)
            new = self.pos[ax] + steps
            if a.steps_to_mm(new) < -0.01 or a.steps_to_mm(new) > a.travel_mm + 0.01:
                return self._reply(cmd, "ERR5", t + 0.05)
            f = a.hz_per_code * (self.speed + 1) * 1.03   # lech 3% so voi danh dinh: de thu hieu chuan
            t0 = t + self.lat
            self._move = (ax, self.pos[ax], steps, t0, f)
            return self._reply(cmd, "OK", t0 + abs(steps) / f)
        return self._reply(cmd, "ERR3", t + 0.01)
