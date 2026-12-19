from app.passwords import hash_password, verify_password


def test_hash_is_argon2id_and_does_not_contain_the_password() -> None:
    password_hash = hash_password("correct horse")

    assert password_hash.startswith("$argon2id$")
    assert "correct horse" not in password_hash


def test_verify_accepts_the_password_and_refuses_others() -> None:
    password_hash = hash_password("correct horse")

    assert verify_password(password_hash, "correct horse")
    assert not verify_password(password_hash, "wrong horse")
