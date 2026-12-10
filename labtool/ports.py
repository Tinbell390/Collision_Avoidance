"""exp ports : シリアルポートの診断（ポートは開かない）。"""
from __future__ import annotations

from typing import Callable

from monitor.serial_common import EXPECTED_USB_IDS, PortInfo, SerialManager

from .exitcodes import ExitCode


def format_ports(ports: list[PortInfo]) -> str:
    lines = [
        "Serial port diagnostic (ports are not opened)",
        "-" * 96,
        f"{'Recommended':<12} {'Device':<14} {'VID:PID':<12} {'Serial':<22} Description",
        "-" * 96,
    ]
    for p in ports:
        if p.vid is not None and p.pid is not None:
            vidpid = f"{p.vid:04X}:{p.pid:04X}"
        else:
            vidpid = "unknown"
        mark = "YES *" if p.recommended else "NO"
        lines.append(f"{mark:<12} {p.device:<14} {vidpid:<12} {p.serial_number or '-':<22} {p.description}")
    lines.append("")
    lines.append("Recommended USB-serial IDs:")
    for (vid, pid), name in sorted(EXPECTED_USB_IDS.items()):
        lines.append(f"  {vid:04X}:{pid:04X}  {name}")
    if not any(p.recommended for p in ports):
        lines.append("No known USB-serial ID detected. Check the cable and the board.")
    return "\n".join(lines)


def run_ports(args=None, out: Callable[[str], None] = print) -> int:
    ports = SerialManager.diagnose_ports()
    if not ports:
        out("No serial ports detected.")
        out("Check that the USB cable supports data, reconnect the board, and check permissions.")
        out("(Linux: your user must be in the 'dialout' group; log in again after adding it.)")
        return int(ExitCode.PORT)
    out(format_ports(ports))
    return int(ExitCode.OK)
