# Personal Cam architecture

Personal Cam uses Tk for the Windows UI, a dedicated asyncio thread for HTTPS and WebRTC, and a supervised PyAV capture process. DirectShow enumerates devices without starting capture. When Start is pressed, both devices open in one DirectShow graph. The worker sends raw timestamped frames across an anonymous pipe. The parent retains one video frame and a short audio queue and only encodes frames for an active peer.

The phone uses a receive-only WebRTC connection served by the selected IPv4 address. HTTPS plus a per-installation CA protect signaling. An explicit empty ICE server list on both sides avoids public discovery. The host binds one UDP socket for the peer and accepts packets only from the authenticated HTTPS client's IPv4 address. A reserved DHCP address provides a stable origin without a multicast discovery dependency.

The implementation proceeds through synthetic media proof, capture lifecycle, trusted HTTPS and pairing, viewer, scoped firewall, and packaging and acceptance. The initial Windows wheel exposes DirectShow and H.264 and Opus encoders. Physical capture, iOS trust and browser behavior require device acceptance. Versions and build inputs are pinned separately. No external streaming service, Windows service, browser extension, remote administration or media persistence is required.
