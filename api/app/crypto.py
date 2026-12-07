"""Field-level encryption for personal data we must hold (consent principals, requester identity).

Per-tenant keys are derived with HKDF from one master key in SOS_MASTER_KEY (base64, 32 bytes).
ponytail: master key from the environment; in AWS, KMS-decrypt it at startup (envelope encryption).
Rotate it with `python -m app.cli rotate-master-key` (app/rekey.py).
"""
import base64
import hashlib
import hmac
import os
from functools import cache

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def parse_master(value: str | None, name: str = "SOS_MASTER_KEY") -> bytes:
    if not value:
        raise RuntimeError(f"{name} is not set")  # fail closed: never fall back to a default key
    key = base64.b64decode(value)
    if len(key) != 32:
        raise RuntimeError(f"{name} must be 32 bytes, base64-encoded")
    return key


@cache
def _master() -> bytes:
    return parse_master(os.environ.get("SOS_MASTER_KEY"))


@cache
def _key(tenant_id: str, use: str, master: bytes | None = None) -> bytes:
    """Per-tenant key; `master` is given only by the key rotation tool (app/rekey.py)."""
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=f"securityos:{use}:{tenant_id}".encode()).derive(master or _master())


def encrypt(tenant_id: str, plaintext: str, master: bytes | None = None) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(_key(tenant_id, "enc", master)).encrypt(nonce, plaintext.encode(), tenant_id.encode())


def decrypt(tenant_id: str, blob: bytes, master: bytes | None = None) -> str:
    blob = bytes(blob)
    return AESGCM(_key(tenant_id, "enc", master)).decrypt(blob[:12], blob[12:], tenant_id.encode()).decode()


def lookup_hash(tenant_id: str, value: str, master: bytes | None = None) -> bytes:
    """Deterministic, tenant-scoped HMAC so we can find a person without storing them in clear."""
    return hmac.new(_key(tenant_id, "lookup", master), value.strip().encode(), hashlib.sha256).digest()


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()
