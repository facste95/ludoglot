import unittest
from typing import Any

from translate_game.capture import gamescope_serial
from translate_game.session import Session

GAME = 620
OTHER_GAME = 400
POE2 = 2694490
MAX_APP_ID = 2**32 - 1
START = 100.0


def started(delay: int = 0) -> Session:
    session = Session()
    session.start(GAME, offline=True, delay=delay, now=START)
    return session


class SessionTest(unittest.TestCase):
    def test_menu_closed_during_the_delay_allows_capture_only_at_the_deadline(self) -> None:
        session = started(delay=5)
        self.assertFalse(session.update(GAME, True, True, START + 1))
        self.assertFalse(session.update(GAME, False, True, START + 2))
        self.assertFalse(session.update(GAME, False, True, START + 4.99))
        self.assertTrue(session.update(GAME, False, True, START + 5))

    def test_menu_closed_after_the_delay_allows_capture_at_once(self) -> None:
        session = started(delay=5)
        self.assertFalse(session.update(GAME, True, True, START + 7.99))
        self.assertTrue(session.update(GAME, False, True, START + 8))

    def test_immediate_start_still_waits_for_menu_and_model(self) -> None:
        session = started(delay=0)
        self.assertFalse(session.update(GAME, True, True, START))
        self.assertFalse(session.update(GAME, None, True, START))
        self.assertFalse(session.update(GAME, False, False, START))
        self.assertTrue(session.update(GAME, False, True, START))

    def test_stop_cancels_the_countdown_and_a_restart_counts_from_zero(self) -> None:
        session = started(delay=5)
        first_generation = session.generation
        session.stop()
        self.assertFalse(session.update(GAME, False, True, START + 6))
        session.start(GAME, offline=True, delay=5, now=START + 10)
        self.assertGreater(session.generation, first_generation)
        self.assertFalse(session.update(GAME, False, True, START + 14.99))
        self.assertTrue(session.update(GAME, False, True, START + 15))

    def test_repeated_stop_invalidates_pending_results_once(self) -> None:
        session = started()
        generation = session.generation
        session.stop()
        self.assertFalse(session.active)
        stopped_generation = session.generation
        self.assertGreater(stopped_generation, generation)
        session.stop()
        self.assertEqual(session.generation, stopped_generation)

    def test_second_start_is_refused_and_leaves_the_session_unchanged(self) -> None:
        session = started(delay=5)
        generation = session.generation
        with self.assertRaises(RuntimeError):
            session.start(OTHER_GAME, offline=True, delay=0, now=START + 1)
        self.assertEqual(session.generation, generation)
        self.assertFalse(session.update(GAME, False, True, START + 4.99))
        self.assertTrue(session.update(GAME, False, True, START + 5))

    def test_changing_or_losing_the_game_stops_the_session_for_good(self) -> None:
        for app_id in (OTHER_GAME, None):
            with self.subTest(app_id=app_id):
                session = started(delay=5)
                generation = session.generation
                self.assertTrue(session.active)
                self.assertFalse(session.update(app_id, False, True, START + 2))
                self.assertFalse(session.active)
                self.assertGreater(session.generation, generation)
                self.assertFalse(session.update(GAME, False, True, START + 6))

    def test_open_or_unknown_menu_suspends_and_invalidates_pending_results(self) -> None:
        for menu_open in (True, None):
            with self.subTest(menu_open=menu_open):
                session = started()
                self.assertTrue(session.update(GAME, False, True, START + 1))
                generation = session.generation
                self.assertFalse(session.update(GAME, menu_open, True, START + 2))
                self.assertTrue(session.active)
                self.assertGreater(session.generation, generation)
                self.assertTrue(session.update(GAME, False, True, START + 3))
                self.assertGreater(session.generation, generation)

    def test_start_requires_offline_confirmation_an_allowed_game_and_a_known_delay(self) -> None:
        refused = [(GAME, False, 0)]
        refused += [(app_id, True, 0) for app_id in (-1, 0, MAX_APP_ID + 1, POE2)]
        refused += [(GAME, True, delay) for delay in (-1, 1, 6)]
        for app_id, offline, delay in refused:
            with self.subTest(app_id=app_id, offline=offline, delay=delay):
                session = Session()
                with self.assertRaises(ValueError):
                    session.start(app_id, offline=offline, delay=delay, now=START)
                self.assertFalse(session.active)

    def test_start_accepts_the_highest_app_id(self) -> None:
        session = Session()
        session.start(MAX_APP_ID, offline=True, delay=0, now=START)
        self.assertTrue(session.update(MAX_APP_ID, False, True, START))


def node(name: str, serial: object, media_class: str = "Video/Source") -> dict[str, Any]:
    props = {"node.name": name, "media.class": media_class, "object.serial": serial}
    return {"type": "PipeWire:Interface:Node", "info": {"props": props}}


class GamescopeSerialTest(unittest.TestCase):
    def test_picks_the_gamescope_video_source_among_other_objects(self) -> None:
        others = [{"info": None}, node("webcam", 5), node("gamescope", 7, "Audio/Source")]
        nodes = [*others, node("gamescope", 42)]
        self.assertEqual(gamescope_serial(nodes), "42")

    def test_refuses_a_missing_or_ambiguous_source(self) -> None:
        lookalikes = [node("webcam", 5), node("gamescope-camera", 6)]
        for nodes in ([], lookalikes, [node("gamescope", 42), node("gamescope", 43)]):
            with self.subTest(nodes=nodes), self.assertRaises(RuntimeError):
                gamescope_serial(nodes)

    def test_refuses_an_invalid_serial(self) -> None:
        for serial in (None, 0, -1, "42 ! filesink location=frame"):
            with self.subTest(serial=serial), self.assertRaises(RuntimeError):
                gamescope_serial([node("gamescope", serial)])
