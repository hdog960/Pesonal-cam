import hashlib
import plistlib
import ssl

import pytest
from cryptography import x509

from personal_cam.security import Pairing, Vault, create_tls, iphone_profile


def test_code_needs_windows_confirmation_and_reset_invalidates(tmp_path):
    vault = Vault(tmp_path)
    pairing = Pairing(vault)
    assert pairing.request("00000000") is None
    code = pairing.open()
    assert pairing.request("wrong") is None
    pending = pairing.request(code)
    assert pending and pairing.request(code) is None
    assert pairing.finish(pending) is None
    pairing.approve()
    credential = pairing.finish(pending)
    assert len(credential) >= 40 and pairing.finish(pending) is None
    assert Pairing(Vault(tmp_path)).authenticated(credential)
    assert not pairing.authenticated("invalid")
    assert credential.encode() not in (tmp_path / "private.dat").read_bytes()
    pairing.revoke()
    assert not Pairing(Vault(tmp_path)).authenticated(credential)


def test_pairing_expires_and_limits_attempts(tmp_path):
    time = [0]
    pairing = Pairing(Vault(tmp_path), clock=lambda: time[0])
    code = pairing.open()
    for _ in range(6):
        assert pairing.request("wrong") is None
    assert pairing.request(code) is None
    code = pairing.open()
    time[0] += 121
    assert pairing.request(code) is None


def test_tls_identity_persists_and_changes_leaf_when_ip_changes(tmp_path):
    vault = Vault(tmp_path)
    original = create_tls(vault, "192.168.1.10")
    moved = create_tls(Vault(tmp_path), "192.168.1.20")
    assert original.root == moved.root and original.leaf != moved.leaf
    assert original.context.minimum_version == ssl.TLSVersion.TLSv1_2
    cert = x509.load_der_x509_certificate(moved.leaf)
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    assert str(san.value.get_values_for_type(x509.IPAddress)[0]) == "192.168.1.20"
    assert hashlib.sha256(moved.root).hexdigest().upper() == moved.fingerprint.replace(":", "")
    assert not list(tmp_path.glob("*.pem"))


def test_iphone_profile_contains_only_the_public_root(tmp_path):
    authority = create_tls(Vault(tmp_path), "192.168.1.11")
    data = plistlib.loads(iphone_profile(authority.root))
    assert data["PayloadType"] == "Configuration"
    assert len(data["PayloadContent"]) == 1
    certificate, = data["PayloadContent"]
    assert certificate["PayloadType"] == "com.apple.security.root"
    assert certificate["PayloadContent"] == authority.root
