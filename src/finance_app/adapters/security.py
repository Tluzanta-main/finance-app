"""Password hashing (argon2) and Plaid token encryption (Fernet)."""

from __future__ import annotations


class Argon2PasswordHasher:
    """Implements domain.ports.PasswordHasher."""

    def hash(self, password: str) -> str:
        raise NotImplementedError("T06")

    def verify(self, hashed: str, password: str) -> bool:
        raise NotImplementedError("T06")


class FernetTokenCipher:
    """Implements domain.ports.TokenCipher."""

    def __init__(self, key: str) -> None:
        raise NotImplementedError("T08")

    def encrypt(self, plain: str) -> bytes:
        raise NotImplementedError("T08")

    def decrypt(self, token: bytes) -> str:
        raise NotImplementedError("T08")
