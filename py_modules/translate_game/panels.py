"""Gather the paragraphs of one column in a single block of the overlay.

Each paragraph is still translated and placed on its own. A panel only gives them one background,
one set of sizes and the free space around them, so that a dialogue does not look like a pile of
strips. Labels of a menu stay separate, because each of them belongs to its button.
"""

from typing import Any

from .colors import distance, legible, middle
from .grouping import PROSE, Line, union

GAP = 2.8  # Line heights between two paragraphs of a column.
INSIDE = 0.8  # Share of a unit that must lie in the column.
SAME_COLOR = 48
SAME_INK = 48
SAME_SIZE = 1.2  # OCR boxes of the same font differ by the letters they contain.
WIDER = 0.6  # How much wider than its original a label can be, or how many letters.
WIDER_LETTERS = 8
TOUCHING = 0.2  # OCR boxes of two rows can overlap by this share of the lower one.

Panel = dict[str, Any]


def _shared(a: list[float], b: list[float], axis: int) -> float:
    """How much two boxes overlap across (0) or down (1). Negative when they are apart."""
    return float(min(a[axis] + a[axis + 2], b[axis] + b[axis + 2]) - max(a[axis], b[axis]))


def _hides(box: list[float], other: list[float]) -> bool:
    """Tell whether a filled box would cover a part of another one that can be noticed."""
    return all(_shared(box, other, axis) > TOUCHING * other[axis + 2] for axis in (0, 1))


def _belongs(line: Line, unit: Line) -> bool:
    """Tell whether the centre of a line is in a unit, so that its translation replaces it."""
    x, y, width, height = line["box"]
    left, top, across, down = unit["box"]
    return bool(left <= x + width / 2 <= left + across and top <= y + height / 2 <= top + down)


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
        self.units.append(unit)
        self.box = union([item["box"] for item in self.units])

    def is_panel(self) -> bool:
        prose = sum(len(unit["text"]) for unit in self.units if _is_prose(unit))
        return len(self.units) > 1 and prose > sum(len(unit["text"]) for unit in self.units) / 2

    def apart(self, others: list[Line]) -> list["_Column"]:
        """Split the column where its background would hide text that is not part of it.

        A title can stay with the paragraph below or above it, so both ways are tried.
        """
        if len(self.units) == 1 or not any(map(_is_prose, self.units)):
            return [self]
        foreign = [
            other["box"]
            for other in others
            if any(map(str.isalnum, other["text"]))
            and not any(_belongs(other, unit) for unit in self.units)
            and _hides(self.box, other["box"])
        ]
        if not foreign:
            return [self]
        ways = []
        for step in (1, -1):
            parts: list[list[Line]] = []
            for unit in self.units[::step]:
                box = union([item["box"] for item in parts[-1]] + [unit["box"]]) if parts else []
                if parts and not any(_hides(box, other) for other in foreign):
                    parts[-1].append(unit)
                else:
                    parts.append([unit])
            columns = []
            for part in parts:
                column = _Column(part[::step][0], self._zones)
                for unit in part[::step][1:]:
                    column.add(unit)
                columns.append(column)
            ways.append(columns[::step])
        return max(ways, key=lambda way: sum(len(c.units) for c in way if c.is_panel()))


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


def gather(
    units: list[Line], zones: list[dict[str, Any]], lines: list[Line] | None = None
) -> list[Panel]:
    """Mark the units of each panel with its number and return the panels, from top to bottom.

    The lines are all the text on the screen. A panel never covers the ones it does not translate.
    """
    columns: list[_Column] = []
    for unit in sorted(units, key=lambda unit: (unit["box"][1], unit["box"][0])):
        # The nearest text above, so that a label beside a title does not take its paragraph.
        near = max(
            (column for column in reversed(columns) if column.accepts(unit)),
            key=lambda column: column.box[1] + column.box[3],
            default=None,
        )
        if near:
            near.add(unit)
        else:
            columns.append(_Column(unit, zones))
    result: list[Panel] = []
    for column in (part for whole in columns for part in whole.apart(lines or units)):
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


def _growth(unit: Line) -> float:
    """How much wider each side of a label can get. Paragraphs only grow downwards."""
    if unit.get("rows") != 1 or "panel" in unit:
        return 0
    # A longer word needs a few letters more, not the whole row.
    return float(unit["box"][2] * max(WIDER, WIDER_LETTERS / len(unit["text"])))


def _sides(unit: Line, others: list[Line], area: list[float]) -> list[float]:
    """The left and right edges that the translation of a label can reach beside its original.

    Two labels in a row divide the space between them, because both translations can be longer.
    """
    box = unit["box"]
    x, _, width, height = box
    growth = _growth(unit)
    before, after = min(growth, x - area[0]), min(growth, area[0] + area[2] - x - width)
    for other in others:
        near = other["box"]
        if other is unit or near[1] >= box[1] + height or near[1] + near[3] <= box[1]:
            continue
        vertical = _shared(box, near, 1)
        gap = -_shared(box, near, 0)
        # Diagonal neighbours may share a fraction of a pixel vertically.
        # Divide the gap even then, without penalizing aligned rows whose
        # original OCR masks already touch along their horizontal edges.
        if gap < 0 and vertical <= TOUCHING * min(height, near[3]):
            continue
        # A tall adjacent panel needs a margin proportional to a row, not
        # a quarter of the entire column, which can swallow a short button.
        margin = min(max(height, near[3]), 2 * min(height, near[3])) / 4
        free = max(0, gap - margin)
        wanted = growth + _growth(other)
        if wanted <= free:
            continue
        limit = free * growth / wanted
        if near[0] + near[2] / 2 >= x + width / 2:
            after = min(after, limit)
        else:
            before = min(before, limit)
    return [x - max(0, before), x + width + max(0, after)]


def _reach(item: Line) -> list[float]:
    """The box of an item with the space that it can take on its sides."""
    x, y, width, height = item["box"]
    left, right = item.get("sides", (x, x + width))
    return [left, y, right - left, height]


def _room(item: Line, others: list[list[float]], bottom: float) -> float:
    """Height that a longer translation can take before it covers another text or its space."""
    reach = _reach(item)
    _, y, _, height = reach
    for near in others:
        if y + height <= near[1] + near[3] / 2 and _shared(reach, near, 0) > 0:
            bottom = min(bottom, near[1])
    return float(max(height, bottom - y))


def spread(units: list[Line], panels: list[Panel], lines: list[Line], area: list[float]) -> None:
    """Give each block the free space around it, so that no two translations can overlap.

    Text that is not translated, such as a price, keeps its place too.
    """
    kept = [line for line in lines if not any(_belongs(line, unit) for unit in units)]
    others = [*units, *panels, *kept]
    for unit in units:
        if unit["rows"] == 1 and "panel" not in unit:
            left, right = _sides(unit, others, area)
            # Icons and button borders have no OCR box. Keep the original mask
            # even if a shadow at the edge looked like a new background.
            x, _, width, _ = unit["box"]
            for line in lines:
                if "clearance" in line and _belongs(line, unit):
                    start, end = line["clearance"]
                    left, right = max(left, min(start, x)), min(right, max(end, x + width))
            unit["sides"] = [left, right]
    # Side limits are final now, so each neighbour has the same reach for every comparison.
    reaches = [(other, _reach(other)) for other in others]
    bottom = area[1] + area[3]
    for unit in units:
        own = panels[unit["panel"]] if "panel" in unit else None
        unit["room"] = _room(
            unit, [box for o, box in reaches if o is not unit and o is not own], bottom
        )
    for i, panel in enumerate(panels):
        panel["room"] = _room(panel, [box for o, box in reaches if o.get("panel") != i], bottom)
