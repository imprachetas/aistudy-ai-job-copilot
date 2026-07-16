"""Resume encryption using Fernet (symmetric AES-128-CBC + HMAC)."""

from cryptography.fernet import Fernet
from app.core.config import get_settings

settings = get_settings()
_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        key = settings.ENCRYPTION_KEY
        if not key:
            # Generate a key on first use if not configured (dev only)
            key = Fernet.generate_key().decode()
        _fernet = Fernet(key.encode() if isinstance(key, str) else key)
    return _fernet


def encrypt_text(text: str) -> str:
    return _get_fernet().encrypt(text.encode()).decode()


def decrypt_text(token: str) -> str:
    return _get_fernet().decrypt(token.encode()).decode()


def generate_key() -> str:
    """Helper to generate a new Fernet key for .env"""
    return Fernet.generate_key().decode()
