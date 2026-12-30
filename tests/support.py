"""Helpers shared by the tests."""

import asyncio
import sys
import unittest

from translate_game.live import Blocks

# Scripts used as programs, signals, process groups and links that need no permission.
needs_unix = unittest.skipIf(sys.platform == "win32", "Needs Linux or macOS")


async def settled(blocks: Blocks) -> None:
    """Wait until nothing on screen still waits for its translation."""
    while blocks._pending and not blocks._failed and not blocks._closed:
        if blocks._jobs:
            await asyncio.wait(list(blocks._jobs))
        else:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0)


class Awake:
    """What a session asks of a local model that never rests."""

    asleep = waking = False

    def touch(self) -> None:
        pass

    async def rest(self) -> None:
        pass
