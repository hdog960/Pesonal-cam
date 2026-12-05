import asyncio
import errno
import sys
from pathlib import Path

import pytest
from av import VideoFrame
from aiortc.mediastreams import MediaStreamError

from personal_cam.capture import Capture, CaptureTrack, unpack_video
from personal_cam import capture_worker
from personal_cam.capture_worker import pack_video


def test_video_pipe_carries_only_visible_planes():
    original = VideoFrame(642, 480, "yuv420p")
    for n, plane in enumerate(original.planes):
        plane.update(bytes([40 + 10 * n]) * plane.buffer_size)
    packed = pack_video(original)
    assert len(packed) == 642 * 480 * 3 // 2
    decoded = unpack_video(642, 480, packed)
    assert pack_video(decoded) == packed


def test_directshow_without_capture_devices_returns_empty_lists(monkeypatch):
    def no_devices(_):
        raise OSError(errno.EIO, "DirectShow capture classes unavailable")

    monkeypatch.setattr(capture_worker, "enumerate_input_devices", no_devices)
    assert capture_worker.devices() == {"video": [], "audio": []}


@pytest.mark.asyncio
async def test_slow_consumer_only_gets_latest_video_and_stop_clears_frames():
    track = CaptureTrack("video")
    for frame in range(100):
        track.put(frame)
    assert await track.recv() == 99
    track.put(100)
    track.stop()
    with pytest.raises(MediaStreamError):
        await track.recv()


@pytest.mark.asyncio
async def test_audio_queue_drops_oldest_at_limit():
    track = CaptureTrack("audio")
    for frame in range(100):
        track.put(frame)
    assert await track.recv() == 94


@pytest.mark.asyncio
async def test_50_start_stop_cycles_release_worker_and_tracks():
    capture = Capture(lambda: [sys.executable, str(Path(__file__).with_name("pipe_fixture.py"))])
    async with asyncio.timeout(90):
        for _ in range(50):
            await capture.start("generated camera", "generated microphone")
            tracks = capture.subscribe().copy()
            audio, video = await asyncio.gather(tracks["audio"].recv(), tracks["video"].recv())
            assert audio.samples == 960 and video.width == 320
            child = capture.child
            await capture.stop()
            assert child.returncode is not None and not capture.healthy
            assert all(track.readyState == "ended" for track in tracks.values())


@pytest.mark.asyncio
async def test_capture_worker_loss_reports_unhealthy_and_allows_recapture():
    capture = Capture(lambda: [sys.executable, str(Path(__file__).with_name("pipe_fixture.py"))])
    async with asyncio.timeout(12):
        try:
            await capture.start("generated camera", "generated microphone")
            child = capture.child
            child.kill()
            await capture.reader
            assert not capture.healthy
            await capture.stop()
            await capture.start("generated camera", "generated microphone")
            assert capture.healthy and capture.child is not child
        finally:
            await capture.stop()
