import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from config import Settings, settings
from main import app
from tests.conftest import PASSWORD, STUDENT

BAD_LOGIN = {"username": "admin@uni.edu", "password": "wrong-password"}


def assert_429(response, max_retry_after: int):
    assert response.status_code == 429, response.text
    retry_after = int(response.headers["Retry-After"])
    assert 0 < retry_after <= max_retry_after
    assert "Too many requests" in response.json()["detail"]
    assert "X-Process-Time" in response.headers


@pytest.fixture
def other_ip(client):
    """A second client from a different IP address, sharing the same test database."""
    with TestClient(app, client=("10.0.0.2", 50000)) as other:
        yield other


def test_login_is_limited_to_20_a_minute_per_ip(client, admin):
    for _ in range(20):
        assert client.post("/token", data=BAD_LOGIN).status_code == 401
    assert_429(client.post("/token", data=BAD_LOGIN), max_retry_after=60)
    # Successful logins count too, and are blocked just the same once the limit is reached.
    assert_429(client.post("/token", data={"username": "admin@uni.edu", "password": PASSWORD}), 60)


def test_login_hourly_window_also_applies(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_login", "100/minute;3/hour")
    for _ in range(3):
        client.post("/token", data=BAD_LOGIN)
    assert_429(client.post("/token", data=BAD_LOGIN), max_retry_after=3600)


def test_limit_is_per_ip(client, other_ip, admin):
    for _ in range(20):
        client.post("/token", data=BAD_LOGIN)
    assert client.post("/token", data=BAD_LOGIN).status_code == 429
    assert other_ip.post("/token", data={"username": "admin@uni.edu", "password": PASSWORD}).status_code == 200


def test_limit_is_checked_before_the_body_is_read(client):
    for _ in range(20):
        client.post("/token", data={})                          # 422s still count
    assert client.post("/token", data={}).status_code == 429


def test_register_is_limited_to_30_an_hour_per_ip(client, other_ip):
    for i in range(30):
        assert client.post("/auth/register", json={**STUDENT, "email": f"s{i}@uni.edu"}).status_code == 201
    assert_429(client.post("/auth/register", json={**STUDENT, "email": "late@uni.edu"}), max_retry_after=3600)
    assert other_ip.post("/auth/register", json={**STUDENT, "email": "late@uni.edu"}).status_code == 201


def test_resend_is_limited_to_5_an_hour_per_ip(client, other_ip):
    for i in range(5):
        assert client.post("/auth/resend-verification", json={"email": f"x{i}@uni.edu"}).status_code == 202
    assert_429(client.post("/auth/resend-verification", json={"email": "x9@uni.edu"}), max_retry_after=3600)
    assert other_ip.post("/auth/resend-verification", json={"email": "x9@uni.edu"}).status_code == 202


def test_resend_is_limited_to_3_an_hour_per_email_across_ips(client, other_ip, outbox):
    client.post("/auth/register", json=STUDENT)
    for sender in (client, other_ip, client):
        assert sender.post("/auth/resend-verification", json={"email": STUDENT["email"]}).status_code == 202
    assert_429(other_ip.post("/auth/resend-verification", json={"email": "ANNIE54@gmail.com"}), 3600)
    assert len(outbox.to(STUDENT["email"])) == 4                # sign-up email + 3 resends
    # A different address is not affected.
    assert other_ip.post("/auth/resend-verification", json={"email": "someone@uni.edu"}).status_code == 202


def test_other_routes_are_not_limited(client):
    for _ in range(40):
        assert client.get("/courses/").status_code == 200


@pytest.mark.parametrize("value", ["lots", "10/fortnight", "", "ten per minute"])
def test_invalid_rate_limit_settings_are_rejected(value):
    with pytest.raises(ValidationError, match="not a valid rate limit"):
        Settings(app_secret_key="x" * 32, rate_limit_login=value)
