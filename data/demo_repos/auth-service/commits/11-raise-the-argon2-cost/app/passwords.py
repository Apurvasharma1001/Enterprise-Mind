from argon2 import PasswordHasher, profiles
from argon2.exceptions import VerifyMismatchError

# The low-memory profile of RFC 9106: Argon2id, 64 MiB, 3 passes and 4 lanes (issue #4).
password_hasher = PasswordHasher.from_parameters(profiles.RFC_9106_LOW_MEMORY)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def needs_rehash(password_hash: str) -> bool:
    # A hash records the parameters it was made with, so one from v1.0.0 is found here and made
    # again at its user's next login, the only time the password is known.
    return password_hasher.check_needs_rehash(password_hash)
