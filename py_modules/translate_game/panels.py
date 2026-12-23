"""Gather the paragraphs of one column in a single block of the overlay.

Each paragraph is still translated and placed on its own. A panel only gives them one background,
one set of sizes and the free space around them, so that a dialogue does not look like a pile of
strips. Labels of a menu stay separate, because each of them belongs to its button.
"""

from typing import Any

from .colors import distance, legible, middle
from .grouping import PROSE, Line

GAP = 2.8  # Line heights between two paragraphs of a column.
INSIDE = 0.8  # Share of a unit that must lie in the column.
SAME_COLOR = 48
SAME_INK = 48
SAME_SIZE = 1.2  # OCR boxes of the same font differ by the letters they contain.

Panel = dict[str, Any]


def _is_prose(unit: Line) -> bool:
    return unit["rows"] > 1 or "lead" in unit or len(unit["text"]) > PROSE


class _Column:
    def __init__(self, unit: Line, zones: list[dict[str, Any]]) -> None:
        self.units = [unit]
        self.box = list(unit["box"])
        self._zones = zones

    def _unit(self, unit: Line) -> str:
        return str(self._zones[unit["zone"]]["unit"]) if "zone" in unit else ""

    def accepts(self, unit: Line) -> bool:
        last = self.units[-1]
        titled = "title" in (unit.get("role"), last.get("role"))
        if not titled and "line" in (self._unit(unit), self._unit(last)):
            return False
        same_zone = "zone" in unit and unit["zone"] == last.get("zone")
        x, y, width, height = self.box
        left, top, across, _ = unit["box"]
        limit = GAP * max(unit["line"], last["line"])
        if not -last["line"] <= top - y - height <= limit:
            return False
        shared = min(x + width, left + across) - max(x, left)
        if shared < INSIDE * min(width, across):
            return False
        a, b = unit.get("background"), last.get("background")
        return same_zone or not (a and b) or distance(a, b) <= SAME_COLOR

    def add(self, unit: Line) -> None:
        x, y, width, height = self.box
        left, top, across, down = unit["box"]
        right, bottom = max(x + width, left + across), max(y + height, top + down)
        self.box = [min(x, left), min(y, top)]
        self.box += [right - self.box[0], bottom - self.box[1]]
        self.units.append(unit)

    def is_panel(self) -> bool:
        prose = sum(len(unit["text"]) for unit in self.units if _is_prose(unit))
        return len(self.units) > 1 and prose > sum(len(unit["text"]) for unit in self.units) / 2


def _even(units: list[Line], key: str, values: list[Any], same: Any, middle_of: Any) -> None:
    """Give one value to the units that differ only by the noise of the reading."""
    groups: list[list[int]] = []
    for i, value in enumerate(values):
        if value is None:
            continue
        for group in groups:
            if same(values[group[0]], value):
                group.append(i)
                break
        else:
            groups.append([i])
    for group in groups:
        shared = middle_of([values[i] for i in group])
        for i in group:
            units[i][key] = shared


def _look(column: _Column, zones: list[dict[str, Any]]) -> str | None:
    """One background for the whole panel. Also evens the ink and the size of its units."""
    units = column.units
    prose = [unit for unit in units if _is_prose(unit)]
    height = sorted(unit["line"] for unit in prose)[len(prose) // 2]
    for unit in prose:
        unit["line"] = height
    labels = [unit for unit in units if not _is_prose(unit)]
    _even(
        labels,
        "line",
        [unit["line"] for unit in labels],
        lambda a, b: max(a, b) <= SAME_SIZE * min(a, b),
        lambda found: sorted(found)[len(found) // 2],
    )
    _even(
        units,
        "ink",
        [unit.get("ink") for unit in units],
        lambda a, b: distance(a, b) <= SAME_INK,
        middle,
    )
    measured = middle(unit["background"] for unit in units if "background" in unit)
    learned = next(
        (zones[u["zone"]] for u in units if "zone" in u and zones[u["zone"]].get("background")), {}
    )
    known = learned.get("background")
    if known and (learned.get("fixed") or not measured or distance(known, measured) <= SAME_COLOR):
        return str(known)
    return measured


def gather(units: list[Line], zones: list[dict[str, Any]]) -> list[Panel]:
    """Mark the units of each panel with its number and return the panels, from top to bottom."""
    columns: list[_Column] = []
    for unit in sorted(units, key=lambda unit: (unit["box"][1], unit["box"][0])):
        for column in reversed(columns):
            if column.accepts(unit):
                column.add(unit)
                break
        else:
            columns.append(_Column(unit, zones))
    result: list[Panel] = []
    for column in columns:
        if not column.is_panel():
            continue
        background = _look(column, zones)
        for unit in column.units:
            unit["panel"] = len(result)
            if background:
                unit["background"] = background
        panel: Panel = {"box": column.box, "count": len(column.units)}
        result.append(panel | ({"background": background} if background else {}))
    return result


def inks(units: list[Line], zones: list[dict[str, Any]]) -> None:
    """Choose the text colour of each unit: what the user fixed, or a readable game colour."""
    for unit in units:
        zone = zones[unit["zone"]] if "zone" in unit else {}
        ink = unit.pop("ink", None)
        if zone.get("fixed"):
            unit["color"] = zone.get("color") or ink
            if zone.get("background"):
                unit["background"] = zone["background"]
            if unit["color"] is None:
                del unit["color"]
            continue
        ink = ink or zone.get("color")
        if "background" in unit:
            unit["color"] = legible(ink, unit["background"])
        elif ink:
            unit["color"] = ink
