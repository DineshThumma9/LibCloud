import logging
import os
from typing import Optional

log = logging.getLogger(__name__)

from app.services.ratelimit import RateLimitedClient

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
        self.client = client or RateLimitedClient(headers=req_headers, timeout=timeout)

    async def __aenter__(self):
        return self

    async def __aexit__(self,*args):
        await self.close()

    async def execute(self, variables, headers: dict | None = None):
        request_headers = dict(self._headers)
        if headers:
            request_headers.update(headers)
        try:
            response = await self.client.post(self.url, json=variables or {}, headers=request_headers)
            if response.status_code == 200:
                body = response.json() or {}
                if "errors" in body and body["errors"]:
                    log.warning("GraphQL errors: %s", body["errors"])
                return body.get("data")
            log.error("HTTP error: %s", response.status_code)
            return None 
            
        except Exception as e:
            log.error("Error has occurred with code Error: %s", str(e))
            return None 
    async def close(self):
        if self._owns_client:
            await self.client.aclose()
