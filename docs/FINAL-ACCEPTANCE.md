# Release candidate acceptance

**Release status** — 1.0.0-rc.2. Final v1.0 requires physical iPhone and Private-LAN acceptance.

| Milestone | Evidence and outstanding checks |
| --- | --- |
| Architecture and early proof (10%) | Windows DirectShow capability and initial synthetic H.264/Opus decode verified. The owner package uses a source-built PyAV with pinned LGPL FFmpeg, VP8 and Opus. |
| Windows capture host (20%) | Packaged launch and normal exit, bounded IPC frame queues, 50 synthetic capture cycles, simulated worker loss and recovery, and a short simultaneous real Windows camera and microphone test. Explicit selection and actual USB unplug behavior remain to be exercised. |
| iPhone viewer (15%) | Edge ran the real viewer with synthetic video. Windows Playwright WebKit passed static UI, pairing, reload and revocation. That engine build has no WebRTC API. Physical Safari and Home Screen playback remain required. |
| Local network, encryption and pairing (25%) | Loopback verified real certificate validation, restricted candidate exchange, encrypted media and pairing authorization. Actual Private network, firewall, sleep, WAN-disconnected operation and iPhone trust remain pending. The available PC network was Public during testing. |
| Performance and resilience (10%) | Repeated synthetic worker cycles and continuous loopback measurements. Physical latency, A/V sync and sustained LAN measurements remain pending. |
| Packaging, repository and Pages (10%) | Portable ZIP and matching media-source archive, pinned build inputs, checksum verification, and Windows/Pages workflows. The Pages landing page and stylesheet returned HTTP 200, and the runtime viewer asset returned 404. |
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

## RC.2 package and final debugging

- [Release build source](https://github.com/hdog960/Pesonal-cam/commit/615aa20c3818547e54ceb1c4f4daa757ad257396), Git tree `3ba39b652052aa98b059f2e031a366a76e876144`. [Windows build and verification run](https://github.com/hdog960/Pesonal-cam/actions/runs/47455600108).
- [Published GitHub prerelease](https://github.com/hdog960/Pesonal-cam/releases/tag/v1.0.0-rc.2). The hosted Windows ZIP SHA-256 is `24e84321e218ed0b1b6b5522ff26409e75ec72a07f252c44e8cc591763953c91`, and the hosted media-source ZIP SHA-256 is `d99437986841e87cb20ef531f2e15211e0a9319e3e2021eaa95318a387845897`. All four hosted downloads matched their GitHub digests and both ZIPs matched the published checksum files. The extracted hosted app and capture helper passed the Windows launch and exit smoke check. The GitHub build and the local build have separate checksums.
- The local 40,195,887-byte RC.2 Windows ZIP is `PersonalCam-1.0.0-rc.2-win-x64.zip`, SHA-256 `63f16c6fab7f2de4332f3252b43d26737d860c083c4a20a4810de95bc8392b03`. The local corresponding media source ZIP has SHA-256 `26a54c253e167f35a13c7ea9bfdccfba79d7d93dbb5068eb587a79318c294b08`. The Windows package is unsigned. Independent clean checkout built the current media libraries, passed all 16 tests, and launched and closed the extracted app with a clean PATH. Repacking identical files produced an identical ZIP.
- Desktop Edge verified decoded media, pairing, reload, rejection of a parallel viewer, Stop, simulated backgrounding and return, interrupted signaling and reconnect, and clearing the media on revocation. Desktop Playwright WebKit passed the non-media viewer and pairing checks. A simulated Windows profile transition and sleep stopped the host and did not resume capture. Leaf renewal preserved the trusted root.
- The firewall script fixture verified program, interface, local address, subnet and port scope, as well as Public-profile rejection. The uninstall fixture verified that generated app state was removed and an unrelated file was preserved. Both used fixture commands that did not change installed firewall policy. Two Windows socket snapshots during the generated loopback tests showed only loopback TCP and UDP endpoints for the test processes. An actual WAN-disconnected LAN test is still pending.
- The RC.2 720p VP8/Opus 60-second loopback test decoded 1,799 video frames and 2,994 audio blocks. The first picture arrived in 65 ms. A generated image marker measured 5.5 ms median and 7.4 ms p95 from source frame generation to decoded delivery on the same PC. CPU time was 21.6 seconds across sender and receiver. Actual-device timing remains pending.
- The RC.2 720p 20-minute VP8/Opus session decoded 35,999 frames and 59,994 audio blocks. First picture took 74 ms. Synthetic video delivery measured 6.0 ms median and 8.7 ms p95. After startup, working set ranged from 110.6 to 113.8 MiB and handles ranged from 311 to 320. It used 496.9 CPU seconds across sender and receiver. The difference in aggregate audio/video delivery durations changed by 0 ms between the first minute and the final sample. Physical lip sync remains pending.
- The initial H.264/Opus loopback session ran for 3,600 seconds and decoded 107,999 video frames and 179,994 audio blocks. After startup, the observed working set ranged from 54.8 to 73.0 MiB and handles ranged from 286 to 295. The encoder and decoder used 810.6 CPU seconds. These are synthetic transport measurements.
- The RC.1 VP8/Opus loopback session ran for 3,600 seconds and decoded 107,999 video frames and 179,995 audio blocks. After startup, the observed working set ranged from 51.5 to 72.1 MiB and handles ranged from 534 to 544. The encoder and decoder used 729.3 CPU seconds. The difference in aggregate delivery durations changed by 20 ms between the first minute and the final sample. The four-hour stretch run and physical A/V sync measurements remain pending.
- Reviewed the upstream [FFmpeg security advisories](https://ffmpeg.org/security.html), [libvpx changelog](https://github.com/webmproject/libvpx/blob/main/CHANGELOG), and [Opus release notes](https://opus-codec.org/news/). Version queries in OSV returned no entries for the pinned native media versions. Advisory coverage varies by ecosystem and version tagging.

## Physical gate

1. Install the portable package. On the trusted Private home network, configure the scoped firewall and establish CA trust by direct transfer. In Safari, add the Home Screen icon and pair from it.
2. Start capture. Verify audible microphone audio and moving webcam video in portrait and landscape. Stop and confirm the stream clears and both devices are released. Repeat for the separate microphone if available.
3. Reopen the PC app and the phone icon. Verify pairing survives, background/foreground returns to live playback, and a separate unpaired browser sees no feed.
4. Disconnect WAN while leaving Wi-Fi active, then interrupt Wi-Fi, sleep/wake the PC, and change its network profile. Verify the local feed works without WAN and capture stays stopped after sleep or an unsafe network change. An authorized Windows firewall inspection must verify the actual scoped filters. Run physical latency and one-hour sync measurements before declaring final v1.0.

The automated test suite used generated media. For the physical tests, use a scene and audio you control.
