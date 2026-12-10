"""ADR 0005: long-lived access information of an external account, encrypted at rest.

AES-256-GCM with the key from `EXTERNAL_TOKEN_KEY` (only in services/api). The workspace id and the
provider are bound as associated data, so a value copied into another company's row does not
decrypt (spec 0014 R-9, AC-10). The plain value never reaches a log, a response or an exception
message.
"""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_ID = "k1"
NONCE_BYTES = 12


class TokenCryptoError(Exception):
    """The stored value cannot be read (wrong key, wrong company, damaged). Carries no detail."""

    def __init__(self) -> None:
        super().__init__("token unreadable")


def _aad(provider: str, workspace_id: str) -> bytes:
    return f"{provider}:{workspace_id}".encode()


def encrypt_token(key: bytes, provider: str, workspace_id: str, plain: str) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, plain.encode("utf-8"), _aad(provider, workspace_id))


def decrypt_token(key: bytes, provider: str, workspace_id: str, blob: bytes) -> str:
    if len(blob) <= NONCE_BYTES:
        raise TokenCryptoError()
    try:
        plain = AESGCM(key).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], _aad(provider, workspace_id))
    except (InvalidTag, ValueError):
        raise TokenCryptoError() from None
    return plain.decode("utf-8")
