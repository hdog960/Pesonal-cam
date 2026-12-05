"""Bounded live capture and cancellation-safe ownership of the media worker."""
import asyncio
import json
import subprocess
import sys
import time
from collections import deque
from fractions import Fraction
from pathlib import Path

import win32api
import win32con
import win32job
from aiortc import MediaStreamTrack
from aiortc.mediastreams import MediaStreamError
from av import AudioFrame, VideoFrame

from personal_cam.capture_worker import HEADER, MODES

CAPTURE_ERROR = (
    "Camera or microphone unavailable. Check both selections, USB connections, "
    "Windows camera and microphone privacy settings, and other apps using either device."
)


def worker_command():
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).with_name("PersonalCamCapture.exe"))]
    return [sys.executable, str(Path(__file__).with_name("capture_worker.py"))]


async def enumerate_devices():
    child = await asyncio.create_subprocess_exec(
        *worker_command(), "list", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        output, _ = await asyncio.wait_for(child.communicate(), 8)
        if child.returncode:
            raise RuntimeError("Windows could not list camera and microphone devices.")
        return json.loads(output)
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()


def unpack_video(width, height, payload):
    frame = VideoFrame(width, height, "yuv420p")
    offset = 0
    for plane in frame.planes:
        size = plane.width * plane.height
        data = payload[offset:offset + size]
        offset += size
        if plane.width != plane.line_size:
            padding = bytes(plane.line_size - plane.width)
            data = b"".join(data[i:i + plane.width] + padding
                            for i in range(0, size, plane.width))
        plane.update(data)
    return frame


class CaptureTrack(MediaStreamTrack):
    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        self.queue = deque(maxlen=1 if kind == "video" else 6)
        self.changed = asyncio.Event()

    def put(self, frame):
        if self.readyState == "live":
            self.queue.append(frame)
            self.changed.set()

    async def recv(self):
        while self.readyState == "live":
            if self.queue:
                return self.queue.popleft()
            self.changed.clear()
            await self.changed.wait()
        raise MediaStreamError

    def stop(self):
        super().stop()
        self.queue.clear()
        self.changed.set()


def _job_for(pid):
    job = win32job.CreateJobObject(None, "")
    try:
        limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
        process = win32api.OpenProcess(win32con.PROCESS_TERMINATE | win32con.PROCESS_SET_QUOTA, False, pid)
        try:
            win32job.AssignProcessToJobObject(job, process)
        finally:
            process.Close()
        return job
    except BaseException:
        job.Close()
        raise


class Capture:
    def __init__(self, command=worker_command):
        self.command = command
        self.child = self.job = self.reader = None
        self.last = {}
        self.tracks = {}
        self.clock = 0

    @property
    def healthy(self):
        now = time.monotonic()
        return self.reader is not None and not self.reader.done() and all(
            now - self.last.get(kind, 0) < 3 for kind in ("audio", "video")
        )

    async def start(self, camera, microphone):
        if not camera or not microphone:
            raise RuntimeError(CAPTURE_ERROR)
        await self.stop()
        for index in range(len(MODES)):
            try:
                self.clock = time.monotonic_ns()
                self.child = await asyncio.create_subprocess_exec(
                    *self.command(), "capture", camera, microphone, str(index),
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW, limit=128 * 1024,
                )
                self.job = _job_for(self.child.pid)
                self.reader = asyncio.create_task(self._read())
                deadline = time.monotonic() + 4
                while not self.reader.done() and time.monotonic() < deadline:
                    if self.healthy:
                        return
                    await asyncio.sleep(.05)
            except OSError:
                pass
            except BaseException:
                await self.stop()
                raise
            await self.stop()
        raise RuntimeError(CAPTURE_ERROR)

    def subscribe(self):
        self.unsubscribe()
        self.tracks = {kind: CaptureTrack(kind) for kind in ("audio", "video")}
        return self.tracks

    def unsubscribe(self):
        for track in self.tracks.values():
            track.stop()
        self.tracks.clear()

    async def _read(self):
        reader = self.child.stdout
        points = {"audio": -960, "video": -1}
        try:
            while True:
                kind, width, height, size, stamp = HEADER.unpack(await reader.readexactly(HEADER.size))
                if kind == b"V" and 2 <= width <= 1280 and 2 <= height <= 720 \
                        and width % 2 == height % 2 == 0 and size == width * height * 3 // 2:
                    name, rate, step = "video", 90000, 1
                elif kind == b"A" and size == 1920:
                    name, rate, step = "audio", 48000, 960
                else:
                    return
                data = await reader.readexactly(size)
                self.last[name] = time.monotonic()
                track = self.tracks.get(name)
                if not track:
                    continue
                if name == "video":
                    frame = unpack_video(width, height, data)
                else:
                    frame = AudioFrame(format="s16", layout="mono", samples=960)
                    frame.planes[0].update(data)
                    frame.sample_rate = 48000
                pts = max(points[name] + step, (stamp - self.clock) * rate // 1_000_000_000)
                points[name] = pts
                frame.pts = pts
                frame.time_base = Fraction(1, rate)
                track.put(frame)
        except asyncio.IncompleteReadError:
            return

    async def stop(self):
        self.unsubscribe()
        if self.child:
            if self.child.returncode is None:
                try:
                    self.child.kill()
                except ProcessLookupError:
                    pass
            if self.job:
                self.job.Close()
                self.job = None
            # Keep draining stdout until the killed child's pipe reaches EOF.
            # Cancelling a paused pipe before wait() can strand the subprocess.
            if self.reader is None or self.reader.done():
                await self.child.communicate()
            else:
                await asyncio.gather(self.reader, return_exceptions=True)
                await self.child.wait()
        if self.reader:
            self.reader.cancel()
            await asyncio.gather(self.reader, return_exceptions=True)
        self.child = self.reader = None
        self.last.clear()
