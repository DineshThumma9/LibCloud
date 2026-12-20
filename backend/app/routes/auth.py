import base64
import hashlib
import hmac
import logging
import secrets
from html import escape
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.config import sanitize_public_url, settings

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger(__name__)
COOKIE_NAME = "libcloud_gh_token"
STATE_COOKIE = "libcloud_oauth_state"
GITHUB_OAUTH_URL = "https://github.com/login/oauth"


def _fernet(secret: str) -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    return Fernet(key)


def seal_token(token: str, secret: str) -> str:
    return _fernet(secret).encrypt(token.encode()).decode()


def unseal_token(cookie: str, secret: str) -> str | None:
    if not cookie or not secret:
        return None
    try:
        return _fernet(secret).decrypt(cookie.encode()).decode()
    except InvalidToken:
        return None


def _oauth_ready() -> bool:
    return bool(
        settings.github_client_id
        and settings.github_client_secret
        and settings.oauth_session_secret
    )


def _is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return proto.split(",", 1)[0].strip().lower() == "https"


def _callback_uri(request: Request) -> str:
    public_url = sanitize_public_url(settings.app_public_url)
    if public_url:
        return f"{public_url}/api/auth/github/callback"
    url = request.url_for("github_callback")
    forwarded_host = request.headers.get("x-forwarded-host")
    if forwarded_host:
        url = url.replace(netloc=forwarded_host.split(",", 1)[0].strip())
    if _is_https(request) and url.scheme != "https":
        url = url.replace(scheme="https")
    return str(url)


def _post_oauth_redirect() -> str:
    for candidate in (settings.frontend_url, settings.app_public_url):
        destination = sanitize_public_url(candidate)
        if destination:
            return destination
    return "/"


@router.get("/status")
async def oauth_status(request: Request):
    enabled = _oauth_ready()
    connected = bool(
        enabled
        and unseal_token(
            request.cookies.get(COOKIE_NAME, ""),
            settings.oauth_session_secret or "",
        )
    )
    return JSONResponse(
        {"enabled": enabled, "connected": connected},
        headers={"Cache-Control": "no-store"},
    )


@router.get("/github/login")
async def github_login(
    request: Request,
    private: bool = False,
    private_repos: bool = False,
    scope: str | None = None,
):
    if not _oauth_ready():
        raise HTTPException(status_code=503, detail="GitHub OAuth is not configured")
    state = secrets.token_urlsafe(24)
    # GitHub's dependency graph fields require public_repo. OAuth scopes
    # include write permissions, so private repository access remains opt-in.
    requested_scopes = set((scope or "").replace(",", " ").split())
    request_private_repos = private or private_repos or "repo" in requested_scopes
    callback_uri = _callback_uri(request)
    params = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": callback_uri,
            "scope": "repo" if request_private_repos else "read:user public_repo",
            "state": state,
        }
    )
    resp = RedirectResponse(f"{GITHUB_OAUTH_URL}/authorize?{params}")
    resp.headers["Cache-Control"] = "no-store"
    resp.set_cookie(
        STATE_COOKIE,
        state,
        httponly=True,
        samesite="lax",
        secure=_is_https(request) or callback_uri.startswith("https://"),
        max_age=600,
    )
    return resp


@router.get("/github/callback", name="github_callback")
async def github_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
):
    if not _oauth_ready():
        raise HTTPException(status_code=503, detail="GitHub OAuth is not configured")
    expected = request.cookies.get(STATE_COOKIE, "")
    if not code or not state or not expected or not hmac.compare_digest(state, expected):
        log.warning(
            "GitHub OAuth callback rejected (code present=%s, state present=%s, state cookie present=%s)",
            bool(code), bool(state), bool(expected),
        )
        raise HTTPException(status_code=400, detail="Invalid OAuth state")

    callback_uri = _callback_uri(request)
    async with httpx.AsyncClient(timeout=15) as client:
        res = await client.post(
            f"{GITHUB_OAUTH_URL}/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
                "redirect_uri": callback_uri,
            },
        )

    if res.status_code != 200:
        raise HTTPException(status_code=502, detail="GitHub OAuth token exchange failed")

    token = res.json().get("access_token")
    if not token:
        raise HTTPException(status_code=400, detail="Failed to obtain GitHub token")

    redirect_to = _post_oauth_redirect()
    destination = escape(redirect_to, quote=True)
    # The callback passes through external proxies. Return an HTML navigation
    # so the browser can continue after receiving the OAuth session cookies.
    resp = HTMLResponse(
        f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<meta http-equiv="refresh" content="0;url={destination}">'
        '<title>GitHub connected</title></head><body>'
        f'<p>GitHub connected. <a href="{destination}">Continue to LibCloud</a>.</p>'
        '</body></html>',
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )
    resp.delete_cookie(STATE_COOKIE)
    resp.set_cookie(
        COOKIE_NAME,
        seal_token(token, settings.oauth_session_secret or ""),
        httponly=True,
        samesite="lax",
        secure=_is_https(request) or callback_uri.startswith("https://"),
        max_age=60 * 60 * 24 * 30,
    )
    return resp


@router.post("/disconnect")
async def disconnect():
    resp = JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})
    resp.delete_cookie(COOKIE_NAME)
    return resp
