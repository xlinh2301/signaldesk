"""Authentication router handling registration, login, logout, and current user lookup."""

from __future__ import annotations

import os
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from api.light.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    get_current_user,
    hash_password,
    verify_password,
)
from api.light.db import get_db
from api.light.models import User

router = APIRouter()

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


class RegisterRequest(BaseModel):
    """Payload for registering a new user."""

    email: str
    password: str = Field(min_length=8, description="Password must be at least 8 characters long")

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        trimmed = v.strip().lower()
        if not EMAIL_REGEX.match(trimmed):
            raise ValueError("Invalid email address format")
        return trimmed


class LoginRequest(BaseModel):
    """Payload for user login."""

    email: str
    password: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        trimmed = v.strip().lower()
        if not EMAIL_REGEX.match(trimmed):
            raise ValueError("Invalid email address format")
        return trimmed


class UserResponse(BaseModel):
    """Public user identity response."""

    id: str
    email: str


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Register a new user account with PBKDF2 hashed password."""
    normalized_email = payload.email.lower().strip()

    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    pwd_hash, salt = hash_password(payload.password)
    new_user = User(
        email=normalized_email,
        password_hash=pwd_hash,
        salt=salt,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "id": new_user.id,
        "email": new_user.email,
    }


@router.post("/login", status_code=status.HTTP_200_OK)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Authenticate user credentials and attach an HttpOnly session cookie."""
    normalized_email = payload.email.lower().strip()

    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.password_hash, user.salt):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_session_token(user_id=user.id, email=user.email)
    is_production = os.environ.get("VERCEL_ENV") == "production"

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_production,
        path="/",
    )

    return {
        "id": user.id,
        "email": user.email,
        "message": "Login successful",
    }


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(response: Response) -> dict[str, str]:
    """Clear session cookie to invalidate client session."""
    is_production = os.environ.get("VERCEL_ENV") == "production"
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=is_production,
    )
    return {"message": "Logged out"}


@router.get("/me", status_code=status.HTTP_200_OK, response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Return currently authenticated user identity."""
    return {
        "id": current_user.id,
        "email": current_user.email,
    }
