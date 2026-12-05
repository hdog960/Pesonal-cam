# Third-party components

Personal Cam's public source license is pending the owner's decision. This repository does not grant a public source license.

The development and private local build uses CPython, Tk, PyInstaller, aiohttp, aiortc, aioice, PyAV, cryptography, pywin32 and their dependencies. The package builds an inventory under `licenses/components.txt` and copies upstream notices present in installed distributions. Exact Python wheels and hashes are in `uv.lock`.

The stock Windows PyAV wheel used for the initial H.264 proof bundles a GPL-enabled FFmpeg build. RC.2 builds PyAV 19.0.2 against independently replaceable LGPL FFmpeg 9.1 shared DLLs. The release build enables DirectShow and the codecs needed for webcam inputs and VP8/Opus WebRTC. FFmpeg networking is disabled. The Windows ZIP contains all corresponding notices and the exact FFmpeg configuration. Its companion media-source ZIP contains the exact FFmpeg, libvpx 1.17.0, Opus 1.6.1 and PyAV source archives and both build recipes.

Personal Cam uses FFmpeg libraries under the LGPL version 2.1 or later. You can replace the FFmpeg DLLs and reverse engineer Personal Cam as necessary to debug modifications to those libraries under the LGPL terms. The Winpthreads runtime comes from the checksum-pinned MSYS2 package for MinGW-w64 revision `38da246f8`. Its redistribution notice is bundled.

- [FFmpeg licensing and checklist](https://ffmpeg.org/legal.html)
- [PyAV FFmpeg build and component versions](https://github.com/PyAV-Org/pyav-ffmpeg)
- [PyAV wheel license discussion](https://github.com/PyAV-Org/PyAV/issues/2270)
- [FFmpeg 9.1 source release](https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz)
- [Winpthreads source and license](https://github.com/mingw-w64/mingw-w64/tree/38da246f8/mingw-w64-libraries/winpthreads)
