# Release candidate acceptance

**Release status** — 1.0.0-rc.1 engineering candidate. Final v1.0 requires physical acceptance and public package redistribution clearance.

| Milestone | Evidence and outstanding checks |
| --- | --- |
| Architecture and early proof (10%) | Windows DirectShow capability and initial synthetic H.264/Opus decode verified. The owner package uses a source-built PyAV with pinned LGPL FFmpeg, VP8 and Opus. |
| Windows capture host (20%) | Packaged launch and normal exit, bounded IPC frame queues, 50 synthetic capture cycles, simulated worker loss and recovery, and a short simultaneous real Windows camera and microphone test. Explicit selection and actual USB unplug behavior remain to be exercised. |
| iPhone viewer (15%) | Edge ran the real viewer with synthetic video. Windows Playwright WebKit passed static UI, pairing, reload and revocation. That engine build has no WebRTC API. Physical Safari and Home Screen playback remain required. |
| Local network, encryption and pairing (25%) | Loopback verified real certificate validation, restricted candidate exchange, encrypted media and pairing authorization. Actual Private network, firewall, sleep, WAN-disconnected operation and iPhone trust remain pending. The available PC network was Public during testing. |
| Performance and resilience (10%) | Repeated synthetic worker cycles and loopback measurements. Physical latency, A/V sync and sustained LAN measurements remain pending. |
| Packaging, repository and Pages (10%) | Portable build and checksum, pinned build inputs and Windows verification/Pages workflows. The public Pages landing page and stylesheet returned HTTP 200, and the runtime viewer asset returned 404. Public binary is gated on corresponding-source and dependency notice verification. |
| Final debugging and acceptance (10%) | Regression suite, synthetic browser and package checks. Outstanding hardware, network and public release gates prevent final acceptance. |

## Defect register

| Severity | Finding and reproduction | Root cause and resolution | Evidence |
| --- | --- | --- | --- |
| High | Synthetic capture could not start on Windows | The Job Object wrapper rejected a null name. Pass its supported empty string for an unnamed job. | Repeated piped Start/Stop suite |
| High | Windows pipe cleanup warned after repeated cycles | The subprocess wait could complete before the stdout reader had drained the killed child. Await pipe EOF before releasing it. | 50 cycles with unraisable warnings treated as errors |
| High | Stock PyAV wheel was incompatible with the planned LGPL package | Upstream Windows wheel includes a GPL FFmpeg build and x264. Build PyAV from the pinned source against LGPL shared FFmpeg and verify VP8/Opus. | Codec inventory, decoded transport and Edge browser test |
| High | Hosted package smoke failed on a machine without capture devices | DirectShow returns EIO when its capture classes are empty or unavailable. Handle that condition as an empty inventory and present the desktop recovery message if capture is requested. | Unit regression and local rebuilt-package smoke |
| High | Initial minimal FFmpeg build could negotiate WebRTC but could not encode audio | PyAV's audio resampler needs FFmpeg's `aformat` and `aresample` filters. Enable both and verify the whole resampling graph during build preparation. | Native capability check and decoded audio/video regression |
| Open | No real iPhone playback session was exercised | Physical acceptance is required. Windows Playwright WebKit lacks WebRTC and cannot satisfy iPhone acceptance. | Windows WebKit viewer smoke and runtime capability inspection |

## Verified first candidate

- GitHub source commit [1df5461](https://github.com/hdog960/Pesonal-cam/commit/1df54610923a95af82a786d775e06fe764cf525c), tree `269afa3c381077c4fda8633445a8199cceacd17e`.
- `PersonalCam-1.0.0-rc.1-win-x64.zip`, SHA-256 `91bf62b5ee72e31faddd6270aef17a328dbfe7111f91880a720511ce9e8784ea`. Rebuilt from the matching clean source tree. The extracted desktop and capture helper ran with only Windows System32 on PATH. Checks found no generated keys, certificates, media or diagnostic logs in the ZIP.
- The Windows suite passed 16 tests, including 50 synthetic Start/Stop cycles. Desktop Edge decoded video, refused a second viewer and removed the video on Stop. Windows Playwright WebKit verified UI assets, pairing, reload and revocation. The Python audit reviewed 23 runtime packages and reported no known advisories. Native libraries and operating-system components have separate advisory coverage. [Hosted Windows verification](https://github.com/hdog960/Pesonal-cam/actions/runs/47452257959)
- With the owner's approval, the packaged helper captured camera and microphone together. The in-memory check consumed 49 video frames and 47,040 PCM samples, then verified that the capture worker had exited. The test recorded no media or device identifiers.
- A 60-second 720p synthetic VP8/Opus loopback run decoded 1,799 video frames and 2,994 audio blocks. A generated image marker measured video delivery at 14 ms median and 22 ms p95. The first decoded picture arrived in 70 ms. The process ended the sample at about 100 MiB working set and used 56.7 CPU seconds across encoder and decoder. This measurement excludes physical capture, LAN and iPhone rendering.

## Physical gate

1. Install the portable package. On the trusted Private home network, configure the scoped firewall and establish CA trust by direct transfer. In Safari, add the Home Screen icon and pair from it.
2. Start capture. Verify audible microphone audio and moving webcam video in portrait and landscape. Stop and confirm the stream clears and both devices are released. Repeat for the separate microphone if available.
3. Reopen the PC app and the phone icon. Verify pairing survives, background/foreground returns to live playback, and a separate unpaired browser sees no feed.
4. Disconnect WAN while leaving Wi-Fi active, then interrupt Wi-Fi, sleep/wake the PC, and change its network profile. Verify the local feed works without WAN and capture stays stopped after sleep or an unsafe network change. An authorized Windows firewall inspection must verify the actual scoped filters. Run physical latency and one-hour sync measurements before declaring final v1.0.

The automated test suite used generated media. For the physical tests, use a scene and audio you control.
