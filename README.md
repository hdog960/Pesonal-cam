# Personal Cam

Personal Cam streams the live webcam and microphone on your Windows PC to one paired iPhone over your home network. Open the Windows app, press **Start**, and open the Home Screen viewer. Press **Stop** to release both devices.

- [Set up Windows and the iPhone](docs/SETUP.md)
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

The build uses an MSVC x64 developer environment to compile PyAV against the pinned LGPL FFmpeg DLLs. It writes a ZIP and its SHA-256 file in `dist`. Tests use generated media. For a continuous synthetic session, run `uv run --no-sync python scripts/soak.py --seconds 3600`. For the actual viewer on desktop Edge, run `uv run --no-sync python scripts/browser-smoke.py --media`.
