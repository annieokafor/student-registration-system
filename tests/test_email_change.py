"""A student changing their own email: the new address waits in pending_email until its link is clicked."""
from datetime import timedelta

import pytest
from sqlmodel import select

from models import User
from schemas import Role
from security import create_email_token
from tests.conftest import PASSWORD, STUDENT

PROFILE = {k: v for k, v in STUDENT.items() if k != "password"}
OLD = STUDENT["email"]


@pytest.fixture
def me(student, student_headers):
    """The logged-in student: their record and their headers."""
    return {"id": student["id"], "headers": student_headers, "url": f"/student/{student['id']}"}


def request_change(client, me, email, method="PATCH"):
    body = {"email": email} if method == "PATCH" else {**PROFILE, "email": email}
    return client.request(method, me["url"], json=body, headers=me["headers"])


def can_log_in(client, email):
    return client.post("/token", data={"username": email, "password": PASSWORD}).status_code == 200


def account(session):
    session.expire_all()
    return session.exec(select(User).where(User.role == Role.STUDENT)).one()


def confirm(client, outbox, email):
    return client.get("/auth/verify", params={"token": outbox.last_token(email)})


@pytest.mark.parametrize("method", ["PATCH", "PUT"])
def test_requesting_a_change_keeps_the_old_login_email(client, session, outbox, me, method):
    response = request_change(client, me, "New@Uni.edu", method)
    assert response.status_code == 200
    assert (response.json()["email"], response.json()["pending_email"]) == (OLD, "new@uni.edu")

    user = account(session)
    assert (user.email, user.pending_email) == (OLD, "new@uni.edu")
    assert can_log_in(client, OLD) and not can_log_in(client, "new@uni.edu")

    # The link goes to the NEW address only.
    [message] = outbox.to("new@uni.edu")
    assert message.subject == "Confirm your new email address"
    assert outbox.to(OLD) == []


def test_confirming_switches_the_login_email(client, session, outbox, me):
    request_change(client, me, "new@uni.edu")
    response = confirm(client, outbox, "new@uni.edu")
    assert response.status_code == 200 and "new@uni.edu" in response.json()["message"]

    user = account(session)
    assert (user.email, user.pending_email, user.pending_email_change_id) == ("new@uni.edu", None, None)
    assert user.email_verified_at is not None
    assert can_log_in(client, "new@uni.edu") and not can_log_in(client, OLD)
    assert client.get("/users/me", headers=me["headers"]).json()["email"] == "new@uni.edu"

    # A used link can't be replayed (there is no pending change any more).
    assert confirm(client, outbox, "new@uni.edu").status_code == 400


def test_mistyped_email_does_not_lock_the_student_out(client, session, outbox, me):
    request_change(client, me, "anie54@gmial.com")              # typo: the student never gets this email
    assert can_log_in(client, OLD)                               # still logs in with the old address
    typo_link = outbox.last_token("anie54@gmial.com")

    request_change(client, me, "annie.fixed@uni.edu")            # they simply try again
    assert confirm(client, outbox, "annie.fixed@uni.edu").status_code == 200
    assert can_log_in(client, "annie.fixed@uni.edu")
    # Whoever owns the mistyped address can't take the account over with the first link.
    assert client.get("/auth/verify", params={"token": typo_link}).status_code == 400
    assert account(session).email == "annie.fixed@uni.edu"


def test_a_new_request_replaces_the_pending_one_and_old_links_stop_working(client, session, outbox, me):
    request_change(client, me, "first@uni.edu")
    first_link = outbox.last_token("first@uni.edu")
    request_change(client, me, "second@uni.edu")
    assert account(session).pending_email == "second@uni.edu"

    response = client.get("/auth/verify", params={"token": first_link})
    assert response.status_code == 400 and "no longer valid" in response.json()["detail"]
    assert account(session).email == OLD

    assert confirm(client, outbox, "second@uni.edu").status_code == 200
    assert account(session).email == "second@uni.edu"


def test_going_back_to_an_earlier_address_does_not_revive_its_old_link(client, session, outbox, me):
    request_change(client, me, "first@uni.edu")
    stale_link = outbox.last_token("first@uni.edu")
    request_change(client, me, "second@uni.edu")
    request_change(client, me, "first@uni.edu")                  # same address again: a new request
    assert account(session).pending_email == "first@uni.edu"

    assert client.get("/auth/verify", params={"token": stale_link}).status_code == 400
    assert confirm(client, outbox, "first@uni.edu").status_code == 200   # only the newest link works


@pytest.mark.parametrize("taken", ["other@uni.edu", "OTHER@Uni.edu", "registrar@uni.edu"])
def test_duplicate_email_is_409_when_requested(client, session, outbox, me, make_student, registrar, taken):
    make_student(email="other@uni.edu")
    for method in ("PATCH", "PUT"):
        assert request_change(client, me, taken, method).status_code == 409
    assert account_of(session, OLD).pending_email is None
    assert outbox.to(taken.lower()) == []


def account_of(session, email):
    session.expire_all()
    return session.exec(select(User).where(User.email == email)).one()


def test_duplicate_email_is_checked_again_when_confirmed(client, session, outbox, me, admin_headers):
    request_change(client, me, "wanted@uni.edu")
    # Before the student clicks, an admin creates another account with that address.
    client.post("/student/", json={**STUDENT, "email": "WANTED@uni.edu"}, headers=admin_headers)

    response = confirm(client, outbox, "wanted@uni.edu")
    assert response.status_code == 409
    user = account_of(session, OLD)
    assert (user.email, user.pending_email) == (OLD, None)       # unchanged, and the dead request is dropped
    assert can_log_in(client, OLD)


def test_admin_change_applies_immediately_and_cancels_a_pending_request(client, session, outbox, me,
                                                                         admin_headers):
    request_change(client, me, "pending@uni.edu")
    pending_link = outbox.last_token("pending@uni.edu")

    response = client.patch(me["url"], json={"email": "Admin.Set@uni.edu"}, headers=admin_headers)
    assert response.status_code == 200
    assert (response.json()["email"], response.json()["pending_email"]) == ("admin.set@uni.edu", None)
    user = account_of(session, "admin.set@uni.edu")
    assert user.email_verified_at is not None and user.pending_email_change_id is None
    assert can_log_in(client, "admin.set@uni.edu")
    assert outbox.to("admin.set@uni.edu") == []                  # no confirmation needed
    assert client.get("/auth/verify", params={"token": pending_link}).status_code == 400


def test_admin_change_verifies_an_unverified_student(client, session, admin_headers, outbox):
    student = client.post("/auth/register", json=STUDENT).json()
    client.patch(f"/student/{student['id']}", json={"email": "checked@uni.edu"}, headers=admin_headers)
    assert account_of(session, "checked@uni.edu").email_verified_at is not None
    assert can_log_in(client, "checked@uni.edu")


def test_admin_email_conflict_is_still_409(client, me, admin_headers, make_student):
    make_student(email="other@uni.edu")
    assert client.patch(me["url"], json={"email": "OTHER@uni.edu"}, headers=admin_headers).status_code == 409


def test_sending_the_current_email_changes_nothing(client, session, outbox, me):
    assert client.put(me["url"], json={**PROFILE, "name": "Annie"}, headers=me["headers"]).status_code == 200
    assert account(session).pending_email is None and outbox.messages == []


def test_expired_change_link_is_rejected(client, session, me, outbox):
    request_change(client, me, "new@uni.edu")
    user = account(session)
    expired = create_email_token(user.id, "new@uni.edu", user.pending_email_change_id,
                                 expires_delta=timedelta(seconds=-1))
    response = client.get("/auth/verify", params={"token": expired})
    assert response.status_code == 400 and "expired" in response.json()["detail"]
    assert account(session).email == OLD


def test_change_link_with_a_forged_change_id_is_rejected(client, session, me):
    request_change(client, me, "new@uni.edu")
    user = account(session)
    # Correctly signed, but the change_id doesn't match the account's request.
    forged = create_email_token(user.id, "new@uni.edu", "guessed-change-id")
    assert client.get("/auth/verify", params={"token": forged}).status_code == 400
    # And a plain sign-up style link for the pending address doesn't switch the email either.
    assert client.get("/auth/verify", params={"token": create_email_token(user.id, "new@uni.edu")}).status_code == 400
    assert account(session).email == OLD


def test_change_requests_are_rate_limited_per_target_address(client, me):
    for _ in range(3):                                           # RATE_LIMIT_RESEND_EMAIL = 3/hour
        assert request_change(client, me, "victim@uni.edu").status_code == 200
    response = request_change(client, me, "victim@uni.edu")
    assert response.status_code == 429 and int(response.headers["Retry-After"]) > 0
