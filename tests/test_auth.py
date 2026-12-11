from datetime import datetime, timedelta, timezone

import jwt
import pytest
from argon2 import PasswordHasher

from config import settings
from models import User
from schemas import Role
from security import create_access_token, verify_password
from tests.conftest import PASSWORD, bearer, create_user


def make_token(payload: dict, key: str | None = None, algorithm: str = "HS256") -> dict[str, str]:
    """A hand-made login token; every claim is valid unless the test overrides it (None = leave it out)."""
    payload = {"aud": "access", **payload}
    payload = {claim: value for claim, value in payload.items() if value is not None}
    token = jwt.encode(payload, key if key is not None else settings.app_secret_key, algorithm=algorithm)
    return {"Authorization": f"Bearer {token}"}


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- /token

def test_login_returns_a_working_bearer_token(client, admin):
    response = client.post("/token", data={"username": "admin@uni.edu", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.access_token_expire_minutes * 60

    claims = jwt.decode(body["access_token"], settings.app_secret_key, algorithms=[settings.jwt_algorithm],
                        audience="access")
    assert claims["sub"] == str(admin.id)
    assert claims["exp"] - claims["iat"] == settings.access_token_expire_minutes * 60

    me = client.get("/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "admin@uni.edu" and me.json()["role"] == "admin"


def test_login_email_is_case_insensitive(client, admin):
    response = client.post("/token", data={"username": "  ADMIN@Uni.edu ", "password": PASSWORD})
    assert response.status_code == 200


@pytest.mark.parametrize("username, password", [
    ("admin@uni.edu", "wrong-password"),
    ("nobody@uni.edu", PASSWORD),
])
def test_bad_login_is_401_with_the_same_message(client, admin, username, password):
    response = client.post("/token", data={"username": username, "password": password})
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"
    assert response.headers["www-authenticate"] == "Bearer"


def test_deactivated_account_cannot_log_in(client, session):
    create_user(session, "gone@uni.edu", Role.REGISTRAR, is_active=False)
    response = client.post("/token", data={"username": "gone@uni.edu", "password": PASSWORD})
    assert response.status_code == 403


def test_weak_hash_is_upgraded_on_login(client, session):
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
    user = User(email="old@uni.edu", hashed_password=weak, role=Role.REGISTRAR, email_verified_at=now())
    session.add(user)
    session.commit()

    assert client.post("/token", data={"username": "old@uni.edu", "password": PASSWORD}).status_code == 200
    session.refresh(user)
    assert user.hashed_password != weak
    assert verify_password(PASSWORD, user.hashed_password)


# ---------------------------------------------------------------- 401: no or bad token

def test_missing_token_is_401(client):
    response = client.get("/users/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", [
    "Bearer not-a-jwt",
    "Bearer ",
    "Basic YWRtaW46cGFzc3dvcmQ=",
    "Bearer a.b.c",
])
def test_malformed_token_is_401(client, admin, header):
    response = client.get("/users/me", headers={"Authorization": header})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_expired_token_is_401(client, admin):
    token = create_access_token(admin.id, expires_delta=timedelta(seconds=-1))
    response = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Token has expired"
    assert response.headers["www-authenticate"] == "Bearer"


def test_token_signed_with_another_key_is_401(client, admin):
    headers = make_token({"sub": str(admin.id), "iat": now(), "exp": now() + timedelta(minutes=5)},
                         key="a-different-secret-key-that-is-32-chars-long")
    assert client.get("/users/me", headers=headers).status_code == 401


def test_tampered_token_is_401(client, admin):
    token = create_access_token(admin.id)
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[:-2]}{'AA' if signature[-2:] != 'AA' else 'BB'}"
    assert client.get("/users/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401


def test_unsigned_alg_none_token_is_401(client, admin):
    token = jwt.encode({"sub": str(admin.id), "iat": now(), "exp": now() + timedelta(minutes=5)},
                       key=None, algorithm="none")
    assert client.get("/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


@pytest.mark.filterwarnings("ignore::jwt.warnings.InsecureKeyLengthWarning")
def test_token_with_other_hmac_algorithm_is_401(client, admin):
    headers = make_token({"sub": str(admin.id), "iat": now(), "exp": now() + timedelta(minutes=5)},
                         algorithm="HS512")
    assert client.get("/users/me", headers=headers).status_code == 401


@pytest.mark.parametrize("change", [
    {"sub": None}, {"exp": None}, {"iat": None}, {"aud": None},   # None = leave the claim out
    {"sub": "not-a-number"},
    {"aud": "email-verification"},                               # a verification token is not a login token
    {"aud": "something-else"},
])
def test_token_with_missing_or_bad_claims_is_401(client, admin, change):
    claims = {"sub": str(admin.id), "iat": now(), "exp": now() + timedelta(minutes=5)}
    claims.update(change)
    assert client.get("/users/me", headers=make_token(claims)).status_code == 401


def test_token_for_deleted_user_is_401(client, session):
    user = create_user(session, "temp@uni.edu", Role.REGISTRAR)
    headers = bearer(user.id)
    session.delete(user)
    session.commit()
    assert client.get("/users/me", headers=headers).status_code == 401


def test_token_stops_working_when_account_is_deactivated(client, admin_headers, registrar, registrar_headers):
    assert client.get("/users/me", headers=registrar_headers).status_code == 200
    client.patch(f"/users/{registrar.id}", json={"is_active": False}, headers=admin_headers)
    assert client.get("/users/me", headers=registrar_headers).status_code == 401


def test_role_change_applies_to_existing_token(client, admin_headers, registrar, registrar_headers):
    assert client.get("/users/", headers=registrar_headers).status_code == 403
    client.patch(f"/users/{registrar.id}", json={"role": "admin"}, headers=admin_headers)
    assert client.get("/users/", headers=registrar_headers).status_code == 200


# ---------------------------------------------------------------- /users/me

def test_me_for_a_student_includes_their_student_id(client, student, student_headers):
    me = client.get("/users/me", headers=student_headers).json()
    assert me["role"] == "student" and me["student_id"] == student["id"]
    assert "hashed_password" not in me


def test_change_own_password(client, admin, login):
    headers = login("admin@uni.edu")
    wrong = client.post("/users/me/password", headers=headers,
                        json={"current_password": "nope", "new_password": "brand-new-password"})
    assert wrong.status_code == 400

    short = client.post("/users/me/password", headers=headers,
                        json={"current_password": PASSWORD, "new_password": "short"})
    assert short.status_code == 422

    ok = client.post("/users/me/password", headers=headers,
                     json={"current_password": PASSWORD, "new_password": "brand-new-password"})
    assert ok.status_code == 204
    assert client.post("/token", data={"username": "admin@uni.edu", "password": PASSWORD}).status_code == 401
    assert client.post("/token", data={"username": "admin@uni.edu", "password": "brand-new-password"}).status_code == 200


def test_placeholder_auth_routes_are_gone(client):
    paths = client.get("/openapi.json").json()["paths"]
    for removed in ("/student/login/", "/student/verify-header/", "/student/register/"):
        assert removed not in paths
    assert "/token" in paths
