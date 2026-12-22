from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

# Argon2id at 19 MiB and 2 passes, the lowest cost OWASP recommends: the first server has only
# 1 GB of memory, and every login computes one hash.
password_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
