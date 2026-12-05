"""DirectShow capture in a disposable process. Output is an anonymous pipe."""
import errno
import json
import logging
import struct
import sys
import time

import av
from av.device import enumerate_input_devices

HEADER = struct.Struct("!cHHIQ")
MODES = ((1280, 720, 30), (640, 480, 30), (640, 480, 15), None)


def devices():
    found = {"video": [], "audio": []}
    try:
        installed = enumerate_input_devices("dshow")
    except OSError as error:
        # DirectShow returns EIO when an input device class is empty or
        # unavailable, including on headless Windows CI machines.
        if error.errno != errno.EIO:
            raise
        return found
    for device in installed:
        for kind in found:
            if kind in device.media_types:
                found[kind].append([device.name, device.description or device.name])
    return found


def pack_video(frame):
    packed = []
    for plane in frame.planes:
        raw = bytes(plane)
        if plane.width == plane.line_size:
            packed.append(raw)
        else:
            packed.extend(raw[start:start + plane.width] for start in
                          range(0, plane.line_size * plane.height, plane.line_size))
    return b"".join(packed)


def emit(kind, payload, time_ns=0, width=0, height=0):
    stream = sys.stdout.buffer
    stream.write(HEADER.pack(kind, width, height, len(payload), time_ns))
    stream.write(payload)
    stream.flush()


def capture(camera, microphone, index):
    mode = MODES[index]
    options = {"rtbufsize": "8388608"}
    if mode:
        width, height, fps = mode
        options.update(video_size=f"{width}x{height}", framerate=str(fps), audio_buffer_size="40")
    path = f"video={camera}:audio={microphone}"
    with av.open(path, format="dshow", options=options) as source:
        if not source.streams.video or not source.streams.audio:
            raise RuntimeError("both devices required")
        scaler = av.video.reformatter.VideoReformatter()
        resampler = av.AudioResampler(format="s16", layout="mono", rate=48000, frame_size=960)
        last_video = 0
        audio_next = None
        origins = {}
        for packet in source.demux(source.streams.video[0], source.streams.audio[0]):
            now = time.monotonic_ns()
            for frame in packet.decode():
                kind = packet.stream.type
                # Anchor each device clock to the same Windows monotonic
                # timeline. Re-anchor only on discontinuity or sustained drift.
                value = int(frame.pts * frame.time_base * 1_000_000_000) if frame.pts is not None else now
                origin = origins.get(kind, now - value)
                if abs(value + origin - now) > 140_000_000:
                    origin = now - value
                origins[kind] = origin
                timestamp = value + origin
                if kind == "video" and now - last_video >= 29_000_000:
                    last_video = now
                    factor = min(1, 1280 / frame.width, 720 / frame.height)
                    width = max(2, int(frame.width * factor) // 2 * 2)
                    height = max(2, int(frame.height * factor) // 2 * 2)
                    frame = scaler.reformat(frame, width, height, format="yuv420p")
                    emit(b"V", pack_video(frame), timestamp, width, height)
                elif kind == "audio":
                    if audio_next is None or abs(audio_next - timestamp) > 140_000_000:
                        audio_next = timestamp
                    # Capture timestamps can jitter even with contiguous samples.
                    # The resampler's FIFO expects an exact input sample clock.
                    frame.pts = None
                    for output in resampler.resample(frame):
                        emit(b"A", bytes(output.planes[0])[:1920], audio_next)
                        audio_next += 20_000_000


def main():
    logging.disable(logging.CRITICAL)
    av.logging.set_level(av.logging.PANIC)
    try:
        if len(sys.argv) == 2 and sys.argv[1] == "list":
            print(json.dumps(devices()))
            return 0
        if len(sys.argv) == 5 and sys.argv[1] == "capture":
            capture(sys.argv[2], sys.argv[3], int(sys.argv[4]))
            return 1
    except (Exception, KeyboardInterrupt):
        # Keep capture diagnostics local and generic. FFmpeg exceptions can
        # include device identifiers, and stdout carries only framed media.
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
