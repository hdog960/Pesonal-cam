# Personal Cam architecture

Personal Cam uses Tk for the Windows UI, a dedicated asyncio thread for HTTPS and WebRTC, and a supervised PyAV capture process. DirectShow enumerates devices without starting capture. When Start is pressed, both devices open in one DirectShow graph. The worker sends raw timestamped frames across an anonymous pipe. The parent retains one video frame and a short audio queue and only encodes frames for an active peer.

The phone uses a receive-only WebRTC connection served by the selected IPv4 address. HTTPS plus a per-installation CA protect signaling. An explicit empty ICE server list on both sides avoids public discovery. The host binds one exclusive UDP socket for the peer, sets the interface with Winsock, and accepts packets only from the authenticated HTTPS client's IPv4 address. A reserved DHCP address provides a stable origin without a multicast discovery dependency.

The initial Windows wheel demonstrated DirectShow and H.264/Opus synthetic streaming. The release build uses PyAV 19.0.2 and independently replaceable LGPL FFmpeg 9.1 shared libraries with networking disabled. FFmpeg supplies DirectShow and local decoding, VP8 video and Opus audio. Safari implements VP8 receive over WebRTC. Versions and build inputs are pinned. Device acceptance separately exercises physical capture, iOS trust and the Safari viewer. The host uses no external streaming service, Windows service, browser extension, remote administration or media persistence.

[Safari VP8 WebRTC support](https://webkit.org/blog/8672/on-the-road-to-webrtc-1-0-including-vp8/) · [Windows IPv4 socket options](https://learn.microsoft.com/en-us/windows/win32/winsock/ipproto-ip-socket-options)
