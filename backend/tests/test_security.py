from fastapi.testclient import TestClient
from jose import jwt

from app.config import settings
from app.main import app
from app.security import JWT_ALGORITHM, create_access_token, hash_password, verify_password


def test_password_hash_verifies_only_correct_password():
    encoded = hash_password("correct horse battery staple")

    assert encoded.startswith("scrypt$")
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("incorrect password", encoded)


def test_access_token_contains_user_id(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret_key", "test-signing-secret")

    token = create_access_token(42)
    claims = jwt.decode(token, "test-signing-secret", algorithms=[JWT_ALGORITHM])

    assert claims["sub"] == "42"


def test_customer_api_requires_bearer_token():
    response = TestClient(app).get("/api/customers")

    assert response.status_code == 401
