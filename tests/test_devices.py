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


L4, R4, STEAM, A, B = 41, 42, 13, 7, 5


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
        self.shortcuts: dict[str, list[tuple[int, ...]]] = {"translate": [(549,)]}

    def copy(self) -> int:
        """The virtual pad that Steam makes for the games."""
        path = self.root / "event0"
        os.mkfifo(path)
        writer = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)
        self.devices.scan()
        return writer

    def actions(self, *reports: bytes) -> set[str]:
        for data in reports:
            os.write(self.writer, data)
        return self.devices.poll(self.shortcuts).actions

    def test_a_press_fires_once_however_long_it_is_held(self) -> None:
        self.assertEqual(self.actions(report(), report(R4), report(R4)), {"translate"})
        self.assertEqual(self.actions(report(R4)), set())
        self.assertEqual(self.actions(report(), report(R4), report()), {"translate"})

    def test_a_combination_inside_a_longer_one_answers_on_release(self) -> None:
        self.shortcuts["pause"] = [(548, 549)]
        for reports, expected in (
            ([report(), report(R4)], set()),
            ([report()], {"translate"}),
            ([report(R4), report(L4, R4)], {"pause"}),  # In any order, only the longer one.
            ([report(R4), report()], set()),
            ([report(L4), report(L4, R4), report()], {"pause"}),
            ([report(R4), report()], {"translate"}),
        ):
            self.assertEqual(self.actions(*reports), expected)

    def test_the_copy_does_not_answer_for_a_button_of_a_longer_combination(self) -> None:
        # The copy has A but not R4, so on its own it would see only the short one.
        self.shortcuts = {"translate": [(304,)], "pause": [(304, 549)]}
        writer = self.copy()
        for first in (R4, A):
            os.write(self.writer, report() + report(first))
            if first == A:
                os.write(writer, event(304))
                self.assertEqual(self.actions(), set())
            self.assertEqual(self.actions(report(A, R4)), {"pause"})
            if first == R4:
                os.write(writer, event(304))
                self.assertEqual(self.actions(), set())
            os.write(writer, event(304, 0))
            self.assertEqual(self.actions(report()), set())
        os.write(writer, event(304) + event(304, 0))
        self.assertEqual(self.actions(report(A), report()), {"translate"}, "once, not twice")
        self.assertEqual(self.actions(), set())

    def test_of_three_nested_combinations_only_the_longest_pressed_answers(self) -> None:
        self.shortcuts = {"stop": [(304,)], "pause": [(304, 549)], "translate": [(304, 548, 549)]}
        for first_up in (A, R4):
            self.assertEqual(self.actions(report(), report(A), report(A, R4)), set())
            left = R4 if first_up == A else A
            self.assertEqual(self.actions(report(left)), {"pause"})
            self.assertEqual(self.actions(report()), set())
        self.assertEqual(self.actions(report(A), report(A, R4), report(A, R4, L4)), {"translate"})
        self.assertEqual(self.actions(report()), set())
        self.assertEqual(self.actions(report(A), report()), {"stop"})

    def test_a_late_copy_of_a_combination_leaves_the_next_press_alone(self) -> None:
        self.shortcuts = {"stop": [(304,)], "pause": [(304, 305)], "translate": [(304, 305, 548)]}
        writer = self.copy()
        late = event(304) + event(305) + event(305, 0) + event(304, 0)
        self.assertEqual(self.actions(report(), report(A, B, L4)), {"translate"})
        os.write(writer, late)
        self.assertEqual(self.actions(report()), set())
        self.assertEqual(self.actions(report(A), report()), {"stop"})
        self.assertEqual(self.actions(report(A, B), report()), {"pause"})
        self.assertEqual(self.actions(report(A)), set())
        os.write(writer, late)
        self.assertEqual(self.actions(), set())
        self.assertEqual(self.actions(report()), {"stop"})

    def test_a_button_that_steam_turns_into_a_key_answers_once(self) -> None:
        self.shortcuts = {
            "pause": [(549,), (30,)],
            "translate": [(548, 549)],
            "stop": [(304, 548, 549)],
        }
        writer = self.copy()
        for then, answers in (((), {"pause"}), ((L4,), {"translate"})):
            self.assertEqual(self.actions(report(), report(R4)), set())
            os.write(writer, event(30))
            self.assertEqual(self.actions(), set(), "the pad waits for a longer combination")
            # However long it is held: the time of an echo is over.
            self.devices._fired.clear()
            os.write(writer, event(30, 0))
            self.assertEqual(self.actions(*(report(R4, b) for b in then), report()), answers)
        for held in ((), (R4,)):
            self.assertEqual(self.actions(report(), report(*held)), set())
            self.devices._fired.clear()
            os.write(writer, event(30) + event(30, 0))
            self.assertEqual(self.actions(), {"pause"}, "a later press of the key is another one")

    def test_a_button_already_down_is_not_a_press_but_can_complete_a_chord(self) -> None:
        self.shortcuts = {"pause": [(548, 549)]}
        self.assertEqual(self.actions(report(L4)), set())
        self.assertEqual(self.actions(report(L4, R4)), {"pause"})

    def test_commands_of_steam_and_other_reports_are_ignored(self) -> None:
        self.assertEqual(self.actions(report(), report(STEAM), report(STEAM, R4)), set())
        self.assertEqual(self.actions(report(R4)), set(), "Steam was released first")
        self.assertEqual(self.actions(report(), report(R4, kind=1), b"\1\0\x09"), set())

    def test_the_virtual_copy_of_the_pad_does_not_fire_again(self) -> None:
        writer = self.copy()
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

    def test_record_prefers_the_pad_to_its_copy_and_forgets_what_was_held(self) -> None:
        pad = self.root / "hidraw3"
        os.mkfifo(pad)
        writer = os.open(pad, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)

        def hold(*bits: int) -> None:
            pressed = sum(1 << bit for bit in bits)
            os.write(writer, struct.pack("<HBBIQ", 1, 9, 60, 0, pressed).ljust(64, b"\0"))

        self.devices = Devices(self.root, lambda: [pad])
        self.addCleanup(self.devices.close)
        copy = self.connect("event0")
        # A starts the recording, and it is still down. The touch screen is not a button.
        hold(7)
        os.write(copy, event(330) + event(330, 0) + event(304, 0))
        self.assertIsNone(self.devices.record())
        os.write(copy, event(305))
        self.assertIsNone(self.devices.record())
        hold()
        hold(5)
        hold(5, 42)
        self.assertIsNone(self.devices.record())
        os.write(copy, event(305, 0))
        self.assertIsNone(self.devices.record())
        hold(42)
        self.assertEqual(self.devices.record(), [305, 549])

    def test_record_refuses_more_than_four_buttons(self) -> None:
        first = self.connect("event0")
        os.write(first, b"".join(event(code) for code in range(30, 35)))
        self.assertEqual(self.devices.record(), [])
