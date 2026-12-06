"""Field-level encryption for personal data we must hold (consent principals, requester identity).

Per-tenant keys are derived with HKDF from one master key in SOS_MASTER_KEY (base64, 32 bytes).
ponytail: master key from the environment; in AWS, KMS-decrypt it at startup (envelope encryption).
"""
import base64
import hashlib
import hmac
import os
from functools import cache

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


@cache
def _master() -> bytes:
    value = os.environ.get("SOS_MASTER_KEY")
    if not value:
        raise RuntimeError("SOS_MASTER_KEY is not set")  # fail closed: never fall back to a default key
    key = base64.b64decode(value)
    if len(key) != 32:
        raise RuntimeError("SOS_MASTER_KEY must be 32 bytes, base64-encoded")
    return key


@cache
def _key(tenant_id: str, use: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=f"securityos:{use}:{tenant_id}".encode()).derive(_master())


def encrypt(tenant_id: str, plaintext: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(_key(tenant_id, "enc")).encrypt(nonce, plaintext.encode(), tenant_id.encode())


def decrypt(tenant_id: str, blob: bytes) -> str:
    blob = bytes(blob)
    return AESGCM(_key(tenant_id, "enc")).decrypt(blob[:12], blob[12:], tenant_id.encode()).decode()


def lookup_hash(tenant_id: str, value: str) -> bytes:
    """Deterministic, tenant-scoped HMAC so we can find a person without storing them in clear."""
    return hmac.new(_key(tenant_id, "lookup"), value.strip().encode(), hashlib.sha256).digest()


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()
