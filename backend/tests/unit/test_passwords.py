from app.auth.passwords import hash_password, verify_password


def test_password_matches_its_hash() -> None:
    assert verify_password(hash_password("correct horse"), "correct horse")


def test_wrong_password_does_not_match() -> None:
    assert not verify_password(hash_password("correct horse"), "wrong horse")


def test_hash_is_argon2id_with_a_new_salt_each_time() -> None:
    first_hash = hash_password("same password")
    second_hash = hash_password("same password")

    assert first_hash.startswith("$argon2id$")
    assert first_hash != second_hash
