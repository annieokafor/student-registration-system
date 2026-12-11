from datetime import timedelta

import jwt
import pytest
from sqlmodel import select

from config import settings
from models import User
from schemas import Role
from security import create_access_token, create_email_token
from tests.conftest import PASSWORD, STUDENT, create_user

LOGIN = {"username": STUDENT["email"], "password": PASSWORD}


def register(client, **overrides):
    response = client.post("/auth/register", json={**STUDENT, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def user_by_email(session, email):
    session.expire_all()
    return session.exec(select(User).where(User.email == email)).one()


def verify(client, token):
    return client.get("/auth/verify", params={"token": token})


# ---------------------------------------------------------------- sign-up email

def test_registration_emails_a_verification_link(client, outbox, session):
    register(client)
    [message] = outbox.to(STUDENT["email"])
    assert message.subject == "Verify your email address"
    assert f"{settings.public_base_url}/app/#/verify?token=" in message.body

    user = user_by_email(session, STUDENT["email"])
    assert user.email_verified_at is None
    assert verify(client, outbox.last_token(STUDENT["email"])).json()["message"].startswith("Email verified")
    assert user_by_email(session, STUDENT["email"]).email_verified_at is not None


def test_failed_registration_sends_no_email(client, outbox, make_student):
    make_student()
    assert client.post("/auth/register", json=STUDENT).status_code == 409
    assert client.post("/auth/register", json={**STUDENT, "email": "x@uni.edu", "role": "admin"}).status_code == 422
    assert outbox.messages == []


def test_unverified_student_cannot_log_in_until_verified(client, outbox):
    register(client)
    response = client.post("/token", data=LOGIN)
    assert response.status_code == 403
    assert "not verified" in response.json()["detail"]
    # The check comes after the password check, so a wrong password still gets the usual 401.
    assert client.post("/token", data={**LOGIN, "password": "wrong-password"}).status_code == 401

    verify(client, outbox.last_token(STUDENT["email"]))
    assert client.post("/token", data=LOGIN).status_code == 200


def test_verifying_twice_is_fine(client, outbox):
    register(client)
    token = outbox.last_token(STUDENT["email"])
    assert verify(client, token).status_code == 200
    second = verify(client, token)
    assert second.status_code == 200 and "already verified" in second.json()["message"]


def test_me_reports_verification(client, outbox, login):
    register(client)
    verify(client, outbox.last_token(STUDENT["email"]))
    me = client.get("/users/me", headers=login(STUDENT["email"])).json()
    assert me["email_verified"] is True and me["pending_email"] is None


# ---------------------------------------------------------------- bad links

def test_expired_link_is_rejected(client, session):
    register(client)
    user = user_by_email(session, STUDENT["email"])
    token = create_email_token(user.id, user.email, expires_delta=timedelta(seconds=-1))
    response = verify(client, token)
    assert response.status_code == 400 and "expired" in response.json()["detail"]
    assert user_by_email(session, STUDENT["email"]).email_verified_at is None


def test_tampered_link_is_rejected(client, outbox, session):
    register(client)
    token = outbox.last_token(STUDENT["email"])
    header, payload, signature = token.split(".")
    for bad in (
        f"{header}.{payload}.{signature[:-2]}{'AA' if signature[-2:] != 'AA' else 'BB'}",   # signature changed
        f"{header}.{payload[:-2]}xx.{signature}",                                          # payload changed
        token[:-10],
        "not-a-token",
    ):
        assert verify(client, bad).status_code == 400, bad
    assert user_by_email(session, STUDENT["email"]).email_verified_at is None


def test_link_signed_with_another_key_is_rejected(client, session):
    register(client)
    user = user_by_email(session, STUDENT["email"])
    forged = jwt.encode({"sub": str(user.id), "email": user.email, "aud": "email-verification",
                         "iat": 1_700_000_000, "exp": 4_000_000_000},
                        "another-secret-key-that-is-at-least-32-chars", algorithm="HS256")
    assert verify(client, forged).status_code == 400


def test_login_token_cannot_verify_an_email(client, session):
    register(client)
    user = user_by_email(session, STUDENT["email"])
    assert verify(client, create_access_token(user.id)).status_code == 400
    assert user_by_email(session, STUDENT["email"]).email_verified_at is None


def test_verification_token_cannot_be_used_to_log_in(client, outbox):
    register(client)
    token = outbox.last_token(STUDENT["email"])
    assert client.get("/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_link_for_a_deleted_account_is_rejected(client, outbox, session):
    register(client)
    token = outbox.last_token(STUDENT["email"])
    session.delete(user_by_email(session, STUDENT["email"]))
    session.commit()
    assert verify(client, token).status_code == 400


def test_link_stops_working_once_the_email_has_changed(client, outbox, session, admin_headers):
    student = register(client)
    token = outbox.last_token(STUDENT["email"])
    client.patch(f"/student/{student['id']}", json={"email": "fixed@uni.edu"}, headers=admin_headers)
    response = verify(client, token)
    assert response.status_code == 400 and "no longer uses" in response.json()["detail"]


def test_missing_token_is_422(client):
    assert client.get("/auth/verify").status_code == 422


# ---------------------------------------------------------------- resend

RESEND_MESSAGE = "If that email has an account waiting for verification, a new link is on its way."


def test_resend_sends_a_new_working_link(client, outbox):
    register(client)
    response = client.post("/auth/resend-verification", json={"email": "ANNIE54@gmail.com"})
    assert response.status_code == 202 and response.json()["message"] == RESEND_MESSAGE
    assert len(outbox.to(STUDENT["email"])) == 2
    assert verify(client, outbox.last_token(STUDENT["email"])).status_code == 200
    assert client.post("/token", data=LOGIN).status_code == 200


def test_resend_gives_the_same_answer_for_every_email(client, outbox, session, registrar):
    register(client)
    create_user(session, "off@uni.edu", Role.REGISTRAR, is_active=False, verified=False)
    answers = {
        email: client.post("/auth/resend-verification", json={"email": email})
        for email in ("nobody@uni.edu", "registrar@uni.edu", "off@uni.edu", STUDENT["email"])
    }
    assert {(r.status_code, r.json()["message"]) for r in answers.values()} == {(202, RESEND_MESSAGE)}
    # Only the active, unverified account got an email: the sign-up email plus the resent one.
    assert [m.to for m in outbox.messages] == [STUDENT["email"], STUDENT["email"]]


def test_resend_validation(client):
    assert client.post("/auth/resend-verification", json={"email": "not-an-email"}).status_code == 422
    assert client.post("/auth/resend-verification", json={"email": "a@uni.edu", "x": 1}).status_code == 422


# ---------------------------------------------------------------- accounts verified automatically

def test_admin_created_accounts_are_verified(client, admin_headers, login, outbox):
    response = client.post("/student/", json=STUDENT, headers=admin_headers)
    assert response.status_code == 201
    headers = login(STUDENT["email"])                       # no verification step needed
    assert client.get("/users/me", headers=headers).json()["email_verified"] is True

    staff = client.post("/users/", headers=admin_headers,
                        json={"email": "reg2@uni.edu", "password": "long-enough-pw", "role": "registrar"})
    assert staff.json()["email_verified"] is True
    login("reg2@uni.edu", "long-enough-pw")
    assert outbox.messages == []                            # and no verification emails


@pytest.mark.parametrize("verified", [True, False])
def test_unverified_staff_cannot_log_in_either(client, session, verified):
    create_user(session, "staff@uni.edu", Role.REGISTRAR, verified=verified)
    status = client.post("/token", data={"username": "staff@uni.edu", "password": PASSWORD}).status_code
    assert status == (200 if verified else 403)
