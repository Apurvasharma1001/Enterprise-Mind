from argon2 import PasswordHasher

from app.passwords import hash_password, needs_rehash, verify_password

V1_0_HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def test_hash_is_argon2id_and_does_not_contain_the_password() -> None:
    password_hash = hash_password("correct horse")

    assert password_hash.startswith("$argon2id$")
    assert "correct horse" not in password_hash


def test_verify_accepts_the_password_and_refuses_others() -> None:
    password_hash = hash_password("correct horse")

    assert verify_password(password_hash, "correct horse")
    assert not verify_password(password_hash, "wrong horse")


def test_hash_uses_the_rfc_9106_low_memory_profile() -> None:
    assert "$m=65536,t=3,p=4$" in hash_password("correct horse")


def test_only_a_hash_from_v1_0_needs_a_rehash() -> None:
    assert needs_rehash(V1_0_HASHER.hash("correct horse"))
    assert not needs_rehash(hash_password("correct horse"))


def test_verify_still_accepts_a_hash_from_v1_0() -> None:
    assert verify_password(V1_0_HASHER.hash("correct horse"), "correct horse")
