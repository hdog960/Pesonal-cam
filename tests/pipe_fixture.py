"""Synthetic subprocess for the capture supervisor tests."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from personal_cam.capture_worker import emit


def main():
    video = bytes([90]) * (320 * 180 * 3 // 2)
    audio = bytes([55, 0]) * 960
    while True:
        now = time.monotonic_ns()
        emit(b"V", video, now, 320, 180)
        emit(b"A", audio, now)
        time.sleep(.02)


if __name__ == "__main__":
    main()
