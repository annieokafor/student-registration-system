"""The frontend at /app/: every page, file and module it needs is served, and the security headers that
protect the login token are sent with it."""
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

from config import BASE_DIR

FRONTEND = BASE_DIR / "frontend"
ROUTES = ["/", "/register", "/check-email", "/verify", "/login", "/courses", "/my-courses", "/profile", "/staff"]


class References(HTMLParser):
    """Collects src/href attributes, inline scripts and inline event handlers."""

    def __init__(self):
        super().__init__()
        self.urls, self.inline_scripts, self.handlers = [], 0, []
        self._in_script = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for name in ("src", "href"):
            if attrs.get(name):
                self.urls.append(attrs[name])
        if tag == "script" and not attrs.get("src"):
            self.inline_scripts += 1
        self.handlers += [name for name in attrs if name.startswith("on")]


def local(url):
    parts = urlsplit(url)
    return not parts.scheme and not parts.netloc and not url.startswith("#") and parts.path


def test_root_redirects_to_the_app(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/app/"


def test_app_page_is_served(client):
    response = client.get("/app/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>Roll Call</title>" in response.text
    assert 'src="js/main.js"' in response.text


def test_every_file_the_page_references_is_served(client):
    page = References()
    page.feed(client.get("/app/").text)
    urls = {urljoin("/app/", url.split("#")[0]) for url in page.urls if local(url)}
    assert "/app/js/main.js" in urls and "/app/assets/app.css" in urls
    for url in urls:
        assert client.get(url).status_code == 200, url


def test_every_javascript_import_resolves(client):
    """Walk the module graph from main.js, as the browser would, so a typo in an import path fails here."""
    pattern = re.compile(r"""(?:^|\n)\s*(?:import|export)\s[^;]*?from\s*["']([^"']+)["']|(?:^|\n)\s*import\s*["']([^"']+)["']""")
    seen, todo = set(), ["/app/js/main.js"]
    while todo:
        url = todo.pop()
        if url in seen:
            continue
        seen.add(url)
        response = client.get(url)
        assert response.status_code == 200, url
        assert "javascript" in response.headers["content-type"], url
        for match in pattern.finditer(response.text):
            todo.append(urljoin(url, match.group(1) or match.group(2)))
    pages = {f"/app/js/pages/{p.name}" for p in (FRONTEND / "js" / "pages").glob("*.js")}
    assert pages <= seen, f"page modules nobody imports: {pages - seen}"


def test_stylesheet_urls_resolve(client):
    for sheet in ("/app/assets/fonts.css", "/app/assets/theme.css", "/app/assets/backgrounds.css", "/app/assets/app.css"):
        # Drop inline data: URIs first: the SVGs inside them have their own url(#id) references.
        css = re.sub(r"""url\(\s*(["'])data:.*?\1\s*\)""", "", client.get(sheet).text)
        for url in re.findall(r"""url\(\s*["']?([^"')]+)""", css):
            assert client.get(urljoin(sheet, url)).status_code == 200, (sheet, url)


@pytest.mark.parametrize("path", ["/app/", "/app/index.html", "/app/js/main.js", "/app/assets/app.css"])
def test_frontend_security_headers(client, path):
    headers = client.get(path).headers
    csp = dict(part.strip().split(" ", 1) for part in headers["content-security-policy"].split(";"))
    assert csp["script-src"] == "'self'"            # no inline scripts, no eval, no other origins
    assert csp["default-src"] == "'self'"
    assert csp["style-src"] == "'self'"             # the app has no inline styles
    assert csp["connect-src"] == "'self'"           # the token can only be sent to this origin
    assert csp["frame-ancestors"] == "'none'"
    assert csp["object-src"] == "'none'"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"


def test_only_the_style_preview_may_use_inline_styles(client):
    csp = client.get("/app/preview.html").headers["content-security-policy"]
    assert "style-src 'self' 'unsafe-inline'" in csp
    assert "script-src 'self';" in csp


def test_app_markup_has_no_inline_styles():
    for path in [FRONTEND / "index.html", *(FRONTEND / "js").rglob("*.js")]:
        assert 'style="' not in path.read_text(encoding="utf-8"), path.name


def test_api_responses_do_not_get_the_page_policy(client):
    assert "content-security-policy" not in client.get("/courses/").headers


def test_app_page_has_no_inline_scripts_or_handlers():
    """The Content-Security-Policy would block them, so they must never creep in."""
    page = References()
    page.feed((FRONTEND / "index.html").read_text(encoding="utf-8"))
    assert page.inline_scripts == 0
    assert page.handlers == []
    for script in (FRONTEND / "js").rglob("*.js"):
        assert not re.search(r"""\son[a-z]+=["']""", script.read_text(encoding="utf-8")), script


def test_api_base_is_defined_in_one_place():
    definitions = [p for p in (FRONTEND / "js").rglob("*.js")
                   if re.search(r"\bAPI_BASE\s*=", p.read_text(encoding="utf-8"))]
    assert [p.name for p in definitions] == ["api.js"]
    for script in (FRONTEND / "js").rglob("*.js"):
        text = script.read_text(encoding="utf-8")
        assert "fetch(" not in text or script.name == "api.js", f"{script.name} calls fetch directly"


def test_router_knows_every_page():
    main = (FRONTEND / "js" / "main.js").read_text(encoding="utf-8")
    for route in ROUTES:
        assert f'"{route}": {{ page:' in main, route


def test_token_is_kept_in_session_storage_only():
    """localStorage (kept forever, shared by every tab) holds only display preferences; the token lives in
    sessionStorage, and no cookies are used."""
    used = {"localStorage": set(), "sessionStorage": set()}
    for script in [*(FRONTEND / "js").rglob("*.js")]:
        text = script.read_text(encoding="utf-8")
        assert "document.cookie" not in text, script.name
        for store, key in re.findall(r"""(localStorage|sessionStorage)\.(?:get|set|remove)Item\(\s*["']([^"']+)""", text):
            used[store].add(key)
        for store, constant in re.findall(r"""(localStorage|sessionStorage)\.(?:get|set|remove)Item\(\s*([A-Z_]+)""", text):
            used[store].add(constant)
    assert used["localStorage"] == {"rollcall.background", "rollcall.motion"}
    assert used["sessionStorage"] == {"KEY", "PENDING_EMAIL_KEY"}
    session_js = (FRONTEND / "js" / "session.js").read_text(encoding="utf-8")
    assert 'const KEY = "rollcall.session";' in session_js


def test_verification_link_opens_the_frontend_verify_page(client, outbox):
    from tests.conftest import STUDENT

    client.post("/auth/register", json=STUDENT)
    body = outbox.to(STUDENT["email"])[-1].body
    link = re.search(r"https?://\S+", body).group(0)
    parts = urlsplit(link)
    assert parts.path == "/app/"
    assert parts.fragment.startswith("/verify?token=")
    assert client.get(parts.path).status_code == 200
    token = outbox.last_token(STUDENT["email"])
    assert client.get("/auth/verify", params={"token": token}).status_code == 200
