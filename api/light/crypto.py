"""Symmetric encryption and secret masking utilities for user settings."""

from __future__ import annotations

import base64
import hashlib
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


def _get_cipher() -> Fernet:
    """Retrieve encryption key from environment and return configured Fernet cipher."""
    raw_key = os.environ.get("SETTINGS_ENCRYPTION_KEY")
    if not raw_key:
        raise RuntimeError("SETTINGS_ENCRYPTION_KEY environment variable is required")

    try:
        return Fernet(raw_key.encode("utf-8"))
    except (ValueError, Exception):
        # Derive standard 32-byte urlsafe-base64 key via SHA256 if arbitrary passphrase provided
        digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
        derived_key = base64.urlsafe_b64encode(digest)
        return Fernet(derived_key)


def encrypt_secret(plaintext: str | None) -> str | None:
    """Encrypt a secret string at rest using Fernet symmetric encryption."""
    if not plaintext:
        return None

    cipher = _get_cipher()
    token = cipher.encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_secret(ciphertext: str | None) -> str | None:
    """Decrypt a ciphertext token back into plaintext."""
    if not ciphertext:
        return None

    cipher = _get_cipher()
    try:
        decrypted = cipher.decrypt(ciphertext.encode("utf-8"))
        return decrypted.decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Decryption failed: corrupted ciphertext or mismatched key") from exc


def mask_secret(secret: str | None) -> str:
    """Mask sensitive credentials for safe API reads while revealing only presence/suffix.

    Example:
        - None or "" -> ""
        - "sk-abc1234xyz" -> "sk-****4xyz"
        - "supersecret" -> "****cret"
        - "123" -> "****"
    """
    if not secret:
        return ""

    if len(secret) <= 4:
        return "****"

    # Retain standard prefix if exists (e.g., 'sk-')
    prefix = ""
    remainder = secret
    if "-" in secret[:5]:
        parts = secret.split("-", 1)
        prefix = f"{parts[0]}-"
        remainder = parts[1]

    if len(remainder) <= 4:
        return f"{prefix}****"

    suffix = remainder[-4:]
    return f"{prefix}****{suffix}"


def format_secret_field(secret_plaintext: str | None) -> dict[str, Any]:
    """Format a secret attribute as a masked safe payload dict."""
    is_set = bool(secret_plaintext and secret_plaintext.strip())
    masked_value = mask_secret(secret_plaintext) if is_set else ""
    return {
        "is_set": is_set,
        "masked_value": masked_value,
    }
