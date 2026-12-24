"""Read the screen on request. SteamOS runs this file with its own Python, which has GStreamer.

Gamescope can crash when a PipeWire client leaves or holds on to its buffers (#2641). So one
connection serves every session, its stream is active only while a frame is being read, and the
end of standard input closes it in order.
"""

import os
import signal
import struct
import sys
import time
from importlib import import_module
from typing import Any

WIDTH, HEIGHT = 1280, 800
REPLY = struct.Struct("<I")
POLL_NS = 200_000_000
FRAME_SECONDS = 5.0  # Then the reader gives up and the next request opens another.
# The first frames after a pause can still show what was on screen before it.
STALE_FRAMES = 2


class Reader:
    def __init__(self, gst: Any, serial: int) -> None:
        self.gst = gst
        self.used = False
        self.pipeline = gst.parse_launch(
            f"pipewiresrc name=source target-object={serial} keepalive-time=250 do-timestamp=true "
            "stream-properties=p,node.dont-fallback=(string)true "
            "! queue max-size-buffers=1 leaky=downstream "
            "! videoscale add-borders=false ! videoconvert "
            f"! video/x-raw,format=RGB,width={WIDTH},height={HEIGHT},pixel-aspect-ratio=1/1 "
            "! appsink name=sink max-buffers=1 drop=true sync=false"
        )
        self.source = self.pipeline.get_by_name("source")
        self.sink = self.pipeline.get_by_name("sink")

    def _check(self) -> None:
        kinds = self.gst.MessageType.ERROR | self.gst.MessageType.EOS
        if self.pipeline.get_bus().pop_filtered(kinds):
            raise RuntimeError("Screen unavailable")

    def _sample(self, deadline: float) -> Any:
        while time.monotonic() < deadline:
            self._check()
            if sample := self.sink.emit("try-pull-sample", POLL_NS):
                return sample
        raise RuntimeError("No frames")

    def frame(self) -> bytes:
        self._check()
        if self.used:
            # A paused pipewiresrc stays unlocked and would refuse to play again.
            self.source.send_event(self.gst.Event.new_flush_start())
            self.source.send_event(self.gst.Event.new_flush_stop(True))
        self.used = True
        if self.pipeline.set_state(self.gst.State.PLAYING) == self.gst.StateChangeReturn.FAILURE:
            raise RuntimeError("Screen unavailable")
        deadline = time.monotonic() + FRAME_SECONDS
        try:
            for _ in range(STALE_FRAMES):
                self._sample(deadline)
            buffer = self._sample(deadline).get_buffer()
            return bytes(buffer.extract_dup(0, buffer.get_size()))
        finally:
            self.pipeline.set_state(self.gst.State.PAUSED)

    def close(self) -> None:
        self.pipeline.set_state(self.gst.State.PAUSED)
        self.pipeline.get_state(POLL_NS)
        self.pipeline.set_state(self.gst.State.NULL)


def main() -> None:
    gi: Any = import_module("gi")
    gi.require_version("Gst", "1.0")
    gst: Any = import_module("gi.repository.Gst")
    gst.init(None)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())
    reader = Reader(gst, int(sys.argv[1]))
    try:
        while len(request := sys.stdin.buffer.read(REPLY.size)) == REPLY.size:
            # No name keeps the picture while waiting for the next request.
            sys.stdout.buffer.write(request + reader.frame())
            sys.stdout.buffer.flush()
    except (BrokenPipeError, RuntimeError):
        # Nothing is left to flush at exit.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    finally:
        reader.close()


if __name__ == "__main__":
    main()
