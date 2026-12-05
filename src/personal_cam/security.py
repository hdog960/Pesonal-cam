"""Local certificates and single-owner pairing."""
import hashlib
import hmac
import json
import plistlib
import secrets
import ssl
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import win32crypt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

COOKIE = "__Host-personal-cam"
PENDING_COOKIE = "__Host-personal-cam-approval"


class Vault:
    """The current Windows account owns the DPAPI encryption scope."""
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "private.dat"
        if self.path.exists():
            self.data = json.loads(win32crypt.CryptUnprotectData(
                self.path.read_bytes(), None, None, None, 1,
            )[1])
        else:
            self.data = {}

    def update(self, **values):
        updated = {**self.data, **values}
        protected = win32crypt.CryptProtectData(
            json.dumps(updated).encode(), "Personal Cam", None, None, None, 1,
        )
        temporary = self.path.with_suffix(".new")
        try:
            temporary.write_bytes(protected)
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)
        self.data = updated


class Pairing:
    def __init__(self, vault, clock=time.monotonic):
        self.vault = vault
        self.clock = clock
        self.cancel()

    def open(self):
        if self.paired:
            raise ValueError("Remove the paired phone first")
        self.cancel()
        self.code = f"{secrets.randbelow(100_000_000):08d}"
        self.expires = self.clock() + 120
        return self.code

    @property
    def paired(self):
        return bool(self.vault.data.get("phone_verifier"))

    @property
    def enabled(self):
        if self.clock() >= self.expires:
            self.cancel()
        return self.code is not None or self.pending is not None

    def cancel(self):
        self.code = self.pending = None
        self.expires = self.failures = 0
        self.approved = False

    def request(self, code):
        if not self.enabled or self.code is None:
            return None
        if not hmac.compare_digest(self.code, code):
            self.failures += 1
            if self.failures >= 6:
                self.cancel()
            return None
        self.code = None
        self.pending = secrets.token_urlsafe(32)
        return self.pending

    def approve(self):
        self.approved = self.enabled and self.pending is not None

    def waiting(self, pending):
        return (self.enabled and self.pending is not None and pending.isascii()
                and len(pending) == 43 and hmac.compare_digest(self.pending, pending))

    def finish(self, pending):
        if not self.waiting(pending) or not self.approved:
            return None
        credential = secrets.token_urlsafe(32)
        self.vault.update(phone_verifier=self._digest(credential))
        self.cancel()
        return credential

    def authenticated(self, credential):
        verifier = self.vault.data.get("phone_verifier")
        return (bool(verifier) and len(credential) == 43 and credential.isascii()
                and hmac.compare_digest(verifier, self._digest(credential)))

    def revoke(self):
        self.cancel()
        self.vault.update(phone_verifier=None)

    @staticmethod
    def _digest(token):
        return hashlib.sha256(token.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class TLSIdentity:
    context: ssl.SSLContext
    root: bytes
    leaf: bytes
    fingerprint: str
    renew_at: datetime


def iphone_profile(root_der):
    root = x509.load_der_x509_certificate(root_der)
    common_name = root.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
    identifier = "personalcam.local." + hashlib.sha256(root_der).hexdigest()[:24]

    def payload(name, kind, identifier):
        return {
            "PayloadDisplayName": name, "PayloadType": kind,
            "PayloadIdentifier": identifier, "PayloadVersion": 1,
            "PayloadUUID": str(uuid5(NAMESPACE_URL, identifier)).upper(),
        }

    certificate = payload(common_name, "com.apple.security.root", identifier + ".certificate")
    certificate.update(PayloadCertificateFileName="Personal-Cam-CA.cer", PayloadContent=root_der)
    profile = payload(common_name, "Configuration", identifier)
    profile.update(PayloadDescription="Trusts your PC's local Personal Cam HTTPS certificate.",
                   PayloadContent=[certificate])
    return plistlib.dumps(profile)


def _name(common_name):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def _pem_key(key):
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")


def _certificate(subject, issuer, key, now, validity):
    return (
        x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=10)).not_valid_after(now + validity)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
    )


def create_tls(vault, address, context=None):
    now = datetime.now(UTC)
    if vault.data.get("root_cert"):
        root = x509.load_pem_x509_certificate(vault.data["root_cert"].encode())
        if root.not_valid_after_utc < now + timedelta(days=30):
            raise ValueError("The Personal Cam CA is expiring. Reset app data and enroll the phone again.")
    else:
        root_key = ec.generate_private_key(ec.SECP256R1())
        name = _name("Personal Cam " + secrets.token_hex(4).upper())
        root = (
            _certificate(name, name, root_key, now, timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), True)
            .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, None, None), True)
            .sign(root_key, hashes.SHA256())
        )
        vault.update(root_cert=root.public_bytes(serialization.Encoding.PEM).decode(),
                     root_key=_pem_key(root_key))

    leaf = None
    if vault.data.get("leaf_ip") == address:
        leaf = x509.load_pem_x509_certificate(vault.data["leaf_cert"].encode())
    if leaf is None or leaf.not_valid_after_utc < now + timedelta(days=7):
        root_key = serialization.load_pem_private_key(vault.data["root_key"].encode(), None)
        key = ec.generate_private_key(ec.SECP256R1())
        leaf = (
            _certificate(_name(address), root.subject, key, now, timedelta(days=90))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(IPv4Address(address))]), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root.public_key()), False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .add_extension(x509.KeyUsage(True, False, False, False, False, False, False, None, None), True)
            .sign(root_key, hashes.SHA256())
        )
        vault.update(leaf_ip=address, leaf_key=_pem_key(key),
                     leaf_cert=leaf.public_bytes(serialization.Encoding.PEM).decode())
    else:
        key = serialization.load_pem_private_key(vault.data["leaf_key"].encode(), None)

    if context is None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    password = secrets.token_bytes(32).hex().encode()
    encrypted_key = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(password),
    )
    # OpenSSL's loader needs a path. The temporary bytes contain only an
    # encrypted PKCS#8 key and a public certificate.
    with tempfile.NamedTemporaryFile(dir=vault.directory, prefix="personal-cam-", suffix=".pem", delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(leaf.public_bytes(serialization.Encoding.PEM) + encrypted_key)
    try:
        context.load_cert_chain(temporary, password=password)
    finally:
        temporary.unlink(missing_ok=True)
    return TLSIdentity(context, root.public_bytes(serialization.Encoding.DER),
                       leaf.public_bytes(serialization.Encoding.DER),
                       root.fingerprint(hashes.SHA256()).hex(":").upper(),
                       leaf.not_valid_after_utc - timedelta(days=7))
