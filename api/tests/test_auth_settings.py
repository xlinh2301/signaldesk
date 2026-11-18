"""Comprehensive tests for S2 Secure Account & Settings.

Covers:
- Password PBKDF2 hashing & verification
- JWT session token lifecycle, tampering, and expiration
- Symmetric encryption/decryption and secret masking
- Auth routes: register (201, 409, 422), login, logout, me (200, 401)
- Settings routes: GET (masked), PUT (encrypted at rest, version bump)
- Multi-tenant cross-account isolation
"""

from __future__ import annotations

import os
import time
from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

# Ensure test secrets are configured before importing app components
os.environ["JWT_SECRET"] = "test-jwt-super-secret-key-32-bytes!!"
os.environ["SETTINGS_ENCRYPTION_KEY"] = "test-encryption-key-for-settings-32!"

from api.index import app
from api.light.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    decode_session_token,
    get_current_user,
    hash_password,
    verify_password,
)
from api.light.crypto import (
    decrypt_secret,
    encrypt_secret,
    format_secret_field,
    mask_secret,
)
from api.light.db import get_db
from api.light.models import Base, User, UserSettings


@pytest.fixture(autouse=True)
def test_db():
    """Create isolated in-memory SQLite database per test run."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        session = testing_session_local()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield testing_session_local
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    """FastAPI test client instance."""
    return TestClient(app)


# -------------------------------------------------------------------------
# 1. PBKDF2 Hash & Verify Tests
# -------------------------------------------------------------------------

def test_password_hash_and_verification():
    raw_pwd = "CorrectHorseBatteryStaple99!"
    pwd_hash, salt = hash_password(raw_pwd)

    assert pwd_hash is not None
    assert len(salt) > 0
    assert verify_password(raw_pwd, pwd_hash, salt) is True
    assert verify_password("WrongPassword123!", pwd_hash, salt) is False


def test_password_salting_uniqueness():
    raw_pwd = "SamePasswordAcrossUsers123!"
    hash1, salt1 = hash_password(raw_pwd)
    hash2, salt2 = hash_password(raw_pwd)

    assert salt1 != salt2
    assert hash1 != hash2


# -------------------------------------------------------------------------
# 2. JWT Session Lifecycle Tests
# -------------------------------------------------------------------------

def test_jwt_create_and_decode():
    token = create_session_token(user_id="usr_123", email="user@example.com")
    payload = decode_session_token(token)

    assert payload["sub"] == "usr_123"
    assert payload["email"] == "user@example.com"
    assert "exp" in payload


def test_jwt_expiration_rejected():
    token = create_session_token(
        user_id="usr_expired",
        email="expired@example.com",
        expires_delta=timedelta(seconds=-10),
    )
    with pytest.raises(ValueError, match="Session token has expired"):
        decode_session_token(token)


def test_jwt_tampered_signature_rejected():
    token = create_session_token(user_id="usr_orig", email="orig@example.com")
    parts = token.split(".")
    tampered_sig = parts[2][:-4] + "xxxx"
    tampered_token = f"{parts[0]}.{parts[1]}.{tampered_sig}"

    with pytest.raises(ValueError, match="Invalid token signature"):
        decode_session_token(tampered_token)


def test_jwt_malformed_token():
    with pytest.raises(ValueError, match="Invalid JWT token structure"):
        decode_session_token("not.a.valid.jwt.token.structure")


# -------------------------------------------------------------------------
# 3. Symmetric Encryption & Masking Tests
# -------------------------------------------------------------------------

def test_crypto_round_trip():
    payload_text = "sample-payload-for-crypto-roundtrip"  # pragma: allowlist secret
    ciphertext = encrypt_secret(payload_text)

    assert ciphertext is not None
    assert ciphertext != payload_text
    assert decrypt_secret(ciphertext) == payload_text


def test_crypto_handles_empty_values():
    assert encrypt_secret(None) is None
    assert encrypt_secret("") is None
    assert decrypt_secret(None) is None
    assert decrypt_secret("") is None


def test_mask_secret_rules():
    assert mask_secret(None) == ""
    assert mask_secret("") == ""
    assert mask_secret("123") == "****"
    assert mask_secret("api-12345678") == "api-****5678"
    assert mask_secret("provider-12345678") == "****5678"
    assert mask_secret("supersecretkey") == "****tkey"


def test_format_secret_field():
    empty_field = format_secret_field(None)
    assert empty_field == {"is_set": False, "masked_value": ""}

    set_field = format_secret_field("provider-alpha-987654321")
    assert set_field["is_set"] is True
    assert set_field["masked_value"].startswith("****")
    assert set_field["masked_value"].endswith("4321")
    assert "alpha" not in set_field["masked_value"]


# -------------------------------------------------------------------------
# 4. Authentication Endpoints Integration Tests
# -------------------------------------------------------------------------

def test_register_flow(client: TestClient):
    # Valid registration -> 201
    resp = client.post(
        "/api/auth/register",
        json={"email": "alice@example.com", "password": "SecurePassword123!"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["email"] == "alice@example.com"

    # Duplicate registration -> 409 Conflict
    dup_resp = client.post(
        "/api/auth/register",
        json={"email": "alice@example.com", "password": "DifferentPassword123!"},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["detail"] == "Email already registered"

    # Invalid email -> 422
    inv_email = client.post(
        "/api/auth/register",
        json={"email": "not-an-email", "password": "SecurePassword123!"},
    )
    assert inv_email.status_code == 422

    # Short password (< 8 chars) -> 422
    inv_pwd = client.post(
        "/api/auth/register",
        json={"email": "bob@example.com", "password": "short"},
    )
    assert inv_pwd.status_code == 422


def test_login_and_logout_flow():
    c = TestClient(app)
    c.post(
        "/api/auth/register",
        json={"email": "charlie@example.com", "password": "StrongPassword888!"},
    )

    # Invalid credentials -> 401
    bad_login = c.post(
        "/api/auth/login",
        json={"email": "charlie@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401
    assert SESSION_COOKIE_NAME not in bad_login.cookies

    # Unknown user -> 401
    unknown_login = c.post(
        "/api/auth/login",
        json={"email": "unknown@example.com", "password": "StrongPassword888!"},
    )
    assert unknown_login.status_code == 401

    # Valid login -> 200 + cookie stored in client session
    login_resp = c.post(
        "/api/auth/login",
        json={"email": "charlie@example.com", "password": "StrongPassword888!"},
    )
    assert login_resp.status_code == 200
    assert SESSION_COOKIE_NAME in login_resp.cookies

    # /api/auth/me with session cookie
    me_resp = c.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "charlie@example.com"

    # Logout -> 200 + cookie cleared
    logout_resp = c.post("/api/auth/logout")
    assert logout_resp.status_code == 200

    # /api/auth/me after logout -> 401
    me_after = c.get("/api/auth/me")
    assert me_after.status_code == 401


def test_me_unauthenticated():
    c = TestClient(app)
    resp = c.get("/api/auth/me")
    assert resp.status_code == 401


# -------------------------------------------------------------------------
# 5. Settings Endpoints & Encryption at Rest Tests
# -------------------------------------------------------------------------

def test_settings_masked_read_and_encrypted_update(test_db):
    c = TestClient(app)
    # Register and login
    c.post(
        "/api/auth/register",
        json={"email": "tenant1@example.com", "password": "PasswordTen1!"},
    )
    login_resp = c.post(
        "/api/auth/login",
        json={"email": "tenant1@example.com", "password": "PasswordTen1!"},
    )
    assert login_resp.status_code == 200

    # Initial GET -> defaults with masked/empty secrets
    get_init = c.get("/api/settings")
    assert get_init.status_code == 200
    init_data = get_init.json()
    assert init_data["crawl_api_url"] == ""
    assert init_data["crawl_api_key"]["is_set"] is False
    assert init_data["version"] == 1

    # PUT settings with sensitive secrets
    put_resp = c.put(
        "/api/settings",
        json={
            "crawl_api_url": "https://api.crawlprovider.com",
            "crawl_api_key": "token-real-crawl-fixture-1234",
            "proxy_url": "http://user:proxysecret@proxy.network:8080",
        },
    )
    assert put_resp.status_code == 200
    put_data = put_resp.json()

    # Verify version incremented
    assert put_data["version"] == 2
    assert put_data["crawl_api_url"] == "https://api.crawlprovider.com"

    # Verify response is strictly MASKED, never plaintext
    assert put_data["crawl_api_key"]["is_set"] is True
    assert "token-real-crawl-fixture-1234" not in str(put_data)
    assert put_data["crawl_api_key"]["masked_value"].startswith("****")
    assert put_data["crawl_api_key"]["masked_value"].endswith("1234")
    assert put_data["proxy_url"]["is_set"] is True
    assert "proxysecret" not in str(put_data)

    # Verify database persistence stores CIPHERTEXT, never plaintext
    session = test_db()
    try:
        user = session.query(User).filter(User.email == "tenant1@example.com").first()
        db_settings = session.query(UserSettings).filter(UserSettings.user_id == user.id).first()

        assert db_settings is not None
        assert db_settings.crawl_api_key_encrypted is not None
        assert "token-real-crawl-fixture-1234" not in db_settings.crawl_api_key_encrypted
        assert "proxysecret" not in db_settings.proxy_url_encrypted
        # Decrypts back to the original secret
        assert decrypt_secret(db_settings.crawl_api_key_encrypted) == "token-real-crawl-fixture-1234"
    finally:
        session.close()


# -------------------------------------------------------------------------
# 6. Multi-Tenant Cross-Account Isolation Tests
# -------------------------------------------------------------------------

def test_strict_multi_tenant_isolation():
    client_a = TestClient(app)
    client_b = TestClient(app)

    # Register & login User A
    client_a.post(
        "/api/auth/register",
        json={"email": "tenant_a@example.com", "password": "PasswordForUserA!"},
    )
    client_a.post(
        "/api/auth/login",
        json={"email": "tenant_a@example.com", "password": "PasswordForUserA!"},
    )

    # User A updates settings
    client_a.put(
        "/api/settings",
        json={
            "crawl_api_url": "https://api.user-a.com",
            "crawl_api_key": "token-fixture-key-of-user-aaaa",
            "proxy_url": "http://proxy-a.org:3128",
        },
    )

    # Register & login User B
    client_b.post(
        "/api/auth/register",
        json={"email": "tenant_b@example.com", "password": "PasswordForUserB!"},
    )
    client_b.post(
        "/api/auth/login",
        json={"email": "tenant_b@example.com", "password": "PasswordForUserB!"},
    )

    # User B updates settings
    client_b.put(
        "/api/settings",
        json={
            "crawl_api_url": "https://api.user-b.com",
            "crawl_api_key": "token-fixture-key-of-user-bbbb",
            "proxy_url": "http://proxy-b.org:8080",
        },
    )

    # Inspect User A settings via client_a
    get_a = client_a.get("/api/settings").json()
    assert get_a["crawl_api_url"] == "https://api.user-a.com"
    assert get_a["crawl_api_key"]["masked_value"].endswith("aaaa")

    # Inspect User B settings via client_b
    get_b = client_b.get("/api/settings").json()
    assert get_b["crawl_api_url"] == "https://api.user-b.com"
    assert get_b["crawl_api_key"]["masked_value"].endswith("bbbb")

    # Ensure no crosstalk or leakage
    assert get_a["crawl_api_url"] != get_b["crawl_api_url"]
    assert get_a["crawl_api_key"]["masked_value"] != get_b["crawl_api_key"]["masked_value"]
