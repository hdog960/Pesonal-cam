import asyncio
import math
from array import array
from fractions import Fraction

from aiortc import AudioStreamTrack, VideoStreamTrack
from av import AudioFrame, VideoFrame


class ColorBars(VideoStreamTrack):
    def __init__(self, width=320, height=180):
        super().__init__()
        self.width = width
        self.height = height
        self.generated = {}

    async def recv(self):
        pts, time_base = await self.next_timestamp()
        offset = pts // 3000
        frame = VideoFrame(self.width, self.height, "yuv420p")
        stripe = self.width // 8
        bars = b"".join(bytes([28 + ((x + offset) % 8) * 26]) * stripe for x in range(8))
        block = self.width // 16
        marker = b"".join(bytes([230 if offset & (1 << bit) else 20]) * block for bit in range(16))
        frame.planes[0].update(marker * 12 + bars * (self.height - 12))
        for plane in frame.planes[1:]:
            plane.update(bytes([128]) * plane.buffer_size)
        frame.pts = pts
        frame.time_base = time_base
        self.generated[offset & 65535] = asyncio.get_running_loop().time()
        if len(self.generated) > 600:
            del self.generated[next(iter(self.generated))]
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


def synthetic_tracks(width=320, height=180):
    return {"video": ColorBars(width, height), "audio": TestTone()}
