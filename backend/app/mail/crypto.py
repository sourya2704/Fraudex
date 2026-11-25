"""
Encryption for stored mailbox passwords.

IMAP needs the password itself, so it cannot be hashed; it is encrypted with
Fernet. The key comes from MAIL_ENCRYPTION_KEY, or is derived from
JWT_SECRET_KEY so a deployment works without an extra secret. Changing the
key makes stored passwords unreadable: the mailboxes then need reconnecting.
"""

import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Fernet:
    key = os.getenv("MAIL_ENCRYPTION_KEY")
    if key:
        return Fernet(key.encode())
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret:
        raise RuntimeError("Set MAIL_ENCRYPTION_KEY or JWT_SECRET_KEY to store mailbox passwords")
    digest = hashlib.sha256(f"fraudex-mailbox:{secret}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_password(password: str) -> str:
    return _fernet().encrypt(password.encode()).decode()


def decrypt_password(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise ValueError("Stored mailbox password cannot be decrypted (the encryption key changed); reconnect the inbox")
