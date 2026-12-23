"""Helpers shared by the tests."""

import asyncio

from translate_game.live import Blocks


async def settled(blocks: Blocks) -> None:
    """Wait until nothing on screen still waits for its translation."""
    while blocks._pending and not blocks._failed and not blocks._closed:
        if blocks._jobs:
            await asyncio.wait(list(blocks._jobs))
        else:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0)
