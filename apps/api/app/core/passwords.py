from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

hasher = PasswordHasher()  # argon2id with the library's recommended cost
UNKNOWN_USER_HASH = hasher.hash("nobody has this password")


def hash_password(password: str) -> str:
    return hasher.hash(password)


def password_matches(password: str, password_hash: str | None) -> bool:
    """Without a hash it does the same work and returns False, so the answer time does not tell
    whether the email exists."""
    try:
        hasher.verify(password_hash or UNKNOWN_USER_HASH, password)
    except VerificationError:
        return False
    return password_hash is not None
