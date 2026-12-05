"""Continuous synthetic WebRTC soak on Windows. Writes only numeric summaries."""
import argparse
import asyncio
import ctypes
import json
import statistics
import sys
import time
from ipaddress import IPv4Network
from pathlib import Path

import win32api
import win32process
from aiortc import RTCBundlePolicy, RTCConfiguration, RTCPeerConnection

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / "tests")]

from personal_cam.media import make_answer, restrict_ice
from synthetic import synthetic_tracks


async def soak(seconds, high_resolution):
    phone = RTCPeerConnection(RTCConfiguration(iceServers=[], bundlePolicy=RTCBundlePolicy.MAX_BUNDLE))
    tracks = {}
    counts = {"audio": 0, "video": 0}
    times = {}
    latencies = []
    phone.on("track", lambda track: tracks.update({track.kind: track}))
    for kind in counts:
        phone.addTransceiver(kind, direction="recvonly")
    address = "127.0.0.1"
    restrict_ice(phone, address, address, (0,))
    start = time.perf_counter()
    await phone.setLocalDescription(await phone.createOffer())
    sources = synthetic_tracks(1280, 720) if high_resolution else synthetic_tracks()
    host, answer = await make_answer(
        phone.localDescription.sdp, address, address, IPv4Network("127.0.0.0/8"),
        sources, ports=(0,), allow_loopback=True,
    )

    async def drain(kind):
        while True:
            frame = await asyncio.wait_for(tracks[kind].recv(), timeout=3)
            times.setdefault(kind, time.perf_counter() - start)
            counts[kind] += 1
            if kind == "video":
                luma = frame.planes[0]
                marker = memoryview(luma)
                block = frame.width // 16
                number = sum((marker[5 * luma.line_size + bit * block + block // 2] > 125) << bit
                             for bit in range(16))
                generated = sources["video"].generated.get(number)
                if generated is not None:
                    latencies.append(asyncio.get_running_loop().time() - generated)

    try:
        await phone.setRemoteDescription(answer)
        readings = []
        cpu_start = time.process_time()

        def sample(elapsed):
            process = win32api.GetCurrentProcess()
            handles = ctypes.c_ulong()
            ctypes.windll.kernel32.GetProcessHandleCount(ctypes.c_void_p(-1), ctypes.byref(handles))
            return dict(
                elapsed=round(elapsed, 2), counts=counts.copy(), handles=handles.value,
                working_set=win32process.GetProcessMemoryInfo(process)["WorkingSetSize"],
                cpu_seconds=round(time.process_time() - cpu_start, 2),
            )

        async def measure():
            began = time.perf_counter()
            readings.append(sample(0))
            while (elapsed := time.perf_counter() - began) < seconds:
                await asyncio.sleep(min(60, seconds - elapsed))
                readings.append(sample(time.perf_counter() - began))
                print(json.dumps(readings[-1]), flush=True)

        record = asyncio.create_task(measure())
        consumers = [asyncio.create_task(drain(kind)) for kind in counts]
        try:
            await asyncio.wait({record, *consumers}, return_when=asyncio.FIRST_COMPLETED)
            await next(task for task in (record, *consumers) if task.done())
        finally:
            for task in (record, *consumers):
                task.cancel()
            await asyncio.gather(record, *consumers, return_exceptions=True)
        latency = {}
        if len(latencies) >= 2:
            latency = {"count": len(latencies), "median": statistics.median(latencies),
                       "p95": statistics.quantiles(latencies, n=100)[94]}
        print(json.dumps({"first_sample_seconds": times, "video_delivery_seconds": latency,
                          "readings": readings}), flush=True)
    finally:
        await asyncio.gather(host.close(), phone.close())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=3600)
    parser.add_argument("--720p", action="store_true", dest="high_resolution")
    args = parser.parse_args()
    asyncio.run(soak(args.seconds, args.high_resolution))
