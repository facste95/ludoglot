"""The buttons of the Steam Deck itself, read from its HID reports without root.

Steam shows games a virtual pad without the back buttons, and reports no button to plugins while
a game is in front. Reading here is passive: Steam and the game still receive every button.
"""

import struct
from collections.abc import Iterator
from pathlib import Path

HID_ID = "0003:000028DE:00001205"
REPORT_BYTES = 64
REPORTS_KEPT = 64  # By the kernel for each reader. The pad sends 250 a second.
# Version 1, type 9: the state of the controls. The buttons follow a counter.
HEADER = struct.Struct("<HBBIQ")
VERSION, STATE = 1, 9
# Bits of the report to Linux button codes, the ones of devices.PAD.
BUTTONS = {
    0: 313,  # R2
    1: 312,  # L2
    2: 311,  # R1
    3: 310,  # L1
    4: 308,  # Y
    5: 305,  # B
    6: 307,  # X
    7: 304,  # A
    8: 544,  # D-pad up
    9: 547,  # D-pad right
    10: 546,  # D-pad left
    11: 545,  # D-pad down
    12: 314,  # View
    14: 315,  # Menu
    15: 550,  # L5
    16: 551,  # R5
    17: 289,  # Left pad click
    18: 290,  # Right pad click
    22: 317,  # L3
    26: 318,  # R3
    41: 548,  # L4
    42: 549,  # R4
}
# Steam and Quick Access. With one of them held, the other buttons are commands of Steam.
SYSTEM = 1 << 13 | 1 << 50


def pads(root: Path = Path("/sys/class/hidraw"), dev: Path = Path("/dev")) -> list[Path]:
    found = []
    for path in root.glob("hidraw[0-9]*"):
        try:
            description = (path / "device" / "uevent").read_text()
        except OSError:
            continue
        if f"HID_ID={HID_ID}" in description.splitlines():
            found.append(dev / path.name)
    return found


def buttons(report: bytes) -> int | None:
    """The pressed buttons, or nothing for a report of another kind."""
    if len(report) != REPORT_BYTES:
        return None
    version, kind, _, _, pressed = HEADER.unpack_from(report)
    return int(pressed) if (version, kind) == (VERSION, STATE) else None


def changes(before: int, after: int) -> Iterator[tuple[int, int]]:
    """Linux code and value, 1 or 0, of every button that changed. Releases come first."""
    for down in (0, 1):
        if down and after & SYSTEM:
            return
        changed = (after & ~before) if down else (before & ~after)
        for bit, code in BUTTONS.items():
            if changed >> bit & 1:
                yield code, down
