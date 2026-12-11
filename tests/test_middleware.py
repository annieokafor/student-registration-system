import logging
import re

import pytest
from fastapi.testclient import TestClient

from main import app
from tests.conftest import PASSWORD, STUDENT

LINE = re.compile(r"^(GET|POST|PUT|PATCH|DELETE|OPTIONS) (/\S*) (\d{3}) (\d+\.\d)ms$")


def access_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "app.access"]


@pytest.fixture(autouse=True)
def capture_info(caplog):
    caplog.set_level(logging.INFO, logger="app")


def test_each_request_is_logged_with_method_path_status_and_duration(client, caplog):
    client.get("/courses/")
    client.get("/courses/999")
    client.post("/token", data={"username": "a@b.co", "password": "x"})
    lines = access_lines(caplog)
    assert [LINE.match(line).group(1, 2, 3) for line in lines] == [
        ("GET", "/courses/", "200"), ("GET", "/courses/999", "404"), ("POST", "/token", "401"),
    ]


@pytest.mark.parametrize("method, path, expected", [
    ("GET", "/", 200), ("GET", "/courses/999", 404), ("GET", "/users/me", 401), ("POST", "/courses/", 401),
    ("GET", "/student/0", 401), ("GET", "/auth/verify", 422),
])
def test_every_response_has_x_process_time(client, method, path, expected):
    response = client.request(method, path)
    assert response.status_code == expected
    assert float(response.headers["X-Process-Time"]) >= 0


def test_passwords_tokens_and_query_strings_are_never_logged(client, caplog, outbox, admin_headers):
    client.post("/auth/register", json=STUDENT)
    link_token = outbox.last_token(STUDENT["email"])
    client.get("/auth/verify", params={"token": link_token})
    access_token = client.post("/token", data={"username": STUDENT["email"], "password": PASSWORD}).json()["access_token"]
    client.get("/users/me", headers={"Authorization": f"Bearer {access_token}"})
    client.get("/courses/", params={"tag": "secret-query-value"})

    # The emailed link is meant to appear in the email log (it stands in for sending). Nothing else may leak.
    logged = "\n".join(r.getMessage() for r in caplog.records if r.name != "app.email")
    for secret in (PASSWORD, link_token, access_token, admin_headers["Authorization"], "secret-query-value",
                   "token=", "Bearer"):
        assert secret not in logged
    assert "GET /auth/verify 200" in logged


def test_crashes_are_logged_as_500_and_reraised(client, caplog):
    def boom():
        raise RuntimeError("kaboom")

    app.add_api_route("/__boom", boom)
    try:
        with TestClient(app, raise_server_exceptions=False) as crashing:
            assert crashing.get("/__boom").status_code == 500
    finally:
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", None) != "/__boom"]
    assert "GET /__boom 500" in [line.rsplit(" ", 1)[0] for line in access_lines(caplog)]
    assert any(r.levelno == logging.ERROR and r.name == "app.access" for r in caplog.records)


def test_uvicorn_access_log_is_switched_off(client):
    # It would log full URLs, query strings included, i.e. verification tokens.
    assert logging.getLogger("uvicorn.access").disabled


def test_log_email_backend_writes_the_email_to_the_log(caplog):
    from email_service import send_verification_email

    send_verification_email("someone@uni.edu", "the-token")
    [record] = [r for r in caplog.records if r.name == "app.email"]
    assert "to=someone@uni.edu" in record.getMessage()
    assert "/app/#/verify?token=the-token" in record.getMessage()
