"""Settings router providing encrypted account-scoped configuration and masked secret reads."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.light.auth import get_current_user
from api.light.crypto import decrypt_secret, encrypt_secret, format_secret_field
from api.light.db import get_db
from api.light.models import User, UserSettings

router = APIRouter()


class SecretFieldResponse(BaseModel):
    """Safe masked representation of sensitive secrets."""

    is_set: bool
    masked_value: str


class SettingsResponse(BaseModel):
    """Account-scoped settings with masked secrets and version tracking."""

    crawl_api_url: str = ""
    crawl_api_key: SecretFieldResponse
    proxy_url: SecretFieldResponse
    version: int


class SettingsUpdateRequest(BaseModel):
    """Payload to update account-scoped settings."""

    crawl_api_url: str | None = Field(default=None, max_length=512)
    crawl_api_key: str | None = Field(default=None, description="Plaintext secret to encrypt at rest")
    proxy_url: str | None = Field(default=None, description="Plaintext proxy URL to encrypt at rest")


def _build_settings_response(settings: UserSettings) -> dict[str, Any]:
    crawl_key_plain = (
        decrypt_secret(settings.crawl_api_key_encrypted)
        if settings.crawl_api_key_encrypted
        else None
    )
    proxy_url_plain = (
        decrypt_secret(settings.proxy_url_encrypted)
        if settings.proxy_url_encrypted
        else None
    )

    return {
        "crawl_api_url": settings.crawl_api_url or "",
        "crawl_api_key": format_secret_field(crawl_key_plain),
        "proxy_url": format_secret_field(proxy_url_plain),
        "version": settings.version,
    }


@router.get("", status_code=status.HTTP_200_OK, response_model=SettingsResponse)
def get_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve tenant settings with sensitive values masked."""
    settings = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    if not settings:
        settings = UserSettings(user_id=current_user.id, version=1)
        db.add(settings)
        db.commit()
        db.refresh(settings)

    return _build_settings_response(settings)


@router.put("", status_code=status.HTTP_200_OK, response_model=SettingsResponse)
def update_settings(
    payload: SettingsUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Encrypt and persist settings at rest, incrementing the record version."""
    settings = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    if not settings:
        settings = UserSettings(user_id=current_user.id, version=0)
        db.add(settings)

    if payload.crawl_api_url is not None:
        settings.crawl_api_url = payload.crawl_api_url.strip()

    if payload.crawl_api_key is not None:
        trimmed_key = payload.crawl_api_key.strip()
        if not trimmed_key:
            settings.crawl_api_key_encrypted = None
        elif not trimmed_key.startswith("****"):
            settings.crawl_api_key_encrypted = encrypt_secret(trimmed_key)

    if payload.proxy_url is not None:
        trimmed_proxy = payload.proxy_url.strip()
        if not trimmed_proxy:
            settings.proxy_url_encrypted = None
        elif not trimmed_proxy.startswith("****"):
            settings.proxy_url_encrypted = encrypt_secret(trimmed_proxy)

    settings.version += 1
    db.commit()
    db.refresh(settings)

    return _build_settings_response(settings)
