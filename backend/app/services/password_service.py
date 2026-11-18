from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

COMMON_WEAK_PASSWORDS = {
    "password123456",
    "pintutiga#2026",
    "123456789012",
    "qwertyuiop12",
    "administrator",
    "admin#password",
    "password#2026",
    "pintutiga2026",
}

hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=1,
    hash_len=32,
    type=Type.ID,
)

DUMMY_HASH = hasher.hash("dummy-password-for-timing-only")


def hash_password(plain_password: str) -> str:
    return hasher.hash(plain_password)


def verify_password(password_hash: str | None, plain_password: str) -> bool:
    if not password_hash:
        return False

    try:
        hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False

    return True


def check_password_policy(
    plain_password: str,
    username: str = "",
    email: str = "",
) -> tuple[bool, str]:
    if len(plain_password) < MIN_PASSWORD_LENGTH:
        return False, f"Password minimal {MIN_PASSWORD_LENGTH} karakter."

    if len(plain_password) > MAX_PASSWORD_LENGTH:
        return False, f"Password maksimal {MAX_PASSWORD_LENGTH} karakter."

    lowered = plain_password.lower()

    if lowered in COMMON_WEAK_PASSWORDS:
        return False, "Password terlalu umum dan mudah ditebak."

    if username and username.lower() in lowered:
        return False, "Password tidak boleh mengandung username."

    if email and email.lower() in lowered:
        return False, "Password tidak boleh mengandung email."

    return True, "OK"
