"""One LAN-bound, bundled WebRTC peer. No discovery service is configured."""
import asyncio
import re
import socket
from ipaddress import IPv4Address, IPv4Network

import av
from aioice.ice import Candidate, StunProtocol, candidate_foundation, candidate_priority
from aiortc import RTCBundlePolicy, RTCConfiguration, RTCPeerConnection, RTCRtpSender, RTCSessionDescription
from aiortc.sdp import SessionDescription

from personal_cam.network import bind_ipv4

UDP_PORTS = range(45181, 45185)


def available_video_codecs():
    codecs = []
    for encoder, mime in (("libx264", "video/H264"), ("libvpx", "video/VP8")):
        if encoder in av.codecs_available:
            codecs.append(mime)
    return tuple(codecs)


class PhoneDatagrams(StunProtocol):
    def __init__(self, connection, address):
        super().__init__(connection)
        self.address = address

    def datagram_received(self, data, addr):
        if addr[0] == self.address:
            super().datagram_received(data, addr)


def restrict_ice(peer, local_ip, remote_ip, ports=UDP_PORTS, interface_index=None):
    """Limit the pinned aioice implementation before it opens a socket."""
    connections = {
        t.receiver.transport.transport.iceGatherer._connection
        for t in peer.getTransceivers()
    }
    for connection in connections:
        if connection.stun_server or connection.turn_server:
            raise RuntimeError("External ICE server configured")
        connection._use_ipv4 = False
        connection._use_ipv6 = False

        async def gather(component, addresses, timeout=5, *, conn=connection):
            if component != 1:
                return []
            loop = asyncio.get_running_loop()
            for port in ports:
                try:
                    udp = bind_ipv4(local_ip, port, socket.SOCK_DGRAM, interface_index)
                except OSError:
                    continue
                try:
                    transport, protocol = await loop.create_datagram_endpoint(
                        lambda: PhoneDatagrams(conn, remote_ip), sock=udp,
                    )
                except BaseException:
                    udp.close()
                    raise
                address, bound_port = transport.get_extra_info("sockname")
                candidate = Candidate(
                    candidate_foundation("host", "udp", address), 1, "udp",
                    candidate_priority(1, "host"), address, bound_port, "host",
                )
                protocol.local_candidate = candidate
                conn._protocols.append(protocol)
                return [candidate]
            raise OSError("The Personal Cam UDP media ports are unavailable")

        connection.get_component_candidates = gather


def local_offer(raw, remote_ip, network, *, allow_loopback=False):
    source = IPv4Address(remote_ip)
    if source not in network or source.is_multicast or source.is_unspecified:
        raise ValueError("Phone is outside the selected LAN")
    if source.is_loopback and not allow_loopback:
        raise ValueError("Unexpected loopback client")
    if len(raw) > 24000 or len(raw.splitlines()) > 300:
        raise ValueError("Offer exceeds limits")
    description = SessionDescription.parse(raw)
    if len(description.media) != 2 or {m.kind for m in description.media} != {"audio", "video"}:
        raise ValueError("Exactly one audio and one video receiver are required")
    mids = {m.rtp.muxId for m in description.media}
    bundles = [g for g in description.group if g.semantic == "BUNDLE"]
    if len(mids) != 2 or not all(mids) or len(bundles) != 1 or set(bundles[0].items) != mids:
        raise ValueError("One bundled connection is required")
    for media in description.media:
        if (media.direction != "recvonly" or not media.rtcp_mux
                or media.profile != "UDP/TLS/RTP/SAVPF" or not media.dtls
                or not media.ice.usernameFragment or not media.ice.password
                or len(media.ice_candidates) > 20):
            raise ValueError("Invalid receiver description")
        approved = []
        for candidate in media.ice_candidates:
            if (candidate.type != "host" or candidate.protocol.lower() != "udp"
                    or candidate.component != 1 or not 1 <= candidate.port <= 65535):
                continue
            # WebKit may mask the phone's address with mDNS. The HTTPS
            # socket already determines its address, so do not resolve it.
            if candidate.ip != remote_ip and not re.fullmatch(
                r"[a-zA-Z0-9-]{1,63}\.local\.?", candidate.ip, re.IGNORECASE
            ):
                continue
            candidate.ip = remote_ip
            candidate.relatedAddress = None
            candidate.relatedPort = None
            approved.append(candidate)
        media.ice_candidates = approved
        media.ice_candidates_complete = True
    if not any(m.ice_candidates for m in description.media):
        raise ValueError("No local phone ICE candidate")
    return str(description)


async def make_answer(raw, local_ip, remote_ip, network, tracks, *,
                      ports=UDP_PORTS, allow_loopback=False, interface_index=None):
    offer = local_offer(raw, remote_ip, network, allow_loopback=allow_loopback)
    description = SessionDescription.parse(offer)
    peer = RTCPeerConnection(RTCConfiguration(
        iceServers=[], bundlePolicy=RTCBundlePolicy.MAX_BUNDLE,
    ))
    try:
        for media in description.media:
            kind = media.kind
            transceiver = peer.addTransceiver(tracks[kind], direction="sendonly")
            capabilities = RTCRtpSender.getCapabilities(kind).codecs
            names = available_video_codecs() if kind == "video" else ("audio/opus",)
            if not names:
                raise RuntimeError("No supported WebRTC video encoder is installed")
            transceiver.setCodecPreferences([
                codec for name in names for codec in capabilities if codec.mimeType == name
            ])
        restrict_ice(peer, local_ip, remote_ip, ports, interface_index)
        await peer.setRemoteDescription(RTCSessionDescription(offer, "offer"))
        await peer.setLocalDescription(await peer.createAnswer())
        return peer, peer.localDescription
    except BaseException:
        await peer.close()
        raise
