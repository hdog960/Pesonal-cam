import socket
import struct
from ipaddress import IPv4Network

import pytest

from personal_cam.network import Lan, bind_ipv4


def test_policy_only_allows_selected_subnet_peers():
    lan = Lan(5, "Home", "192.168.2.10", IPv4Network("192.168.2.0/25"))
    assert lan.permits("192.168.2.20")
    for outside in (
        "192.168.2.0", "192.168.2.127", "192.168.2.129", "192.168.3.9",
        "10.3.2.1", "8.8.8.8", "::ffff:192.168.2.20", "fe80::1", "127.0.0.1",
    ):
        assert not lan.permits(outside)


@pytest.mark.parametrize("kind", [socket.SOCK_STREAM, socket.SOCK_DGRAM])
def test_win_socket_binds_one_ipv4_address_exclusively(kind):
    with bind_ipv4("127.0.0.1", 0, kind, 1) as bound:
        assert bound.getsockname()[0] == "127.0.0.1"
        option = getattr(socket, "IP_UNICAST_IF", 31)
        assert struct.unpack("=I", bound.getsockopt(socket.IPPROTO_IP, option, 4))[0] == 1
        with pytest.raises(OSError):
            bind_ipv4("127.0.0.1", bound.getsockname()[1], kind, 1)
