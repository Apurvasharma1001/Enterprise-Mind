from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

# argon2-cffi's defaults are the RFC 9106 low-memory profile: Argon2id, 64 MiB, 3 passes, 4 lanes.
password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a password with Argon2id and a new random salt."""
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Return whether the password matches the stored Argon2 hash."""
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
