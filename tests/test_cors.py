import pytest
from pydantic import ValidationError

from config import Settings

ALLOWED = "http://localhost:3000"
ALSO_ALLOWED = "http://127.0.0.1:5500"
BLOCKED = "https://evil.example"


def preflight(client, origin, method="POST", headers="authorization,content-type"):
    return client.options("/courses/", headers={
        "Origin": origin, "Access-Control-Request-Method": method, "Access-Control-Request-Headers": headers,
    })


@pytest.mark.parametrize("origin", [ALLOWED, ALSO_ALLOWED])
def test_preflight_from_an_allowed_origin(client, origin):
    response = preflight(client, origin)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin     # echoed, never "*"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "X-Process-Time" in response.headers


def test_preflight_from_another_origin_is_refused(client):
    response = preflight(client, BLOCKED)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_preflight_for_a_header_we_do_not_allow_is_refused(client):
    assert preflight(client, ALLOWED, headers="x-something-else").status_code == 400


def test_simple_request_from_an_allowed_origin_can_read_our_headers(client):
    response = client.get("/courses/", headers={"Origin": ALLOWED})
    assert response.headers["access-control-allow-origin"] == ALLOWED
    exposed = response.headers["access-control-expose-headers"]
    assert "X-Process-Time" in exposed and "Retry-After" in exposed


def test_simple_request_from_another_origin_gets_no_cors_headers(client):
    response = client.get("/courses/", headers={"Origin": BLOCKED})
    assert response.status_code == 200                       # the browser, not the server, blocks the read
    assert "access-control-allow-origin" not in response.headers


def make(cors_origins: str) -> Settings:
    return Settings(app_secret_key="x" * 32, cors_origins=cors_origins)


def test_default_origins():
    assert make(Settings.model_fields["cors_origins"].default).cors_origin_list == [ALLOWED, ALSO_ALLOWED]


def test_comma_separated_origins_are_parsed():
    assert make(" https://app.uni.edu , http://localhost:3000,").cors_origin_list == [
        "https://app.uni.edu", "http://localhost:3000"]
    assert make("").cors_origin_list == []


@pytest.mark.parametrize("bad", [
    "*", "http://localhost:3000,*", "https://*.uni.edu",
    "http://localhost:3000/", "https://app.uni.edu/path", "localhost:3000", "ftp://files.uni.edu",
])
def test_wildcards_and_malformed_origins_are_rejected(bad):
    with pytest.raises(ValidationError):
        make(bad)
