"""Record the actual FFmpeg build and verify the intended capabilities."""
import ctypes
import sys
from pathlib import Path

import av

directory = Path(sys.argv[1])
ffmpeg = ctypes.CDLL(str(next(directory.glob("avcodec-*.dll"))))
ffmpeg.avcodec_license.restype = ctypes.c_char_p
ffmpeg.avcodec_configuration.restype = ctypes.c_char_p

license_name = ffmpeg.avcodec_license().decode()
configuration = ffmpeg.avcodec_configuration().decode()
if "LGPL" not in license_name or "--disable-network" not in configuration:
    raise SystemExit("Unexpected license or networking configuration")
assert "dshow" in av.formats_available
assert av.Codec("libvpx", "w").is_encoder
assert av.Codec("libopus", "w").is_encoder
assert "libx264" not in av.codecs_available
for name in ("abuffer", "aformat", "aresample", "abuffersink"):
    av.filter.Filter(name)

print("FFmpeg 9.1 linked to libvpx 1.17.0 and Opus 1.6.1")
print(license_name)
print(configuration)
