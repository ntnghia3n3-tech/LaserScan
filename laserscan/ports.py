"""Tu do cong COM cua Arduino (LASERGATE) va bo dieu khien MOC-01.

Cach nhan dien:
  - Arduino: mo cong 115200 baud. Mega tu reset khi mo cong (DTR), firmware in
    "BOOT LASERGATE ..." sau ~1.5-2 s. Neu khong thay, gui "ID?" va cho "ID LASERGATE".
  - MOC-01 : mo cong 9600 baud, gui "?R\\r", cho phan hoi co "OK" trong ~200 ms
    (theo tai lieu Serial Commands cua Optics Focus).
Cong co VID cua Arduino/CH340 duoc thu truoc de nhanh hon.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import serial
from serial.tools import list_ports

from .i18n import tr

ARDUINO_ID = b"LASERGATE"
# VID thuong gap: Arduino (2341, 2A03), CH340 (1A86), CP210x (10C4), FTDI (0403)
LIKELY_ARDUINO_VID = {0x2341, 0x2A03, 0x1A86, 0x10C4}


@dataclass
class PortInfo:
    device: str
    description: str
    vid: Optional[int]
    pid: Optional[int]


def list_serial_ports() -> list[PortInfo]:
    return [PortInfo(p.device, p.description or "", p.vid, p.pid) for p in list_ports.comports()]


def probe_arduino(device: str, boot_wait_s: float = 2.5) -> Optional[str]:
    """Tra ve chuoi ID firmware neu cong la LASERGATE, nguoc lai None."""
    try:
        with serial.Serial(device, 115200, timeout=0.05) as s:
            t_end = time.monotonic() + boot_wait_s
            buf = b""
            asked = False
            while time.monotonic() < t_end:
                buf += s.read(64)
                if ARDUINO_ID in buf:
                    line = buf[buf.find(ARDUINO_ID):].split(b"\n")[0]
                    return line.decode(errors="replace").strip()
                # Neu board khong reset (vd. da tat auto-reset), hoi truc tiep
                if not asked and time.monotonic() > t_end - 0.8:
                    s.write(b"ID?\n")
                    asked = True
    except (serial.SerialException, OSError):
        pass
    return None


def probe_moc(device: str, timeout_s: float = 0.6) -> bool:
    try:
        with serial.Serial(device, 9600, timeout=0.05) as s:
            s.reset_input_buffer()
            s.write(b"?R\r")
            t_end = time.monotonic() + timeout_s
            buf = b""
            while time.monotonic() < t_end:
                buf += s.read(32)
                if b"OK" in buf:
                    return True
    except (serial.SerialException, OSError):
        pass
    return False


def autodetect(want_arduino: bool = True, want_moc: bool = True, log=print) -> dict:
    """Quet tat ca cong COM. Tra ve {'arduino': port|None, 'arduino_id': str, 'moc': port|None}."""
    ports = list_serial_ports()
    ports.sort(key=lambda p: 0 if (p.vid in LIKELY_ARDUINO_VID) else 1)
    result = {"arduino": None, "arduino_id": "", "moc": None}
    log(tr("ports_found_fmt", n=len(ports), lst=", ".join(f"{p.device} ({p.description})" for p in ports)))

    if want_arduino:
        for p in ports:
            ident = probe_arduino(p.device)
            if ident:
                result["arduino"], result["arduino_id"] = p.device, ident
                log(tr("ard_found_fmt", port=p.device, id=ident))
                break
    if want_moc:
        for p in ports:
            if p.device == result["arduino"]:
                continue
            if probe_moc(p.device):
                result["moc"] = p.device
                log(tr("moc_found_fmt", port=p.device))
                break
    if want_arduino and not result["arduino"]:
        log(tr("ard_none"))
    if want_moc and not result["moc"]:
        log(tr("moc_none"))
    return result
