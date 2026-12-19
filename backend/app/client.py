import logging
import os
import time
from typing import Optional
from app.reporting.attempts import record_attempt
from app.services.ratelimit import RateLimitedClient, get_shared_rate_limit_buckets

log = logging.getLogger(__name__)

_HTTP_ERROR_MESSAGES = {
    401: "Invalid or expired GitHub token.",
    403: "GitHub API access forbidden.",
    429: "GitHub API rate limit exceeded.",
}


class GitHubAPIError(RuntimeError):
    """Raised when the GitHub GraphQL API fails or returns an HTTP/API error."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


class GitHubInsufficientScopesError(GitHubAPIError):
    """GitHub denied part or all of the query due to token permissions."""

    def __init__(self):
        super().__init__("GitHub token lacks the required permissions.", status_code=200)


class GitHubRateLimitError(GitHubAPIError):
    """GitHub rejected a request because its API quota was exhausted."""

    def __init__(self, status_code: int = 429):
        super().__init__("GitHub API rate limit exceeded.", status_code=status_code)


def is_github_rate_limited(response) -> bool:
    if response.status_code == 429:
        return True
    if response.status_code != 403:
        return False
    headers = getattr(response, "headers", None) or {}
    if headers.get("Retry-After") or headers.get("X-RateLimit-Remaining") == "0":
        return True
    try:
        return "rate limit" in response.text.lower()
    except Exception:
        return False


class GraphGithubClient:
    def __init__(
        self,
        token,
        url: str = "https://api.github.com/graphql",
        timeout: int = 30,
        headers: dict | None = None,
        client: Optional[RateLimitedClient] = None,
    ):
        self.token = token or os.environ.get("GITHUB_TOKEN")
        self._owns_client = client is None
        self.url = url
        req_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "GithubAnalysis"
        }
        if headers:
            req_headers.update(headers)
        if self.token:
            req_headers["Authorization"] = f"Bearer {self.token}"
        self._headers = req_headers
        self._timeout = timeout
        self.rate_limited = False
        self.client = client or RateLimitedClient(
            headers=req_headers,
            timeout=timeout,
            buckets=get_shared_rate_limit_buckets(),
            github_token=token,
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self,*args):
        await self.close()

    async def execute(self, variables, headers: dict | None = None):
        request_headers = dict(self._headers)
        if headers:
            request_headers.update(headers)
        started = time.perf_counter()
        try:
            response = await self.client.post(
                self.url,
                json=variables or {},
                headers=request_headers,
                timeout=self._timeout,
            )
        except Exception as e:
            record_attempt(
                "github_graphql",
                url=self.url,
                status="exception",
                elapsed_ms=int((time.perf_counter() - started) * 1000),
            )
            log.error("GitHub GraphQL request failed: %r", e)
            raise GitHubAPIError(f"GitHub API request failed: {e or type(e).__name__}") from e

        record_attempt(
            "github_graphql",
            url=self.url,
            status=str(response.status_code),
            elapsed_ms=int((time.perf_counter() - started) * 1000),
        )
        if is_github_rate_limited(response):
            self.rate_limited = True
            raise GitHubRateLimitError(response.status_code)
        if response.status_code != 200:
            msg = _HTTP_ERROR_MESSAGES.get(
                response.status_code,
                f"GitHub API error (HTTP {response.status_code}).",
            )
            log.error("GitHub GraphQL HTTP %s: %s", response.status_code, msg)
            raise GitHubAPIError(msg, status_code=response.status_code)

        body = response.json() or {}
        errors = body.get("errors") or []
        if any(
            isinstance(err, dict) and (
                err.get("type") == "RATE_LIMITED"
                or "rate limit" in str(err.get("message", "")).lower()
            )
            for err in errors
        ):
            self.rate_limited = True
            raise GitHubRateLimitError(response.status_code)
        if any(
            isinstance(err, dict) and err.get("type") == "INSUFFICIENT_SCOPES"
            for err in errors
        ):
            raise GitHubInsufficientScopesError()
        if errors:
            log.warning("GraphQL errors: %s", errors)
            # Only NOT_FOUND errors are expected when probing missing users/repos.
            if body.get("data") is None and not any(
                isinstance(err, dict) and err.get("type") == "NOT_FOUND" for err in errors
            ):
                first_msg = (
                    errors[0].get("message") if isinstance(errors[0], dict) else str(errors[0])
                ) or "GitHub GraphQL error."
                raise GitHubAPIError(first_msg, status_code=200)
        return body.get("data")
        
    async def close(self):
        if self._owns_client:
            await self.client.aclose()
