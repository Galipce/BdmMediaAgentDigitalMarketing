import contextlib

from argon2 import PasswordHasher
from argon2.exceptions import HashingError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
_DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$RdescudvJCsgqlsbDaYhmAZNpsHSZWDCXcKdaSr/LKE"


def hash_password(password: str) -> str:
    """Hash password using Argon2id."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify password against Argon2id hash."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, HashingError):
        return False


def fake_verify() -> None:
    """Perform dummy Argon2 verification to equalize timing."""
    with contextlib.suppress(VerifyMismatchError, VerificationError, HashingError):
        _hasher.verify(_DUMMY_HASH, "dummy_timing_pad_string")
