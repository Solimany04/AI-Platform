"""
Encrypts secrets we must be able to read back, like a Telegram bot token
(Architecture tab: secrets are stored hashed or encrypted, never plain).

A worker token only needs checking, so it is hashed. A bot token has to be
sent to Telegram, so it is encrypted with Fernet (AES plus a signature).
The key comes from FIELD_ENCRYPTION_KEY; without it, a key is derived from
DJANGO_SECRET_KEY, which is fine locally but means changing the secret key
makes saved tokens unreadable.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet() -> Fernet:
    key = settings.FIELD_ENCRYPTION_KEY
    if not key:
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest()).decode()
    return Fernet(key)


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        raise ValueError("Cannot decrypt: the encryption key changed. Add the bot again.") from None
