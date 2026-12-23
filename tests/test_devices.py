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
        result = self.devices.poll(keys, (31,))
        self.assertEqual((result.presses, result.translate, result.pause), (2, False, False))
        os.write(first, event(30) + event(30))
        self.assertTrue(self.devices.poll(keys, ()).translate)
        self.assertFalse(self.devices.poll(keys, ()).translate)
        os.write(first, event(30, 0) + event(30))
        self.assertTrue(self.devices.poll(keys, ()).translate)

    def test_unplug_discards_held_keys_and_reconnects(self) -> None:
        first = self.connect("event0")
        os.write(first, event(29))
        self.devices.poll((), (29, 30))
        (self.root / "event0").unlink()
        self.devices.scan()
        self.assertFalse(self.devices.names)
        second = self.connect("event0")
        os.write(second, event(30))
        self.assertFalse(self.devices.poll((), (29, 30)).pause)
        self.devices.close()
        self.assertFalse(self.devices.names)

    def test_record_returns_only_a_completed_chord_and_stops(self) -> None:
        first = self.connect("event0")
        os.write(first, event(29) + event(30))
        self.assertIsNone(self.devices.record())
        os.write(first, event(29, 0) + event(32))
        self.assertEqual(self.devices.record(), [29, 30])
        self.assertFalse(self.devices.names)
