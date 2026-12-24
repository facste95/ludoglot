"""One explicit offline game selection, independent of the platform UI."""

POE2 = 2694490


def valid_game(app_id: object) -> bool:
    return type(app_id) is int and 0 < app_id < 2**32 and app_id != POE2


class Session:
    def __init__(self) -> None:
        self._app: int | None = None
        self._deadline = 0.0
        self._reading = False
        self.generation = 0

    @property
    def active(self) -> bool:
        return self._app is not None

    def start(self, app_id: int, offline: bool, delay: int, now: float) -> None:
        if self.active:
            raise RuntimeError("The session has already started")
        if not valid_game(app_id) or offline is not True:
            raise ValueError("Select a supported offline game")
        if type(delay) is not int or delay not in (0, 5):
            raise ValueError("Invalid delay")
        self._app = app_id
        self._deadline = now + delay
        self.generation += 1

    def update(self, app_id: int | None, menu_open: bool | None, ready: bool, now: float) -> bool:
        if not valid_game(app_id) or app_id != self._app:
            self.stop()
            return False
        allowed = menu_open is False and ready is True and now >= self._deadline
        if self._reading and not allowed:
            self.generation += 1
        self._reading = allowed
        return allowed

    def pause(self) -> None:
        if self._reading:
            self._reading = False
            self.generation += 1

    def stop(self) -> None:
        if self.active:
            self._app = None
            self._reading = False
            self.generation += 1
