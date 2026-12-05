import asyncio
import math
from array import array
from fractions import Fraction

from aiortc import AudioStreamTrack, VideoStreamTrack
from av import AudioFrame, VideoFrame


class ColorBars(VideoStreamTrack):
    async def recv(self):
        pts, time_base = await self.next_timestamp()
        frame = VideoFrame(320, 180, "yuv420p")
        offset = pts // 3000
        bars = bytes(28 + ((x // 40 + offset) % 8) * 26 for x in range(320))
        frame.planes[0].update(bars * 180)
        for plane in frame.planes[1:]:
            plane.update(bytes([128]) * plane.buffer_size)
        frame.pts = pts
        frame.time_base = time_base
        return frame


class TestTone(AudioStreamTrack):
    def __init__(self):
        super().__init__()
        self.samples = 0
        self.origin = None

    async def recv(self):
        loop = asyncio.get_running_loop()
        if self.origin is None:
            self.origin = loop.time()
        await asyncio.sleep(max(0, self.origin + self.samples / 48000 - loop.time()))
        frame = AudioFrame(format="s16", layout="mono", samples=960)
        tone = array("h", (int(7000 * math.sin(i * 2 * math.pi * 440 / 48000))
                           for i in range(self.samples, self.samples + 960)))
        frame.planes[0].update(tone.tobytes())
        frame.sample_rate = 48000
        frame.time_base = Fraction(1, 48000)
        frame.pts = self.samples
        self.samples += 960
        return frame


def synthetic_tracks():
    return {"video": ColorBars(), "audio": TestTone()}
