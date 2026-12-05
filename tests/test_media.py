import asyncio
from ipaddress import IPv4Network

import av
import pytest
from aiortc import RTCBundlePolicy, RTCConfiguration, RTCPeerConnection

from personal_cam.media import available_video_codecs, make_answer, restrict_ice
from synthetic import synthetic_tracks


@pytest.mark.asyncio
async def test_decodes_changing_picture_and_audible_tone():
    phone = RTCPeerConnection(RTCConfiguration(iceServers=[], bundlePolicy=RTCBundlePolicy.MAX_BUNDLE))
    phone.addTransceiver("video", direction="recvonly")
    phone.addTransceiver("audio", direction="recvonly")
    tracks = {}
    phone.on("track", lambda track: tracks.update({track.kind: track}))
    restrict_ice(phone, "127.0.0.1", "127.0.0.1", (0,))
    await phone.setLocalDescription(await phone.createOffer())
    peer, answer = await make_answer(
        phone.localDescription.sdp, "127.0.0.1", "127.0.0.1", IPv4Network("127.0.0.0/8"),
        synthetic_tracks(), ports=(0,), allow_loopback=True,
    )
    try:
        await phone.setRemoteDescription(answer)
        async with asyncio.timeout(12):
            video, audio = await asyncio.gather(
                frames(tracks["video"], 8), frames(tracks["audio"], 8),
            )
        assert len({bytes(frame.planes[0]) for frame in video}) > 2
        assert any(max(bytes(frame.planes[0])) > 20 for frame in audio)
        assert phone.connectionState == peer.connectionState == "connected"
        assert "UDP/TLS/RTP/SAVPF" in answer.sdp
        assert "opus/48000" in answer.sdp
        assert any(mime.rsplit("/", 1)[-1] + "/90000" in answer.sdp
                   for mime in available_video_codecs())
        assert " typ srflx" not in answer.sdp and " typ relay" not in answer.sdp
        assert " typ host" in answer.sdp
    finally:
        await asyncio.gather(peer.close(), phone.close())


async def frames(track, count):
    return [await track.recv() for _ in range(count)]


def test_windows_binary_supports_directshow_and_required_encoders():
    assert "dshow" in av.formats_available
    assert av.Codec("libvpx", "w").is_encoder
    assert av.Codec("libopus", "w").is_encoder
