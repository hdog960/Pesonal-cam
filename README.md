# Personal Cam

Personal Cam streams the live webcam and microphone on your Windows PC to one paired iPhone over your home network. Open the Windows app, press **Start**, and open the Home Screen viewer. Press **Stop** to release both devices.

- [Set up Windows and the iPhone](docs/SETUP.md)
- [Download the Windows x64 release candidate and checksums](https://github.com/hdog960/Pesonal-cam/releases/tag/v1.0.0-rc.2)
- [Current verification and outstanding acceptance](docs/FINAL-ACCEPTANCE.md)
- [Architecture](docs/ARCHITECTURE.md) and [threat model](docs/THREAT-MODEL.md)
- [Dependency licenses and distribution status](docs/THIRD-PARTY.md)

The project is a release candidate. The portable local build can be tested without developer tools. For contributors on Windows x64:

```powershell
uv python install 3.13.18
uv sync --locked --python 3.13.18
uv run --no-sync pytest -q
./scripts/prepare-lgpl.ps1
./scripts/build.ps1
```

The build uses MSYS2 UCRT64 for FFmpeg, Opus and libvpx, and MSVC x64 build tools for PyAV. Install `make`, `diffutils`, `patch`, `perl` and the UCRT64 `gcc`, `nasm` and `pkgconf` packages in the build environment. Use `-Bash` on `prepare-lgpl.ps1` if MSYS2 is installed at a custom path. The build writes the portable ZIP, corresponding media source ZIP and their checksums in `dist`. Tests use generated media. For a continuous synthetic session, run `uv run --no-sync python scripts/soak.py --seconds 3600`. For the actual viewer on desktop Edge, run `uv run --no-sync python scripts/browser-smoke.py --media`.
