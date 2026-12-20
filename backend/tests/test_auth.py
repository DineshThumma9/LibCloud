from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.routes.auth import COOKIE_NAME, STATE_COOKIE, seal_token, unseal_token


@pytest.fixture(autouse=True)
def use_request_url_by_default(monkeypatch):
    monkeypatch.setattr(settings, "app_public_url", "")


def test_seal_and_unseal_token_roundtrip():
    secret = "test-secret-key"
    sealed = seal_token("gho_12345", secret)
    assert sealed != "gho_12345"
    assert unseal_token(sealed, secret) == "gho_12345"
    assert unseal_token(sealed, "wrong-secret") is None
    assert unseal_token("not-a-valid-token", secret) is None


def test_oauth_flow_and_scan_cookie_precedence(monkeypatch):
    monkeypatch.setattr(settings, "github_client_id", "client-id")
    monkeypatch.setattr(settings, "github_client_secret", "client-secret")
    monkeypatch.setattr(settings, "oauth_session_secret", "session-secret")
    monkeypatch.setattr(settings, "frontend_url", "")

    client = TestClient(app)

    status = client.get("/api/auth/status").json()
    assert status == {"enabled": True, "connected": False}

    login = client.get("/api/auth/github/login", follow_redirects=False)
    assert login.status_code == 307
    assert "https://github.com/login/oauth/authorize?" in login.headers["location"]
    scopes = parse_qs(urlparse(login.headers["location"]).query)["scope"][0].split()
    assert set(scopes) == {"read:user", "public_repo"}
    state = client.cookies.get(STATE_COOKIE)
    assert state

    bad_cb = client.get("/api/auth/github/callback?code=abc&state=wrong", follow_redirects=False)
    assert bad_cb.status_code == 400

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"access_token": "gho_oauth_token"}

    with patch("app.routes.auth.httpx.AsyncClient.post", new=AsyncMock(return_value=FakeResponse())):
        cb = client.get(
            f"/api/auth/github/callback?code=abc&state={state}",
            follow_redirects=False,
        )

    assert cb.status_code == 200
    assert "location" not in cb.headers
    assert 'content="0;url=/"' in cb.text
    assert client.cookies.get(COOKIE_NAME)
    assert client.get("/api/auth/status").json() == {"enabled": True, "connected": True}

    captured_tokens: list[str | None] = []

    async def fake_pipeline(jm, _username, token=None, scan_all=False):
        captured_tokens.append(token)
        await jm.emit("done", {"total": 0})

    with patch("app.routes.scan.run_pipeline", side_effect=fake_pipeline):
        client.get("/libcloud?username=octocat")
        client.get("/libcloud?username=octocat", headers={"Authorization": "Bearer ghp_manual"})

    assert captured_tokens == ["gho_oauth_token", "ghp_manual"]

    disc = client.post("/api/auth/disconnect")
    assert disc.status_code == 200
    assert client.get("/api/auth/status").json() == {"enabled": True, "connected": False}


def test_oauth_private_repo_scope_requires_explicit_opt_in(monkeypatch):
    monkeypatch.setattr(settings, "github_client_id", "client-id")
    monkeypatch.setattr(settings, "github_client_secret", "client-secret")
    monkeypatch.setattr(settings, "oauth_session_secret", "session-secret")

    client = TestClient(app)

    private_login = client.get(
        "/api/auth/github/login?private=true", follow_redirects=False
    )
    assert private_login.status_code == 307
    assert "scope=repo" in private_login.headers["location"]

    scope_login = client.get(
        "/api/auth/github/login?scope=repo", follow_redirects=False
    )
    assert scope_login.status_code == 307
    assert "scope=repo" in scope_login.headers["location"]


def test_oauth_callback_redirects_to_frontend_url(monkeypatch):
    monkeypatch.setattr(settings, "github_client_id", "client-id")
    monkeypatch.setattr(settings, "github_client_secret", "client-secret")
    monkeypatch.setattr(settings, "oauth_session_secret", "session-secret")
    monkeypatch.setattr(settings, "frontend_url", "https://frontend.example/")

    client = TestClient(app)
    login = client.get("/api/auth/github/login", follow_redirects=False)
    state = client.cookies.get(STATE_COOKIE)
    assert login.status_code == 307 and state

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"access_token": "gho_oauth_token"}

    with patch("app.routes.auth.httpx.AsyncClient.post", new=AsyncMock(return_value=FakeResponse())):
        cb = client.get(
            f"/api/auth/github/callback?code=abc&state={state}",
            follow_redirects=False,
        )

    assert cb.status_code == 200
    assert "location" not in cb.headers
    assert 'content="0;url=https://frontend.example"' in cb.text
    assert cb.headers["cache-control"] == "no-store"


def test_oauth_callback_sanitizes_malformed_redirect_url(monkeypatch):
    monkeypatch.setattr(settings, "github_client_id", "client-id")
    monkeypatch.setattr(settings, "github_client_secret", "client-secret")
    monkeypatch.setattr(settings, "oauth_session_secret", "session-secret")
    monkeypatch.setattr(
        settings,
        "frontend_url",
        "https://frontend.example\n" + " " * 160 + "OPS_USER=admin",
    )

    client = TestClient(app)
    login = client.get("/api/auth/github/login", follow_redirects=False)
    state = client.cookies.get(STATE_COOKIE)
    assert login.status_code == 307 and state

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"access_token": "gho_oauth_token"}

    with patch("app.routes.auth.httpx.AsyncClient.post", new=AsyncMock(return_value=FakeResponse())):
        cb = client.get(
            f"/api/auth/github/callback?code=abc&state={state}",
            follow_redirects=False,
        )

    assert cb.status_code == 200
    assert 'content="0;url=https://frontend.example"' in cb.text
    assert "OPS_USER" not in cb.text
    assert "ops_user" not in cb.text.lower()


def test_oauth_callback_falls_back_to_public_url_for_redirect(monkeypatch):
    monkeypatch.setattr(settings, "github_client_id", "client-id")
    monkeypatch.setattr(settings, "github_client_secret", "client-secret")
    monkeypatch.setattr(settings, "oauth_session_secret", "session-secret")
    monkeypatch.setattr(settings, "frontend_url", "")
    monkeypatch.setattr(settings, "app_public_url", "https://public.example/")

    client = TestClient(app, base_url="https://public.example")
    login = client.get("/api/auth/github/login", follow_redirects=False)
    state = client.cookies.get(STATE_COOKIE)
    assert login.status_code == 307 and state

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"access_token": "gho_oauth_token"}

    with patch("app.routes.auth.httpx.AsyncClient.post", new=AsyncMock(return_value=FakeResponse())):
        cb = client.get(
            f"/api/auth/github/callback?code=abc&state={state}",
            follow_redirects=False,
        )

    assert cb.status_code == 200
    assert 'content="0;url=https://public.example"' in cb.text
    status = client.get("/api/auth/status")
    assert status.headers["cache-control"] == "no-store"
    assert status.json() == {"enabled": True, "connected": True}


def test_oauth_uses_public_callback_behind_proxy(monkeypatch):
    monkeypatch.setattr(settings, "github_client_id", "client-id")
    monkeypatch.setattr(settings, "github_client_secret", "client-secret")
    monkeypatch.setattr(settings, "oauth_session_secret", "session-secret")
    monkeypatch.setattr(settings, "app_public_url", "https://frontend.example")
    monkeypatch.setattr(settings, "frontend_url", "https://frontend.example")

    client = TestClient(app, base_url="https://frontend.example")
    login = client.get(
        "/api/auth/github/login",
        headers={"x-forwarded-host": "backend.example", "x-forwarded-proto": "http"},
        follow_redirects=False,
    )
    params = parse_qs(urlparse(login.headers["location"]).query)
    callback_url = "https://frontend.example/api/auth/github/callback"
    assert params["redirect_uri"] == [callback_url]
    assert "Secure" in login.headers["set-cookie"]
    assert login.headers["cache-control"] == "no-store"
    state = params["state"][0]
    assert client.cookies.get(STATE_COOKIE) == state

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"access_token": "gho_oauth_token"}

    with patch("app.routes.auth.httpx.AsyncClient.post", new=AsyncMock(return_value=FakeResponse())) as exchange:
        cb = client.get(
            callback_url,
            params={"code": "abc", "state": state},
            headers={"x-forwarded-host": "other-backend.example", "x-forwarded-proto": "http"},
            follow_redirects=False,
        )

    assert cb.status_code == 200
    assert exchange.call_args.kwargs["data"]["redirect_uri"] == callback_url
    assert "location" not in cb.headers
    assert 'content="0;url=https://frontend.example"' in cb.text
    assert cb.headers["content-type"].startswith("text/html")
    assert cb.headers["referrer-policy"] == "no-referrer"
    assert cb.headers["cache-control"] == "no-store"
    assert any(COOKIE_NAME in cookie and "Secure" in cookie for cookie in cb.headers.get_list("set-cookie"))
    assert not client.cookies.get(STATE_COOKIE)
    assert client.get("/api/auth/status").json() == {"enabled": True, "connected": True}


def test_public_oauth_login_requests_dependency_graph_scope(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from starlette.datastructures import URL
    from app.routes.auth import github_login

    monkeypatch.setattr(settings, "github_client_id", "client-id")
    monkeypatch.setattr(settings, "github_client_secret", "client-secret")
    monkeypatch.setattr(settings, "oauth_session_secret", "session-secret")
    request = SimpleNamespace(
        headers={},
        url=URL("http://testserver/api/auth/github/login"),
        url_for=lambda name: URL("http://testserver/api/auth/github/callback"),
    )

    public = asyncio.run(github_login(request))
    private = asyncio.run(github_login(request, private=True))
    public_scopes = parse_qs(urlparse(public.headers["location"]).query)["scope"][0].split()
    private_scopes = parse_qs(urlparse(private.headers["location"]).query)["scope"][0].split()
    assert set(public_scopes) == {"read:user", "public_repo"}
    assert private_scopes == ["repo"]
