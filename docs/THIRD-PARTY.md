# Third-party components

Personal Cam's public source license is pending the owner's decision. This repository does not grant a public source license.

The development and private local build uses CPython, Tk, PyInstaller, aiohttp, aiortc, aioice, PyAV, cryptography, pywin32 and their dependencies. The package builds an inventory under `licenses/components.txt` and copies upstream notices present in installed distributions. Exact Python wheels and hashes are in `uv.lock`.

The stock Windows PyAV wheel used for the initial H.264 proof bundles a GPL-enabled FFmpeg build including libx264 and libx265. The owner package builds PyAV 19.0.2 against independently replaceable FFmpeg shared DLLs from a pinned LGPL build. Its WebRTC video encoder is VP8 and its audio encoder is Opus. The exact FFmpeg binary identity, configuration and upstream license are bundled. Public redistribution still requires verification and availability of corresponding source and notices for that FFmpeg build and the libraries linked into it. The local package is for the owner's acceptance.

- [FFmpeg licensing and checklist](https://ffmpeg.org/legal.html)
- [PyAV FFmpeg build and component versions](https://github.com/PyAV-Org/pyav-ffmpeg)
- [PyAV wheel license discussion](https://github.com/PyAV-Org/PyAV/issues/2270)
- [Pinned LGPL shared FFmpeg release](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-12-04-12-45)
- [FFmpeg corresponding source revision](https://github.com/FFmpeg/FFmpeg/commit/918444b930)
