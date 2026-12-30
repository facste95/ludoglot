"""Tell from the pixels whether the page behind the translations is still the same.

The screen of a Deck is captured with the translations on it, so they have to leave it before the
text is read again. While nothing around them changes, that would only make them blink.
Only how bright the parts of each tile are is kept, never a picture.
"""

from collections.abc import Iterable, Sequence

from .screen_reader import HEIGHT, WIDTH

TILE = 40  # Pixels. About one word.
ACROSS, DOWN = WIDTH // TILE, HEIGHT // TILE
ROWS = 2  # One row of pixels out of two is enough to see a letter.
FADED = 24  # A page that comes slowly, a little at each look, is past this before it is read.
PARTS = 4  # Of a tile across, and half as many down. Each keeps only how bright it is.
NOISE = 2  # Levels out of 255. Games move a still background by less, no letter does.
DRIFT = 8  # The same between two pictures seconds apart, as slow smoke moves more.
CHANGED = 3  # Tiles. Less is a clock, a counter or a cursor.
REPLACED = 8  # Tiles away from the translations, which can be a little wider than expected.
CALM = 0.8  # Part of the tiles around the texts that must be still.
QUIET = 0.7  # Part of the whole area. A subtitle over a moving scene is not noticed.
LITTLE = 0.25  # Part of them that may change while the rest of the page is surely the same.
LOOKS = 2  # Comparisons without a change before a tile counts as still.


Print = tuple[float, ...]


def prints(pixels: bytes) -> list[Print]:
    """How bright each part of each tile is, in a picture of the whole screen."""
    stride = len(pixels) // HEIGHT
    # Whole rows are added at once, as one long number that has room for each sum.
    room = int.from_bytes(b"\xff\0" * (stride // 2), "little")
    part = stride // 2 // ACROSS // PARTS
    height = TILE * 2 // PARTS
    bands = []
    for top in range(0, HEIGHT, height):
        rows = (pixels[y * stride : (y + 1) * stride] for y in range(top, top + height, ROWS))
        added = sum(int.from_bytes(row, "little") & room for row in rows)
        values = memoryview(added.to_bytes(stride, "little")).cast("H")
        level = part * height // ROWS
        bands.append([sum(values[x : x + part]) / level for x in range(0, len(values), part)])
    down = TILE // height
    return [
        tuple(value for band in bands[row : row + down] for value in band[left : left + PARTS])
        for row in range(0, len(bands), down)
        for left in range(0, ACROSS * PARTS, PARTS)
    ]


def _same(old: Print, new: Print, limit: int = NOISE) -> bool:
    return old == new or all(abs(a - b) <= limit for a, b in zip(old, new, strict=True))


def _tiles(box: Sequence[float], around: int = 1) -> set[int]:
    """The tiles under a box, a fraction of the screen, and the ones around it."""
    x, y, width, height = box
    left, right = int(x * ACROSS) - around, int((x + width) * ACROSS) + around
    top, bottom = int(y * DOWN) - around, int((y + height) * DOWN) + around
    return {
        row * ACROSS + column
        for row in range(max(0, top), min(DOWN, bottom + 1))
        for column in range(max(0, left), min(ACROSS, right + 1))
    }


class Still:
    def __init__(self, area: Sequence[float]) -> None:
        self._area = _tiles(area, 0)
        self._texts: list[str] = []
        self._near: set[int] = set()
        self._covered: set[int] = set()
        self._restless: set[int] = set()  # Changed before without a new text, as a blinking button.
        self._clean: Sequence[Print] = []  # The last picture without translations.
        self._fixed: set[int] | None = None  # What was the same in the last two of them.
        self._last: Sequence[Print] = []
        self._first: list[Print] = []  # What each tile was after its last sudden change.
        self._same = [0] * (ACROSS * DOWN)
        self.elsewhere = False  # The last change was away from most of the texts.

    def forget(self) -> None:
        self._clean, self._fixed = [], None

    def read(self, screen: Sequence[Print]) -> None:
        """Take the tiles of a picture without translations."""
        old, self._clean = self._clean, screen
        self._fixed = (
            {i for i in self._area if _same(old[i], screen[i])} if old and screen else None
        )

    def cover(
        self, texts: list[str], boxes: Iterable[Sequence[float]], covers: Iterable[Sequence[float]]
    ) -> None:
        """The translations of these texts are on screen from now on, as wide as the covers."""
        if texts != self._texts:
            self._restless.clear()
        self._texts = texts
        self._near = self._area & set().union(*map(_tiles, boxes))
        self._covered = set().union(*map(_tiles, covers)) | self._near
        self._last = []
        self._same = [0] * (ACROSS * DOWN)

    @property
    def calm(self) -> bool:
        """Tell whether new text around the translations would be noticed."""
        still = sum(self._same[i] >= LOOKS for i in self._near)
        return bool(self._near) and still >= CALM * len(self._near)

    @property
    def quiet(self) -> bool:
        """Tell whether new text would be noticed almost everywhere, not only near the old one."""
        still = sum(self._same[i] >= LOOKS for i in self._area)
        return self.calm and still >= QUIET * len(self._area)

    def _replaced(self, now: Sequence[Print], *, most: bool = False) -> bool:
        """Tell whether the page has changed while its translation was being prepared."""
        away = (self._area if self._fixed is None else self._fixed) - self._covered - self._restless
        found = {i for i in away if self._clean and not _same(self._clean[i], now[i], DRIFT)}
        self._restless |= found
        # Without a second picture nobody knows what moves by itself.
        few = self._fixed is not None and not most
        return len(found) >= (REPLACED if few else max(1, len(away) // 2))

    def changed(self, now: Sequence[Print]) -> bool:
        """Tell whether the page behind the translations is no longer the one that was read."""
        calm = self.calm
        last, self._last = self._last, now
        if not last:
            self.elsewhere = False
            self._first = list(now)
            return self._replaced(now)
        # Nothing was still for long enough, but a whole page that goes away is always noticed.
        gone = not calm and self._replaced(now, most=True)
        found = set()
        faded = 0
        for i in self._area:
            if _same(last[i], now[i]):
                self._same[i] += 1
                faded += i not in self._covered and not _same(self._first[i], now[i], FADED)
                continue
            self._first[i] = now[i]
            if self._same[i] >= LOOKS:
                found.add(i)
            self._same[i] = 0
        gone = gone or faded >= REPLACED
        found -= self._restless
        self.elsewhere = not gone and len(found & self._near) <= LITTLE * len(self._near)
        self._restless |= found
        return gone or (calm and len(found) >= CHANGED)
