import asyncio
import os
import struct
import tempfile
import unittest
from pathlib import Path

from translate_game import pad
from translate_game.devices import Devices


def event(code: int, value: int = 1, kind: int = 1) -> bytes:
    return struct.pack("@llHHi", 0, 0, kind, code, value)


def report(*bits: int, kind: int = 9) -> bytes:
    pressed = sum(1 << bit for bit in bits)
    return struct.pack("<HBBIQ", 1, kind, 60, 7, pressed).ljust(64, b"\0")


L4, R4, STEAM, A = 41, 42, 13, 7


class PadTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "hidraw3"
        os.mkfifo(self.path)
        self.writer = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, self.writer)
        self.devices = Devices(self.root, lambda: [self.path])
        self.addCleanup(self.devices.close)
        self.devices.scan()

    def actions(self, *reports: bytes) -> set[str]:
        for data in reports:
            os.write(self.writer, data)
        return self.devices.poll({"translate": [(549,)], "pause": [(548, 549)]}).actions

    def test_a_press_fires_once_however_long_it_is_held(self) -> None:
        self.assertEqual(self.actions(report(), report(R4), report(R4)), {"translate"})
        self.assertEqual(self.actions(report(R4)), set())
        self.assertEqual(self.actions(report(), report(R4), report()), {"translate"})
        self.assertEqual(self.actions(report(L4), report(L4, R4)), {"translate", "pause"})

    def test_a_button_already_down_is_not_a_press_but_can_complete_a_chord(self) -> None:
        self.assertEqual(self.actions(report(L4)), set())
        self.assertEqual(self.actions(report(L4, R4)), {"translate", "pause"})

    def test_commands_of_steam_and_other_reports_are_ignored(self) -> None:
        self.assertEqual(self.actions(report(), report(STEAM), report(STEAM, R4)), set())
        self.assertEqual(self.actions(report(R4)), set(), "Steam was released first")
        self.assertEqual(self.actions(report(), report(R4, kind=1), b"\1\0\x09"), set())

    def test_the_virtual_copy_of_the_pad_does_not_fire_again(self) -> None:
        path = self.root / "event0"
        os.mkfifo(path)
        writer = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)
        self.devices.scan()
        self.assertEqual(self.actions(report(), report(R4)), {"translate"})
        os.write(writer, event(549))
        self.assertEqual(self.actions(), set())

    def test_only_the_pad_of_the_deck_is_opened(self) -> None:
        for name, identity in (("hidraw0", pad.HID_ID), ("hidraw1", "0018:00002808:00001015")):
            folder = self.root / "sys" / name / "device"
            folder.mkdir(parents=True)
            (folder / "uevent").write_text(f"DRIVER=x\nHID_ID={identity}\n")
        self.assertEqual(pad.pads(self.root / "sys", Path("/dev")), [Path("/dev/hidraw0")])


class DrainTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_short_press_between_two_late_polls_is_kept(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "hidraw0"
            os.mkfifo(path)
            writer = os.open(path, os.O_RDWR | os.O_NONBLOCK)
            self.addCleanup(os.close, writer)
            devices = Devices(Path(name), lambda: [path])
            devices.refresh()
            os.write(writer, report() + report(A) + report())
            await asyncio.sleep(0.2)
            with self.assertRaises(BlockingIOError):
                os.read(writer, 1)
            self.assertEqual(devices.poll({"a": [(304,)]}).actions, {"a"})
            devices.close()


class DevicesTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.devices = Devices(self.root)
        self.addCleanup(self.devices.close)

    def connect(self, name: str) -> int:
        path = self.root / name
        os.mkfifo(path)
        writer = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)
        self.devices.scan()
        return writer

    def test_only_key_down_counts_and_chords_stay_on_one_device(self) -> None:
        first = self.connect("event0")
        second = self.connect("event1")
        keys = (29, 30)
        os.write(first, event(29) + event(30, 2) + event(30, kind=3) + event(330))
        os.write(second, event(30))
        shortcuts: dict[str, list[tuple[int, ...]]] = {"translate": [keys], "pause": [(31,)]}
        result = self.devices.poll(shortcuts)
        self.assertEqual((result.presses, result.actions), (2, set()))
        os.write(first, event(30) + event(30))
        self.assertEqual(self.devices.poll(shortcuts).actions, {"translate"})
        self.assertEqual(self.devices.poll(shortcuts).actions, set())
        os.write(first, event(30, 0) + event(30))
        self.assertEqual(self.devices.poll(shortcuts).actions, {"translate"})

    def test_an_action_answers_to_the_keyboard_and_to_the_pad(self) -> None:
        keyboard, pad = self.connect("event0"), self.connect("event1")
        shortcuts = {"translate": [(29, 20), (310, 308)], "stop": [(29, 31)]}
        for writer, codes, action in (
            (keyboard, (29, 20), "translate"),
            (pad, (310, 308), "translate"),
            (keyboard, (31,), "stop"),  # Ctrl is still held.
        ):
            for code in codes:
                os.write(writer, event(code))
            self.assertEqual(self.devices.poll(shortcuts).actions, {action})

    def test_unplug_discards_held_keys_and_reconnects(self) -> None:
        first = self.connect("event0")
        os.write(first, event(29))
        shortcuts = {"pause": [(29, 30)]}
        self.devices.poll(shortcuts)
        (self.root / "event0").unlink()
        self.devices.scan()
        self.assertFalse(self.devices.names)
        second = self.connect("event0")
        os.write(second, event(30))
        self.assertFalse(self.devices.poll(shortcuts).actions)
        self.devices.close()
        self.assertFalse(self.devices.names)

    def test_record_returns_only_a_completed_chord_and_stops(self) -> None:
        first = self.connect("event0")
        os.write(first, event(29) + event(30))
        self.assertIsNone(self.devices.record())
        os.write(first, event(29, 0) + event(32))
        self.assertEqual(self.devices.record(), [29, 30])
        self.assertFalse(self.devices.names)
