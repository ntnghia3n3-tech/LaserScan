"""Dieu khien cong TTL laser qua Arduino Mega chay firmware LASERGATE.

PC quyet dinh moi thoi diem bat/tat. Arduino chi thuc hien ON/OFF va tu tat
laser neu khong nhan duoc byte nao trong watchdog_ms (luong ping giu lien lac).
"""
from __future__ import annotations

import queue
import statistics
import threading
import time
from typing import Optional

import serial

from .config import AppConfig
from .timing import now


class LaserError(Exception):
    pass


class LaserGate:
    def __init__(self, cfg: AppConfig, port: str, ser=None):
        self.cfg = cfg
        self.port = port
        self._ser = ser
        self._replies: "queue.Queue[str]" = queue.Queue()
        self._cmd_lock = threading.Lock()
        self._alive = False
        self._reader: Optional[threading.Thread] = None
        self._pinger: Optional[threading.Thread] = None
        self.is_on = False
        self.fw_id = ""
        self.event_cb = None        # ham(str) nhan su kien EVT WDOFF / EVT ILOFF
        self.log_cb = None

    # ---------------- ket noi ----------------
    def open(self, boot_wait_s: float = 2.5) -> None:
        if self._ser is None:
            self._ser = serial.Serial(self.port, self.cfg.laser.baud, timeout=0.02, write_timeout=0.5)
        self._alive = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        # Mega reset khi mo cong: cho dong BOOT, sau do hoi ID cho chac
        t_end = now() + boot_wait_s
        while now() < t_end and not self.fw_id:
            time.sleep(0.05)
        r = self._cmd("ID?", expect="ID")
        self.fw_id = r[3:]
        self._cmd(f"WD {int(self.cfg.laser.watchdog_ms)}", expect="OK WD")
        self.off()
        self._pinger = threading.Thread(target=self._ping_loop, daemon=True)
        self._pinger.start()

    def close(self) -> None:
        try:
            self.off()
        except Exception:
            pass
        self._alive = False
        time.sleep(0.05)
        if self._ser:
            self._ser.close()

    # ---------------- luong nen ----------------
    def _read_loop(self) -> None:
        buf = bytearray()
        while self._alive:
            try:
                b = self._ser.read(64)
            except Exception:
                break
            if not b:
                continue
            buf += b
            while b"\n" in buf:
                line, _, rest = bytes(buf).partition(b"\n")
                buf = bytearray(rest)
                s = line.decode(errors="replace").strip()
                if not s:
                    continue
                if self.log_cb:
                    self.log_cb(f"{now():.4f} L<< {s}")
                if s.startswith("BOOT"):
                    self.fw_id = s[5:]
                    self.is_on = False
                elif s.startswith("EVT"):
                    self.is_on = False
                    if self.event_cb:
                        self.event_cb(s)
                else:
                    self._replies.put(s)

    def _ping_loop(self) -> None:
        while self._alive:
            time.sleep(self.cfg.laser.ping_interval_s)
            try:
                self._cmd("PING", expect="PONG", timeout_s=0.5)
            except Exception:
                pass

    # ---------------- lenh ----------------
    def _cmd(self, cmd: str, expect: str, timeout_s: float = 0.5) -> str:
        with self._cmd_lock:
            while not self._replies.empty():
                self._replies.get_nowait()
            self._ser.write((cmd + "\n").encode())
            self._ser.flush()
            if self.log_cb:
                self.log_cb(f"{now():.4f} L>> {cmd}")
            try:
                r = self._replies.get(timeout=timeout_s)
            except queue.Empty:
                raise LaserError(f"Arduino khong tra loi lenh {cmd!r}")
            if not r.startswith(expect):
                raise LaserError(f"Lenh {cmd!r}: phan hoi la {r!r}")
            return r

    def on(self) -> float:
        """Bat laser. Tra ve thoi diem perf_counter khi lenh da gui di."""
        t = now()
        self._cmd("ON", expect="OK ON")
        self.is_on = True
        return t

    def off(self) -> float:
        """Tat laser. Thu lai 3 lan neu loi; nem LaserError neu that bai hoan toan."""
        t = now()
        last = None
        for _ in range(3):
            try:
                self._cmd("OFF", expect="OK OFF")
                self.is_on = False
                return t
            except Exception as e:      # noqa: BLE001
                last = e
        raise LaserError(f"KHONG TAT DUOC LASER: {last}")

    def state(self) -> str:
        return self._cmd("STATE?", expect="STATE")

    def measure_rtt(self, n: int = 200) -> dict:
        """Do thoi gian khu hoi PC -> Arduino -> PC (lenh PING). Tre mot chieu ~ RTT/2."""
        rtts = []
        for _ in range(n):
            t0 = now()
            self._cmd("PING", expect="PONG")
            rtts.append(now() - t0)
        rtts.sort()
        return {
            "n": n,
            "median_ms": statistics.median(rtts) * 1e3,
            "p95_ms": rtts[int(0.95 * (n - 1))] * 1e3,
            "max_ms": rtts[-1] * 1e3,
            "min_ms": rtts[0] * 1e3,
        }


class SimLaserSerial:
    """Mo phong firmware LASERGATE (de chay thu khong can Arduino)."""

    def __init__(self):
        self._out = bytearray(b"BOOT LASERGATE 1.0-SIM\n")
        self._in = b""
        self._lock = threading.Lock()
        self.on = False
        self.history: list[tuple[float, bool]] = []    # (thoi diem, trang thai) de kiem tra

    def write(self, data: bytes) -> int:
        with self._lock:
            self._in += data
            while b"\n" in self._in:
                line, self._in = self._in.split(b"\n", 1)
                c = line.decode().strip()
                if c == "ID?":
                    r = "ID LASERGATE 1.0-SIM"
                elif c == "ON":
                    self.on = True; self.history.append((now(), True)); r = "OK ON"
                elif c == "OFF":
                    self.on = False; self.history.append((now(), False)); r = "OK OFF"
                elif c == "PING":
                    r = "PONG"
                elif c == "STATE?":
                    r = f"STATE {'ON' if self.on else 'OFF'} IL OK WD 2000"
                elif c.startswith("WD "):
                    r = "OK " + c
                else:
                    r = "ERR CMD"
                self._out += (r + "\n").encode()
        return len(data)

    def flush(self):
        pass

    def read(self, n: int = 1) -> bytes:
        time.sleep(0.001)
        with self._lock:
            d = bytes(self._out[:n])
            del self._out[:n]
            return d

    def close(self):
        pass
