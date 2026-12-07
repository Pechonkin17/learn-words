from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError


class PasswordHasher:
    """Hash and verify passwords with pwdlib's recommended Argon2 settings."""

    def __init__(self) -> None:
        self._password_hash = PasswordHash.recommended()

    def hash(self, password: str) -> str:
        return self._password_hash.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            return self._password_hash.verify(password, password_hash)
        except HashVerificationError, UnknownHashError:
            return False


password_hasher = PasswordHasher()
