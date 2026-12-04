"""Encryption helpers for per-user e621 credentials."""
import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken


def _fernet(passphrase: str, salt: bytes) -> Fernet:
    key = hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_credentials(username: str, api_key: str, passphrase: str) -> tuple[bytes, bytes, bytes, bytes]:
    salt = os.urandom(16)
    cipher = _fernet(passphrase, salt)
    return (
        cipher.encrypt(username.encode()),
        cipher.encrypt(api_key.encode()),
        cipher.encrypt(b"TOKEN_VALID"),
        salt,
    )


def decrypt_credentials(username: bytes, api_key: bytes, check: bytes, salt: bytes, passphrase: str) -> tuple[str, str] | None:
    cipher = _fernet(passphrase, salt)
    try:
        if cipher.decrypt(check) != b"TOKEN_VALID":
            return None
        return cipher.decrypt(username).decode(), cipher.decrypt(api_key).decode()
    except (InvalidToken, UnicodeDecodeError):
        return None
