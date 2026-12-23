import os
import struct
import tempfile
import unittest
from pathlib import Path

from translate_game.devices import Devices


def event(code: int, value: int = 1, kind: int = 1) -> bytes:
    return struct.pack("@llHHi", 0, 0, kind, code, value)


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
